"""Account requests and usage, with a fake Codex process and synthetic account data."""

import pytest

from claude_panel import config
from claude_panel.core.usage import FIVE_HOUR, SEVEN_DAY, Gauge, codex_rate_limit_gauges
from claude_panel.system import codex_auth
from codex_harness import Fake, stop_bridge, wait_until
from fake_codex import ACCOUNT, AUTH_URL


@pytest.fixture
def fake(tmp_path, monkeypatch):
    server = Fake(tmp_path, monkeypatch)
    yield server
    for chat in server.bridges:
        stop_bridge(chat.bridge)


def rpc(bridge, method, params):
    return bridge._submit(bridge._client.request(method, params)).result(5)


def notify(bridge, method, **params):
    rpc(bridge, "fake/account/notify", {"method": method, "params": params})


def window(minutes, used, resets=None):
    return {"windowDurationMins": minutes, "usedPercent": used, "resetsAt": resets}


def snapshot(*, primary=None, secondary=None, limit_id="codex"):
    return {"limitId": limit_id, "primary": primary, "secondary": secondary}


def test_codex_limits_are_percentages_and_identified_by_duration_in_one_bucket():
    usage = {
        "rateLimits": snapshot(primary=window(300, 90), limit_id=None),
        "rateLimitsByLimitId": {
            "codex": snapshot(primary=window(10080, 12, 1900000000), secondary=window(300, 45)),
            "other": snapshot(primary=window(300, 88), limit_id="other"),
        },
    }
    gauges = codex_rate_limit_gauges(usage, read=True)
    assert gauges[FIVE_HOUR] == Gauge(45)
    assert gauges[SEVEN_DAY].percent == 12 and "se reinicia" in gauges[SEVEN_DAY].detail
    assert codex_rate_limit_gauges({"rateLimits": usage["rateLimits"]}) == {FIVE_HOUR: Gauge(90)}
    assert codex_rate_limit_gauges({"rateLimits": usage["rateLimitsByLimitId"]["other"]}) is None
    assert (
        codex_rate_limit_gauges({"rateLimits": snapshot(primary=window(None, 90), secondary=window(300, None))}) == {}
    )


@pytest.mark.parametrize("account", [None, {"account": {"type": "apiKey"}, "requiresOpenaiAuth": True}])
def test_missing_chatgpt_session_keeps_every_request_out_of_the_chat(fake, account):
    fake.play(account=account)
    chat = fake.bridge()
    wait_until(lambda: chat.bridge.chatgpt_status.phase == "signed_out")
    assert chat.turn() == codex_auth.SIGN_IN
    assert fake.received("account/read") == [{"refreshToken": True}]
    assert fake.received("thread/start") == fake.received("turn/start") == []
    assert fake.received("account/rateLimits/read") == []
    assert 'cli_auth_credentials_store = "keyring"' in (config.CODEX_HOME / "config.toml").read_text()


def test_browser_login_uses_the_current_id_and_logs_out_only_that_account(fake):
    fake.play(account=None)
    chat = fake.bridge()
    bridge = chat.bridge
    wait_until(lambda: bridge.chatgpt_status.phase == "signed_out")
    bridge.chatgpt_action("login")
    bridge.chatgpt_action("login")
    login_id, url, generation = chat.wait("chatgpt_browser")[0]
    assert url == AUTH_URL and bridge.is_chatgpt_login_current(login_id, generation)
    assert fake.received("account/login/start") == [{"type": "chatgpt"}]
    fake.play(account=ACCOUNT)
    notify(bridge, "account/login/completed", loginId="old-login", success=True)
    assert bridge.chatgpt_status.phase == "signing_in"
    notify(bridge, "account/login/completed", loginId=login_id, success=True)
    wait_until(lambda: bridge.chatgpt_status.signed_in)
    assert bridge.chatgpt_status.account.plan == "Plus"
    assert bridge.chatgpt_status.account.email == "ana@example.test"
    assert chat.turn() == "" and bridge.session_id
    bridge.chatgpt_action("logout")
    bridge.chatgpt_action("logout")
    wait_until(lambda: bridge.chatgpt_status.phase == "signed_out")
    assert bridge.session_id is None and fake.received("account/logout") == [{}]
    assert len(fake.starts()) == 1
    assert chat.turn() == "Sesión de ChatGPT cerrada en Estrela."
    assert len(fake.received("turn/start")) == 1


def test_cancel_before_the_login_start_reply_and_drop_its_late_completion(fake):
    fake.play(account=None, deferAccount=["account/login/start"])
    chat = fake.bridge()
    bridge = chat.bridge
    wait_until(lambda: bridge.chatgpt_status.phase == "signed_out")
    bridge.chatgpt_action("login")
    wait_until(lambda: fake.received("account/login/start"))
    bridge.chatgpt_action("cancel")
    wait_until(lambda: bridge.chatgpt_status.phase == "canceling")
    rpc(bridge, "fake/account/release", {"method": "account/login/start"})
    wait_until(lambda: bridge.chatgpt_status.phase == "signed_out")
    notify(bridge, "account/login/completed", loginId="login-1", success=True)
    assert fake.received("account/login/cancel") == [{"loginId": "login-1"}]
    assert chat.of("chatgpt_browser") == [] and not bridge.chatgpt_status.signed_in


def test_read_and_login_failures_use_fixed_messages(fake):
    private_error = f"keyring refused ana@example.test, {AUTH_URL}"
    fake.play(account=None, accountErrors={"account/read": private_error})
    chat = fake.bridge()
    bridge = chat.bridge
    wait_until(lambda: bridge.chatgpt_status.phase == "error")
    assert bridge.chatgpt_status.message == codex_auth.KEYRING
    fake.play(accountErrors={"account/login/start": private_error})
    bridge.chatgpt_action("check")
    wait_until(lambda: bridge.chatgpt_status.phase == "signed_out")
    bridge.chatgpt_action("login")
    wait_until(lambda: bridge.chatgpt_status.message == codex_auth.KEYRING)
    assert not chat.of("chatgpt_browser") and private_error not in repr(chat.seen)


def test_an_auth_file_in_estrela_home_does_not_enable_file_auth(fake):
    config.CODEX_HOME.mkdir()
    (config.CODEX_HOME / "auth.json").write_text('{"synthetic":true}')
    chat = fake.bridge()
    wait_until(lambda: chat.bridge.chatgpt_status.phase == "error")
    assert "auth.json" in chat.bridge.chatgpt_status.message
    assert not fake.starts()


def test_account_refresh_expiry_clears_the_thread_and_allows_sign_in(fake):
    chat = fake.bridge()
    bridge = chat.bridge
    assert chat.turn() == "" and bridge.session_id
    fake.play(accountErrors={"account/read": "HTTP 401 from account refresh"})
    notify(bridge, "account/updated", authMode="chatgpt", planType="plus")
    wait_until(lambda: bridge.chatgpt_status.message == codex_auth.EXPIRED)
    assert bridge.session_id is None and bridge.chatgpt_status.phase == "signed_out"
    assert chat.turn() == codex_auth.EXPIRED
    assert len(fake.received("turn/start")) == 1
    bridge.chatgpt_action("login")
    assert chat.wait("chatgpt_browser")[0][1] == AUTH_URL


def test_a_newer_notification_wins_against_an_in_flight_limits_read(fake):
    method = "account/rateLimits/read"
    initial = {"rateLimits": snapshot(primary=window(300, 21))}
    fake.play(accountLimits=initial, deferAccount=[method])
    chat = fake.bridge()
    bridge = chat.bridge
    wait_until(lambda: fake.received(method))
    notify(bridge, "account/rateLimits/updated", rateLimits=snapshot(primary=window(10080, 62)))
    wait_until(lambda: chat.of("chatgpt_limits")[-1][0] == {SEVEN_DAY: Gauge(62)})
    notify(bridge, "account/rateLimits/updated", rateLimits=snapshot(primary=window(300, 80), limit_id="other"))
    rpc(bridge, "fake/account/release", {"method": method})
    chat.settle()
    assert chat.of("chatgpt_limits")[-1][0] == {SEVEN_DAY: Gauge(62)}
    assert chat.turn() == ""


def test_same_engine_switch_cancels_login_and_gpt_api_uses_no_account_rpcs(fake, keychain):
    keychain.put("gpt-api", "sk-test-0123456789")
    fake.play(account=None)
    chat = fake.bridge()
    bridge = chat.bridge
    wait_until(lambda: bridge.chatgpt_status.phase == "signed_out")
    bridge.chatgpt_action("login")
    login_id, _, generation = chat.wait("chatgpt_browser")[0]
    bridge.set_provider("gpt-api", "gpt-5.5", "low")
    chat.wait("ready", 2)
    bridge.chatgpt_action("logout")
    assert chat.turn() == ""
    assert not bridge.is_chatgpt_login_current(login_id, generation)
    assert fake.received("account/login/cancel") == [{"loginId": login_id}]
    assert len(fake.received("account/read")) == 1
    assert fake.received("account/logout") == []
    assert "ephemeral" in (config.CODEX_HOME / "config.toml").read_text()

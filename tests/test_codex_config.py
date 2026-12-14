"""Lo que la app le da al app-server de Codex (core/codex_config.py): config.toml, entorno y parámetros del chat."""

import asyncio
import os
import shutil
import sys
import tomllib
from pathlib import Path

import pytest

from claude_panel import config
from claude_panel.core import codex_config, providers
from claude_panel.core.codex_client import CodexClient

KEY = "sk-test-0123456789"
HELPER = ["/usr/bin/python3", "-P", "-E", "-m", "claude_panel.keyhelper", "gpt-api"]
ODD_PATH = '/nowhere/José Pérez/mi "carpeta"/c:\\tmp/tab\there/del\x7f/ñ 🙂/session'
DISABLED = (
    "unified_exec_tty",
    "view_image",
    "multi_agent",
    "multi_agent_v2",
    "apps",
    "plugins",
    "hooks",
    "image_generation",
    "shell_snapshot",
    "tool_suggest",
    "goals",
    "sleep_tool",
    "skill_mcp_dependency_install",
)


def toml(provider=providers.GPT, session_dir="/home/ana/session", helper=None, **options) -> dict:
    return tomllib.loads(codex_config.config_toml(provider, session_dir, helper, **options))


def test_codex_has_a_home_of_its_own_next_to_the_session():
    assert config.CODEX_HOME == config.STATE_DIR / "codex"
    assert config.CODEX_HOME.parent == config.SESSION_DIR.parent


# ------------------------------------------------------------ config.toml
@pytest.mark.parametrize(("provider", "helper"), [(providers.GPT, None), (providers.GPT_API, HELPER)])
def test_the_config_is_hardened(provider, helper):
    data = toml(provider, helper=helper)
    assert data["projects"]["/home/ana/session"] == {"trust_level": "untrusted"}
    assert data["agents"] == {"enabled": False}
    assert data["features"] == dict.fromkeys(DISABLED, False)
    assert data["shell_environment_policy"] == {"ignore_default_excludes": False}
    assert data["web_search"] == "live"
    assert "approval_policy" not in data  # «untrusted» is not accepted in the file: it goes in thread/start


def test_the_subscription_keeps_the_login_in_the_keychain_and_uses_openai():
    data = toml()
    assert data["cli_auth_credentials_store"] == "keyring"
    assert "model_provider" not in data and "model_providers" not in data


def test_the_api_key_goes_through_a_provider_of_our_own_and_the_helper():
    data = toml(providers.GPT_API, helper=HELPER)
    chosen = data["model_provider"]
    assert chosen == codex_config.API_PROVIDER_ID and chosen != "openai"  # «openai» is reserved
    assert list(data["model_providers"]) == [chosen]
    entry = data["model_providers"][chosen]
    assert entry["base_url"] == "https://api.openai.com/v1" and entry["wire_api"] == "responses"
    assert entry["name"] != "OpenAI"  # that name turns on things that are only of the built-in provider
    assert entry["supports_standalone_web_search"] is True  # without it the newest models have no web search
    assert entry["auth"]["command"] == HELPER[0] and entry["auth"]["args"] == HELPER[1:]
    assert entry["auth"]["timeout_ms"] >= 30_000  # a locked keychain asks for its password first
    assert "env_key" not in entry and "experimental_bearer_token" not in entry
    assert data["cli_auth_credentials_store"] == "ephemeral"  # nothing of this provider is ever saved by Codex


def test_no_key_is_written_in_the_file(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    for provider, helper in ((providers.GPT, None), (providers.GPT_API, providers.helper_argv(providers.GPT_API))):
        assert KEY not in codex_config.config_toml(provider, "/s", helper)


def test_odd_paths_are_read_back_as_they_are():
    helper = [ODD_PATH + "/python", "--key-helper", "gpt-api"]
    data = toml(providers.GPT_API, ODD_PATH, helper)
    assert list(data["projects"]) == [ODD_PATH]
    auth = data["model_providers"][data["model_provider"]]["auth"]
    assert [auth["command"], *auth["args"]] == helper


def test_a_session_behind_a_link_is_untrusted_by_both_names(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    projects = toml(session_dir=link)["projects"]
    assert projects == {str(link): {"trust_level": "untrusted"}, str(real.resolve()): {"trust_level": "untrusted"}}


def test_every_mcp_server_asks_for_every_tool():
    data = toml(mcp_servers={"panel": ["/usr/bin/python3", "-m", "server"], "odd name.x": ["/bin/run"]})
    assert data["mcp_servers"]["panel"] == {
        "command": "/usr/bin/python3",
        "args": ["-m", "server"],
        "default_tools_approval_mode": "prompt",
    }
    assert data["mcp_servers"]["odd name.x"]["default_tools_approval_mode"] == "prompt"
    assert "mcp_servers" not in toml()


def test_the_api_key_provider_without_a_helper_is_an_error():
    for helper in (None, []):
        with pytest.raises(ValueError):
            codex_config.config_toml(providers.GPT_API, "/s", helper)


@pytest.mark.parametrize("provider", [providers.CLAUDE, providers.DEEPSEEK])
def test_a_provider_of_the_claude_cli_has_no_codex_config(provider):
    with pytest.raises(ValueError):
        codex_config.config_toml(provider, "/s", HELPER)
    with pytest.raises(ValueError):
        codex_config.thread_params(provider, "opus", "low", "/s")


# ------------------------------------------------------------ the environment of the app-server
def test_the_environment_has_no_keys_and_its_own_home():
    dropped = [
        "OPENAI_API_KEY",
        "CODEX_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_ORG_ID",
        "OPENAI_ORGANIZATION",
        "OPENAI_PROJECT",
        "MY_SERVICE_KEY",
        "GH_TOKEN",
        "CLIENT_SECRET",
        "my_lower_token",
        *providers.MANAGED_VARS,
    ]
    base = {name: KEY for name in dropped} | {"PATH": "/bin", "HOME": "/home/ana", "CODEX_HOME": "/home/ana/.codex"}
    before = dict(base)
    env = codex_config.codex_env(base)
    assert env == {"PATH": "/bin", "HOME": "/home/ana", "CODEX_HOME": str(config.CODEX_HOME)}
    assert base == before  # a copy


def test_the_environment_keeps_what_codex_needs():
    base = {"DBUS_SESSION_BUS_ADDRESS": "unix:x", "XDG_RUNTIME_DIR": "/run", "HTTPS_PROXY": "http://p", "LANG": "es"}
    env = codex_config.codex_env(base)
    assert {k: env[k] for k in base} == base


# ------------------------------------------------------------ thread/start
def test_the_thread_asks_for_everything_and_runs_without_a_sandbox():
    params = codex_config.thread_params(providers.GPT, "gpt-6-luna", "high", Path("/home/ana/session"))
    assert params == {
        "model": "gpt-6-luna",
        "cwd": "/home/ana/session",
        "approvalPolicy": "untrusted",
        "approvalsReviewer": "user",
        "sandbox": "danger-full-access",
        "config": {"model_reasoning_effort": "high"},
    }


def test_the_api_key_thread_uses_our_provider_and_carries_the_instructions():
    params = codex_config.thread_params(
        providers.GPT_API, "gpt-6-luna", "low", "/s", base_instructions="base", developer_instructions="dev"
    )
    assert params["modelProvider"] == codex_config.API_PROVIDER_ID
    assert params["baseInstructions"] == "base" and params["developerInstructions"] == "dev"


def test_a_model_or_effort_of_another_provider_is_not_sent():
    params = codex_config.thread_params(providers.GPT, "opus", "max", "/s")
    assert params["model"] == providers.GPT.default_model
    assert params["config"]["model_reasoning_effort"] == providers.GPT.default_effort


# ------------------------------------------------------------ the real Codex
@pytest.mark.slow
@pytest.mark.parametrize("provider", [providers.GPT, providers.GPT_API])
def test_the_installed_codex_takes_this_config(tmp_path, provider):
    """No turn and no login: the config is read (strictly), the catalogue answers and a thread asks before acting."""
    codex = shutil.which("codex")
    if not codex:
        pytest.skip("sin Codex instalado")
    home, session = tmp_path / "codex-home", tmp_path / "session"
    home.mkdir()
    session.mkdir()
    helper = [sys.executable, "-c", "raise SystemExit(1)"] if provider.uses_key else None  # never a real key
    written = codex_config.config_toml(provider, session, helper, mcp_servers={"panel": [sys.executable, "-c", ""]})
    (home / "config.toml").write_text(written)
    env = codex_config.codex_env(os.environ) | {"CODEX_HOME": str(home)}
    notices = []

    async def main():
        client = CodexClient(on_notification=lambda method, params: notices.append((method, params)))
        await client.start([codex, "app-server", "--strict-config"], env, session)
        try:
            await client.initialize(timeout=60)
            models = await client.request("model/list", {}, timeout=60)
            params = codex_config.thread_params(
                provider, provider.default_model, provider.default_effort, session, developer_instructions="hola"
            )
            return models, await client.request("thread/start", params, timeout=60)
        finally:
            await client.close()

    models, thread = asyncio.run(main())
    listed = {model["id"]: model for model in models["data"]}
    for model in provider.model_ids():
        offered = {each["reasoningEffort"] for each in listed[model]["supportedReasoningEfforts"]}
        assert {value for _, value in provider.efforts} <= offered, model
        assert ("image" in listed[model]["inputModalities"]) is provider.sees_images(model), model
    assert listed[provider.default_model]["isDefault"] is True
    assert thread["approvalPolicy"] == "untrusted" and thread["approvalsReviewer"] == "user"
    assert thread["sandbox"]["type"] == "dangerFullAccess"
    assert thread["reasoningEffort"] == provider.default_effort and thread["model"] == provider.default_model
    assert thread["modelProvider"] == (codex_config.API_PROVIDER_ID if provider.uses_key else "openai")
    warnings = [params["summary"] for method, params in notices if method in ("configWarning", "deprecationNotice")]
    # The one that is expected: `multi_agent` still turns off the old subagents of the models that have them.
    assert [text for text in warnings if "`[features].multi_agent` is deprecated" not in text] == []
    assert 'trust_level = "trusted"' not in (home / "config.toml").read_text()

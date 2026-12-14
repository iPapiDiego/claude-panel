"""El cliente del app-server de Codex (core/codex_client.py), contra un servidor falso (tests/fake_codex.py)."""

import asyncio
import logging
import os
import sys
from pathlib import Path

import pytest

from claude_panel import config
from claude_panel.core.codex_client import CodexClient, CodexError

FAKE = str(Path(__file__).with_name("fake_codex.py"))
LONG = 30  # s: a limit that only a broken client reaches, whatever the speed of the machine


def run(scenario, **options):
    """Run `scenario(client)` against a fake server of its own; it is always closed."""

    async def main():
        client = CodexClient(**options)
        await client.start([sys.executable, FAKE], {**os.environ, "FAKE_CODEX_VAR": "set"}, os.getcwd())
        try:
            return await asyncio.wait_for(scenario(client), LONG)
        finally:
            await client.close()

    return asyncio.run(main())


async def until(condition):
    async with asyncio.timeout(LONG):
        while not condition():
            await asyncio.sleep(0.01)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_initialize_says_who_the_app_is_and_then_says_initialized():
    async def scenario(client):
        answer = await client.initialize()
        return answer, await client.request("state")

    answer, state = run(scenario)
    assert answer["received"]["clientInfo"] == {"name": "claude-panel", "title": "Estrela", "version": config.VERSION}
    assert state["initialized"] is True
    assert state["jsonrpc"] is False  # the app-server protocol has no «jsonrpc» field


def test_the_process_gets_the_environment_and_the_folder_it_is_given(tmp_path):
    async def main():
        client = CodexClient()
        await client.start([sys.executable, FAKE], {"FAKE_CODEX_VAR": "only this"}, tmp_path)
        try:
            return await client.request("state", timeout=LONG)
        finally:
            await client.close()

    state = asyncio.run(main())
    assert state["env"] == "only this" and Path(state["cwd"]).resolve() == tmp_path.resolve()


def test_each_answer_reaches_its_own_request():
    async def scenario(client):
        return await asyncio.gather(*(client.request("echo", {"n": n}) for n in range(20)))

    assert run(scenario) == [{"n": n} for n in range(20)]


def test_an_error_of_the_server_is_a_codex_error_with_its_message_and_no_key():
    async def scenario(client):
        with pytest.raises(CodexError) as raised:
            await client.request("error", {"message": "bad key sk-test-0123456789"})
        return str(raised.value), raised.value.code

    message, code = run(scenario)
    assert "bad key" in message and "sk-test" not in message and code == -32600


def test_a_request_without_an_answer_times_out_and_the_client_goes_on():
    async def scenario(client):
        with pytest.raises(CodexError, match="silent"):
            await client.request("silent", timeout=0.05)
        return await client.request("echo", "still here")

    assert run(scenario) == "still here"


def test_notifications_go_to_the_callback():
    seen = []

    async def scenario(client):
        await client.request("notify", {"delta": "hola"})

    run(scenario, on_notification=lambda method, params: seen.append((method, params)))
    assert seen == [("thing/happened", {"delta": "hola"})]


def test_a_callback_that_fails_does_not_stop_the_reading():
    def explode(method, params):
        raise RuntimeError("boom")

    async def scenario(client):
        await client.request("notify", {})
        return await client.request("echo", 1)

    assert run(scenario, on_notification=explode) == 1


def test_a_request_of_the_server_is_answered_with_what_the_handler_returns():
    asked = []

    async def handler(method, params):
        asked.append((method, params))
        return {"decision": "decline"}

    async def scenario(client):
        return await client.request("ask", {"method": "item/commandExecution/requestApproval", "params": {"c": "ls"}})

    answer = run(scenario, on_request=handler)["answer"]
    assert asked == [("item/commandExecution/requestApproval", {"c": "ls"})]
    assert answer["result"] == {"decision": "decline"} and "jsonrpc" not in answer


def test_a_handler_that_fails_answers_an_error_without_its_text():
    async def handler(method, params):
        raise RuntimeError("secret details")

    async def scenario(client):
        return await client.request("ask", {"method": "x/y", "params": {}})

    answer = run(scenario, on_request=handler)["answer"]
    assert "result" not in answer and answer["error"]["code"] == -32603
    assert "secret" not in answer["error"]["message"]


def test_without_a_handler_a_request_of_the_server_gets_an_error():
    async def scenario(client):
        return await client.request("ask", {"method": "x/y", "params": {}})

    assert run(scenario)["answer"]["error"]["code"] == -32601


def test_a_handler_that_waits_does_not_block_the_rest():
    """The approval card stays open as long as the user wants: the reading goes on meanwhile."""

    async def main():
        release = asyncio.Event()

        async def handler(method, params):
            await release.wait()
            return "approved"

        async def scenario(client):
            asking = asyncio.create_task(client.request("ask", {"method": "x/y", "params": {}}))
            assert await client.request("echo", "meanwhile") == "meanwhile"
            assert not asking.done()
            release.set()
            return await asking

        client = CodexClient(on_request=handler)
        await client.start([sys.executable, FAKE], dict(os.environ), os.getcwd())
        try:
            return await asyncio.wait_for(scenario(client), LONG)
        finally:
            await client.close()

    assert asyncio.run(main())["answer"]["result"] == "approved"


def test_a_line_of_several_megabytes_is_read():
    async def scenario(client):
        return await client.request("big", {"size": 5_000_000})

    assert len(run(scenario)["text"]) == 5_000_000


def test_a_line_that_is_not_a_message_is_ignored():
    async def scenario(client):
        return await client.request("garbage")

    assert run(scenario) == "after the garbage"


def test_when_the_process_dies_the_waiting_requests_fail_with_what_it_said():
    closed = []

    async def scenario(client):
        waiting = asyncio.create_task(client.request("silent"))
        with pytest.raises(CodexError) as died:
            await client.request("die", {"stderr": "config.toml: unknown field sk-test-0123456789"})
        with pytest.raises(CodexError):
            await waiting
        with pytest.raises(CodexError):
            await client.request("echo", 1)
        await until(lambda: closed)
        assert not client.running
        return str(died.value)

    message = run(scenario, on_closed=lambda: closed.append(True))
    assert "unknown field" in message and "sk-test" not in message
    assert closed == [True]


def test_close_ends_the_process_and_is_not_an_unexpected_end():
    closed = []

    async def main():
        client = CodexClient(on_closed=lambda: closed.append(True))
        await client.start([sys.executable, FAKE], dict(os.environ), os.getcwd())
        pid = (await client.request("state", timeout=LONG))["pid"]
        waiting = asyncio.create_task(client.request("silent"))
        await asyncio.sleep(0)
        await client.close()
        await client.close()  # twice is fine
        with pytest.raises(CodexError):
            await asyncio.wait_for(waiting, LONG)
        assert not client.running
        return pid

    pid = asyncio.run(main())
    assert not alive(pid) and closed == []  # reaped: not even a zombie answers to the pid


def test_close_kills_a_process_that_does_not_end_and_its_children():
    async def main():
        client = CodexClient(close_grace=0.2)
        await client.start([sys.executable, FAKE], dict(os.environ), os.getcwd())
        pid = (await client.request("state", timeout=LONG))["pid"]
        child = (await client.request("stubborn", timeout=LONG))["child"]
        await asyncio.wait_for(client.close(), LONG)
        await until(lambda: not alive(child))  # an orphan: init reaps it in a moment
        return pid

    assert not alive(asyncio.run(main()))


def test_close_cancels_a_handler_that_is_still_waiting():
    cancelled = []

    async def main():
        started = asyncio.Event()

        async def handler(method, params):
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        client = CodexClient(on_request=handler)
        await client.start([sys.executable, FAKE], dict(os.environ), os.getcwd())
        asking = asyncio.create_task(client.request("ask", {"method": "x/y", "params": {}}))
        await asyncio.wait_for(started.wait(), LONG)
        await asyncio.wait_for(client.close(), LONG)
        with pytest.raises(CodexError):
            await asking

    asyncio.run(main())
    assert cancelled == [True]


def test_a_missing_program_is_a_codex_error(tmp_path):
    async def main():
        with pytest.raises(CodexError, match="Codex"):
            await CodexClient().start([str(tmp_path / "no-such-codex"), "app-server"], {}, tmp_path)

    asyncio.run(main())


def test_a_request_before_starting_is_a_codex_error():
    async def main():
        with pytest.raises(CodexError):
            await CodexClient().request("echo")

    asyncio.run(main())


def test_nothing_of_a_request_is_logged(caplog):
    """account/login/start carries the key in its params."""

    async def scenario(client):
        await client.request("echo", {"apiKey": "sk-test-0123456789"})
        with pytest.raises(CodexError):
            await client.request("silent", {"apiKey": "sk-test-0123456789"}, timeout=0.05)

    with caplog.at_level(logging.DEBUG):
        run(scenario)
    assert "sk-test" not in caplog.text

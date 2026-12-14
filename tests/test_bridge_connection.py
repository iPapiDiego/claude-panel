"""One connection at a time: connects, reconnects and suspends of the bridge never leave a CLI nobody disconnects."""

import asyncio
import threading

import pytest
from PySide6.QtCore import Qt

from claude_panel.core import bridge as bridge_mod
from conftest import wait_for
from test_bridge_providers import KEY, make  # noqa: F401 - the fixture


class SlowClient:
    """A CLI that takes a moment to start; counts how many connects overlap and which ones are still alive."""

    made: list = []
    running = 0
    overlapped = 0
    fail_first = False
    started = threading.Event()
    release = threading.Event()

    def __init__(self, options):
        self.options = options
        self.connected = False
        self.disconnects = 0
        SlowClient.made.append(self)

    async def connect(self):
        SlowClient.running += 1
        SlowClient.overlapped = max(SlowClient.overlapped, SlowClient.running)
        try:
            self.connected = True  # the process is up as soon as connect() starts
            if SlowClient.fail_first and len(SlowClient.made) == 1:
                SlowClient.started.set()
                await asyncio.to_thread(SlowClient.release.wait, 2)
                raise RuntimeError("la CLI murió al arrancar")
            await asyncio.sleep(0.05)
        finally:
            SlowClient.running -= 1

    async def disconnect(self):
        self.disconnects += 1
        self.connected = False

    async def get_context_usage(self):
        raise RuntimeError("no gauge in the tests")


@pytest.fixture
def slow(make, monkeypatch):  # noqa: F811
    bridge = make()
    SlowClient.made, SlowClient.running, SlowClient.overlapped = [], 0, 0
    SlowClient.fail_first = False
    SlowClient.started.clear()
    SlowClient.release.clear()
    monkeypatch.setattr(bridge_mod, "ClaudeSDKClient", SlowClient)
    bridge.finished_with = []
    bridge.finished.connect(bridge.finished_with.append, Qt.DirectConnection)
    bridge.make = make
    return bridge


def alive():
    return [c for c in SlowClient.made if c.connected]


def test_two_restarts_in_a_row_leave_one_cli_alive(slow):
    slow._restart()
    first = slow._connection
    slow._restart()
    first.result(5)
    slow._connection.result(5)
    assert SlowClient.overlapped == 1  # never two connects at once
    assert alive() == [slow._client] and len(SlowClient.made) == 2


def test_waking_while_a_restart_runs_leaves_one_cli_alive(slow):
    slow.suspend()
    assert wait_for(lambda: slow._client is None)
    slow._restart()
    slow.wake()
    slow._connection.result(5)
    assert wait_for(lambda: len(alive()) == 1) and alive() == [slow._client] and SlowClient.overlapped == 1


def test_a_new_chat_twice_in_a_row_is_not_two_orphans(slow):
    slow.new_session()
    slow.new_session()
    slow._connection.result(5)
    assert wait_for(lambda: len(alive()) == 1) and alive() == [slow._client]


def test_a_turn_right_after_suspend_gets_a_live_client(slow):
    slow.suspend()

    async def ask():
        return await slow._ready_client()

    got = asyncio.run_coroutine_threadsafe(ask(), slow._loop).result(5)
    assert got is slow._client and alive() == [got]


def test_a_connect_that_fails_after_starting_is_disconnected(slow):
    SlowClient.fail_first = True
    slow._restart()
    assert SlowClient.started.wait(2)
    SlowClient.release.set()
    slow._connection.result(5)
    (failed,) = SlowClient.made
    assert failed.disconnects == 1 and not failed.connected  # no process left behind
    assert slow.finished_with and slow.finished_with[0].startswith("No pude iniciar")
    assert slow._client is None


def test_the_failure_of_a_chat_that_was_left_behind_stays_silent(slow):
    SlowClient.fail_first = True
    slow._restart()
    old = slow._connection
    assert SlowClient.started.wait(2)  # the first connection is running, for the old chat
    slow.new_session()  # another chat takes over (another provider does the same through new_session)
    SlowClient.release.set()
    old.result(5)
    slow._connection.result(5)
    assert slow.finished_with == []  # no «No pude iniciar…» in the new chat
    assert alive() == [slow._client] and slow._client is SlowClient.made[-1]


def test_a_connection_that_finishes_for_a_left_behind_chat_is_disconnected(slow, monkeypatch):
    original = SlowClient.connect

    async def connect(self):
        await original(self)
        slow._conversation += 1  # another chat took over while the CLI was starting

    monkeypatch.setattr(SlowClient, "connect", connect)
    slow._restart()
    slow._connection.result(5)
    (stale,) = SlowClient.made
    assert stale.disconnects == 1 and slow._client is None


def test_a_provider_change_during_a_slow_connect_leaves_only_the_new_cli(slow, keychain, monkeypatch):
    """The connect of the old provider (with its own environment and key) is not left running: it is disconnected."""
    keychain.put("deepseek", KEY)
    old = slow._client
    paused, started = threading.Event(), threading.Event()
    original = SlowClient.connect

    async def connect(self):
        if len(SlowClient.made) == 1:  # the first connect, still for the old provider
            started.set()
            await asyncio.to_thread(paused.wait, 2)
        await original(self)

    monkeypatch.setattr(SlowClient, "connect", connect)
    slow._restart()
    first = slow._connection
    assert started.wait(2)
    slow.set_provider("deepseek", "deepseek-flash", "medium")
    second = slow._connection
    paused.set()
    first.result(5)
    second.result(5)
    assert wait_for(lambda: slow._client is not None)
    assert slow.provider.id == "deepseek"
    assert SlowClient.overlapped == 1  # the two connects never ran at once
    assert alive() == [slow._client] and len(SlowClient.made) == 2
    assert [client.disconnects for client in SlowClient.made] == [1, 0]  # the old provider's one is gone
    assert old.disconnected  # the CLI of the previous chat too
    assert slow.finished_with == []  # no «No pude iniciar» from the provider that was left behind


# ------------------------------------------------------------ retiring (another engine takes over)
def test_retiring_disconnects_the_cli_and_ends_its_loop(slow):
    slow.retire()
    slow.retire()  # twice is once
    assert wait_for(lambda: slow.stopped)
    assert alive() == [] and slow._client is None


def test_retiring_during_a_slow_connect_leaves_no_cli(slow):
    slow._restart()
    slow.retire()  # it does not wait: the window goes on
    assert wait_for(lambda: slow.stopped)
    assert alive() == []


def test_a_turn_of_a_retired_bridge_does_not_start_a_cli(slow):
    async def ask():
        return await slow._ready_client()

    slow.suspend()

    async def retire_then_ask():
        slow.retire()
        return await ask()

    asked = asyncio.run_coroutine_threadsafe(retire_then_ask(), slow._loop)
    assert wait_for(lambda: slow.stopped)
    assert alive() == [] and (not asked.done() or asked.result() is None)


def test_a_memory_review_under_way_ends_before_the_loop_does(slow, monkeypatch):
    release, done = threading.Event(), threading.Event()

    async def review(*_args):
        await asyncio.to_thread(release.wait, 5)
        done.set()
        return []

    monkeypatch.setattr(bridge_mod.memory_review, "review", review)
    slow.memory = object()
    slow.review_memory("11111111-aaaa")
    slow.retire()
    assert wait_for(lambda: alive() == [])
    assert not slow.stopped  # the chat the user left is still being read
    release.set()
    assert wait_for(lambda: slow.stopped) and done.is_set()

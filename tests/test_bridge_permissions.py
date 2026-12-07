"""Safety invariant: a tool only runs after the user clicks Permitir."""

import asyncio
from types import SimpleNamespace as NS

import pytest
from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny
from PySide6.QtCore import Qt

from claude_panel.core import bridge as bridge_mod


@pytest.fixture
def bridge(monkeypatch):
    async def no_connect(self):
        return None

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", no_connect)
    b = bridge_mod.ClaudeBridge("haiku", "low")
    yield b
    b._loop.call_soon_threadsafe(b._loop.stop)


def ask(b, answer):
    requests = []
    # Direct: the signal comes from the asyncio thread and the test has no Qt event loop.
    b.permission_requested.connect(lambda rid, t, d: requests.append((rid, t, d)), Qt.DirectConnection)
    ctx = NS(tool_use_id="t1", title=None)
    fut = asyncio.run_coroutine_threadsafe(b._ask_permission("Bash", {"command": "rm -rf x"}, ctx), b._loop)
    with pytest.raises(TimeoutError):
        fut.result(timeout=0.3)  # blocked until the user answers
    assert requests == [("t1", "Claude quiere usar Bash", "rm -rf x")]
    if answer is not None:
        b.answer_permission("t1", answer)
    return fut


def test_deny(bridge):
    assert isinstance(ask(bridge, False).result(timeout=2), PermissionResultDeny)


def test_allow(bridge):
    assert isinstance(ask(bridge, True).result(timeout=2), PermissionResultAllow)


def test_restart_denies_pending(bridge):
    fut = ask(bridge, None)
    bridge._restart()  # new chat / effort change
    assert isinstance(fut.result(timeout=2), PermissionResultDeny)

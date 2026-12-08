"""Safety invariant: a tool only runs after the user clicks Permitir."""

import asyncio
from types import SimpleNamespace as NS

import pytest
from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny
from PySide6.QtCore import Qt

from claude_panel.core import bridge as bridge_mod

STILL_WAITING_S = 0.05  # enough to see that nothing answered for the user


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
        fut.result(timeout=STILL_WAITING_S)  # blocked until the user answers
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


def test_starts_in_ask_mode(bridge, monkeypatch, tmp_path):
    monkeypatch.setattr(bridge_mod, "SESSION_DIR", tmp_path / "s")
    opts = bridge._options()
    assert opts.permission_mode == "default"
    assert opts.can_use_tool is not None


def test_no_tool_skips_the_callback(bridge, monkeypatch, tmp_path):
    # skills="all" makes the SDK add a bare "Skill" to allowed_tools, auto-approving it.
    monkeypatch.setattr(bridge_mod, "SESSION_DIR", tmp_path / "s")
    opts = bridge._options()
    assert opts.allowed_tools == []
    assert opts.skills is None
    assert "project" in opts.setting_sources  # skills are still found in SESSION/.claude/skills


def test_bypass_reconnects(bridge, monkeypatch):
    restarts = []
    monkeypatch.setattr(bridge, "_restart", lambda: restarts.append(bridge.permission_mode))
    bridge.set_permission_mode("bypassPermissions")
    assert restarts == ["bypassPermissions"]


def test_plan_approval_returns_to_previous_mode(bridge, monkeypatch):
    monkeypatch.setattr(bridge, "_submit", lambda coro: coro.close())  # no CLI
    bridge.set_permission_mode("acceptEdits")
    bridge.set_permission_mode("plan")
    changed = []
    bridge.mode_changed.connect(changed.append, Qt.DirectConnection)
    bridge.permission_requested.connect(lambda rid, t, d: bridge.answer_permission(rid, True), Qt.DirectConnection)
    ctx = NS(tool_use_id="p1", title=None)
    coro = bridge._ask_permission("ExitPlanMode", {"plan": "1. hacer x"}, ctx)
    result = asyncio.run_coroutine_threadsafe(coro, bridge._loop).result(timeout=2)
    assert isinstance(result, PermissionResultAllow)
    assert result.updated_permissions[0].mode == "acceptEdits"
    assert bridge.permission_mode == "acceptEdits" and changed == ["acceptEdits"]


def test_read_only_command_runs_without_card(bridge):
    requests = []
    bridge.permission_requested.connect(lambda *a: requests.append(a), Qt.DirectConnection)
    ctx = NS(tool_use_id="r1", title=None)
    coro = bridge._ask_permission("Bash", {"command": "free -h; df -h | head"}, ctx)
    assert isinstance(asyncio.run_coroutine_threadsafe(coro, bridge._loop).result(timeout=2), PermissionResultAllow)
    assert requests == []


def test_read_only_auto_approval_can_be_turned_off(bridge):
    bridge.auto_read_only = False
    fut = asyncio.run_coroutine_threadsafe(
        bridge._ask_permission("Bash", {"command": "free -h"}, NS(tool_use_id="r2", title=None)), bridge._loop
    )
    with pytest.raises(TimeoutError):
        fut.result(timeout=STILL_WAITING_S)  # asks the user
    bridge.answer_permission("r2", False)
    assert isinstance(fut.result(timeout=2), PermissionResultDeny)


# The CLI approves some Bash commands by itself (`ls`, `cat`, read-only `git`...) without calling
# can_use_tool. A PreToolUse hook sends every one of them to the app.
def hook_decision(b, mode):
    data = {"permission_mode": mode} if mode else {}
    data |= {"tool_name": "Bash", "tool_input": {"command": "git status"}}
    out = asyncio.run_coroutine_threadsafe(b._send_to_app(data, "t1", {}), b._loop).result(timeout=2)
    return out.get("hookSpecificOutput", {}).get("permissionDecision")


@pytest.mark.parametrize("mode", ["default", "acceptEdits", "plan", "dontAsk", "something new", None])
def test_every_command_reaches_the_app(bridge, mode):
    assert hook_decision(bridge, mode) == "ask"


@pytest.mark.parametrize("mode", ["auto", "bypassPermissions"])
def test_modes_that_do_not_ask_are_left_alone(bridge, mode):
    assert hook_decision(bridge, mode) is None


def test_the_hook_is_registered_for_shell_tools(bridge, monkeypatch, tmp_path):
    monkeypatch.setattr(bridge_mod, "SESSION_DIR", tmp_path / "s")
    [matcher] = bridge._options().hooks["PreToolUse"]
    assert matcher.matcher == "Bash|Monitor"
    assert matcher.hooks == [bridge._send_to_app]

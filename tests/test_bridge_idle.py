"""suspend() frees the CLI process; wake()/send() reconnect keeping the session."""

import time

import pytest

from claude_panel.core import bridge as bridge_mod


class FakeClient:
    def __init__(self):
        self.disconnected = False

    async def disconnect(self):
        self.disconnected = True


@pytest.fixture
def bridge(monkeypatch):
    connects = []

    async def fake_connect(self):
        self.suspended = False
        client = FakeClient()
        connects.append(client)
        self._client = client

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", fake_connect)
    b = bridge_mod.ClaudeBridge("haiku", "low")
    b._connection.result(timeout=2)
    b.connects = connects
    yield b
    b._loop.call_soon_threadsafe(b._loop.stop)


def wait_for(cond, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_suspend_disconnects_and_keeps_session(bridge):
    bridge.session_id = "abc"
    first = bridge.connects[0]
    bridge.suspend()
    assert bridge.suspended
    assert wait_for(lambda: first.disconnected)
    assert bridge._client is None
    assert bridge.session_id == "abc"


def test_wake_reconnects_once(bridge):
    bridge.suspend()
    assert wait_for(lambda: bridge._client is None)
    bridge.wake()
    bridge.wake()  # second call is a no-op
    bridge._connection.result(timeout=2)
    assert not bridge.suspended
    assert len(bridge.connects) == 2
    assert bridge._client is bridge.connects[1]


def test_suspend_twice_is_harmless(bridge):
    bridge.suspend()
    bridge.suspend()
    assert wait_for(lambda: bridge._client is None)
    assert len(bridge.connects) == 1


def test_starts_resuming_the_given_session(monkeypatch, tmp_path):
    async def no_connect(self):
        return None

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", no_connect)
    monkeypatch.setattr(bridge_mod, "SESSION_DIR", tmp_path / "s")
    b = bridge_mod.ClaudeBridge("haiku", "low", session_id="abc")
    b._connection.result(2)  # await the constructor's no_connect before the test stops the loop
    try:
        assert b._options().resume == "abc"
    finally:
        b._loop.call_soon_threadsafe(b._loop.stop)


def test_announces_session_changes(bridge):
    from PySide6.QtCore import Qt

    seen = []
    bridge.session_changed.connect(seen.append, Qt.DirectConnection)
    bridge._set_session("s1")
    bridge._set_session("s1")  # same id: no repeat
    bridge._set_session(None)  # unknown: keep the current one
    bridge._set_session("s2")
    assert seen == ["s1", "s2"]
    assert bridge.session_id == "s2"

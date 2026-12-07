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

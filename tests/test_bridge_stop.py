"""«Detener» while the message is still being prepared (desktop context, connecting) cancels it."""

import asyncio

import pytest
from PySide6.QtCore import Qt

from claude_panel.core import bridge as bridge_mod
from conftest import settle, wait_for

PREPARING_S = 0.15  # the desktop context takes this long: time to press «Detener» meanwhile


class FakeClient:
    def __init__(self):
        self.queries = []
        self.interrupts = 0

    async def query(self, text):
        self.queries.append(text)

    async def receive_response(self):
        return
        yield  # an empty stream: the turn ends without a result

    async def interrupt(self):
        self.interrupts += 1


@pytest.fixture
def bridge(monkeypatch):
    async def no_connect(self):
        return None

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", no_connect)
    b = bridge_mod.ClaudeBridge("haiku", "low")
    b._connection.result(2)  # await the constructor's no_connect before the fixture can stop the loop
    b.client = FakeClient()
    b.finished_with = []
    b.finished.connect(b.finished_with.append, Qt.DirectConnection)  # from the asyncio thread

    async def ready():
        return b.client

    async def slow_context(text):
        await asyncio.sleep(PREPARING_S)
        return "Kate — notas.txt"

    monkeypatch.setattr(b, "_ready_client", ready)
    monkeypatch.setattr(b, "_desktop_context", slow_context)
    yield b
    b._loop.call_soon_threadsafe(b._loop.stop)


def test_stop_during_the_desktop_context_cancels_the_message(bridge):
    bridge.send("hola", [])
    bridge.stop()
    assert wait_for(lambda: bridge.finished_with == [""])  # the window leaves «trabajando»
    assert bridge.client.queries == []  # and the message never reached Claude


def test_stop_while_connecting_cancels_the_message_too(bridge, monkeypatch):
    async def connecting():
        await asyncio.sleep(PREPARING_S)
        return bridge.client

    async def no_context(text):
        return None

    monkeypatch.setattr(bridge, "_ready_client", connecting)
    monkeypatch.setattr(bridge, "_desktop_context", no_context)
    bridge.send("hola", [])
    bridge.stop()
    assert wait_for(lambda: bridge.finished_with == [""])
    assert bridge.client.queries == []


def test_a_message_sent_after_stop_goes_through(bridge):
    # what the queue does: it sends the next message once the stopped turn is over
    bridge.send("primero", [])
    bridge.stop()
    assert wait_for(lambda: bridge.finished_with == [""])
    bridge.send("segundo", [])
    assert wait_for(lambda: len(bridge.client.queries) == 1)
    assert "segundo" in bridge.client.queries[0] and "primero" not in bridge.client.queries[0]


def test_without_stop_the_message_goes_out(bridge):
    bridge.send("hola", [])
    assert wait_for(lambda: len(bridge.client.queries) == 1)
    assert bridge.finished_with == []


def test_stop_still_interrupts_a_turn_in_progress(bridge):
    bridge._client = bridge.client
    bridge.stop()
    assert wait_for(lambda: bridge.client.interrupts == 1)


def test_another_chat_taking_over_stays_silent(bridge):
    bridge.send("hola", [])
    bridge.new_session()  # the screen is already another chat: nothing to finish there
    settle(PREPARING_S * 3)
    assert bridge.client.queries == [] and bridge.finished_with == []


def test_the_counters_are_independent(bridge):
    bridge.stop()
    bridge.stop()
    assert bridge._stops == 2 and bridge._conversation == 0

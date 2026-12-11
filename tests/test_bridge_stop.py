"""«Detener» while the message is still being prepared (desktop context, connecting) cancels it."""

import asyncio

import pytest
from claude_agent_sdk import ResultMessage, StreamEvent
from PySide6.QtCore import Qt

from claude_panel.core import bridge as bridge_mod
from conftest import settle, stop_bridge, wait_for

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
    stop_bridge(b)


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


# ------------------------------------------------------------ what the CLI still sends after «Detener»
def delta(text):
    event = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}
    return StreamEvent(uuid="u", session_id="s", event=event, parent_tool_use_id=None)


def result():
    return ResultMessage(
        subtype="success",
        duration_ms=1,
        duration_api_ms=1,
        is_error=False,
        num_turns=1,
        session_id="11111111-aaaa",
    )


class StreamingClient(FakeClient):
    """One stream shared by all the turns, like the SDK's: `receive_response()` reads from it up to a ResultMessage
    and what is not read stays there. `"wait"` holds it until `interrupt()` (the CLI cuts the turn short but still
    sends what it had and its ResultMessage)."""

    def __init__(self, turns):
        super().__init__()
        self.stream = [item for turn in turns for item in turn]
        self.interrupted = asyncio.Event()
        self.block_first_query = False
        self.querying = False
        self.disconnects = 0
        self.fail_interrupt = False

    async def query(self, text):
        await super().query(text)
        if self.block_first_query and len(self.queries) == 1:
            self.querying = True  # «Detener» arrives while the message is still being sent
            await asyncio.wait_for(self.interrupted.wait(), 2)
            self.interrupted.clear()

    async def disconnect(self):
        self.disconnects += 1

    async def receive_response(self):
        while self.stream:
            item = self.stream.pop(0)
            if item == "wait":
                await asyncio.wait_for(self.interrupted.wait(), 2)
                continue
            if item == "hang":  # the CLI never sends the ResultMessage
                await asyncio.sleep(3600)
            yield item
            if isinstance(item, ResultMessage):
                return

    async def interrupt(self):
        await super().interrupt()
        if self.fail_interrupt:
            raise RuntimeError("el CLI no contesta")
        self.interrupted.set()


@pytest.fixture
def streaming(bridge, monkeypatch):
    async def no_context(text):
        return None

    monkeypatch.setattr(bridge, "_desktop_context", no_context)
    bridge.texts = []
    bridge.text_delta.connect(bridge.texts.append, Qt.DirectConnection)
    return bridge


def use(bridge, turns):
    bridge.client = bridge._client = StreamingClient(turns)
    return bridge.client


def test_the_rest_of_a_stopped_turn_is_read_and_thrown_away(streaming):
    use(streaming, [[delta("uno"), "wait", delta("viejo"), result()], [delta("nuevo"), result()]])
    streaming.send("primero", [])
    assert wait_for(lambda: streaming.texts == ["uno"])
    streaming.stop()
    assert wait_for(lambda: streaming.finished_with == [""])  # once, when the stopped turn is really over
    assert streaming.texts == ["uno"]  # what came after «Detener» was not painted
    streaming.send("segundo", [])
    assert wait_for(lambda: streaming.finished_with == ["", ""])
    assert streaming.texts == ["uno", "nuevo"]  # the old ResultMessage did not close the new turn


def test_the_stopped_turn_ends_once_even_with_many_messages_left(streaming):
    use(streaming, [[delta("a"), "wait", delta("b"), delta("c"), delta("d"), result()]])
    streaming.send("hola", [])
    assert wait_for(lambda: streaming.texts == ["a"])
    streaming.stop()
    assert wait_for(lambda: streaming.finished_with == [""])
    settle(0.2)
    assert streaming.finished_with == [""] and streaming.texts == ["a"]


def test_a_stopped_stream_that_just_ends_still_finishes_the_turn(streaming):
    use(streaming, [[delta("a"), "wait"]])  # no ResultMessage after the interrupt
    streaming.send("hola", [])
    assert wait_for(lambda: streaming.texts == ["a"])
    streaming.stop()
    assert wait_for(lambda: streaming.finished_with == [""])


def test_without_stop_the_turn_is_handled_as_before(streaming):
    use(streaming, [[delta("a"), delta("b"), result()]])
    streaming.send("hola", [])
    assert wait_for(lambda: streaming.finished_with == [""])
    assert streaming.texts == ["a", "b"]


def test_stop_while_the_message_is_being_sent_still_drains_the_answer(streaming):
    client = use(streaming, [[delta("viejo"), result()], [delta("nuevo"), result()]])
    client.block_first_query = True
    streaming.send("primero", [])
    assert wait_for(lambda: client.querying)
    streaming.stop()
    assert wait_for(lambda: streaming.finished_with == [""])  # read to its ResultMessage, thrown away
    assert streaming.texts == []
    streaming.send("segundo", [])
    assert wait_for(lambda: streaming.finished_with == ["", ""])
    assert streaming.texts == ["nuevo"]  # not «viejo», and the old ResultMessage did not close this turn


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(bridge_mod, "STOP_DRAIN_S", 0.3)
    monkeypatch.setattr(bridge_mod, "STOP_POLL_S", 0.05)


def test_a_stopped_turn_that_never_gets_its_result_ends_and_drops_the_cli(streaming, quick):
    client = use(streaming, [[delta("a"), "hang"]])
    streaming.send("hola", [])
    assert wait_for(lambda: streaming.texts == ["a"])
    streaming.stop()
    assert wait_for(lambda: streaming.finished_with == [""])  # the window is free again
    assert streaming._client is None and client.disconnects == 1  # the next turn connects again
    settle(0.3)
    assert streaming.finished_with == [""]  # once


def test_a_failed_interrupt_does_not_wait_for_the_limit(streaming, monkeypatch):
    monkeypatch.setattr(bridge_mod, "STOP_POLL_S", 0.05)  # the limit stays at 10 s
    client = use(streaming, [[delta("a"), "hang"]])
    client.fail_interrupt = True
    streaming.send("hola", [])
    assert wait_for(lambda: streaming.texts == ["a"])
    streaming.stop()
    assert wait_for(lambda: streaming.finished_with == [""], seconds=3)
    assert streaming._client is None and client.disconnects == 1


def test_a_turn_without_stop_has_no_time_limit(streaming, quick):
    client = use(streaming, [[delta("a"), "wait", delta("b"), result()]])
    streaming.send("hola", [])
    assert wait_for(lambda: streaming.texts == ["a"])
    settle(0.6)  # longer than the limit: it only counts after «Detener»
    assert streaming.finished_with == [] and streaming._client is client
    asyncio.run_coroutine_threadsafe(_set(client), streaming._loop).result(2)  # now the CLI sends the rest
    assert wait_for(lambda: streaming.finished_with == [""])


async def _set(client):
    client.interrupted.set()

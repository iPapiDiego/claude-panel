"""What the chat shows of Claude's tool calls: not the CLI's own, and the cards in Spanish."""

import asyncio
from types import SimpleNamespace as NS

import pytest
from claude_agent_sdk import AssistantMessage, StreamEvent, ToolUseBlock
from PySide6.QtCore import Qt

from claude_panel.core import bridge as bridge_mod
from claude_panel.core import tools_server


@pytest.fixture
def bridge(monkeypatch):
    async def no_connect(self):
        return None

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", no_connect)
    b = bridge_mod.ClaudeBridge("haiku", "low")
    b._connection.result(2)  # await the constructor's no_connect before the fixture can stop the loop
    b.notes, b.doing = [], []
    b.tool_used.connect(b.notes.append, Qt.DirectConnection)
    b.activity.connect(b.doing.append, Qt.DirectConnection)
    yield b
    tools_server.set_cover(None)
    b._loop.call_soon_threadsafe(b._loop.stop)


def handle(b, message):
    asyncio.run_coroutine_threadsafe(b._handle(message), b._loop).result(timeout=2)


def used(name, tool_input):
    block = ToolUseBlock(id="t", name=name, input=tool_input)
    return AssistantMessage(content=[block], model="haiku", parent_tool_use_id=None)


def starts(name):
    event = {"type": "content_block_start", "content_block": {"type": "tool_use", "name": name}}
    return StreamEvent(uuid="u", session_id="s", event=event, parent_tool_use_id=None)


def test_tool_search_is_not_a_line_in_the_chat(bridge):
    handle(bridge, used("ToolSearch", {"query": "select:mcp__panel__type_text"}))
    assert bridge.notes == []


def test_tool_search_is_not_the_activity_either(bridge):
    handle(bridge, starts("ToolSearch"))
    assert bridge.doing == []


def test_the_other_tools_still_show(bridge):
    handle(bridge, used("Bash", {"command": "ls"}))
    handle(bridge, starts("Bash"))
    assert bridge.notes == ["Ejecutando  ls"] and bridge.doing == ["Ejecutando"]


def test_the_card_title_is_ours_not_the_cli_english_one(bridge):
    requests = []
    bridge.permission_requested.connect(
        lambda rid, title, detail: requests.append((title, detail)), Qt.DirectConnection
    )
    ctx = NS(tool_use_id="r1", title="Claude wants to read notes.txt")
    fut = asyncio.run_coroutine_threadsafe(
        bridge._ask_permission("Read", {"file_path": "/a/notes.txt"}, ctx), bridge._loop
    )
    with pytest.raises(TimeoutError):
        fut.result(timeout=0.05)
    assert requests == [("Claude quiere leer un archivo", "/a/notes.txt")]
    bridge.answer_permission("r1", True)
    fut.result(timeout=2)

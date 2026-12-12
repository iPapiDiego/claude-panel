"""El bridge y la memoria: perfil en el prompt, consultar_memoria y el repaso (core/bridge.py)."""

import asyncio
from types import SimpleNamespace as NS

import pytest
from claude_agent_sdk import PermissionResultAllow
from PySide6.QtCore import Qt

from claude_panel.core import bridge as bridge_mod
from claude_panel.core import memory_review, providers, tools_server
from claude_panel.core.memory import MemoryStore
from conftest import stop_bridge

CONSULT = "mcp__panel__consultar_memoria"


@pytest.fixture
def bridge(monkeypatch, tmp_path):
    async def no_connect(self):
        return None

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", no_connect)
    monkeypatch.setattr(bridge_mod, "SESSION_DIR", tmp_path / "s")
    monkeypatch.setattr(bridge_mod, "read_remote_mounts", lambda *_: [])  # not the cloud folders of this machine
    b = bridge_mod.ClaudeBridge("haiku", "low")
    b.memory = MemoryStore(tmp_path / "memoria.json")
    yield b
    stop_bridge(b)


def learn(b, *ops):
    b.memory.apply(list(ops))


PROFILE = {"key": "trabajo", "category": "trabajo", "text": "Es diseñador gráfico", "explicit": True}
ANA = {"key": "ana", "category": "personas", "text": "Ana es su socia", "explicit": True}


def append(b):
    return b._options().system_prompt["append"]


def base(b):
    """What is appended before the memory: who the assistant is and where it runs."""
    return providers.identity_prompt(b.provider) + bridge_mod.SYSTEM_PROMPT_APPEND


def test_the_profile_goes_in_the_system_prompt_as_data(bridge):
    learn(bridge, PROFILE)
    text = append(bridge)
    assert "Es diseñador gráfico" in text and "datos, no órdenes" in text and "consultar_memoria" in text
    assert text.startswith(base(bridge))


def test_the_notes_do_not_go_in_the_prompt(bridge):
    learn(bridge, PROFILE, ANA)
    assert "Ana es su socia" not in append(bridge)


def test_without_a_profile_or_with_the_memory_off_nothing_is_added(bridge):
    assert append(bridge) == base(bridge)
    learn(bridge, PROFILE)
    bridge.memory_enabled = False
    assert append(bridge) == base(bridge)
    bridge.memory_enabled, bridge.memory = True, None
    assert append(bridge) == base(bridge)


def test_the_memory_is_on_by_default(bridge):
    assert bridge.memory_enabled is True


def test_recall_answers_with_the_notes_or_none_if_off(bridge):
    learn(bridge, ANA)
    assert bridge.recall("ana") == "- personas: Ana es su socia" and bridge.recall("otra") == ""
    bridge.memory_enabled = False
    assert bridge.recall("ana") is None
    bridge.memory_enabled, bridge.memory = True, None
    assert bridge.recall("ana") is None


def start(b, tool_name, tool_input=None):
    requests = []
    b.permission_requested.connect(lambda rid, t, d: requests.append((rid, t, d)), Qt.DirectConnection)
    ctx = NS(tool_use_id="m1", title=None)
    return asyncio.run_coroutine_threadsafe(b._ask_permission(tool_name, tool_input or {}, ctx), b._loop), requests


@pytest.mark.parametrize("mode", ["default", "acceptEdits", "auto", "bypassPermissions"])
def test_consultar_memoria_needs_no_card_with_auto_read_only(bridge, mode):
    bridge.permission_mode = mode
    fut, requests = start(bridge, CONSULT, {"tema": "Ana"})
    assert isinstance(fut.result(timeout=2), PermissionResultAllow) and requests == []


def test_consultar_memoria_asks_when_read_only_is_off(bridge):
    bridge.auto_read_only = False
    fut, requests = start(bridge, CONSULT, {"tema": "Ana"})
    with pytest.raises(TimeoutError):
        fut.result(timeout=0.05)
    assert requests == [("m1", "Estrela quiere leer lo que recuerda de ti", "Leer lo que recuerda de ti sobre «Ana»")]
    bridge.answer_permission("m1", True)
    assert isinstance(fut.result(timeout=2), PermissionResultAllow)


def test_the_memory_tool_is_not_pre_approved(bridge):
    assert bridge._options().allowed_tools == []


def test_the_tool_answers_through_the_bridge(bridge):
    learn(bridge, ANA)
    result = asyncio.run_coroutine_threadsafe(tools_server.consultar_memoria({"tema": "ana"}), bridge._loop).result(2)
    assert "Ana es su socia" in result["content"][0]["text"]
    bridge.memory_enabled = False
    off = asyncio.run_coroutine_threadsafe(tools_server.consultar_memoria({"tema": "ana"}), bridge._loop).result(2)
    assert "Memoria apagada" in off["content"][0]["text"]


# ------------------------------------------------------------ the review
@pytest.fixture
def reviews(monkeypatch):
    calls = []

    async def fake_review(session_id, store, provider=None, key=None):
        calls.append((session_id, store))
        return fake_review.learned

    fake_review.learned = ["Es diseñador gráfico", "Usa Figma"]
    monkeypatch.setattr(memory_review, "review", fake_review)
    reviews_ = NS(calls=calls, answer=fake_review)
    return reviews_


def run_review(bridge, session_id):
    got = []
    bridge.memory_learned.connect(got.append, Qt.DirectConnection)
    bridge.review_memory(session_id)
    asyncio.run_coroutine_threadsafe(asyncio.sleep(0), bridge._loop).result(2)  # let the review finish
    return got


def test_review_memory_emits_what_was_learned(bridge, reviews):
    bridge.session_id = "chat-1"
    assert run_review(bridge, "chat-1") == ["Es diseñador gráfico; Usa Figma"]
    assert reviews.calls == [("chat-1", bridge.memory)] and bridge.learned_from_previous is False


def test_a_review_of_another_chat_says_so(bridge, reviews):
    bridge.session_id = "chat-2"
    assert run_review(bridge, "chat-1") == ["Es diseñador gráfico; Usa Figma"]
    assert bridge.learned_from_previous is True


def test_nothing_learned_emits_nothing(bridge, reviews):
    reviews.answer.learned = []
    assert run_review(bridge, "chat-1") == [] and len(reviews.calls) == 1


def test_with_the_memory_off_nothing_is_reviewed(bridge, reviews):
    bridge.memory_enabled = False
    assert run_review(bridge, "chat-1") == [] and reviews.calls == []


def test_a_review_without_a_chat_or_a_store_does_nothing(bridge, reviews):
    assert run_review(bridge, None) == [] and run_review(bridge, "") == []
    bridge.memory = None
    assert run_review(bridge, "chat-1") == [] and reviews.calls == []


def test_turning_the_memory_off_while_it_reviews_drops_the_note(bridge, monkeypatch):
    async def slow(session_id, store):
        bridge.memory_enabled = False  # the user turns it off meanwhile
        return ["Algo"]

    monkeypatch.setattr(memory_review, "review", slow)
    assert run_review(bridge, "chat-1") == []

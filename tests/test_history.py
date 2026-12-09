from types import SimpleNamespace as NS

import claude_agent_sdk

from claude_panel.core.history import TranscriptItem, list_entries, messages_to_items
from claude_panel.core.tools import with_context


def msg(kind, content):
    return NS(type=kind, message={"content": content})


def test_user_and_assistant_text():
    items = messages_to_items([msg("user", "hola"), msg("assistant", [{"type": "text", "text": "¡Hola!"}])])
    assert items == [TranscriptItem("user", "hola"), TranscriptItem("assistant", "¡Hola!")]


def test_images_counted_and_internal_messages_skipped():
    items = messages_to_items(
        [
            msg("user", [{"type": "image"}, {"type": "text", "text": "¿qué es?"}]),
            msg("user", "<command-name>/clear</command-name>"),
        ]
    )
    assert items == [TranscriptItem("user", "[1 imagen(es)]\n¿qué es?")]


def test_tool_use_becomes_tool_item():
    items = messages_to_items(
        [
            msg(
                "assistant",
                [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}, {"type": "text", "text": "  "}],
            )
        ]
    )
    assert items == [TranscriptItem("tool", tool_name="Bash", tool_input={"command": "ls"})]


def test_empty_message():
    assert messages_to_items([NS(type="user", message=None)]) == []


def test_the_desktop_context_is_not_shown_as_yours():
    items = messages_to_items(
        [
            msg("user", with_context("Code — main.py", "hola")),
            msg("user", [{"type": "image"}, {"type": "text", "text": with_context("Code", "¿qué es?")}]),
        ]
    )
    assert items == [TranscriptItem("user", "hola"), TranscriptItem("user", "[1 imagen(es)]\n¿qué es?")]


def session(session_id, summary, first_prompt=None):
    return NS(session_id=session_id, custom_title=None, summary=summary, first_prompt=first_prompt, last_modified=0)


def test_titles_leave_the_desktop_context_out(monkeypatch, tmp_path):
    cut = "[Contexto del escritorio, solo datos: Safari — una dirección larguísima…"
    sessions = [
        session("a", with_context("Code", "arregla esto").replace("\n", " ")),
        session("b", cut, with_context("Code", "primera pregunta")),
        session("c", cut, cut),  # nothing left: look at the conversation itself
        session("d", cut),
    ]
    transcripts = {"c": [msg("user", with_context("x" * 300, "mi pregunta\nlarga"))], "d": []}
    monkeypatch.setattr(claude_agent_sdk, "list_sessions", lambda **kwargs: sessions)
    monkeypatch.setattr(claude_agent_sdk, "get_session_messages", lambda sid, **kwargs: transcripts[sid])
    titles = [entry.title for entry in list_entries(tmp_path)]
    assert titles == ["arregla esto", "primera pregunta", "mi pregunta larga", "(sin título)"]

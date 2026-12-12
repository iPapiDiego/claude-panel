"""Una sola fila de herramientas (la del indicador de actividad) y la firma de Estrela al final de la respuesta."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from claude_panel.core.history import TranscriptItem
from claude_panel.ui.components.messages import ClaudeReply, Note, UserMessage
from claude_panel.ui.components.orb import Orb
from claude_panel.ui.components.permission_card import PermissionCard
from claude_panel.ui.views.chat_view import ChatView
from test_memory_window import make_window, notes  # noqa: F401 - the fixture


def items_of(win, kind):
    layout = win.chat._list
    return [layout.itemAt(i).widget() for i in range(layout.count()) if isinstance(layout.itemAt(i).widget(), kind)]


def start_turn(win, text="haz algo"):
    win._ensure_bridge()
    win.chat.hide_welcome()
    win.chat.add_user_message(text)
    win._dispatch(text, [])


def signatures(win):
    return items_of(win, Orb)


# ------------------------------------------------------------ the only row of tools
def test_three_tools_in_a_row_leave_no_lines_in_the_chat_and_the_indicator_shows_the_last(make_window):  # noqa: F811
    win = make_window()
    win.show()
    start_turn(win)
    for summary in ("Usando habilidad diagnostico", "Ejecutando  ls -la", "Ejecutando  ps aux"):
        win._on_tool(summary)
        assert notes(win) == []  # nothing is added to the chat
        assert win.activity.activity == summary and not win.activity.isHidden()  # the one row follows the tool
    assert items_of(win, Note) == [] and win.activity.activity == "Ejecutando  ps aux"  # only the last one is shown


@pytest.mark.parametrize("error", ["", "No pude seguir: se cayó la conexión."], ids=["normal-o-detener", "error"])
def test_the_row_hides_when_the_turn_ends(make_window, error):  # noqa: F811
    win = make_window()
    win.show()
    start_turn(win)
    win._on_tool("Leyendo  notas.txt")
    assert not win.activity.isHidden()
    win._on_finished(error)  # «Detener» ends like a normal turn: finished("")
    assert win.activity.isHidden() and win.activity.activity == "" and not win.activity.orb.running
    assert notes(win) == ([error] if error else [])  # the error stays; no tool line ever was


def test_the_text_between_two_tools_is_its_own_answer(make_window):  # noqa: F811
    win = make_window()
    start_turn(win)
    win._on_tool("Leyendo  a.txt")
    win._on_delta("Ya leí el primero.")
    win._on_tool("Leyendo  b.txt")
    win._on_delta("Y el segundo.")
    win._on_finished("")
    assert [r.raw for r in items_of(win, ClaudeReply)] == ["Ya leí el primero.", "Y el segundo."]


def test_permission_cards_errors_and_learned_notes_stay(make_window):  # noqa: F811
    win = make_window()
    start_turn(win)
    win._on_tool("Ejecutando  rm x")
    win._on_permission("p1", "Estrela quiere usar Bash", "rm x")
    win.chat.add_note("Aprendí: trabajas en Fedora", "check")
    win.show_error("algo falló")
    win._on_finished("")
    assert len(items_of(win, PermissionCard)) == 1
    assert notes(win) == ["Aprendí: trabajas en Fedora", "algo falló"]


def test_the_chat_has_no_tool_line_api_left():
    assert not hasattr(ChatView, "add_tool_line") and not hasattr(ChatView, "clear_tool_lines")


def test_the_history_does_not_paint_tool_lines(qapp):
    chat = ChatView()
    chat.load_transcript(
        [
            TranscriptItem("user", "hola"),
            TranscriptItem("tool", tool_name="Bash", tool_input={"command": "ls"}),
            TranscriptItem("assistant", "listo"),
            TranscriptItem("tool", tool_name="Read", tool_input={"file_path": "/a"}),
        ]
    )
    kinds = [type(chat._list.itemAt(i).widget()) for i in range(chat._list.count()) if chat._list.itemAt(i).widget()]
    assert kinds[:2] == [UserMessage, ClaudeReply] and Note not in kinds


# ------------------------------------------------------------ the signature of Estrela
def test_the_signature_comes_once_after_the_last_answer_and_goes_when_a_message_is_sent(make_window):  # noqa: F811
    win = make_window()
    start_turn(win)
    assert signatures(win) == [] and not win.chat.has_signature  # not while it works
    win._on_delta("Primera parte.")
    win._on_tool("Ejecutando  ls")
    win._on_delta("Y la respuesta final.")
    win._on_finished("")
    sign = signatures(win)
    assert len(sign) == 1 and sign[0].width() == 20 == sign[0].height() and sign[0].moving
    layout = win.chat._list
    assert layout.itemAt(layout.count() - 2).widget() is sign[0]  # the last thing, under the last answer
    assert layout.itemAt(layout.count() - 3).widget().raw == "Y la respuesta final."
    assert layout.itemAt(layout.count() - 2).alignment() & Qt.AlignLeft  # like the answers
    start_turn(win, "otra cosa")  # a new message: it goes
    assert signatures(win) == [] and not win.chat.has_signature
    win._on_delta("Respuesta nueva.")
    win._on_finished("")
    assert len(signatures(win)) == 1


def test_a_note_that_arrives_late_goes_above_the_signature(make_window):  # noqa: F811
    win = make_window()
    start_turn(win)
    win._on_delta("Hecho.")
    win._on_finished("")
    win.chat.add_note("Aprendí: algo", "check")
    layout = win.chat._list
    assert isinstance(layout.itemAt(layout.count() - 2).widget(), Orb)  # the signature stays last


def test_no_signature_after_an_error_or_without_text(make_window):  # noqa: F811
    win = make_window()
    start_turn(win)
    win._on_delta("Una parte...")
    win._on_finished("No pude seguir")
    assert signatures(win) == []
    start_turn(win, "otra")
    win._on_tool("Ejecutando  ls")  # tools only, no text answer
    win._on_finished("")
    assert signatures(win) == []


def test_the_signature_is_in_a_chat_loaded_from_the_history(qapp):
    chat = ChatView()
    chat.load_transcript(
        [
            TranscriptItem("user", "hola"),
            TranscriptItem("assistant", "listo"),
            TranscriptItem("tool", tool_name="Bash", tool_input={}),
        ]
    )
    assert chat.has_signature
    other = ChatView()
    other.load_transcript([TranscriptItem("user", "hola")])  # ends with the user: nothing to sign
    assert not other.has_signature
    empty = ChatView()
    empty.load_transcript([])
    assert not empty.has_signature
    chat.clear()
    assert not chat.has_signature


def test_the_signature_timer_runs_only_with_the_window_shown_and_not_on_the_welcome(make_window):  # noqa: F811
    win = make_window()
    win.show()
    assert win.chat.is_empty and not win.chat.has_signature  # the welcome has its big orb; no signature there
    start_turn(win)
    win._on_delta("Listo.")
    win._on_finished("")
    sign = signatures(win)[0]
    QApplication.processEvents()  # the layout shows what was added
    assert sign.running
    win.hide()
    assert not sign.running  # nothing moves with the window hidden
    win.show()
    assert sign.running
    win.new_chat()  # back to the welcome: the signature is gone
    assert not win.chat.has_signature and signatures(win) == []


def test_the_signature_is_calmer_than_the_working_orbs(make_window):  # noqa: F811
    from claude_panel.ui.components.header import ORB_PERIOD_S
    from claude_panel.ui.views.chat_view import SIGNATURE_PERIOD_S

    assert SIGNATURE_PERIOD_S >= 3 * ORB_PERIOD_S

"""El cursor «▍» de la respuesta solo existe mientras se escribe: al terminar el turno y escribirse no queda."""

from claude_panel.ui.components.messages import ClaudeReply
from test_memory_window import make_window  # noqa: F401 - the fixture


def type_it_all(reply: ClaudeReply, limit: int = 2000) -> None:
    for _ in range(limit):
        if not reply.typing:
            return
        reply._type()
    raise AssertionError("the answer never finished typing")


def test_the_caret_goes_away_when_the_answer_is_finished_and_typed(qapp):
    reply = ClaudeReply("")
    assert "▍" in reply.text.text()  # while it waits for text there is a cursor
    reply.append("Una respuesta bastante larga. " * 20)
    reply.finish()
    type_it_all(reply)
    assert not reply.typing and "▍" not in reply.text.text() and reply.complete


def test_the_caret_does_not_stay_in_the_blink_off_state(qapp):
    reply = ClaudeReply("")
    reply.append("Hola")
    for _ in range(200):  # long enough to blink a few times while it waits for more text
        reply._type()
    reply.finish()
    type_it_all(reply)
    assert "▍" not in reply.text.text()


def test_the_turn_that_ends_leaves_no_caret_in_the_chat(make_window):  # noqa: F811
    win = make_window()
    win._ensure_bridge()
    win.chat.hide_welcome()
    win.chat.add_user_message("hola")
    win._dispatch("hola", [])
    win._on_delta("Listo: todo bien.")
    win._on_tool("Ejecutando  ls")
    win._on_delta(" Y la segunda parte.")
    win._on_finished("")
    replies = [win.chat._list.itemAt(i).widget() for i in range(win.chat._list.count())]
    replies = [w for w in replies if isinstance(w, ClaudeReply)]
    assert len(replies) == 2
    for reply in replies:
        type_it_all(reply)
        assert "▍" not in reply.text.text()


def test_a_turn_that_ends_with_an_error_or_stop_leaves_no_caret_either(make_window):  # noqa: F811
    win = make_window()
    win._ensure_bridge()
    win.chat.hide_welcome()
    win._dispatch("hola", [])
    win._on_delta("A medias")
    win._on_finished("No pude seguir")
    reply = next(
        w
        for w in (win.chat._list.itemAt(i).widget() for i in range(win.chat._list.count()))
        if isinstance(w, ClaudeReply)
    )
    type_it_all(reply)
    assert "▍" not in reply.text.text()

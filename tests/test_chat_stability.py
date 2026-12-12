"""El chat estable: la firma pegada a la respuesta con la misma separación en cualquier ventana, y una respuesta larga
que se escribe sin que lo ya escrito se mueva (ni la altura baje ni el cuadro de código «salte»)."""

import re

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from claude_panel.core import streaming
from claude_panel.theme import palette
from claude_panel.ui.components import messages as messages_mod
from claude_panel.ui.components.messages import ClaudeReply, ClaudeText
from claude_panel.ui.helpers import markdown_to_html, with_caret
from claude_panel.ui.views.chat_view import SPACING, ChatView
from test_memory_window import make_window  # noqa: F401 - the fixture

LONG = "\n".join(
    [
        "# Resumen del diagnóstico",
        "",
        "Un texto introductorio que ocupa varias líneas para comprobar el ajuste de línea con la ventana estrecha.",
        "",
        "## Pasos a seguir",
        "",
        "1. Primer paso con una explicación algo larga para que se envuelva en dos líneas o más en la ventana.",
        "2. Segundo paso",
        "3. Tercer paso",
        "",
        "## Lista de hallazgos",
        "",
        "- elemento uno con texto largo que también se envuelve cuando hay poco ancho disponible en la ventana",
        "- elemento dos",
        "- elemento tres",
        "  - anidado a",
        "  - anidado b",
        "",
        "### Código de ejemplo",
        "",
        "```python",
        "def hola():",
        "    return 'mundo'",
        "```",
        "",
        "Texto final con **negrita**, *cursiva* y `código en línea` para ver el estilo.",
        "",
        "## Conclusión",
        "",
        "- uno",
        "- dos",
        "- tres",
        "",
        "Fin de la respuesta, que cierra todo el contenido anterior sin más.",
    ]
)


def settle(n: int = 6) -> None:
    for _ in range(n):
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # the welcome that is removed goes now
        QApplication.processEvents()


def replies_of(chat: ChatView) -> list[ClaudeReply]:
    items = (chat._list.itemAt(i).widget() for i in range(chat._list.count()))
    return [w for w in items if isinstance(w, ClaudeReply)]


def type_it_all(reply: ClaudeReply, limit: int = 4000) -> None:
    for _ in range(limit):
        if reply._shown >= len(reply.raw):
            return
        reply._type()
    raise AssertionError("never finished typing")


# ------------------------------------------------------------ 1. the signature under the answer
def gap_to_signature(win) -> tuple[int, int]:
    chat = win.chat
    content = chat.widget()
    reply = replies_of(chat)[-1]
    sig = chat._signature
    below_reply = reply.mapTo(content, QPoint(0, reply.height())).y()
    return sig.mapTo(content, QPoint(0, 0)).y() - below_reply, reply.height() - reply.text.height()


def answered(win, text: str) -> None:
    win._ensure_bridge()
    win.chat.hide_welcome()
    win._dispatch("hola", [])
    win._on_delta(text)
    win._on_finished("")
    for reply in replies_of(win.chat):
        type_it_all(reply)
    settle()


@pytest.mark.parametrize("text", ["Una respuesta corta.", LONG], ids=["corta", "larga"])
def test_the_signature_is_the_same_distance_from_the_answer_in_any_window(make_window, text):  # noqa: F811
    win = make_window()
    gaps = []
    for size in ((420, 640), (1200, 1000), (700, 800), (420, 640)):
        win.resize(*size)
        win.show()
        settle()
        if not win.chat.has_signature:
            answered(win, text)
        settle()
        gaps.append(gap_to_signature(win))
    assert {g for g, _ in gaps} == {SPACING}  # small and fixed
    assert {extra for _, extra in gaps} == {0}  # the answer is as tall as its text: no room of its own inside


def test_the_free_room_goes_under_the_list_and_no_item_grows_with_the_window(make_window):  # noqa: F811
    win = make_window()
    win.resize(420, 640)
    win.show()
    answered(win, "Hola, esto es una respuesta.")
    chat = win.chat
    items = [chat._list.itemAt(i).widget() for i in range(chat._list.count()) if chat._list.itemAt(i).widget()]
    small = [w.height() for w in items]
    win.resize(1200, 1000)
    settle()
    items = [chat._list.itemAt(i).widget() for i in range(chat._list.count()) if chat._list.itemAt(i).widget()]
    big = [w.height() for w in items]
    # the answer may get shorter when the text takes fewer lines, but never taller; and the stretch is what grows
    assert all(b <= s for b, s in zip(big, small, strict=True))
    last = chat._signature
    assert last.mapTo(chat.widget(), QPoint(0, 0)).y() < 250  # right under the answer, not at the bottom of the window


def test_the_copy_buttons_take_no_room_and_follow_the_mouse(make_window):  # noqa: F811
    win = make_window()
    win.show()
    answered(win, "Mira:\n\n```sh\nls\n```")
    chat = win.chat
    reply = replies_of(chat)[-1]
    tools = chat._tools
    before = [chat._list.itemAt(i).geometry() for i in range(chat._list.count())]
    assert not tools.isVisible()
    QApplication.sendEvent(reply, QEvent(QEvent.Enter))
    settle()
    assert tools.isVisible() and tools.reply is reply and tools.copy_code.isVisible()  # there is code in it
    assert [chat._list.itemAt(i).geometry() for i in range(chat._list.count())] == before  # nothing moved
    assert tools.y() >= reply.mapTo(chat.widget(), QPoint(0, 0)).y() + reply.height() - 4  # under the text
    QApplication.sendEvent(reply, QEvent(QEvent.Leave))
    tools._timer.timeout.emit()
    assert not tools.isVisible()


def test_the_copy_buttons_do_not_show_while_the_answer_is_still_typed(make_window):  # noqa: F811
    win = make_window()
    win.show()
    win._ensure_bridge()
    win.chat.hide_welcome()
    win._dispatch("hola", [])
    win._on_delta("Escribiendo todavía...")
    reply = replies_of(win.chat)[-1]
    QApplication.sendEvent(reply, QEvent(QEvent.Enter))
    assert not win.chat._tools.isVisible()  # the answer is not complete


def test_the_copy_button_copies_the_whole_answer_and_the_code(make_window, monkeypatch):  # noqa: F811
    win = make_window()
    win.show()
    answered(win, "Mira:\n\n```sh\nls -la\n```\n")
    copied = []
    monkeypatch.setattr(messages_mod, "copy_text", copied.append)
    reply = replies_of(win.chat)[-1]
    QApplication.sendEvent(reply, QEvent(QEvent.Enter))
    win.chat._tools.copy_all.click()
    win.chat._tools.copy_code.click()
    assert copied[0] == reply.raw and "ls -la" in copied[1]


def test_an_answer_only_fades_in_and_does_not_slide(qapp):
    chat = ChatView()
    chat.resize(420, 500)
    chat.show()
    chat.append_delta("Hola")
    reply = chat._reply
    margins = reply.layout().contentsMargins()
    settle()
    assert reply.layout().contentsMargins() == margins  # a slide would move the text up while it is typed


# ------------------------------------------------------------ 2. typing an answer
def test_split_never_changes_what_is_settled_as_the_text_grows():
    previous = ""
    for n in range(len(LONG) + 1):
        settled, open_unit = streaming.split(LONG[:n])
        assert settled + open_unit == LONG[:n]
        assert settled.startswith(previous)  # what was settled stays: it can be kept rendered
        previous = settled
    assert streaming.split(LONG)[0].endswith("- tres\n\n")  # the list before the last paragraph is settled
    assert streaming.split(LONG)[1].startswith("Fin de la respuesta")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hola\n##", "Hola\n"),
        ("Hola\n## Títu", "Hola\n## Títu"),
        ("Hola\n-", "Hola\n"),
        ("Hola\n1.", "Hola\n"),
        ("Hola\n>", "Hola\n"),
        ("Hola\n```py", "Hola\n"),  # a fence that is opening
        ("```py\nx = `", "```py\nx = `"),  # inside code every character is what it is...
        ("```py\nx = 1\n``", "```py\nx = 1\n"),  # ...but not the line that may be closing it
        ("Hola **neg", "Hola **neg"),
        ("Hola\n", "Hola\n"),
        ("", ""),
    ],
)
def test_a_mark_with_nothing_yet_is_held_back(text, expected):
    assert streaming.hold_back(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Un `códi", "Un `códi`"),  # inline code still open: drawn as the code it is going to be
        ("Un `", "Un "),  # just opened, nothing to draw yet
        ("Un `a` y `b", "Un `a` y `b`"),
        ("Un `código`", "Un `código`"),
        ("Dos ``a` b", "Dos ``a` b"),  # a span of two backticks: left as it is
        ("Un `códi\n", "Un `códi\n"),  # the line is over
        ("Ver [la guía](https://ejem", "Ver [la guía](https://ejem)"),  # a link: its address is not text to show
        ("Ver [la guía](", "Ver [la guía]()"),
        ("Ver [la guía](https://ejemplo.com) y", "Ver [la guía](https://ejemplo.com) y"),
        ("![foto](https://ejem", "![foto](https://ejem"),  # not an image: half an address is another picture
        ("`[a](b", "`[a](b`"),  # inside code it is not a link
    ],
)
def test_inline_code_and_links_that_are_still_open_are_drawn_closed(text, expected):
    assert streaming.hold_back(text) == expected


def test_a_list_and_a_code_are_one_unit_each_and_the_list_joins_across_blank_lines():
    settled, open_unit = streaming.split("Texto.\n\n- a\n- b\n\n- c")
    assert settled == "Texto.\n\n" and open_unit == "- a\n- b\n\n- c"  # a loose list is one unit
    settled, open_unit = streaming.split("```py\nx\n\ny\n```\n\nDespués")
    assert settled.endswith("```\n\n") and open_unit == "Después"  # a blank line inside code does not split it


def typed_in_chunks(host_width: int, chunk: int = 6):
    """Types LONG as it arrives in chunks; returns the label and, step by step, (height, picture of the text)."""
    host = QWidget()
    lay = QVBoxLayout(host)
    host.resize(host_width, 3000)
    reply = ClaudeReply("")
    # only the _type() below types: the common clock would add steps as the real time goes by, and which lengths of the
    # text get measured would change from one run (and one machine) to another
    reply.advance = lambda now: None
    lay.addWidget(reply)
    lay.addStretch()
    host.show()
    settle()
    frames = []
    pos = 0
    while pos < len(LONG) or reply.typing and reply._shown < len(reply.raw):
        if pos < len(LONG):
            reply.append(LONG[pos : pos + chunk])
            pos += chunk
        reply._type()
        settle(1)
        lay.activate()
        frames.append((reply.text.height(), reply.text.grab().toImage()))
    return host, reply, frames


@pytest.mark.parametrize("width", [420, 1200])
def test_what_is_written_does_not_move_and_the_height_never_goes_down(qapp, width):
    host, reply, frames = typed_in_chunks(width)
    heights = [h for h, _ in frames]
    assert heights == sorted(heights)  # monotonic: a title or a code box does not make it shrink
    for (before, picture_before), (_, picture_after) in zip(frames, frames[1:], strict=False):
        rows = max(0, before - 48)  # all but the last two lines: they are the ones that are being written
        if rows:
            assert picture_after.copy(0, 0, picture_after.width(), rows) == picture_before.copy(
                0, 0, picture_before.width(), rows
            )
    host.close()


@pytest.mark.parametrize("width", [420, 1200])
def test_the_last_picture_typed_is_the_one_of_the_finished_answer(qapp, width):
    host, reply, frames = typed_in_chunks(width)
    reply.finish()
    before = reply.text.heightForWidth(reply.text.width())
    reply._type()
    settle()
    assert reply.text.heightForWidth(reply.text.width()) == before  # no jump at the end
    # and the pieces joined are the same page as one render of everything
    probe = ClaudeText("")
    probe.resize(reply.text.width(), 100)
    probe.setText(markdown_to_html(LONG))
    assert probe.heightForWidth(reply.text.width()) == reply.text.heightForWidth(reply.text.width())
    host.close()


@pytest.mark.parametrize(
    ("text", "before"),
    [
        ("Hola mundo", "Hola mundo"),
        ("- uno\n  - anidado", "anidado"),
        ("```py\nvalor = 1", "valor = 1"),
        ("| a |\n|---|\n| celda |", "celda"),
        ("```py\nif x:\n    ", "    "),  # after the indent of a new line of code
    ],
)
def test_the_cursor_is_right_after_the_last_thing_written(qapp, text, before):
    html = ClaudeText("")._typing_html(text)
    shown = with_caret(html, "@")
    assert re.sub(r"<[^>]*>", "", shown).rstrip("\n").endswith(before + "@")
    assert shown.replace("@", "") == html  # and nothing else changes


def cursor_pixels(label: ClaudeText, width: int) -> int:
    label.resize(width, label.heightForWidth(width))
    picture = label.grab().toImage()
    accent = QColor(palette.ACCENT)
    return sum(
        abs(c.red() - accent.red()) + abs(c.green() - accent.green()) + abs(c.blue() - accent.blue()) < 60
        for x in range(picture.width())
        for y in range(picture.height())
        for c in [picture.pixelColor(x, y)]
    )


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Hola",
        "Antes.\n\n```py\n",  # a box with nothing inside yet: an empty paragraph
        "# T\n\n```py\n",
        "Antes\n\n---\n",
        "```py\n",
        "```py\nvalor = 1\n\n",  # an empty line of code
    ],
)
def test_the_cursor_is_seen_on_an_empty_line_too(qapp, text):
    label = ClaudeText("")
    label.setStyleSheet(f"background: {palette.BG};")
    label.set_markdown(text, caret=True)
    assert cursor_pixels(label, 300) > 10


def test_typing_parses_only_the_open_unit_not_the_whole_text_again(qapp, monkeypatch):
    parsed = []
    real = messages_mod.markdown_body
    monkeypatch.setattr(messages_mod, "markdown_body", lambda text: (parsed.append(len(text)), real(text))[1])
    host, reply, frames = typed_in_chunks(420)
    steps = len(frames)
    # before, every step parsed all that was shown: ~ steps * len / 2 characters
    assert sum(parsed) < steps * len(LONG) / 2 / 4
    assert max(parsed) <= len(LONG)
    host.close()


def test_the_chat_follows_the_text_only_if_it_was_at_the_bottom(qapp):
    chat = ChatView()
    chat.resize(420, 300)
    chat.show()
    settle()
    chat.add_user_message("hola", animate=False)
    chat.append_delta(LONG)
    reply = chat._reply
    type_it_all(reply)
    settle()
    bar = chat.verticalScrollBar()
    assert bar.value() == bar.maximum() > 0  # it was at the bottom: it follows
    bar.setValue(50)  # the user goes up to read
    settle()
    chat.append_delta("\n\nMás texto que llega mientras lee. " * 10)
    type_it_all(reply)
    settle()
    assert bar.value() == 50  # and stays where it is


def heights_with_and_without_caret(label: ClaudeText, text: str, width: int) -> tuple[int, int]:
    label.set_markdown(text, caret=True)
    with_it = label.heightForWidth(width)
    label.set_markdown(text, caret=True)
    label._set_html(label._typing_html(text))  # the same picture, without the cursor
    return with_it, label.heightForWidth(width)


# one of each place where the cursor can be, short: every width around the one that leaves no room for it
FULL_LINES = [
    "Una línea que casi llena el renglón entero",
    "# Resumen del diagnóstico",
    "- un elemento de lista bastante largo",
    "- uno\n  - anidado y bastante largo",
    "Antes.\n\n```py\nvalor = funcion(argumento_uno)",
    "```py\nvalor = 1\n```",
    "| a | b |\n|---|---|\n| uno | dos tres cuatro |",
    "> una cita que también se envuelve",
    "Texto y `código en línea` al final",
    "Antes de la raya\n\n---\n",
    "Antes.\n\n```py\n",  # a box with nothing inside yet
    "```py\nresultado = funcion(uno, ",  # a space at the end of a line of code
]


@pytest.mark.parametrize("text", FULL_LINES)
def test_the_cursor_never_changes_where_the_lines_break_nor_the_height(qapp, text):
    label = ClaudeText("")
    different = []
    for width in range(100, 400, 3):  # narrower than the cursor itself apart: some width leaves it just no room
        label.resize(width, 100)
        with_it, without = heights_with_and_without_caret(label, text, width)
        if with_it != without:
            different.append((width, with_it, without))
    assert not different, different[:5]


@pytest.mark.parametrize("width", [308, 316, 320, 420])  # 304-324 is where «# Resumen…» split with macOS's font
def test_the_height_never_goes_down_at_any_length_with_the_cursor(qapp, width):
    label = ClaudeText("")
    label.resize(width, 100)
    previous, problems = 0, []
    for n in range(1, len(LONG) + 1):
        with_it, without = heights_with_and_without_caret(label, LONG[:n], width)
        if with_it != without or with_it < previous:
            problems.append((n, previous, with_it, without))
        previous = with_it
    assert not problems, problems[:5]


# ------------------------------------------------------------ 3. no empty room under the last thing
LOTS = "\n\n".join(
    f"Párrafo {i} con texto suficiente para ocupar un par de líneas en la ventana estrecha." for i in range(1, 70)
)


def to_the_end(win) -> None:
    settle(10)
    bar = win.chat.verticalScrollBar()
    bar.setValue(bar.maximum())
    settle(4)


def room_under_the_signature(win) -> int:
    chat = win.chat
    sig = chat._signature
    return chat.viewport().height() - (sig.mapTo(chat.viewport(), QPoint(0, sig.height())).y())


def test_after_widening_the_window_the_last_thing_stays_at_the_bottom_of_the_chat(make_window):  # noqa: F811
    win = make_window()
    win.resize(420, 640)
    win.show()
    settle()
    answered(win, LOTS)
    # anything that touches the list while the window is narrow (a new message, the signature...) leaves the layout
    # with its minimum height computed for that width: that is the state the real app is in when it is widened
    win.chat._list.invalidate()
    win.chat.widget().minimumSizeHint()
    to_the_end(win)
    assert win.chat.verticalScrollBar().maximum() > 0 and room_under_the_signature(win) <= 24
    for size in ((1200, 1100), (420, 640), (900, 800), (1200, 1100)):
        win.resize(*size)
        settle(10)
        to_the_end(win)
        chat = win.chat
        assert chat.widget().height() == chat._list.heightForWidth(chat.widget().width())  # no stale minimum height
        if chat.verticalScrollBar().maximum() > 0:  # it scrolls: the signature is at the bottom
            assert 0 <= room_under_the_signature(win) <= 24, size


def test_a_short_chat_stays_at_the_top_whatever_the_window(make_window):  # noqa: F811
    win = make_window()
    win.resize(1200, 1100)
    win.show()
    settle()
    answered(win, "Una respuesta corta.")
    assert win.chat.verticalScrollBar().maximum() == 0
    assert win.chat._signature.mapTo(win.chat.viewport(), QPoint(0, 0)).y() < 120


class _StaleMinimum(QWidget):
    """What an answer's label is when the window is widened: its minimum height was computed for the narrow window."""

    def minimumSizeHint(self):
        return QSize(0, 3000)

    def sizeHint(self):
        return QSize(100, 40)


def test_the_height_of_the_content_is_the_one_of_the_list_not_a_minimum_kept_from_another_width(qapp):
    chat = ChatView()
    chat.resize(900, 700)
    chat.show()
    chat.add(_StaleMinimum(), animate=False)
    chat.show_signature()
    settle(10)
    content = chat.widget()
    assert content.height() < 700  # no 3000 px kept from before
    assert chat.verticalScrollBar().maximum() == 0


# ------------------------------------------------------------ 4. no Qt objects made inside event handlers
def test_converting_markdown_reuses_one_document_and_shadow_makes_no_qobject(qapp, monkeypatch):
    """Making a QTextDocument (or a QGraphicsScene with an effect) from Python at every tick or paint crashed natively
    now and then (SIGSEGV in PySide's retrieveMetaObject, Python 3.13): the conversion shares one document and the
    shadow is painted with a QPainter alone."""
    from claude_panel.ui import helpers
    from claude_panel.ui.components import card_shadow

    made = []
    real = helpers.QTextDocument
    monkeypatch.setattr(helpers, "QTextDocument", lambda *a: (made.append(1), real(*a))[1])
    monkeypatch.setattr(helpers, "_document", None)
    for i in range(50):
        helpers.markdown_body(f"# Título {i}\n\n- uno\n- dos")
    assert len(made) == 1
    assert "QGraphicsScene" not in vars(card_shadow) and "QGraphicsDropShadowEffect" not in vars(card_shadow)


def test_the_clock_forgets_what_it_drives_when_the_application_quits(qapp):
    from claude_panel.ui.components.animation_clock import AnimationClock

    clock = AnimationClock()
    host = QWidget()
    host.show()
    reply = ClaudeReply("")
    reply.setParent(host)
    reply.show()
    clock.add(reply, reply)
    assert clock.running
    clock.shutdown()
    assert not clock.running and not clock.has(reply)
    host.close()

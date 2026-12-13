"""Stretching a long chat with the hand: the height of the answers is kept per width, and the ones out of sight keep
the height they have until the stretch ends."""

import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint
from PySide6.QtWidgets import QLabel

from claude_panel.ui.components.messages import ClaudeReply, ClaudeText, UserMessage
from conftest import settle, wait_for
from test_menu_bar import make_window  # noqa: F401 (fixture)
from test_window_stretch import grab_bottom, release, send, stretching_on_linux

ANSWER = (
    "Suele ser por una de estas cosas: **muchas apps abiertas**, sobre todo pestañas del navegador con mucho texto "
    "que ocupa más de una línea, o **poco espacio libre** en el disco.\n\n- una\n- dos\n\n¿Quieres que lo mire?"
)


def fill(main, pairs=20):
    main.chat.hide_welcome()
    # The app's event loop deletes the welcome screen at once; `processEvents` here never does, and it would stay in the
    # list sliding in (`fade_in`): one pixel moves well after everything looked still.
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    for i in range(pairs):
        main.chat.add_user_message(f"¿Por qué va lento mi equipo esta vez, la número {i}?", animate=False)
        main.chat.add(ClaudeReply(ANSWER), animate=False)
    laid_out(main)


def laid_out(main):
    """Wait until the chat stops moving: the message, the list and the scroll area each ask for the next pass of events,
    so a slow machine has not finished after a given time. Still = the same bar and geometries for several passes."""
    seen = []

    def still() -> bool:
        b = bar(main)
        seen.append((b.maximum(), b.value(), *(w.geometry().getRect() for w in widgets(main))))
        return b.maximum() > 0 and seen[-5:] == [seen[-1]] * 5

    assert wait_for(still), seen[-2:]


def widgets(main) -> list:
    layout = main.chat.widget().layout()
    return [w for i in range(layout.count()) if (w := layout.itemAt(i).widget()) is not None]


def messages(main) -> list:
    return [w for w in widgets(main) if isinstance(w, (ClaudeReply, UserMessage))]


def replies(main) -> list:
    return [w for w in widgets(main) if isinstance(w, ClaudeReply)]


def bar(main):
    return main.chat.verticalScrollBar()


@pytest.fixture
def measured(monkeypatch) -> list:
    """Every time the text of an answer is laid out to know its height (what costs)."""
    seen, real = [], QLabel.heightForWidth

    def height_for_width(label, width):
        seen.append(label)
        return real(label, width)

    monkeypatch.setattr(QLabel, "heightForWidth", height_for_width)
    return seen


def stretching(make_window, monkeypatch, pairs=20):  # noqa: F811
    """A long chat with an edge in the hand (Linux: KWin resizes) and nothing but the test ending the stretch."""
    main = stretching_on_linux(make_window, monkeypatch)
    fill(main, pairs)
    monkeypatch.setattr(main._save_size_timer, "start", lambda *a: None)
    return main


def drag_width(main, qapp, *steps):
    for step in steps:
        main.resize(main.width() + step, main.height())  # KWin
        qapp.processEvents()
    laid_out(main)


def kwin_says_done(main):
    main.window_dbus.position_changed.emit("10,20")
    laid_out(main)


def far_from_view(main) -> list:
    top, view = bar(main).value(), main.chat.viewport().height()
    return [r for r in replies(main) if r.y() + r.height() < top - 2 * view or r.y() > top + 3 * view]


# ------------------------------------------------------------ the cache by width
def test_the_height_of_a_width_is_measured_once(qapp, measured):
    text = ClaudeText(ANSWER)
    first = [text.heightForWidth(w) for w in (300, 400)]
    measured.clear()
    assert [text.heightForWidth(w) for w in (300, 400, 300)] == [*first, first[0]]
    assert measured == []


def test_only_the_last_widths_are_kept(qapp, measured):
    text = ClaudeText(ANSWER)
    for width in range(200, 240):
        text.heightForWidth(width)
    assert len(text._heights) <= 16
    measured.clear()
    text.heightForWidth(239)
    assert measured == []


def test_a_new_text_is_measured_again(qapp):
    text = ClaudeText("corto")
    before = text.heightForWidth(300)
    text.set_markdown(ANSWER)
    assert text.heightForWidth(300) > before


def test_a_new_font_or_style_is_measured_again(qapp):
    text = ClaudeText(ANSWER)
    before = text.heightForWidth(300)
    font = text.font()
    font.setPointSize(font.pointSize() * 2)
    text.setFont(font)
    bigger = text.heightForWidth(300)
    assert bigger > before
    text.setStyleSheet("QLabel { padding: 20px; }")
    text.ensurePolished()
    assert text.heightForWidth(300) > bigger


# ------------------------------------------------------------ while the edge is in the hand
def test_the_answers_out_of_sight_are_not_measured_while_stretching(make_window, qapp, monkeypatch, measured):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    far = far_from_view(main)
    heights = {r: r.height() for r in far}
    assert len(far) > 5
    measured.clear()
    drag_width(main, qapp, 20, 20, 20)  # from the first size on
    assert not {r.text for r in far} & set(measured)
    assert {r: r.height() for r in far} == heights
    seen = replies(main)[-1]
    assert seen.text in measured  # the ones in sight follow the width


def test_an_answer_being_written_is_always_measured(make_window, qapp, monkeypatch, measured):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    far = far_from_view(main)[0]
    far.complete = False
    measured.clear()
    drag_width(main, qapp, 20, 20)
    assert far.text in measured


def test_scrolling_to_an_answer_while_stretching_measures_it(make_window, qapp, monkeypatch):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    drag_width(main, qapp, 40)
    first = replies(main)[0]
    bar(main).setValue(0)
    laid_out(main)
    assert first.height() == first.text.heightForWidth(first.text.width())
    assert first.text._held is None


def test_a_press_that_stretches_nothing_holds_nothing(make_window, monkeypatch):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    main._set_window_size("wide", "full")  # Ajustes, with no notice from KWin in between
    laid_out(main)
    assert all(r.text._held is None for r in replies(main))


# ------------------------------------------------------------ when it ends
def assert_like_new(main):
    """Every message has the height it would have in a chat laid out from nothing at this width."""
    after = [w.height() for w in messages(main)]
    main.chat.clear()
    fill(main)
    assert after == [w.height() for w in messages(main)]


def test_at_the_end_every_height_is_that_of_a_new_chat(make_window, qapp, monkeypatch):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    drag_width(main, qapp, 80, 80, -40)
    kwin_says_done(main)
    assert all(r.text._held is None for r in replies(main))
    assert_like_new(main)


def test_at_the_bottom_it_stays_at_the_bottom(make_window, qapp, monkeypatch):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    assert bar(main).value() == bar(main).maximum()
    drag_width(main, qapp, 90, 90, -60)
    kwin_says_done(main)
    assert bar(main).value() == bar(main).maximum()


@pytest.mark.parametrize("steps", [(60, 60), (120, -60)])  # wider, and narrower again
def test_what_is_being_read_does_not_jump(make_window, qapp, monkeypatch, steps):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    bar(main).setValue(bar(main).maximum() // 2)
    laid_out(main)
    drag_width(main, qapp, *steps)
    top = bar(main).value()
    first = next(w for w in widgets(main) if w.y() + w.height() > top)
    offset = first.y() - top
    kwin_says_done(main)
    assert bar(main).value() != bar(main).maximum()
    assert first.y() - bar(main).value() == offset
    settle()
    assert first.y() - bar(main).value() == offset


def test_the_timer_ends_it_if_kwin_never_says(make_window, qapp, monkeypatch):  # noqa: F811
    main = stretching_on_linux(make_window, monkeypatch)
    fill(main)
    drag_width(main, qapp, 40)
    assert wait_for(lambda: not main.chat.holding, 2)


@pytest.mark.parametrize("way", ["hide", "settings", "new chat", "minimize"])
def test_every_way_out_ends_it(make_window, qapp, monkeypatch, way):  # noqa: F811
    main = stretching(make_window, monkeypatch)
    drag_width(main, qapp, 40)
    assert main.chat.holding
    if way == "hide":
        main.hide()
    elif way == "settings":
        main.pages.setCurrentWidget(main.settings)
    elif way == "new chat":
        main.chat.clear()
    else:
        main.showMinimized()
        qapp.sendEvent(main, QEvent(QEvent.WindowStateChange))
    assert not main.chat.holding
    assert all(r.text._held is None for r in replies(main))


def test_releasing_the_edge_on_macos_ends_it(make_window):  # noqa: F811
    main = make_window()
    main.show_window()
    fill(main)
    point = main.mapToGlobal(QPoint(3, main.height() // 2))  # the left edge (wider to the left)
    send(main, QEvent.MouseButtonPress, point)
    send(main, QEvent.MouseMove, point + QPoint(-60, 0))
    main.stretcher.advance(time.monotonic())
    assert main.chat.holding
    main._save_manual_size()  # a while with the hand still: the drag is still on
    assert main.chat.holding
    release(main, point + QPoint(-60, 0))
    assert not main.chat.holding


def test_ending_what_never_began_does_nothing(make_window):  # noqa: F811
    main = make_window("linux")
    main.show()
    fill(main, 3)
    bar(main).setValue(0)
    main.chat.end_stretch()
    assert bar(main).value() == 0 and not main.chat.holding


def test_the_press_alone_holds_nothing(make_window, monkeypatch):  # noqa: F811
    main = stretching_on_linux(make_window, monkeypatch)
    grab_bottom(main)
    assert not main.chat.holding

"""Stretching the window by its edges without jumps. On macOS the app does it (Qt cannot ask the system): the mouse
only leaves the last point, applied once per frame of the common clock. And while the user has an edge in their hand,
on both systems, the app does not size the window on its own."""

import time

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from claude_panel.core import window_size as ws
from claude_panel.theme.palette import SHADOW
from claude_panel.ui.components.animation_clock import BRIEF_HZ, animation_clock
from conftest import settle, wait_for
from test_menu_bar import make_window  # noqa: F401 (fixture)


def send(main, kind, point: QPoint, buttons=Qt.LeftButton):
    """A mouse event at a point of the screen."""
    button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
    local = QPointF(main.mapFromGlobal(point))
    QCoreApplication.sendEvent(main, QMouseEvent(kind, local, QPointF(point), button, buttons, Qt.NoModifier))


def grab_bottom(main) -> QPoint:
    """Press on the bottom edge; the point of the screen where it was."""
    point = main.mapToGlobal(QPoint(main.width() // 2, main.height() - 3))
    send(main, QEvent.MouseButtonPress, point)
    return point


def release(main, point: QPoint):
    send(main, QEvent.MouseButtonRelease, point, buttons=Qt.NoButton)


def record_sizes(main, monkeypatch) -> list:
    """Every size the drag asks for."""
    asked, real = [], main.setGeometry

    def set_geometry(*rect):
        asked.append(rect)
        real(*rect)

    monkeypatch.setattr(main, "setGeometry", set_geometry)
    return asked


def mac_window(make_window, prefs=None):  # noqa: F811
    main = make_window(prefs=prefs)
    main.show_window()
    settle()
    return main


def tallest(main) -> int:
    return ws.target_height("full", 0, 0, main.screen().availableGeometry().height()) + 2 * SHADOW


# ------------------------------------------------------------ one size per frame (macOS)
def test_many_moves_make_one_size_per_frame(make_window, monkeypatch):  # noqa: F811
    main = mac_window(make_window)
    before = main.geometry()
    asked = record_sizes(main, monkeypatch)
    start = grab_bottom(main)
    for step in range(1, 6):
        send(main, QEvent.MouseMove, start + QPoint(0, 4 * step))
    assert asked == [] and main.geometry() == before  # the mouse only leaves the point
    main.stretcher.advance(time.monotonic())  # the tick of the clock
    assert len(asked) == 1 and main.height() == before.height() + 20  # the last one
    main.stretcher.advance(time.monotonic())  # the mouse did not move: nothing to do
    assert len(asked) == 1
    release(main, start + QPoint(0, 20))
    assert len(asked) == 1  # already there


def test_the_first_move_is_applied_at_the_next_tick_of_the_clock(make_window):  # noqa: F811
    main = mac_window(make_window)
    before = main.height()
    start = grab_bottom(main)
    assert animation_clock().has(main.stretcher) and main.stretcher.max_hz == BRIEF_HZ
    send(main, QEvent.MouseMove, start + QPoint(0, 12))
    assert wait_for(lambda: main.height() == before + 12, 0.5)
    release(main, start + QPoint(0, 12))


def test_releasing_applies_the_exact_point_of_the_mouse(make_window, monkeypatch):  # noqa: F811
    main = mac_window(make_window)
    before = main.geometry()
    asked = record_sizes(main, monkeypatch)
    start = grab_bottom(main)
    send(main, QEvent.MouseMove, start + QPoint(0, 10))
    release(main, start + QPoint(0, 37))  # it moved on after the last move event
    assert main.height() == before.height() + 37 and main.pos() == before.topLeft() and len(asked) == 1
    assert not animation_clock().has(main.stretcher)


def test_a_click_on_an_edge_changes_nothing(make_window, monkeypatch):  # noqa: F811
    main = mac_window(make_window)
    asked = record_sizes(main, monkeypatch)
    release(main, grab_bottom(main))
    assert asked == [] and not animation_clock().has(main.stretcher)


# ------------------------------------------------------------ the clock is left alone when the drag ends any way
def half_way(make_window):  # noqa: F811
    """A drag with a point not applied yet."""
    main = mac_window(make_window)
    start = grab_bottom(main)
    send(main, QEvent.MouseMove, start + QPoint(0, 15))
    assert animation_clock().has(main.stretcher)
    return main, start


def ended(main) -> bool:
    return not animation_clock().has(main.stretcher) and main._resizing is None and not main._by_hand


def test_losing_the_release_ends_the_drag(make_window):  # noqa: F811
    main, start = half_way(make_window)
    before = main.height()
    send(main, QEvent.MouseMove, start + QPoint(0, 90), buttons=Qt.NoButton)  # no button held: it was released
    assert ended(main) and main.height() == before + 15  # where the drag got to


def test_losing_the_focus_ends_the_drag(make_window, monkeypatch):  # noqa: F811
    main, _ = half_way(make_window)
    before = main.height()
    monkeypatch.setattr(main, "isActiveWindow", lambda: False)
    QCoreApplication.sendEvent(main, QEvent(QEvent.ActivationChange))
    assert ended(main) and main.height() == before + 15


def test_hiding_the_window_ends_the_drag(make_window):  # noqa: F811
    main, _ = half_way(make_window)
    main.hide()
    assert ended(main)
    assert wait_for(lambda: not animation_clock().running, 2)  # with the window hidden, no timer at all


def test_closing_ends_the_drag_before_the_window_flies(make_window):  # noqa: F811
    main, start = half_way(make_window)
    before = main.height()
    main.dismiss()
    assert ended(main) and main.height() == before + 15
    picture = main.height()
    send(main, QEvent.MouseMove, start + QPoint(0, 90))  # the button still held
    settle()
    assert main.height() == picture


# ------------------------------------------------------------ the app does not size the window under the user
def test_the_app_waits_for_the_release_to_size_the_window(make_window):  # noqa: F811
    """Taller than what fits the screen: today the chat growing put it back in the middle of the drag, at every
    step. It waits for the release and then does the same as before."""
    main = mac_window(make_window)
    far = tallest(main) - main.height() + 120
    start = grab_bottom(main)
    send(main, QEvent.MouseMove, start + QPoint(0, far))
    main.stretcher.advance(time.monotonic())
    stretched = main.height()
    assert stretched > tallest(main)
    main._fit_size()  # what the chat growing does
    settle(0.1)  # ...also with the hand still for longer than the delays of saving
    assert main.height() == stretched
    release(main, start + QPoint(0, far))
    assert wait_for(lambda: main.height() == tallest(main), 2)
    assert wait_for(lambda: make_window.saved.get("window_fixed_height") == stretched - 2 * SHADOW, 2)
    assert main._height_mode == "fixed"


def test_holding_still_does_not_forget_that_the_hand_is_on_the_edge(make_window):  # noqa: F811
    """Stretching from the top moves the window, and the move is saved after a while: the drag is still on."""
    main = mac_window(make_window, {"window_height": "full"})
    point = main.mapToGlobal(QPoint(3, main.height() // 2))  # the left edge: the window moves
    send(main, QEvent.MouseButtonPress, point)
    send(main, QEvent.MouseMove, point + QPoint(-30, 0))
    main.stretcher.advance(time.monotonic())
    assert wait_for(lambda: make_window.saved.get("window_pos") is not None, 2)
    assert main._by_hand
    release(main, point + QPoint(-30, 0))
    assert not main._by_hand


def stretching_on_linux(make_window, monkeypatch, prefs=None):  # noqa: F811
    """KWin does the resize: the app only knows the edge was pressed."""
    main = make_window("linux", prefs=prefs)
    main.show()
    settle()
    handle = type("Handle", (), {"startSystemResize": lambda self, edges: None})()
    with monkeypatch.context() as patch:
        patch.setattr(main, "windowHandle", lambda: handle)
        grab_bottom(main)
    return main


def test_linux_waits_for_kwin_to_say_the_stretch_ended(make_window, qapp, monkeypatch):  # noqa: F811
    main = stretching_on_linux(make_window, monkeypatch)
    monkeypatch.setattr(main._save_size_timer, "start", lambda *a: None)  # only KWin's notice counts here
    far = tallest(main) + 120
    main.resize(main.width(), far)  # KWin
    qapp.processEvents()
    main._fit_size()
    assert main.height() == far
    main.window_dbus.position_changed.emit("10,20")
    assert wait_for(lambda: main.height() == tallest(main), 2)


def test_linux_sizes_it_again_if_kwin_never_says_it(make_window, qapp, monkeypatch):  # noqa: F811
    main = stretching_on_linux(make_window, monkeypatch)
    timer = main._save_size_timer
    timer.setInterval(60_000)  # it runs out when the test says, however slow the machine
    far = tallest(main) + 120
    main.resize(main.width(), far)
    qapp.processEvents()
    assert timer.isActive() and timer.isSingleShot()  # the stretch starts it
    main._fit_size()
    assert main.height() == far
    timer.start(0)  # a while without a new size
    assert wait_for(lambda: main.height() == tallest(main), 2)


def test_linux_a_press_that_stretches_nothing_does_not_block_the_app(make_window, monkeypatch):  # noqa: F811
    main = stretching_on_linux(make_window, monkeypatch)
    main._set_window_size("compact", "full")  # Ajustes, with no notice from KWin in between
    assert main.height() == tallest(main)


def test_linux_does_not_use_the_clock_to_stretch(make_window, monkeypatch):  # noqa: F811
    main = stretching_on_linux(make_window, monkeypatch)
    assert not animation_clock().has(main.stretcher) and main._resizing is None

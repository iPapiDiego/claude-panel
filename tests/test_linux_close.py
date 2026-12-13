"""Closing and opening on Linux: no flight (KDE animates the minimize), and the app remembers that it hid the window.

On Wayland Qt asks the compositor to minimize and forgets it at once: `isMinimized()` is False right after
`showMinimized()`, the app is not told when KWin minimizes or restores, and only KWin can unminimize.
"""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QImage

import test_menu_bar
from claude_panel.ui import window
from conftest import settle

make_window = test_menu_bar.make_window  # the fixture of the window, with everything outside it faked


@pytest.fixture
def wayland(make_window, monkeypatch):
    """A Linux window in front, as Qt sees it on Wayland. `minimized` is what the compositor has, which the app is
    never told; `focused` is what `isActiveWindow()` answers."""
    main = make_window("linux")
    main.show_window()
    desk = SimpleNamespace(main=main, minimized=False, focused=True, scripts=[])
    minimize = main.showMinimized

    def show_minimized():
        minimize()
        desk.minimized = True

    def run_once(source):
        desk.scripts.append(source)
        if "w.minimized = false" in source:
            desk.minimized = False
        return True

    monkeypatch.setattr(main, "showMinimized", show_minimized)
    monkeypatch.setattr(main, "isMinimized", lambda: False)
    monkeypatch.setattr(main, "isActiveWindow", lambda: desk.focused)
    monkeypatch.setattr(window.kwin_watch, "run_once", run_once)
    make_window.calls.clear()
    return desk


def click_the_icon(desk):
    desk.main.tray.toggle_requested.emit()


def activation(desk, focused: bool):
    desk.focused = focused
    QCoreApplication.sendEvent(desk.main, QEvent(QEvent.ActivationChange))


@pytest.mark.parametrize("how", ["dismiss", "button", "icon"])
def test_hiding_is_immediate_and_left_to_kde_to_animate(wayland, make_window, monkeypatch, how):
    main = wayland.main
    taken = []
    monkeypatch.setattr(main, "grab", lambda *_: taken.append(1))
    if how == "dismiss":
        main.dismiss()
    elif how == "button":
        main.header.close_button.click()
    else:
        click_the_icon(wayland)
    assert wayland.minimized and not main.fly_away.running and not taken
    assert main._card.updatesEnabled() and not make_window.calls  # no «hide app» nor shadow: those are of macOS


@pytest.mark.parametrize("still_focused", [True, False])
def test_a_second_click_right_after_hiding_opens_it(wayland, still_focused):
    click_the_icon(wayland)
    assert wayland.minimized
    if not still_focused:  # KWin has already taken the focus from it, just now
        activation(wayland, False)
    click_the_icon(wayland)
    assert not wayland.minimized
    assert "w.minimized = false" in wayland.scripts[-1] and "workspace.activeWindow = w" in wayland.scripts[-1]
    activation(wayland, True)
    click_the_icon(wayland)  # and in front again it is put away again
    assert wayland.minimized


def test_after_kwin_minimizes_it_the_icon_brings_it_back(wayland):
    wayland.minimized = True  # Meta+C (scripts/toggle.sh): the app is not told it is minimized, only loses the focus
    wayland.focused = False
    click_the_icon(wayland)
    assert not wayland.minimized and wayland.scripts


def test_restored_by_kwin_the_next_click_hides_it(wayland):
    wayland.main.dismiss()
    activation(wayland, False)
    wayland.minimized = False  # Meta+C again: KWin brings it back and gives it the focus
    activation(wayland, True)
    click_the_icon(wayland)
    assert wayland.minimized and not wayland.scripts


def test_behind_another_window_the_icon_asks_kwin_to_raise_it(wayland):
    wayland.focused = False
    click_the_icon(wayland)
    assert not wayland.minimized and "workspace.activeWindow = w" in wayland.scripts[-1]


def test_a_capture_of_a_zone_comes_back_through_kwin(wayland, monkeypatch):
    main = wayland.main
    monkeypatch.setattr(main.capture, "start", lambda: None)
    main.start_capture()
    assert wayland.minimized
    settle()
    main._capture_done(QImage())
    assert not wayland.minimized


def test_on_macos_opening_asks_nothing_of_kwin_and_hiding_leaves_no_mark(make_window, monkeypatch):
    scripts = []
    monkeypatch.setattr(window.kwin_watch, "run_once", lambda source: scripts.append(source) or True)
    main = make_window()
    main.show_window()
    main._hide_now()
    assert not main._hidden_by_us
    main.show_window()
    assert main.isVisible() and not scripts

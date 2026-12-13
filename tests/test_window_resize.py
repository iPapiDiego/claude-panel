"""Stretching the window by hand: the size the user leaves it at is kept, also smaller."""

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from claude_panel.core import window_size as ws
from claude_panel.theme.palette import SHADOW
from conftest import wait_for
from test_companion import make_window  # noqa: F401 (fixture)


def stretch(main, qapp, width, height):
    """What the user does: press on the bottom edge (KWin then resizes the window), then a new size."""
    edge = QPointF(main.width() / 2, main.height() - SHADOW / 2)
    press = QMouseEvent(QEvent.MouseButtonPress, edge, edge, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    main.mousePressEvent(press)
    main.resize(width, height)
    qapp.processEvents()


def test_a_height_kwin_trims_does_not_change_the_mode(make_window, qapp):  # noqa: F811
    main = make_window({"window_height": "full"}, platform="linux")
    main.show()
    assert wait_for(lambda: main.isVisible())
    main._save_size_timer.setInterval(60_000)  # nothing is saved while the test looks, however slow the machine
    main.resize(main.width(), main.height() - 24)  # KWin fits it on the screen: nobody pressed an edge
    qapp.processEvents()
    assert main.settings.height_combo.currentData() == "full"
    assert "window_height" not in make_window.saved


def test_after_a_stretch_by_hand_ends_kwin_changes_are_not_the_users(make_window, qapp):  # noqa: F811
    main = make_window({"window_height": "full"}, platform="linux")
    main.show()
    assert wait_for(lambda: main.isVisible())
    stretch(main, qapp, main.width() + 40, main.height())  # only wider
    main.window_dbus.position_changed.emit("10,20")  # KWin: the move/resize ended
    main.resize(main.width(), main.height() - 24)
    qapp.processEvents()
    assert main.settings.height_combo.currentData() == "full"


@pytest.mark.parametrize("mode", ["full", "auto", "fixed"])
def test_a_window_made_shorter_by_hand_stays_shorter(make_window, qapp, mode):  # noqa: F811
    main = make_window({"window_height": mode}, platform="linux")
    main.show()
    assert wait_for(lambda: main.isVisible())
    smaller = ws.SMALLEST_HEIGHT + 2 * SHADOW + 10
    stretch(main, qapp, main.width(), smaller)
    main._fit_size()  # what any new message does
    qapp.processEvents()
    assert main.height() == smaller


def test_stretching_the_height_by_hand_switches_to_the_fixed_height(make_window, qapp):  # noqa: F811
    main = make_window({"window_height": "full"}, platform="linux")
    main.show()
    assert wait_for(lambda: main.isVisible())
    stretch(main, qapp, main.width(), 520)
    assert main.settings.height_combo.currentData() == "fixed"
    assert make_window.saved.get("window_height") == "fixed"
    assert wait_for(lambda: make_window.saved.get("window_fixed_height") == 520 - 2 * SHADOW)


def test_stretching_only_the_width_keeps_the_height_mode(make_window, qapp):  # noqa: F811
    main = make_window({"window_height": "full"}, platform="linux")
    main.show()
    assert wait_for(lambda: main.isVisible())
    stretch(main, qapp, main.width() + 40, main.height())
    assert main.settings.height_combo.currentData() == "full"


def test_the_fixed_height_can_go_down_to_the_window_minimum():
    assert ws.target_height("fixed", chrome=200, content=10, available=1400, saved=ws.SMALLEST_HEIGHT) == (
        ws.SMALLEST_HEIGHT
    )
    assert ws.target_height("fixed", chrome=200, content=10, available=1400, saved=10) == ws.SMALLEST_HEIGHT


# ------------------------------------------------------------ the KDE top bar icon menu (scripts/toggle.sh)
def test_commands_from_the_kde_icon_menu(make_window, qapp, monkeypatch):  # noqa: F811
    main = make_window({}, platform="linux")
    quit_calls = []
    monkeypatch.setattr(main, "quit_app", lambda: quit_calls.append(True))
    main.window_dbus.command_requested.emit("settings")
    assert main.isVisible() and main.header.settings.isChecked()
    main.window_dbus.command_requested.emit("new-chat")
    assert not main.header.settings.isChecked()  # back in the chat
    main.window_dbus.command_requested.emit("nada")  # unknown: ignored
    main.window_dbus.command_requested.emit("quit")
    assert quit_calls == [True]


def test_the_dbus_endpoint_passes_commands_on(qapp):
    from claude_panel.system.window_dbus import WindowDBus

    endpoint = WindowDBus()
    got = []
    endpoint.command_requested.connect(got.append)
    endpoint.Command("new-chat")
    assert got == ["new-chat"]

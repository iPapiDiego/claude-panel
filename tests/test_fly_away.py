"""Closing the panel: it flies to its icon (ui/components/fly_away.py) and then hides as before."""

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtDBus import QDBusMessage, QDBusPendingCall
from PySide6.QtGui import QImage, QKeyEvent, QMouseEvent, QPixmap

import test_menu_bar
from claude_panel.system import plasma_panel
from claude_panel.system.window_dbus import WindowDBus
from claude_panel.ui import window
from claude_panel.ui.components import fly_away as fly_mod
from claude_panel.ui.components.animation_clock import BRIEF_HZ, animation_clock
from conftest import settle, wait_for
from test_menu_bar import FakeBridge, landed

make_window = test_menu_bar.make_window  # the fixture of the window, with everything outside it faked


def opened(make_window, *args, **kwargs):
    main = make_window(*args, **kwargs)
    main.show_window() if main.tray else main.show()
    make_window.calls.clear()
    return main


def grabs(main, monkeypatch) -> list:
    """Count the snapshots taken of the window."""
    taken, real = [], main.grab

    def grab(*args):
        taken.append(1)
        return real(*args)

    monkeypatch.setattr(main, "grab", grab)
    return taken


# ------------------------------------------------------------ where it flies to
WINDOW = QRect(1000, 40, 400, 600)
MAC_CASES = [
    (QRect(1100, 10, 22, 22), QPointF(111, 0)),  # menu bar above, inside the width of the window
    (QRect(1389, 10, 22, 22), QPointF(400, 0)),  # past its right side: clamped
    (QRect(200, 10, 22, 22), QPointF(0, 0)),  # far to the left (another monitor): clamped
    (QRect(1189, 800, 22, 22), QPointF(200, 600)),  # below the window: the bottom edge
]


@pytest.mark.parametrize(("icon", "expected"), MAC_CASES)
def test_with_an_icon_it_flies_to_the_edge_that_faces_it(icon, expected):
    assert fly_mod.anchor_point(WINDOW, icon, "bottom") == expected  # the icon wins over the edge of the panel


def test_without_an_icon_the_edge_of_the_panel_decides_and_it_goes_to_the_side_of_the_tray():
    points = {edge: fly_mod.anchor_point(WINDOW, QRect(), edge) for edge in ("top", "bottom", "left", "right")}
    inset = fly_mod.TRAY_INSET
    assert points["top"] == QPointF(400 - inset, 0)
    assert points["bottom"] == QPointF(400 - inset, 600)
    assert points["left"] == QPointF(0, 600 - inset)  # a vertical panel has its tray at the bottom
    assert points["right"] == QPointF(400, 600 - inset)
    assert fly_mod.anchor_point(WINDOW, QRect(), "nonsense") == points["top"]


def test_the_anchor_of_a_tiny_window_stays_inside_it():
    for edge in ("top", "bottom", "left", "right"):
        point = fly_mod.anchor_point(QRect(0, 0, 40, 40), QRect(), edge)
        assert 0 <= point.x() <= 40 and 0 <= point.y() <= 40


# ------------------------------------------------------------ the flight
def test_dismiss_flies_and_then_hides_as_before(make_window, monkeypatch):
    main = opened(make_window)
    taken = grabs(main, monkeypatch)
    main.dismiss()
    fly = main.fly_away
    assert fly.running and main.isVisible() and fly.isVisible() and "hide app" not in make_window.calls
    assert fly.geometry() == main.rect() and fly.testAttribute(Qt.WA_OpaquePaintEvent)
    assert not main._card.updatesEnabled()  # nothing repaints under the picture
    assert landed(main)
    assert not main.isVisible() and make_window.calls.count("hide app") == 1
    assert len(taken) == 1  # one snapshot for the whole flight
    assert fly.picture is None and not fly.isVisibleTo(main) and main._card.updatesEnabled()
    assert not animation_clock().has(fly._tween)
    assert wait_for(lambda: not animation_clock().of_window(main), 2)  # nothing of the window is left on the clock


def test_the_flight_is_short_accelerates_and_runs_on_the_common_clock(make_window):
    main = opened(make_window)
    main.dismiss()
    tween = main.fly_away._tween
    assert animation_clock().has(tween) and tween.max_hz == BRIEF_HZ
    assert 0.12 <= fly_mod.DURATION_S <= 0.25
    assert tween._curve.valueForProgress(0.5) < 0.5
    assert landed(main) and not animation_clock().has(tween)


def test_a_frame_in_the_middle_is_a_smaller_picture_near_the_anchor(make_window):
    main = opened(make_window)
    main.dismiss()
    fly = main.fly_away
    fly._tween.stop()  # hold it
    fly._anchor = QPointF(main.width() / 2, 0)
    fly._step(0.5)
    frame = main.grab().toImage().convertToFormat(QImage.Format_ARGB32)
    ratio = frame.devicePixelRatio()
    w, h = main.width(), main.height()

    def alpha(x, y):
        return frame.pixelColor(int(x * ratio), int(y * ratio)).alpha()

    assert alpha(w / 2, h - 60) == 0 and alpha(40, h / 2) == 0  # what the picture left is clear, not the card
    assert 0 < alpha(w / 2, h * 0.2) < 255  # and the picture fades


def test_the_box_keeps_its_focus_size_and_place(make_window, monkeypatch):
    main = opened(make_window, prefs={"window_pos": [200, 100]})
    main.composer.input.setPlainText("borrador")
    focus, geometry = main.focusWidget(), main.geometry()
    main.dismiss()
    assert main.geometry() == geometry and main.focusWidget() is focus
    assert landed(main)
    main.show_window()
    assert main.geometry() == geometry and main.focusWidget() is focus
    assert main.composer.input.toPlainText() == "borrador" and not main.fly_away.isVisible()
    settle()
    assert make_window.saved.get("window_pos") in (None, [200, 100])


def test_no_clicks_nor_keys_reach_the_card_while_it_flies(make_window):
    main = opened(make_window)
    main.composer.input.setPlainText("")
    main.dismiss()
    centre = main.composer.input.mapTo(main, main.composer.input.rect().center())
    assert main.childAt(centre) is main.fly_away
    press = QMouseEvent(
        QEvent.MouseButtonPress,
        QPointF(1, 1),
        QPointF(main.mapToGlobal(QPoint(1, 1))),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    QCoreApplication.sendEvent(main.fly_away, press)
    assert press.isAccepted() and not main._by_hand  # it does not reach the window: no resize by an edge
    QCoreApplication.sendEvent(main.composer.input, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, "a"))
    assert main.composer.input.toPlainText() == ""
    assert landed(main)
    main.show_window()
    QCoreApplication.sendEvent(main.composer.input, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, "a"))
    assert main.composer.input.toPlainText() == "a"  # and afterwards they do


def test_a_second_dismiss_hides_only_once(make_window, monkeypatch):
    main = opened(make_window)
    taken = grabs(main, monkeypatch)
    main.dismiss()
    main.dismiss()
    main.header.close_button.click()
    assert landed(main)
    settle()
    assert make_window.calls.count("hide app") == 1 and len(taken) == 1


@pytest.mark.parametrize("how", ["toggle_window", "show_window", "icon"])
def test_asking_for_it_again_cancels_the_flight_and_leaves_it_whole(make_window, monkeypatch, how):
    main = opened(make_window)
    monkeypatch.setattr(main, "isActiveWindow", lambda: True)
    main.dismiss()
    if how == "icon":
        main.tray.toggle_requested.emit()
    else:
        getattr(main, how)()
    assert not main.fly_away.running and not main.fly_away.isVisible() and main.fly_away.picture is None
    assert main.isVisible() and main._card.updatesEnabled() and "activate" in make_window.calls
    settle(fly_mod.DURATION_S + 0.1)
    assert main.isVisible() and "hide app" not in make_window.calls


@pytest.mark.parametrize("how", ["hide", "capture cover"])
def test_if_something_else_hides_it_the_flight_is_dropped_without_hiding_again(make_window, monkeypatch, how):
    main = opened(make_window)
    main.dismiss()
    if how == "hide":
        main.hide()
    else:
        main.capture_cover.hide_if_in_the_way(None)
    assert not main.fly_away.running and main.fly_away.picture is None and main._card.updatesEnabled()
    settle(fly_mod.DURATION_S + 0.1)
    assert not main.isVisible() and "hide app" not in make_window.calls
    main.capture_cover.restore()


@pytest.mark.parametrize("platform", ["macos", "linux"])
def test_a_capture_hides_at_once_also_in_the_middle_of_a_flight(make_window, monkeypatch, platform):
    main = opened(make_window, platform)
    monkeypatch.setattr(main.capture, "start", lambda: None)
    main.dismiss()
    main.start_capture()
    assert not main.fly_away.running and main.fly_away.picture is None
    assert main.isMinimized() if platform == "linux" else not main.isVisible()
    settle()  # the capture takes a while: the notices of hiding it arrive before it comes back
    main._capture_done(QImage())
    settle(fly_mod.DURATION_S + 0.1)
    assert main.isVisible() and not main.isMinimized() and "hide app" not in make_window.calls


def test_a_capture_without_a_flight_does_not_start_one(make_window, monkeypatch):
    main = opened(make_window)
    monkeypatch.setattr(main.capture, "start", lambda: None)
    main.start_capture()
    assert not main.fly_away.running and not main.isVisible()


def test_reduced_motion_hides_at_once(make_window, monkeypatch):
    main = opened(make_window)
    monkeypatch.setattr(window.macos, "reduce_motion", lambda: True)
    taken = grabs(main, monkeypatch)
    main.dismiss()
    assert not main.fly_away.running and not main.isVisible() and not taken
    assert make_window.calls.count("hide app") == 1


def test_a_hidden_or_minimized_window_is_put_away_without_a_flight(make_window, monkeypatch):
    main = make_window()  # never shown, as with a hidden start
    taken = grabs(main, monkeypatch)
    main._put_away()
    assert not main.fly_away.running and not main.isVisible()
    main.show_window()
    main.showMinimized()
    main._put_away()
    assert not main.fly_away.running and not taken


def test_without_a_snapshot_it_hides_without_animation(make_window, monkeypatch):
    main = opened(make_window)
    monkeypatch.setattr(main, "grab", lambda *_: QPixmap())
    main.dismiss()
    assert not main.fly_away.running and not main.isVisible() and main._card.updatesEnabled()
    assert make_window.calls.count("hide app") == 1


def test_quitting_and_closing_for_real_do_not_fly(make_window, monkeypatch):
    main = opened(make_window, "linux", tray=False)
    main._bridge = bridge = FakeBridge()
    main.dismiss()  # no icon: it closes
    assert not main.fly_away.running and not main.isVisible() and bridge.closed == 1
    other = opened(make_window)
    other.quit_app()
    assert not other.fly_away.running and "quit" in make_window.calls
    other.dismiss()
    other.close()
    assert not other.fly_away.running and other.fly_away.picture is None


def test_it_flies_toward_the_icon_of_the_menu_bar(make_window, monkeypatch):
    main = opened(make_window)
    frame = main.frameGeometry()
    icon = QRect(frame.x() + 100, frame.y() - 40, 22, 22)
    monkeypatch.setattr(main.tray.icon, "geometry", lambda: icon)
    main.dismiss()
    assert main.fly_away._anchor == fly_mod.anchor_point(frame, icon, "top")
    assert main.fly_away._anchor.y() == 0
    assert landed(main)


def test_on_macos_the_shadow_of_the_system_is_off_while_it_flies(make_window):
    main = opened(make_window)
    main.dismiss()
    assert make_window.calls == ["shadow False"]  # AppKit would keep the outline of the whole window
    assert landed(main)
    assert make_window.calls == ["shadow False", "hide app", "shadow True"]
    main.show_window()
    make_window.calls.clear()
    main.dismiss()
    main.show_window()  # cancelled: back too
    assert [c for c in make_window.calls if c.startswith("shadow")] == ["shadow False", "shadow True"]


def test_what_happens_while_it_leaves_is_notified(make_window, monkeypatch):
    main = opened(make_window)
    posted = []
    monkeypatch.setattr(main, "_post_notification", lambda title, body: posted.append(title))
    monkeypatch.setattr(main, "isActiveWindow", lambda: True)  # it still is, for 180 ms
    main._notify("antes", "no hace falta")
    main.dismiss()
    main._notify("pide permiso", "Bash")
    assert posted == ["pide permiso"]
    assert landed(main)


# ------------------------------------------------------------ Linux
@pytest.fixture
def kwin(monkeypatch):
    scripts = []
    monkeypatch.setattr(window.kwin_watch, "run_once", lambda source: scripts.append(source) or True)
    return scripts


def test_linux_flies_toward_the_panel_of_plasma_and_then_minimizes(make_window, kwin):
    main = opened(make_window, "linux")
    main.panel_edge.edge = "bottom"
    main.dismiss()
    assert main.fly_away.running and not main.isMinimized()
    assert main.fly_away._anchor == fly_mod.anchor_point(main.frameGeometry(), QRect(), "bottom")
    assert landed(main)
    assert main.isMinimized() and "hide app" not in make_window.calls
    assert not [c for c in make_window.calls if "shadow" in str(c)]  # only macOS has a shadow of its own
    assert not main.fly_away.isVisibleTo(main) and main.fly_away.picture is None


def test_linux_asks_plasma_where_its_panel_is_when_the_window_shows(make_window, kwin, monkeypatch):
    asked = []
    monkeypatch.setattr(plasma_panel.PanelEdge, "refresh", lambda self: asked.append(1))
    opened(make_window, "linux")
    assert asked


def test_linux_toggle_sh_asks_the_app_to_put_itself_away(make_window, kwin):
    main = opened(make_window, "linux")
    main.window_dbus.command_requested.emit("put-away")
    assert main.fly_away.running
    assert landed(main)
    assert main.isMinimized()


def test_linux_a_second_toggle_during_the_flight_brings_it_back(make_window, kwin):
    main = opened(make_window, "linux")
    main.window_dbus.command_requested.emit("put-away")
    main.window_dbus.command_requested.emit("put-away")
    assert not main.fly_away.running
    settle(fly_mod.DURATION_S + 0.1)
    assert main.isVisible() and not main.isMinimized()


def test_the_app_says_it_can_put_itself_away(qapp):
    assert WindowDBus().CanPutAway() is True  # toggle.sh asks before leaving the hiding to the app


# ------------------------------------------------------------ the edge of the Plasma panel
class FakeBus:
    """A session bus whose answers are real, already completed, pending calls."""

    def __init__(self, connected=True):
        self.connected, self.sent, self.reply, self.error = connected, [], "top", None

    def isConnected(self):  # noqa: N802
        return self.connected

    def asyncCall(self, message, timeout=-1):  # noqa: N802
        self.sent.append((message, timeout))
        if self.error:
            return QDBusPendingCall.fromCompletedCall(message.createErrorReply("org.kde.Failed", self.error))
        return QDBusPendingCall.fromCompletedCall(message.createReply(self.reply))


@pytest.fixture
def bus(qapp, monkeypatch):
    fake = FakeBus()
    monkeypatch.setattr(plasma_panel, "_bus", lambda: fake)
    return fake


def ask(edge) -> str:
    edge.refresh()
    assert wait_for(lambda: not edge.asking, 2)
    return edge.edge


@pytest.mark.parametrize("where", ["top", "bottom", "left", "right"])
def test_plasma_says_where_the_panel_with_the_tray_is(bus, where):
    bus.reply = f"{where}\n"
    assert ask(plasma_panel.PanelEdge()) == where
    message, timeout = bus.sent[0]
    assert (message.service(), message.path()) == ("org.kde.plasmashell", "/PlasmaShell")
    assert (message.interface(), message.member()) == ("org.kde.PlasmaShell", "evaluateScript")
    assert message.type() == QDBusMessage.MessageType.MethodCallMessage and not message.autoStartService()
    script = message.arguments()[0]
    assert "panels()" in script and "org.kde.plasma.systemtray" in script and "location" in script
    assert 0 < timeout <= 5000


@pytest.mark.parametrize("answer", ["", "floating", "undefined\n"])
def test_an_odd_answer_is_the_top(bus, answer):
    edge = plasma_panel.PanelEdge()
    bus.reply = "bottom"
    assert ask(edge) == "bottom"
    bus.reply = answer
    assert ask(edge) == "top"


def test_an_error_or_no_bus_is_the_top(bus):
    edge = plasma_panel.PanelEdge()
    bus.reply = "bottom"
    assert ask(edge) == "bottom"
    bus.error = "Widgets are locked"
    assert ask(edge) == "top"
    bus.error = None
    assert ask(edge) == "bottom"
    bus.connected = False
    assert ask(edge) == "top" and len(bus.sent) == 3


def test_asking_never_blocks_and_does_not_pile_up(bus):
    edge = plasma_panel.PanelEdge()
    bus.reply = "bottom"
    edge.refresh()
    edge.refresh()
    assert edge.asking and edge.edge == "top" and len(bus.sent) == 1  # the answer arrives later, by the event loop
    assert wait_for(lambda: edge.edge == "bottom", 2)

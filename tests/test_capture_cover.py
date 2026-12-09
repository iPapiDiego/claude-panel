"""Captures without the panel: the window gets out of the way and comes back to where it was."""

import asyncio
from types import SimpleNamespace as NS

import pytest
import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from claude_panel import config
from claude_panel.core import bridge as bridge_mod
from claude_panel.core import tools_server
from claude_panel.system import active_window, capture, kwin_watch
from claude_panel.system.active_window import WindowInfo
from claude_panel.ui import capture_cover
from claude_panel.ui.capture_cover import CaptureCover
from conftest import wait_for


# ------------------------------------------------------------ pure decisions
@pytest.mark.parametrize(
    ("platform", "scope", "expected"),
    [
        ("macos", "window", False),  # screencapture -l takes that window alone
        ("macos", "screen", True),
        ("linux", "window", True),  # Spectacle takes everything and the picture is cropped
        ("linux", "screen", True),
    ],
)
def test_the_panel_only_moves_when_it_can_be_in_the_picture(platform, scope, expected):
    assert capture.panel_may_cover(platform, scope) is expected


def test_the_region_is_the_window_or_the_whole_screen():
    info = WindowInfo(app="Kate", title="x", pid=1, geometry=(10, 20, 300, 200))
    assert capture.target_region("window", info) == (10, 20, 300, 200)
    assert capture.target_region("screen", info) is None
    assert capture.target_region("window", None) is None


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ((0, 0, 100, 100), (50, 50, 100, 100), True),
        ((0, 0, 100, 100), (100, 0, 50, 50), False),  # they only touch
        ((0, 0, 100, 100), (200, 200, 10, 10), False),
        ((10, 10, 5, 5), (0, 0, 100, 100), True),  # one inside the other
    ],
)
def test_rects_overlap(first, second, expected):
    assert capture.rects_overlap(first, second) is expected


def test_unminimize_script_gives_the_keyboard_back_to_the_user_app():
    script = kwin_watch.unminimize_script(4321)
    assert "w.pid === 4321" in script and "w.minimized = false" in script
    assert script.index("previous = workspace.activeWindow") < script.index("w.minimized = false")
    assert "workspace.activeWindow = previous" in script


# ------------------------------------------------------------ the widget that hides the panel
@pytest.fixture
def panel(qapp, monkeypatch):
    monkeypatch.setattr(capture_cover, "HIDE_SETTLE_MS", 10)
    calls = []
    monkeypatch.setattr(kwin_watch, "run_once", lambda source: calls.append(source) or True)
    widget = QWidget()
    widget.setGeometry(0, 0, 300, 300)
    widget.show()
    cover = CaptureCover(widget)
    answers = []
    cover.hidden.connect(answers.append)
    yield NS(widget=widget, cover=cover, answers=answers, kwin=calls)
    widget.hide()
    shiboken6.delete(widget)


def test_macos_hides_a_panel_that_covers_the_screen_and_shows_it_again(panel, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    panel.cover.handle(True, None)  # the whole main screen: the panel is on it
    assert not panel.widget.isVisible()
    assert wait_for(lambda: panel.answers == [True])  # after the settle time
    panel.cover.handle(False, None)
    assert panel.widget.isVisible()
    assert not panel.widget.testAttribute(Qt.WA_ShowWithoutActivating)  # only for that one show


def test_macos_leaves_a_panel_that_is_not_in_the_way(panel, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    panel.cover.handle(True, (5000, 5000, 100, 100))
    assert panel.widget.isVisible() and panel.answers == [False]
    panel.cover.handle(False, None)  # nothing was hidden: nothing to show
    assert panel.widget.isVisible()


def test_a_panel_that_is_already_hidden_is_not_touched(panel, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    panel.widget.hide()
    panel.cover.handle(True, None)
    panel.cover.handle(False, None)
    assert not panel.widget.isVisible() and panel.answers == [False]  # the user had hidden it


def test_linux_minimizes_and_restores_through_kwin_without_stealing_the_keyboard(panel, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    panel.cover.handle(True, (10, 10, 50, 50))  # Wayland does not tell the panel's place: shown = may cover
    assert panel.widget.isMinimized()
    assert wait_for(lambda: panel.answers == [True])
    assert panel.kwin == []
    panel.cover.handle(False, None)
    assert not panel.widget.isMinimized()
    assert len(panel.kwin) == 1 and "workspace.activeWindow = previous" in panel.kwin[0]


def test_restoring_before_the_settle_time_ends_cancels_the_answer(panel, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(capture_cover, "HIDE_SETTLE_MS", 200)
    panel.cover.handle(True, None)
    panel.cover.handle(False, None)  # the bridge gave up waiting
    assert wait_for(lambda: False, 0.3) is False
    assert panel.answers == [] and panel.widget.isVisible()


# ------------------------------------------------------------ the bridge asks and waits
@pytest.fixture
def bridge(monkeypatch):
    async def no_connect(self):
        return None

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", no_connect)
    b = bridge_mod.ClaudeBridge("haiku", "low")
    b.events = []
    b.capture_privacy.connect(lambda hide, region: b.events.append((hide, region)), Qt.DirectConnection)
    yield b
    tools_server.set_cover(None)
    b._loop.call_soon_threadsafe(b._loop.stop)


def call(b, coroutine):
    return asyncio.run_coroutine_threadsafe(coroutine, b._loop).result(timeout=3)


def test_the_bridge_is_the_cover_of_the_tools(bridge):
    assert tools_server._cover is bridge


def test_the_bridge_waits_for_the_window_to_say_it_is_gone(bridge):
    bridge.capture_privacy.connect(
        lambda hide, region: bridge.panel_hidden(True) if hide else None, Qt.DirectConnection
    )
    assert call(bridge, bridge.hide((1, 2, 3, 4))) is True
    call(bridge, bridge.show())
    assert bridge.events == [(True, (1, 2, 3, 4)), (False, None)]


def test_the_bridge_does_not_wait_forever(bridge, monkeypatch):
    monkeypatch.setattr(bridge_mod, "HIDE_TIMEOUT_S", 0.05)  # nobody answers
    assert call(bridge, bridge.hide(None)) is False
    assert bridge._hidden is None


# ------------------------------------------------------------ the tools use it around the capture
@pytest.fixture
def desktop(monkeypatch):
    log = []

    class Cover:
        async def hide(self, region):
            log.append(("hide", region))
            return True

        async def show(self):
            log.append("show")

    async def grab(scope="window", info=None):
        log.append(("grab", scope))
        return None if state.fail else tools_image()

    def tools_image():
        from PySide6.QtGui import QColor, QImage

        image = QImage(40, 40, QImage.Format_RGB32)
        image.fill(QColor("red"))
        return image

    state = NS(fail=False, log=log)
    window = WindowInfo(app="Kate", title="doc", pid=3, window_id=9, geometry=(10, 20, 300, 200))
    monkeypatch.setattr(active_window, "frontmost_window", lambda: window)
    monkeypatch.setattr(active_window, "screen_access", lambda: True)
    monkeypatch.setattr(capture, "grab", grab)
    tools_server.set_cover(Cover())
    yield state
    tools_server.set_cover(None)


def test_a_screen_capture_on_macos_goes_between_hide_and_show(desktop, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    result = asyncio.run(tools_server.look_at_screen({"scope": "screen"}))
    assert not result.get("is_error")
    assert desktop.log == [("hide", None), ("grab", "screen"), "show"]


def test_a_window_capture_on_macos_does_not_touch_the_panel(desktop, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    asyncio.run(tools_server.look_at_screen({}))
    assert desktop.log == [("grab", "window")]


def test_a_window_capture_on_linux_hides_the_panel_for_that_window(desktop, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    asyncio.run(tools_server.look_at_screen({}))
    assert desktop.log == [("hide", (10, 20, 300, 200)), ("grab", "window"), "show"]


def test_the_panel_comes_back_even_if_the_capture_fails(desktop, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    desktop.fail = True
    result = asyncio.run(tools_server.look_at_screen({}))
    assert result["is_error"] and desktop.log[-1] == "show"


def test_without_a_cover_the_capture_just_happens(desktop, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    tools_server.set_cover(None)
    assert not asyncio.run(tools_server.look_at_screen({})).get("is_error")
    assert desktop.log == [("grab", "window")]

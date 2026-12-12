"""El orbe de Estrela: dibujo, widget, bandeja y su estado de trabajo (sin timers en reposo ni con ventana oculta)."""

import colorsys
import re
import time
from functools import partial

import pytest
from PySide6.QtCore import QRectF, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from claude_panel import config
from claude_panel.system import macos
from claude_panel.theme import orb, palette
from claude_panel.ui import window
from claude_panel.ui.components import animation_clock as clock_mod
from claude_panel.ui.components.activity import ActivityIndicator
from claude_panel.ui.components.animation_clock import animation_clock
from claude_panel.ui.components.header import Header
from claude_panel.ui.components.orb import Orb
from claude_panel.ui.components.tray import Tray
from claude_panel.ui.views.welcome import Welcome
from test_memory_window import make_window  # noqa: F401 - the fixture


def frame(size, phase=orb.REST_PHASE, simplified=False) -> QImage:
    return orb.render(size, phase, simplified).toImage().convertToFormat(QImage.Format_ARGB32)


def pixels(image: QImage):
    return [image.pixelColor(x, y) for y in range(image.height()) for x in range(image.width())]


def different(first: QImage, second: QImage) -> int:
    return sum(a != b for a, b in zip(pixels(first), pixels(second), strict=True))


# ------------------------------------------------------------ the drawing
@pytest.mark.parametrize("simplified", [False, True])
def test_the_orb_is_not_empty_is_round_and_has_a_bright_core(qapp, simplified):
    image = frame(64, simplified=simplified)
    middle = image.pixelColor(image.width() // 2, image.height() // 2)
    assert middle.alpha() == 255 and min(middle.red(), middle.green(), middle.blue()) > 200  # the white core
    assert image.pixelColor(0, 0).alpha() == 0 and image.pixelColor(image.width() - 1, 0).alpha() == 0  # no plate
    assert len({c.name() for c in pixels(image) if c.alpha() > 0}) > 30  # soft clouds: many tones


def test_the_orb_changes_with_the_phase_and_comes_back_after_a_loop(qapp):
    rest = frame(48)
    assert different(rest, frame(48, 0.1)) > 100  # the clouds turn and the core breathes
    assert different(frame(48, 0.1), frame(48, 0.35)) > 100
    assert different(rest, frame(48, 1.0)) == 0  # a loop ends where it starts
    assert different(frame(48, 0.25), frame(48, 1.25)) == 0

    def distance(first, second):
        return sum(
            abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue()) + abs(a.alpha() - b.alpha())
            for a, b in zip(pixels(first), pixels(second), strict=True)
        )

    # no jump when it wraps: the last frame of the loop is far closer to the first one than a frame 10 % later
    assert distance(rest, frame(48, 0.9999)) * 20 < distance(rest, frame(48, 0.1))


def test_the_simplified_orb_is_readable_at_18_and_24_px(qapp):
    """Light in the middle, the three colours of the orb around it, and nothing cut by the edge of the square."""
    for size in (18, 24):
        image = frame(size, simplified=True)
        middle = image.pixelColor(size, size)  # ratio 2: the pixmap is twice as big
        assert min(middle.red(), middle.green(), middle.blue()) > 230
        hues = set()
        for color in pixels(image):
            if color.alpha() > 200:
                h, s, v = colorsys.rgb_to_hsv(color.redF(), color.greenF(), color.blueF())
                if s > 0.6 and v > 0.6:
                    hues.add(
                        "magenta"
                        if h > 0.85 or h < 0.05
                        else "cyan"
                        if 0.45 < h < 0.56
                        else "blue"
                        if 0.56 <= h < 0.7
                        else ""
                    )
        assert {"magenta", "cyan", "blue"} <= hues, (size, hues)
        side = image.width()
        edge = [image.pixelColor(i, j) for i in range(side) for j in (0, side - 1)]
        edge += [image.pixelColor(j, i) for i in range(side) for j in (0, side - 1)]
        assert all(c.alpha() < 60 for c in edge), size  # the disc ends before the square does


def test_the_simplified_orb_fills_the_square_for_the_menu_bar(qapp):
    """At 18 px the orb is a solid disc of at least 14 px, not a 7 px dot in the middle of a halo."""
    for size in (18, 22):
        image = frame(size, simplified=True)  # ratio 2
        centre = image.width() / 2
        radius = size * 0.8 / 2 * 2  # a circle of 80 % of the side, in device pixels
        for i, color in enumerate(pixels(image)):
            x, y = i % image.width() + 0.5, i // image.width() + 0.5
            if (x - centre) ** 2 + (y - centre) ** 2 <= radius**2:
                assert color.alpha() >= 250, (size, x, y)
        for phase in (0.0, 0.13, 0.5, 0.77):  # also while it moves
            moving = frame(size, phase, simplified=True)
            xs = [i % moving.width() for i, c in enumerate(pixels(moving)) if c.alpha() >= 200]
            assert max(xs) - min(xs) + 1 >= size * 2 * 0.85, (size, phase)  # 85 % of the side or more


def test_the_centre_of_the_simplified_orb_is_a_soft_glow_lighter_than_the_edge(qapp):
    """White in the middle that melts into violet and the clouds: lighter at the centre, no hard step, no hole."""
    for size in (18, 22):
        image = frame(size, simplified=True)
        centre = image.width() // 2
        disc = image.width() * 0.45  # radius of the disc in device pixels

        row = [image.pixelColor(centre + i, centre) for i in range(int(disc * 0.8))]
        profile = [min(c.red(), c.green(), c.blue()) for c in row]
        assert profile[0] > 230 and profile[-1] < 190, (size, profile)  # white in the middle, colour towards the edge
        assert profile[0] - profile[-1] >= 60
        assert all(a - b <= 80 for a, b in zip(profile, profile[1:], strict=False)), (size, profile)  # melts: no step
        assert (
            image.pixelColor(centre, centre).alpha() == 255
            and image.pixelColor(centre + int(disc) - 1, centre).alpha() > 200
        )


def test_the_orb_paints_into_any_rect_and_ignores_an_empty_one(qapp):
    image = QImage(60, 40, QImage.Format_ARGB32)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    orb.paint_orb(painter, QRectF(0, 0, 0, 0))  # nothing to draw in
    orb.paint_orb(painter, QRectF(10, 0, 40, 40))  # the largest square in the middle
    painter.end()
    assert image.pixelColor(30, 20).alpha() == 255 and image.pixelColor(2, 20).alpha() == 0


def test_the_colours_of_the_orb_come_from_the_palette():
    source = (config.ROOT / "src" / "claude_panel" / "theme" / "orb.py").read_text(encoding="utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", source.replace('"#ffffff"', ""))  # only the white of the core
    assert palette.ORB_MAGENTA in {c[0] for c in orb._CLOUDS}


def make_tray(popup=None):
    return Tray(config.APP_ICON, lambda: False, popup)


def test_the_tray_icon_is_one_still_frame(qapp):
    assert orb.tray_rest(22) is orb.tray_rest(22)  # drawn once
    assert not hasattr(orb, "tray_frames") and not hasattr(orb, "TRAY_FPS")  # the animation frames are gone


# ------------------------------------------------------------ the layers: what a frame is made of
def composite(size, ratio, draw):
    image = QImage(round(size * ratio), round(size * ratio), QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(QColor("#262624"))
    painter = QPainter(image)
    draw(painter)
    painter.end()
    return image.convertToFormat(QImage.Format_ARGB32)


@pytest.mark.parametrize(("size", "simplified"), [(170, False), (84, False), (20, True), (24, True)])
@pytest.mark.parametrize("ratio", [1.0, 2.0])
def test_a_frame_from_the_layers_looks_like_the_orb_drawn_from_scratch(qapp, size, simplified, ratio):
    layers = orb.orb_layers(size, ratio, simplified)
    box = QRectF(0, 0, size, size)
    for phase in (0.0, 0.13, 0.5, 0.77):
        drawn = composite(size, ratio, partial(orb.paint_orb, rect=box, phase=phase, simplified=simplified))
        composed = composite(size, ratio, partial(orb.paint_layers, rect=box, layers=layers, phase=phase))
        total = sum(
            abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())
            for a, b in zip(pixels(drawn), pixels(composed), strict=True)
        )
        assert total / (drawn.width() * drawn.height() * 3) < (
            6.0 if ratio == 1.0 and size < 30 else 3.0
        )  # same picture


def test_the_layers_are_drawn_once_per_size_and_ratio(qapp):
    orb.orb_layers.cache_clear()
    first = orb.orb_layers(170, 2.0, False)
    assert orb.orb_layers(170, 2.0, False) is first and orb.orb_layers(170, 1.0, False) is not first
    assert len(first.clouds) == len(orb._CLOUDS) and first.halo is not None and first.base is None
    small = orb.orb_layers(20, 2.0, True)
    assert small.halo is None and small.base is not None  # the small orb has no halo, it has its disc
    assert first.clouds[0].width() == 340  # 170 logical px at 2x: as sharp as the screen


def test_a_lower_detail_makes_smaller_layers_that_still_fill_the_orb(qapp):
    full = orb.orb_layers(170, 2.0, False, 1.0)
    half = orb.orb_layers(170, 2.0, False, 0.5)
    assert half.clouds[0].width() == 170 < full.clouds[0].width()
    a = composite(170, 2.0, lambda p: orb.paint_layers(p, QRectF(0, 0, 170, 170), full, 0.3))
    b = composite(170, 2.0, lambda p: orb.paint_layers(p, QRectF(0, 0, 170, 170), half, 0.3))
    total = sum(abs(x.red() - y.red()) + abs(x.green() - y.green()) for x, y in zip(pixels(a), pixels(b), strict=True))
    assert total / (a.width() * a.height() * 2) < 3.0


# ------------------------------------------------------------ the widget
@pytest.fixture
def clock(qapp, monkeypatch):
    """A clean clock for the test (the real one is shared by every animation of the process)."""
    fresh = clock_mod.AnimationClock()
    monkeypatch.setattr(clock_mod, "_clock", fresh)
    yield fresh
    fresh._timer.stop()


def test_the_phase_comes_from_the_time_not_from_the_number_of_ticks(qapp, clock):
    widget = Orb(170, period_s=12.0, rest_period_s=24.0)
    widget.show()
    start = widget._started
    widget.advance(start + 6.0)  # a quarter of the 24 s loop
    assert widget.phase == pytest.approx(0.25)
    for _ in range(50):  # many ticks at the same instant do not move it further...
        widget.advance(start + 6.0)
    assert widget.phase == pytest.approx(0.25)
    widget.advance(start + 12.0)  # ...and one late tick lands where the time says, not one tick later
    assert widget.phase == pytest.approx(0.5)
    widget.advance(start + 24.0 + 3.0)
    assert widget.phase == pytest.approx(0.125)  # it wraps
    widget.close()


@pytest.mark.parametrize("hz", [60, 120, 144, 240])
def test_the_speed_is_the_same_at_any_rate_of_the_screen(qapp, clock, hz):
    widget = Orb(170, rest_period_s=24.0)
    widget.show()
    start = widget._started
    for tick in range(1, hz * 6 + 1):  # six seconds of ticks at this rate
        widget.advance(start + tick / hz)
    assert widget.phase == pytest.approx(0.25)
    widget.close()


def test_the_working_pace_is_faster_and_keeps_the_phase_when_it_changes(qapp, clock):
    widget = Orb(20, period_s=12.0, rest_period_s=24.0)
    widget.show()
    widget.advance(widget._started + 6.0)
    assert widget.phase == pytest.approx(0.25)
    widget.set_active(True)  # works: twice as fast, from where it was
    widget.advance(time.monotonic() + 3.0)
    assert widget.phase == pytest.approx(0.5, abs=0.02)
    widget.close()


def test_an_orb_reports_how_far_behind_it_is_and_paints_only_its_own_rectangle(qapp, clock, monkeypatch):
    big, small = Orb(170, rest_period_s=24.0), Orb(20, rest_period_s=24.0)
    host = QWidget()
    for widget in (big, small):
        widget.setParent(host)
    host.show()
    updates = []
    monkeypatch.setattr(Orb, "update", lambda self, *args: updates.append((self, args)))
    for widget in (big, small):
        start = widget._started
        behind = widget.advance(start + 1 / 120)  # one tick of a 120 Hz screen
        assert behind > 0 and widget.phase > 0
        assert updates == []  # computing the phase paints nothing: the clock decides
        widget.paint()
        assert updates == [(widget, (widget.rect(),))]  # and then it is its own rectangle only
        updates.clear()
    assert big._pixels_per_phase() > small._pixels_per_phase()  # a big one moves more pixels
    host.close()


def test_a_big_orb_composed_in_a_smaller_buffer_is_painted_less_often(qapp, clock):
    full, light = Orb(170, rest_period_s=24.0), Orb(170, rest_period_s=24.0, detail=0.35)
    for widget in (full, light):
        widget._started = 100.0
    assert light.advance(100.0 + 0.5) == pytest.approx(full.advance(100.0 + 0.5) * 0.35)


def test_the_clock_paints_only_what_would_look_different_and_all_in_one_go(qapp, clock, monkeypatch):
    first, second = Orb(20, rest_period_s=24.0), Orb(20, rest_period_s=24.0)
    host = QWidget()
    for widget in (first, second):
        widget.setParent(host)
    host.show()
    painted = []
    monkeypatch.setattr(Orb, "paint", lambda self: painted.append(self))
    start = first._started
    for widget in (first, second):
        widget._started = start
    ticks_before_a_change = 0
    for tick in range(1, 400):  # 120 Hz of a 24 s loop turns a 20 px orb by a fraction of a pixel per tick
        monkeypatch.setattr(time, "monotonic", lambda tick=tick: start + tick / 120)
        clock._tick()
        if painted:
            ticks_before_a_change = tick
            break
    assert ticks_before_a_change > 3  # not at every tick
    assert set(painted) == {first, second}  # and when one is due, the other goes along: one flush
    host.close()


def test_the_orb_has_no_clock_until_it_moves_and_is_visible(qapp, clock):
    widget = Orb(40)
    assert not widget.running and not widget.active and not widget.moving
    widget.set_active(True)
    assert widget.active and not widget.running  # not shown: nothing wakes up
    widget.show()
    assert widget.running
    widget.hide()
    assert not widget.running  # hidden: it stops by itself
    widget.show()
    assert widget.running
    widget.set_active(False)
    assert not widget.running and widget.phase == orb.REST_PHASE  # at rest and without a calm pace: still
    widget.close()


def test_the_orb_moves_while_active_and_stays_when_not(qapp, clock):
    widget = Orb(48)
    widget.show()
    still = widget.grab().toImage()
    widget.set_active(True)
    widget.advance(widget._started + 1.7)
    widget.paint()
    assert widget.phase > 0 and widget.grab().toImage() != still
    widget.set_active(False)
    assert widget.grab().toImage() == still
    widget.close()


def test_an_orb_that_is_not_animated_never_runs(qapp, clock):
    widget = Orb(24, animated=False)
    widget.show()
    widget.set_active(True)
    assert not widget.active and not widget.running
    widget.close()


def test_small_orbs_use_the_simplified_drawing(qapp):
    assert Orb(20)._simplified and Orb(32)._simplified and not Orb(84)._simplified


def test_a_big_orb_with_less_detail_looks_the_same_as_one_with_all_of_it(qapp, clock):
    full, light = Orb(170, rest_period_s=24.0), Orb(170, rest_period_s=24.0, detail=0.35)
    for widget in (full, light):
        widget.show()
        widget._phase = widget._painted = 0.3
    a, b = full.grab().toImage(), light.grab().toImage()
    total = sum(
        abs(x.red() - y.red()) + abs(x.green() - y.green()) + abs(x.blue() - y.blue())
        for x, y in zip(pixels(a), pixels(b), strict=True)
    )
    assert total / (a.width() * a.height() * 3) < 4.0
    full.close()
    light.close()


def test_an_orb_with_a_calm_pace_moves_at_rest_only_when_allowed_and_visible(qapp, clock):
    widget = Orb(20, period_s=12.0, rest_period_s=24.0)
    assert widget.moving and not widget.active and not widget.running  # not shown: not on the clock
    widget.show()
    assert widget.running  # calm
    widget.hide()
    assert not widget.running
    widget.show()
    widget.set_active(True)
    assert widget.running  # working
    widget.set_active(False)
    assert widget.running  # calm again
    widget.set_idle_motion(False)
    assert not widget.running and widget.phase == orb.REST_PHASE  # forbidden: still
    widget.set_active(True)
    assert widget.running  # working moves anyway
    widget.close()


def test_the_header_welcome_and_activity_orbs(qapp, clock):
    header = Header()
    assert isinstance(header.orb, Orb) and not header.orb.active
    header.set_working(True)
    assert header.orb.active
    header.set_working(False)
    assert not header.orb.active
    welcome = Welcome()
    assert welcome.orb.moving and not welcome.orb.running  # moves (calmly) as soon as it is shown...
    welcome.show()
    assert welcome.orb.running
    welcome.hide()
    assert not welcome.orb.running  # ...and not a tick with the window hidden
    welcome.close()


def test_the_activity_orb_moves_only_while_the_row_is_shown(qapp, clock):
    row = ActivityIndicator()
    assert not row.orb.active and not row.orb.running and not row.shimmering
    row.show_activity("Pensando")
    assert row.orb.active and row.orb.running and row.shimmering
    assert not hasattr(row, "_star")  # the star of characters is gone
    row.stop()
    assert not row.orb.active and not row.orb.running and not row.shimmering


# ------------------------------------------------------------ the tray: still, always
@pytest.mark.parametrize("popup", [None, lambda entries: None], ids=["linux", "macos"])
def test_the_tray_icon_never_moves_not_even_while_working(qapp, popup):
    tray = make_tray(popup)
    still = orb.tray_rest(22).cacheKey()
    assert tray.icon.icon().cacheKey() == still
    assert not tray.findChildren(QTimer)  # no timer: it costs nothing
    assert not hasattr(tray, "set_working") and not hasattr(tray, "set_idle_motion") and not hasattr(tray, "_animation")


def test_the_window_does_not_touch_the_tray_icon_when_it_works(make_window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(window.Tray, "available", staticmethod(lambda: True))
    win = make_window()
    assert win.tray is not None
    still = win.tray.icon.icon().cacheKey()
    win.set_busy(True)
    assert win.tray.icon.icon().cacheKey() == still
    win.set_busy(False)
    assert win.tray.icon.icon().cacheKey() == still and not win.tray.findChildren(QTimer)


# ------------------------------------------------------------ the window
def test_the_window_moves_its_orbs_on_the_shared_clock_and_none_when_hidden(make_window):  # noqa: F811
    win = make_window()
    clock = animation_clock()
    win.show()
    mine = clock.of_window(win)
    assert win.header.orb in mine and win.chat._welcome.orb in mine and clock.running  # calm at rest
    win.set_busy(True)
    assert win.header.orb.active and clock.has(win.header.orb)
    win.hide()
    assert not [s for s in clock.of_window(win) if isinstance(s, Orb)]  # not one orb of the window on the clock
    win.show()
    assert win.header.orb in clock.of_window(win)
    win.set_busy(False)
    assert clock.has(win.header.orb) and not win.header.orb.active  # at rest it goes on turning, calmly
    win.hide()
    assert not [s for s in clock.of_window(win) if isinstance(s, Orb)]


def test_the_setting_leaves_every_orb_still_at_rest(make_window):  # noqa: F811
    win = make_window()
    win.show()
    clock = animation_clock()
    assert win.settings.animate_idle.isChecked()  # on by default
    assert clock.has(win.chat._welcome.orb)
    win.settings.animate_idle.setChecked(False)
    assert win.prefs["animate_idle"] is False  # in prefs.json like the other ones
    assert not clock.has(win.header.orb) and not clock.has(win.chat._welcome.orb)
    win.set_busy(True)
    assert clock.has(win.header.orb)  # working: it moves
    win.set_busy(False)
    assert not clock.has(win.header.orb)
    win.settings.animate_idle.setChecked(True)
    assert clock.has(win.header.orb) and clock.has(win.chat._welcome.orb)
    assert win.prefs["animate_idle"] is True


def test_the_setting_is_read_from_the_preferences(make_window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(window.prefs, "load", lambda: {"animate_idle": False})
    win = make_window()
    win.show()
    assert not win.settings.animate_idle.isChecked()
    assert not animation_clock().has(win.header.orb)


def test_reduce_motion_of_macos_keeps_the_orbs_still_at_rest(make_window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(window.config, "PLATFORM", "macos")
    monkeypatch.setattr(window.macos, "reduce_motion", lambda: True)
    monkeypatch.setattr(window.macos, "own_the_edges", lambda _: None)
    win = make_window()
    win.show()
    clock = animation_clock()
    assert win.settings.animate_idle.isChecked()  # the setting is on, but the system asks for no motion
    assert not clock.has(win.header.orb) and not clock.has(win.chat._welcome.orb)
    win.set_busy(True)
    assert clock.has(win.header.orb)  # while it works it may move
    win.set_busy(False)
    assert not clock.has(win.header.orb)
    monkeypatch.setattr(window.macos, "reduce_motion", lambda: False)  # the user turns it off in the system
    win.hide()
    win.show()  # it is read again each time the window is shown
    assert clock.has(win.header.orb)


def test_reduce_motion_reads_the_system_flag_and_never_raises(monkeypatch):
    seen = []

    def fake(target, selector, restype=None, argtype=None, arg=None):
        seen.append(selector)
        return 1 if selector == "sharedWorkspace" else True

    monkeypatch.setattr(macos, "_send", fake)
    assert macos.reduce_motion() is True and seen == ["sharedWorkspace", "accessibilityDisplayShouldReduceMotion"]
    monkeypatch.setattr(macos, "_send", lambda *a, **k: (_ for _ in ()).throw(OSError("no objc")))
    assert macos.reduce_motion() is False


def test_the_idle_motion_setting_is_in_the_window_section(qapp):
    from claude_panel.ui.views.settings_view import SettingsView

    view = SettingsView()
    got = []
    view.animate_idle_changed.connect(got.append)
    assert view.animate_idle.text() == "Animar el icono en reposo" and view.animate_idle.isChecked()
    view.animate_idle.setChecked(False)
    assert got == [False]


def test_the_activity_row_moves_the_orb_while_the_turn_lasts(make_window):  # noqa: F811
    win = make_window()
    win.show()
    win._dispatch("hola", [])
    assert win.activity.orb.running and win.header.orb.running
    win._on_finished("")
    assert not win.activity.orb.running and not win.activity.orb.active

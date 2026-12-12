"""El reloj común: topes por suscriptor (60, 30 en reposo, 120 un instante), un solo timer, fase por tiempo."""

import time

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QScrollArea, QWidget

from claude_panel.ui.components import animation_clock as clock_mod
from claude_panel.ui.components.activity import ActivityIndicator
from claude_panel.ui.components.animation_clock import AnimationClock, Tween, animation_hz
from claude_panel.ui.components.animations import fade_in
from claude_panel.ui.components.messages import ClaudeReply
from claude_panel.ui.components.orb import Orb
from claude_panel.ui.components.smooth_scroll import SmoothScroll
from test_memory_window import make_window  # noqa: F401 - the fixture


@pytest.fixture
def clock(qapp, monkeypatch):
    fresh = AnimationClock()
    monkeypatch.setattr(clock_mod, "_clock", fresh)
    monkeypatch.delenv(clock_mod.FORCE_HZ, raising=False)
    yield fresh
    fresh._timer.stop()


class _Signal:
    def connect(self, _slot):
        pass


class FakeScreen:
    refreshRateChanged = _Signal()

    def __init__(self, hz):
        self.hz = hz

    def refreshRate(self):
        return self.hz


@pytest.mark.parametrize(
    ("monitor", "cap", "wanted"),
    [  # the default cap (60): the monitor divided by the smallest whole number that does not pass it
        (60, 60, 60),
        (59.94, 60, 60),
        (75, 60, 75),  # up to 75 Hz it goes at its own rate: 75 / 2 = 37.5 would look worse
        (72, 60, 72),
        (90, 60, 45),
        (100, 60, 50),
        (120, 60, 60),
        (144, 60, 48),
        (165, 60, 55),
        (240, 60, 60),
        (360, 60, 60),
        (1000, 60, 1000 / 17),
        # at rest (30): 60 -> 30, 120 -> 30, and never under the minimum
        (60, 30, 30),
        (120, 30, 30),
        (144, 30, 36),  # 144 / 5 = 28.8 would be under MIN_HZ
        (165, 30, 33),
        (240, 30, 30),
        (75, 30, 37.5),
        # what lasts an instant (120): up to 150 Hz at its own rate, above it divided
        (60, 120, 60),
        (120, 120, 120),
        (144, 120, 144),
        (165, 120, 82.5),
        (240, 120, 120),
        # odd values: a screen that does not say gets the minimum
        (30, 60, 30),
        (24, 60, 30),
        (0, 60, 30),
        (-1, 60, 30),
        (float("nan"), 60, 30),
        (float("inf"), 60, 30),
        (None, 60, 30),
        ("x", 60, 30),
        (120, None, 60),  # a cap that is not a number is the default one
        (120, float("nan"), 60),
    ],
)
def test_the_rate_is_the_monitor_divided_by_the_smallest_whole_number_that_passes_the_cap(monitor, cap, wanted):
    assert animation_hz(monitor, cap) == pytest.approx(wanted)


def test_without_a_cap_the_default_one_is_60():
    assert [animation_hz(hz) for hz in (60, 120, 144, 240)] == [60, 60, 48, 60]
    assert clock_mod.DEFAULT_HZ == 60 and clock_mod.REST_HZ == 30 and clock_mod.BRIEF_HZ == 120


def working(widget=None, size=20):
    """An orb that works: the cap of 60."""
    orb_ = Orb(size, period_s=12.0, rest_period_s=24.0)
    orb_.set_active(True)
    return orb_


def test_the_clock_follows_the_screen_and_the_window_to_another_one(qapp, clock, monkeypatch):
    screen = FakeScreen(144)
    monkeypatch.setattr(Orb, "screen", lambda self: screen)
    widget = working()
    widget.show()
    assert clock.running and clock.monitor_hz == 144 and clock.hz == 48  # 144 / 3
    assert clock._timer.timerType() == Qt.PreciseTimer
    screen = FakeScreen(60)  # the window goes to another monitor (screenChanged)
    clock._screen_changed(screen)
    assert clock.hz == 60 and clock.interval == 17
    screen.hz = 120  # the monitor changes its rate (refreshRateChanged)
    clock._retune()
    assert clock.hz == 60 and clock.interval == 17  # 120 / 2
    screen.hz = 0  # a screen that does not say
    clock._retune()
    assert clock.hz == 30 and clock.interval == 33
    widget.close()


def test_a_240_hz_screen_gets_a_60_hz_clock_and_a_60_hz_one_its_own_rate(qapp, clock, monkeypatch):
    screen = FakeScreen(240)
    monkeypatch.setattr(Orb, "screen", lambda self: screen)
    widget = working()
    widget.show()
    assert clock.hz == 60 and clock.interval == 17  # 240 / 4: not 4 ms
    screen.hz = 60
    clock._retune()
    assert clock.hz == 60 and clock.interval == 17
    widget.close()


def test_the_rate_can_be_forced_to_measure_and_the_caps_apply_on_top_of_it(qapp, clock, monkeypatch):
    monkeypatch.setattr(Orb, "screen", lambda self: FakeScreen(60))
    widget = working()
    widget.show()
    monkeypatch.setenv(clock_mod.FORCE_HZ, "240")
    assert clock.monitor_hz == 240 and clock.hz == 60 and clock.interval == 17  # still the cap of the orb
    clock._retune()
    assert clock.hz == 60 and clock.interval == 17
    monkeypatch.setenv(clock_mod.FORCE_HZ, "144")
    clock._retune()
    assert clock.hz == 48 and clock.interval == 21
    for bad in ("", "x", "-5", "0"):  # a bad value is ignored: the screen decides
        monkeypatch.setenv(clock_mod.FORCE_HZ, bad)
        assert clock.monitor_hz == 60
    widget.close()


class Spy:
    """A subscriber that only remembers when it was called."""

    def __init__(self, max_hz=None):
        if max_hz is not None:
            self.max_hz = max_hz
        self.times = []

    def advance(self, now):
        self.times.append(now)


class FakeTime:
    """The monotonic clock of the test: time goes where the test says."""

    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def fake_time(monkeypatch):
    fake = FakeTime()
    monkeypatch.setattr(time, "monotonic", fake)
    return fake


def test_each_kind_of_subscriber_has_its_own_cap(qapp, clock, monkeypatch):
    host = QWidget()
    resting = Orb(20, rest_period_s=24.0, parent=host)  # only the calm motion
    active = Orb(20, period_s=12.0, rest_period_s=24.0, parent=host)
    active.set_active(True)
    row = ActivityIndicator()
    row.setParent(host)
    reply = ClaudeReply("")
    reply.setParent(host)
    host.show()
    assert resting.max_hz == clock_mod.REST_HZ == 30
    assert active.max_hz == clock_mod.DEFAULT_HZ == 60
    assert getattr(row, "max_hz", clock_mod.DEFAULT_HZ) == 60 and getattr(reply, "max_hz", clock_mod.DEFAULT_HZ) == 60
    child = QWidget(host)
    assert fade_in(child, duration=200, slide=0).max_hz == clock_mod.BRIEF_HZ == 120
    assert Tween(child, 1.0, lambda p: None).max_hz == 60  # a plain tween is a plain animation
    resting.set_active(True)
    assert resting.max_hz == 60  # it starts working: the clock is told and goes up
    resting.set_active(False)
    assert resting.max_hz == 30
    host.close()


def test_the_clock_runs_at_the_fastest_rate_asked_and_goes_down_when_it_leaves(qapp, clock, monkeypatch, fake_time):
    monkeypatch.setenv(clock_mod.FORCE_HZ, "120")
    slow, normal = Spy(30), Spy()
    clock.add(slow)
    assert clock.hz == 30 and clock.interval == 33  # only the calm one: 30 Hz, 120 / 4
    clock.add(normal)
    assert clock.hz == 60 and clock.interval == 17
    brief = Spy(120)
    clock.add(brief)  # a scroll starts
    assert clock.hz == 120 and clock.interval == 8
    clock.remove(brief)  # ...and ends
    assert clock.hz == 60
    clock.remove(normal)
    assert clock.hz == 30
    clock.remove(slow)
    assert not clock.running  # nobody: no timer


def test_a_slower_subscriber_skips_the_ticks_that_are_not_its_own_and_they_all_fall_on_the_same_ones(
    qapp, clock, monkeypatch, fake_time
):
    monkeypatch.setenv(clock_mod.FORCE_HZ, "120")
    fast, normal, slow = Spy(120), Spy(), Spy(30)
    for spy in (fast, normal, slow):
        clock.add(spy)
    assert clock.hz == 120
    for _ in range(240):  # two seconds
        fake_time.now += clock.interval / 1000
        clock._tick()
    assert len(fast.times) == pytest.approx(240, abs=2)
    assert len(normal.times) == pytest.approx(120, abs=2)
    assert len(slow.times) == pytest.approx(60, abs=2)
    assert set(slow.times) <= set(normal.times) <= set(fast.times)  # one flush per tick: the same ticks


def test_a_scroll_raises_the_clock_to_120_and_it_goes_down_when_it_ends(qapp, clock, monkeypatch):
    monkeypatch.setenv(clock_mod.FORCE_HZ, "120")
    area = QScrollArea()
    inner = QWidget()
    inner.setFixedSize(100, 5000)
    area.setWidget(inner)
    area.resize(200, 300)
    area.show()
    orb_ = working()
    orb_.setParent(area)
    orb_.show()
    scroll = SmoothScroll(area)
    assert clock.hz == 60 and clock.interval == 17
    wheel = QWheelEvent(
        QPointF(10, 10),
        QPointF(10, 10),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.NoScrollPhase,
        False,
    )
    scroll.eventFilter(area.viewport(), wheel)
    assert scroll.running and scroll._tween.max_hz == 120
    assert clock.hz == 120 and clock.interval == 8  # the scroll lasts a quarter of a second: all the fluidity
    scroll._tween.advance(scroll._tween._started + 1.0)
    assert not scroll.running
    assert clock.hz == 60 and clock.interval == 17  # and the clock goes down
    area.close()


@pytest.mark.parametrize(("monitor", "asked"), [(60, 60), (75, 75), (120, 60), (144, 48), (165, 55), (240, 60)])
def test_the_mean_cadence_is_the_one_asked_whatever_the_whole_milliseconds(
    qapp, clock, monkeypatch, fake_time, monitor, asked
):
    monkeypatch.setenv(clock_mod.FORCE_HZ, str(monitor))
    spy = Spy()
    clock.add(spy)
    assert clock.hz == asked
    start = fake_time.now
    ticks = 3000
    for n in range(ticks):  # a QTimer is a bit late (up to 0.5 ms) and only knows whole milliseconds
        fake_time.now += clock.interval / 1000 + (n * 7 % 6) * 0.0001
        clock._tick()
    mean = ticks / (fake_time.now - start)
    assert mean == pytest.approx(asked, rel=0.01)
    plain = 1000 / round(1000 / asked)  # without the correction, 60 Hz would be 58.8 and 165 Hz 55.5
    assert abs(plain - asked) / asked > 0.004 or monitor in (120, 240)
    assert len(spy.times) == ticks


def test_a_stall_does_not_make_the_clock_catch_up_in_a_burst(qapp, clock, monkeypatch, fake_time):
    monkeypatch.setenv(clock_mod.FORCE_HZ, "60")
    spy = Spy()
    clock.add(spy)
    for _ in range(5):
        fake_time.now += clock.interval / 1000
        clock._tick()
    fake_time.now += 2.0  # the machine stopped for two seconds
    clock._tick()
    assert clock.interval == 17  # not 1 ms until it has made up: a whole period from now
    fake_time.now += 0.017
    clock._tick()
    assert len(spy.times) == 7


def test_the_clock_makes_no_object_per_tick(qapp, clock, monkeypatch, fake_time):
    monkeypatch.setenv(clock_mod.FORCE_HZ, "120")
    widget = working()
    widget.show()
    timer, count = clock._timer, len(clock.findChildren(QTimer))
    for _ in range(200):
        fake_time.now += clock.interval / 1000
        clock._tick()
    assert clock._timer is timer and len(clock.findChildren(QTimer)) == count == 1
    widget.close()


def test_there_is_one_timer_for_all_the_animations_and_none_when_nothing_is_visible(qapp, clock):
    host = QWidget()
    orbs = [Orb(20, rest_period_s=24.0, parent=host), Orb(170, rest_period_s=24.0, parent=host)]
    row = ActivityIndicator()
    row.setParent(host)
    host.show()
    row.show_activity("Pensando")
    assert clock.running and all(clock.has(o) for o in orbs) and clock.has(row)
    assert not any(w.findChildren(QTimer) for w in (*orbs, row))  # nobody has a timer of its own
    assert len(clock.findChildren(QTimer)) == 1
    host.hide()
    assert not clock.running and not any(clock.has(s) for s in (*orbs, row))  # hidden: 0 timers
    host.show()
    assert clock.running
    host.close()


def test_the_shimmer_follows_the_time_and_not_the_ticks(qapp, clock):
    row = ActivityIndicator()
    row.show()
    row.show_activity("Ejecutando  ls -la")
    start = row._glow_since
    row.advance(start + 0.6)  # 0.6 s at 60 ms a character: ten characters
    assert row._frame == pytest.approx(10.0)
    for _ in range(100):
        row.advance(start + 0.6)
    assert row._frame == pytest.approx(10.0)
    rendered = []
    row._render = lambda: rendered.append(1)
    for tick in range(1, 241):  # 240 Hz for a second: the text is not drawn again at every tick
        row.advance(start + 0.6 + tick / 240)
    assert 0 < len(rendered) <= 16.7 * 2 + 1  # half a character at most
    row.stop()
    row.close()


def test_the_typing_of_an_answer_runs_on_the_clock_and_ends_at_once_if_the_window_is_hidden(qapp, clock):
    host = QWidget()
    reply = ClaudeReply("")
    reply.setParent(host)
    host.show()
    assert reply.typing and clock.has(reply)
    reply.append("Hola, " * 40)
    host.hide()
    assert not reply.typing and not clock.has(reply)  # hidden: what is left is shown at once, no clock
    reply.append(" más texto")  # text that arrives with the window hidden is not typed either
    assert not reply.typing
    assert "más texto" in reply.text.text()
    reply.finish()
    assert "▍" not in reply.text.text()
    host.close()


@pytest.mark.parametrize("hz", [60, 144, 240])
def test_the_typing_speed_does_not_depend_on_the_rate(qapp, clock, hz):
    host = QWidget()
    reply = ClaudeReply("")
    reply.setParent(host)
    host.show()
    reply.append("x" * 2000)
    start = reply._last
    for tick in range(1, hz // 2 + 1):  # half a second
        reply.advance(start + tick / hz)
    shown = reply._shown
    host.close()
    assert shown == pytest.approx(_typed_in_half_a_second(), abs=40)


def _typed_in_half_a_second() -> int:
    from claude_panel.core import animation

    shown, pending = 0, 2000
    for _ in range(int(0.5 / (animation.TYPE_TICK_MS / 1000))):
        step = animation.reveal_step(pending - shown)
        shown += step
    return shown


def test_the_entrance_of_a_message_is_a_tween_on_the_clock_that_removes_its_effect(qapp, clock):
    host = QWidget()
    child = QWidget(host)
    host.show()
    tween = fade_in(child, duration=200, slide=0)
    assert tween.running and child.graphicsEffect() is not None
    tween.advance(tween._started + 0.1)
    assert 0.5 < child.graphicsEffect().opacity() <= 1.0  # eased: more than half of the way at half the time
    tween.advance(tween._started + 0.25)
    assert child.graphicsEffect() is None and not tween.running  # finished: the effect is gone
    host.close()


def test_a_tween_of_a_hidden_widget_ends_at_once(qapp, clock):
    widget = QWidget()  # never shown
    seen = []
    tween = Tween(widget, 5.0, seen.append, lambda: seen.append("done"))
    tween.start()
    tween.advance(time.monotonic())
    assert seen[-1] == "done" and not tween.running and not clock.running


def test_the_smooth_scroll_is_a_tween_on_the_clock(qapp, clock):
    area = QScrollArea()
    inner = QWidget()
    inner.setFixedSize(100, 5000)
    area.setWidget(inner)
    area.resize(200, 300)
    area.show()
    scroll = SmoothScroll(area)
    assert not scroll.running
    scroll._target = None
    bar = area.verticalScrollBar()
    tween = Tween(area, 0.26, lambda p: bar.setValue(round(300 * p)))
    tween.start()
    tween.advance(tween._started + 0.13)
    assert 0 < bar.value() < 300
    tween.advance(tween._started + 1.0)
    assert bar.value() == 300
    area.close()


def test_the_window_has_no_timer_of_its_own_for_an_animation(make_window):  # noqa: F811
    """Every animation of ui/ goes through the common clock: no QTimer of an animation at a fixed rate."""
    import pathlib
    import re

    source = pathlib.Path(clock_mod.__file__).parent.parent
    offenders = []
    for path in source.rglob("*.py"):
        if path.name == "animation_clock.py":
            continue
        text = path.read_text(encoding="utf-8")
        if re.search(r"QPropertyAnimation|QVariantAnimation|QParallelAnimationGroup|SHIMMER_TICK_MS", text):
            offenders.append(path.name)
    assert offenders == []

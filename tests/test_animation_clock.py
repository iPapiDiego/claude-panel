"""El reloj común de la interfaz: sigue la frecuencia real del monitor (sin tope), un solo timer, fase por tiempo."""

import time

import pytest
from PySide6.QtCore import Qt, QTimer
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
    ("given", "wanted"),
    [(60, 60), (59.94, 60), (90, 90), (120, 120), (144, 144), (165, 165), (240, 240), (360, 360)]  # no cap
    + [(30, 30), (24, 30), (0, 30), (-1, 30), (float("nan"), 30), (float("inf"), 30), (None, 30), ("x", 30)],
)
def test_the_rate_is_the_refresh_rate_of_the_screen_with_a_minimum_of_30(given, wanted):
    assert animation_hz(given) == wanted


def test_the_clock_follows_the_screen_and_the_window_to_another_one(qapp, clock, monkeypatch):
    screen = FakeScreen(144)
    monkeypatch.setattr(Orb, "screen", lambda self: screen)
    widget = Orb(20, rest_period_s=24.0)
    widget.show()
    assert clock.running and clock.hz == 144 and clock.interval == round(1000 / 144)  # not capped at 120
    assert clock._timer.timerType() == Qt.PreciseTimer
    screen = FakeScreen(60)  # the window goes to another monitor (screenChanged)
    clock._screen_changed(screen)
    assert clock.hz == 60 and clock.interval == round(1000 / 60)
    screen.hz = 240  # the monitor changes its rate (refreshRateChanged)
    clock._retune()
    assert clock.hz == 240 and clock.interval == round(1000 / 240)
    screen.hz = 0  # a screen that does not say
    clock._retune()
    assert clock.hz == 30 and clock.interval == round(1000 / 30)
    widget.close()


def test_a_240_hz_screen_gets_a_240_hz_clock(qapp, clock, monkeypatch):
    monkeypatch.setattr(Orb, "screen", lambda self: FakeScreen(240))
    widget = Orb(20, rest_period_s=24.0)
    widget.show()
    assert clock.hz == 240 and clock.interval == 4  # 1000 / 240 = 4.17 ms
    widget.close()


def test_the_rate_can_be_forced_to_measure_and_a_bad_value_is_ignored(qapp, clock, monkeypatch):
    monkeypatch.setattr(Orb, "screen", lambda self: FakeScreen(60))
    widget = Orb(20, rest_period_s=24.0)
    widget.show()
    monkeypatch.setenv(clock_mod.FORCE_HZ, "240")
    assert clock.hz == 240
    clock._retune()
    assert clock.interval == 4
    for bad in ("", "x", "-5", "0"):
        monkeypatch.setenv(clock_mod.FORCE_HZ, bad)
        assert clock.hz == 60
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

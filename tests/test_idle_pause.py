"""La pausa por inactividad: los orbes de reposo frenan y quedan quietos tras N minutos sin uso, y vuelven al usarla.

Todo con tiempo simulado (`time.monotonic` parcheado): ninguna prueba espera de verdad.
"""

import math

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QEnterEvent, QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication

from claude_panel.core import prefs
from claude_panel.theme import orb as orb_theme
from claude_panel.ui import window
from claude_panel.ui.components import animation_clock as clock_mod
from claude_panel.ui.components.idle_pause import USE_EVENTS
from claude_panel.ui.components.orb import RAMP_S, Orb
from test_animation_clock import FakeTime
from test_memory_window import make_window  # noqa: F401 - the fixture

MINUTES = 60.0


@pytest.fixture
def fake_time(monkeypatch):
    import time

    fake = FakeTime(5000.0)
    monkeypatch.setattr(time, "monotonic", fake)
    return fake


@pytest.fixture
def clock(qapp, monkeypatch, fake_time):
    """A clean clock, so that `clock.running` is about the window of the test and nothing else."""
    fresh = clock_mod.AnimationClock()
    monkeypatch.setattr(clock_mod, "_clock", fresh)
    monkeypatch.delenv(clock_mod.FORCE_HZ, raising=False)
    yield fresh
    fresh.shutdown()


@pytest.fixture
def win(make_window, clock):  # noqa: F811
    main = make_window()
    main.show()
    import time

    time.monotonic.now += 2.0
    clock._tick()  # the entrance of the welcome is over
    yield main
    main.hide()


def go_idle(win_, minutes=5.0):
    """The time of the test goes by without use and the timer goes off (it would, after that long)."""
    import time

    time.monotonic.now += minutes * MINUTES
    win_.idle_pause._check()


def settle_orbs(clock, fake_time, seconds=RAMP_S + 0.2):
    """Ticks of the clock while the orbs slow down (or speed up)."""
    end = fake_time.now + seconds
    while fake_time.now < end:
        fake_time.now += 1 / 60
        clock._tick()


# ------------------------------------------------------------ the orb: slows down, stays, goes on
def test_an_orb_slows_down_and_stops_in_the_phase_it_was_in_without_a_jump(qapp, clock, fake_time):
    orb = Orb(20, rest_period_s=24.0)
    orb.show()
    start = fake_time.now
    orb.advance(start + 6.0)
    before = orb.phase
    assert before == pytest.approx(orb_theme.REST_PHASE + 6.0 / 24.0)
    fake_time.now = start + 6.0
    orb.set_paused(True)
    assert orb.paused and not orb.frozen and clock.has(orb)  # it slows down first: still on the clock
    orb.advance(start + 6.0 + RAMP_S / 2)  # half of the ramp: the speed went from 1 to 0.5, 0.375 s of the 0.3 asked
    assert orb.phase == pytest.approx(before + 0.225 / 24.0)  # the integral of the speed: 0.3 - 0.3 * 0.3 / 1.2 ...
    orb.advance(start + 6.0 + RAMP_S)
    assert orb.frozen and not clock.has(orb) and not clock.running  # off the clock: 0 timers
    assert orb.phase == pytest.approx(before + 0.5 * RAMP_S / 24.0)  # half the speed on average: no jump to REST_PHASE
    still = orb.phase
    assert orb._painted == still  # what is on screen is the phase it stopped in
    fake_time.now += 3600
    assert orb.phase == still  # an hour later: the same


def test_an_orb_that_was_stopped_goes_on_from_the_same_phase_speeding_up(qapp, clock, fake_time):
    orb = Orb(20, rest_period_s=24.0)
    orb.show()
    start = fake_time.now
    orb.set_paused(True)
    orb.advance(start + RAMP_S)
    assert orb.frozen
    still = orb.phase
    fake_time.now += 1000
    resume = fake_time.now
    orb.set_paused(False)
    assert not orb.frozen and clock.has(orb)
    orb.advance(resume)  # at once: not a step from the phase it had
    assert orb.phase == pytest.approx(still)
    orb.advance(resume + RAMP_S)  # speeding up: half the speed on average for the ramp
    assert orb.phase == pytest.approx(still + 0.5 * RAMP_S / 24.0)
    orb.advance(resume + RAMP_S + 2.4)  # and then at the pace of the loop
    assert orb.phase == pytest.approx(still + (0.5 * RAMP_S + 2.4) / 24.0)


def test_pausing_and_resuming_in_the_middle_of_the_ramp_is_continuous(qapp, clock, fake_time):
    orb = Orb(20, rest_period_s=24.0)
    orb.show()
    start = fake_time.now
    orb.advance(start + 5.0)
    last = orb.phase
    fake_time.now = start + 5.0
    orb.set_paused(True)
    for step in range(1, 30):  # a ramp that goes down and up again: the phase never goes back nor jumps
        now = start + 5.0 + step * 0.05
        fake_time.now = now
        if step == 6:
            orb.set_paused(False)
        orb.advance(now)
        assert orb.phase >= last - 1e-12 and orb.phase - last < 0.05 / 24.0 + 1e-9
        last = orb.phase
    assert not orb.frozen and clock.has(orb)


def test_an_orb_that_works_never_stops_and_the_pause_waits_for_it(qapp, clock, fake_time):
    orb = Orb(20, period_s=12.0, rest_period_s=24.0)
    orb.show()
    orb.set_active(True)
    orb.set_paused(True)
    start = fake_time.now
    for tick in range(1, 400):
        fake_time.now = start + tick / 60
        clock._tick()
    assert not orb.frozen and clock.has(orb)
    assert orb.phase == pytest.approx(orb_theme.REST_PHASE + (fake_time.now - start) / 12.0, abs=0.02)
    orb.set_active(False)  # the work ends and the pause is still there: now it slows down
    settle_orbs(clock, fake_time)
    assert orb.frozen and not clock.running
    orb.set_active(True)  # it works again: it moves
    assert not orb.frozen and clock.has(orb)


def test_an_orb_that_does_not_move_at_rest_has_nothing_to_pause(qapp, clock, fake_time):
    orb = Orb(20, rest_period_s=24.0)
    orb.set_idle_motion(False)  # the setting or «Reducir movimiento»
    orb.show()
    orb.set_paused(True)
    assert not orb.moving and not clock.running and orb.phase == orb_theme.REST_PHASE
    orb.set_paused(False)
    assert not clock.running and orb.phase == orb_theme.REST_PHASE


# ------------------------------------------------------------ the window
def test_the_timer_is_one_single_shot_one_set_when_the_window_is_shown(win, clock):
    pause = win.idle_pause
    assert len(pause.findChildren(QTimer)) == 1 and pause._timer.isSingleShot()
    assert pause.minutes == 5 and pause.armed and pause.filtering
    assert pause._timer.interval() == 5 * 60 * 1000 and not pause.paused


def test_five_minutes_without_use_stop_the_orbs_and_the_clock_stays_without_a_timer(win, clock, fake_time):
    assert clock.running
    go_idle(win)
    assert win.idle_pause.paused and win.header.orb.paused and win.chat._welcome.orb.paused
    settle_orbs(clock, fake_time)
    assert win.header.orb.frozen and win.chat._welcome.orb.frozen
    assert not clock.running and not clock.of_window(win)  # all still: 0 fps
    assert not win.idle_pause.armed  # and nothing waits for the user either: the filter does


def test_the_signature_orb_stops_too_and_a_new_one_is_born_already_paused(win, clock, fake_time):
    win.chat.hide_welcome()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # the welcome is gone, with its orb
    win.chat.show_signature()
    QApplication.processEvents()  # the layout shows what was added to it
    signature = win.chat._signature
    go_idle(win)
    assert signature.paused
    settle_orbs(clock, fake_time)
    assert signature.frozen and not clock.running
    win.chat.show_signature()  # an answer came: something from the agent, the window is awake again
    win.idle_pause.note()
    assert not win.chat._signature.paused and clock.running


def interactions():
    centre, other = QPointF(40, 40), QPointF(80, 60)
    mouse = lambda kind, pos=centre, button=Qt.LeftButton: QMouseEvent(  # noqa: E731
        kind, pos, pos, button, button, Qt.NoModifier
    )
    return {
        "mouse moves to a new place": lambda w: (w.chat.viewport(), mouse(QEvent.MouseMove, other, Qt.NoButton)),
        "click": lambda w: (w.chat.viewport(), mouse(QEvent.MouseButtonPress)),
        "release": lambda w: (w.chat.viewport(), mouse(QEvent.MouseButtonRelease)),
        "double click": lambda w: (w.chat.viewport(), mouse(QEvent.MouseButtonDblClick)),
        "wheel": lambda w: (
            w.chat.viewport(),
            QWheelEvent(
                centre, centre, QPoint(0, 0), QPoint(0, 0), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False
            ),
        ),
        "key": lambda w: (w.composer, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, "a")),
        "drag (the button down)": lambda w: (w.chat.viewport(), mouse(QEvent.MouseMove, other, Qt.LeftButton)),
        "enters the window with the mouse": lambda w: (w, QEnterEvent(centre, centre, centre)),
        "the window is activated": lambda w: (w, QEvent(QEvent.WindowActivate)),
        "the app is activated": lambda w: (w, QEvent(QEvent.ApplicationActivate)),
    }


@pytest.mark.parametrize("name", list(interactions()))
def test_every_kind_of_interaction_starts_the_orbs_again_at_once(win, clock, fake_time, name):
    go_idle(win)
    settle_orbs(clock, fake_time)
    assert win.header.orb.frozen
    target, event = interactions()[name](win)
    QApplication.sendEvent(target, event)
    pause = win.idle_pause
    assert not pause.paused and not win.header.orb.paused and not win.chat._welcome.orb.paused
    assert not win.header.orb.frozen and clock.has(win.header.orb)  # it moves again, speeding up
    assert pause.armed and pause.idle_s == 0  # and the count starts again


def test_what_counts_as_use_is_a_short_list_of_events(qapp):
    assert {
        QEvent.MouseButtonPress,
        QEvent.Wheel,
        QEvent.KeyPress,
        QEvent.DragEnter,
        QEvent.WindowActivate,
    } <= USE_EVENTS
    assert not {QEvent.MouseMove, QEvent.Paint, QEvent.Timer, QEvent.HoverMove, QEvent.Enter} & USE_EVENTS


def test_a_mouse_that_rests_over_the_window_is_not_use_nor_the_moves_qt_makes_up(win, clock, fake_time):
    pause = win.idle_pause
    spot = QPointF(30, 30)
    move = lambda: QMouseEvent(QEvent.MouseMove, spot, spot, Qt.NoButton, Qt.NoButton, Qt.NoModifier)  # noqa: E731
    QApplication.sendEvent(win.chat.viewport(), move())  # it arrives: use
    fake_time.now += 4 * MINUTES
    stamp = pause._last
    for _ in range(20):  # the same place again and again (Qt does it when a widget moves under the mouse)
        QApplication.sendEvent(win.chat.viewport(), move())
    assert pause._last == stamp
    QApplication.sendEvent(win.chat.viewport(), QEnterEvent(spot, spot, spot))  # it enters a widget, not the window
    assert pause._last == stamp
    fake_time.now += 1 * MINUTES
    pause._check()
    assert pause.paused  # the mouse was there all the time and nothing else happened
    QApplication.sendEvent(win.chat.viewport(), move())
    assert pause.paused  # still: a resting mouse does not wake it
    spot = QPointF(31, 30)  # one pixel
    QApplication.sendEvent(win.chat.viewport(), move())
    assert not pause.paused


def test_the_mouse_does_not_restart_the_timer_it_only_stamps_and_the_timer_sets_itself_for_what_is_missing(
    win, clock, fake_time
):
    pause = win.idle_pause
    timer_id = pause._timer.timerId()
    fake_time.now += 3 * MINUTES
    for x in range(200):  # a mouse moving for a while
        QApplication.sendEvent(
            win.chat.viewport(),
            QMouseEvent(QEvent.MouseMove, QPointF(x, 7), QPointF(x, 7), Qt.NoButton, Qt.NoButton, Qt.NoModifier),
        )
    assert pause._timer.timerId() == timer_id and pause.idle_s == 0  # the same timer, not set again
    fake_time.now += 5 * MINUTES - 30  # the timer would go off at the five minutes it had been set for
    pause._check()
    assert not pause.paused and pause._timer.isActive()
    assert pause._timer.interval() == pytest.approx(30_000, abs=5)  # it sets itself for what is missing
    fake_time.now += 31
    pause._check()
    assert pause.paused


def test_something_from_the_agent_starts_the_orbs_again(win, clock, fake_time):
    bridge = win._ensure_bridge()
    for signal, args in (
        (bridge.text_delta, ("hola",)),
        (bridge.activity, ("Pensando",)),
        (bridge.tool_used, ("ls",)),
        (bridge.permission_requested, ("id", "Bash", "ls")),
        (bridge.finished, ("",)),
        (bridge.warning, ("aviso",)),
    ):
        go_idle(win)
        assert win.idle_pause.paused
        signal.emit(*args)
        assert not win.idle_pause.paused, signal


def test_a_turn_that_starts_starts_the_orbs_and_never_pauses_while_it_lasts(win, clock, fake_time):
    go_idle(win)
    assert win.idle_pause.paused
    win.set_busy(True)  # a turn starts
    assert not win.idle_pause.paused and win.header.orb.active
    for _ in range(3):  # a long turn, also waiting for a permission: not one pause
        go_idle(win, 120)
        assert not win.idle_pause.paused
    assert not win.idle_pause.armed
    win.set_busy(False)  # the count starts when it ends
    assert win.idle_pause.armed and win.idle_pause.idle_s == 0
    go_idle(win, 4.9)
    assert not win.idle_pause.paused
    go_idle(win, 0.2)
    assert win.idle_pause.paused


def test_the_window_shown_again_starts_them_and_hidden_nothing_runs(win, clock, fake_time):
    go_idle(win)
    win.hide()
    pause = win.idle_pause
    assert not pause.armed and not pause.filtering and not clock.running  # hidden: no timer, no filter, no clock
    win.show()
    assert not pause.paused and pause.armed and pause.filtering and clock.running
    assert not win.header.orb.frozen


def test_the_setting_off_or_reduce_motion_or_never_leave_the_pause_with_nothing_to_do(win, clock, monkeypatch):
    pause = win.idle_pause
    win.settings.animate_idle.setChecked(False)  # «Animar el icono en reposo»
    assert not pause.armed and not pause.filtering and not clock.running
    assert not win.settings.pause_combo.isEnabled() and not win.settings.pause_label.isEnabled()
    win.settings.animate_idle.setChecked(True)
    assert pause.armed and pause.filtering and win.settings.pause_combo.isEnabled()
    monkeypatch.setattr(window.macos, "reduce_motion", lambda: True)  # the system asks for no motion
    win._apply_motion()
    assert not pause.armed and not pause.filtering and not clock.running
    monkeypatch.setattr(window.macos, "reduce_motion", lambda: False)
    win._apply_motion()
    assert pause.armed
    win.settings.pause_combo.setCurrentIndex(win.settings.pause_combo.findData(0))  # «Nunca»
    assert win.prefs["animation_pause_min"] == 0
    assert not pause.armed and not pause.filtering and clock.running  # the orbs keep turning


def test_a_pause_in_course_is_lifted_when_the_setting_takes_the_motion_away(win, clock, fake_time):
    go_idle(win)
    assert win.idle_pause.paused
    win.settings.animate_idle.setChecked(False)
    assert not win.idle_pause.paused and not win.header.orb.paused  # nothing is left stopped by a pause


# ------------------------------------------------------------ the preference and the setting
@pytest.mark.parametrize(
    ("stored", "minutes"),
    [(1, 1), (5, 5), (15, 15), (60, 60), (0, 0), (5.0, 5), (60.0, 60)]
    + [(2, 5), (-1, 5), (61, 5), (7.5, 5), ("5", 5), (None, 5), (True, 5), (False, 5), ([], 5), (float("nan"), 5)]
    + [(float("inf"), 5), (10**9, 5)],
)
def test_the_stored_minutes_are_valid_or_five(stored, minutes):
    assert prefs.animation_pause_min({"animation_pause_min": stored}) == minutes
    assert not math.isnan(prefs.animation_pause_min({"animation_pause_min": stored}))


def test_without_the_preference_it_is_five_minutes():
    assert prefs.animation_pause_min({}) == prefs.DEFAULT_PAUSE_MIN == 5
    assert prefs.PAUSE_CHOICES == (1, 5, 15, 60)


def test_the_setting_lists_the_choices_and_shows_five_by_default(make_window, clock):  # noqa: F811
    win = make_window()
    combo = win.settings.pause_combo
    assert [combo.itemText(i) for i in range(combo.count())] == ["1 min", "5 min", "15 min", "1 hora", "Nunca"]
    assert [combo.itemData(i) for i in range(combo.count())] == [1, 5, 15, 60, 0]
    assert win.settings.pause_label.text() == "Pausar animaciones sin uso tras"
    assert combo.currentData() == 5 and win.idle_pause.minutes == 5
    assert "animation_pause_min" not in win.prefs  # not written until the user picks


@pytest.mark.parametrize(("stored", "shown"), [(15, 15), (0, 0), (1, 1), ("x", 5), (99, 5), (None, 5)])
def test_the_setting_shows_what_is_saved_and_a_wrong_value_shows_five(make_window, clock, stored, shown):  # noqa: F811
    win = make_window({"animation_pause_min": stored})
    assert win.settings.pause_combo.currentData() == shown and win.idle_pause.minutes == shown


def test_a_change_of_the_setting_is_saved_and_applies_at_once(win, clock, fake_time):
    combo = win.settings.pause_combo
    combo.setCurrentIndex(combo.findData(15))
    assert win.prefs["animation_pause_min"] == 15 and win.idle_pause.minutes == 15
    assert win.idle_pause._timer.interval() == 15 * 60 * 1000  # the timer already counts the new time
    go_idle(win, 5)
    assert not win.idle_pause.paused
    combo.setCurrentIndex(combo.findData(1))  # the user picked: that is use, and the count starts from there
    go_idle(win, 1)
    assert win.idle_pause.paused and win.idle_pause._timer.interval() > 0

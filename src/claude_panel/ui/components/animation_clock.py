"""The one clock of every animation of the interface.

A single `QTimer` (precise) ticks while something subscribed to it is animating. With nothing to animate, or with the
window hidden, there is no timer.

**The rate.** Each subscriber has its own cap (`max_hz`, 60 if it says nothing): the orbs working, the typing of an
answer and the shimmer of the activity text 60; an orb at rest 30; what lasts an instant (the entrance of a message, the
smooth scrolling) 120. The rate of a subscriber is the refresh rate of the monitor where the window is divided by the
smallest whole number that does not pass its cap (`animation_hz`): 120 Hz gives 60, 144 gives 48, 165 gives 55, 240
gives 60; a monitor of up to 75 Hz (cap 60) just goes at its own rate (75 / 2 = 37.5 would look worse). Never under
`MIN_HZ`. The clock ticks at the fastest rate anyone asks *right now* and a slower subscriber skips the ticks that are
not its own, so they all fall on the same ticks (one flush of the window per tick at most); when the fast one leaves
(a scroll that ends) the clock goes down again. `CLAUDE_PANEL_FORCE_HZ` pretends the monitor has that rate; the caps
apply on top of it.

**The cadence.** A `QTimer` takes whole milliseconds (60 Hz would be 17 ms = 58.8 Hz): at every tick the clock computes
the next one from a deadline that moves by exactly one period, so the interval alternates (16 and 17 ms) and the mean
rate is the asked one. It creates no object per tick.

What animates takes its state from the *time* of the tick (`advance(now)`, `time.monotonic()`), never from how
many ticks came: the speed is the same at any rate and a late tick does not make anything drift. Nothing in `ui/`
animates with a timer of its own at a fixed rate: the orbs, the typing of an answer, the shimmer of the activity text,
the entrance of the messages and the smooth scrolling all subscribe here.

A subscriber is any object with `advance(now)` (and, if it wants, `max_hz`). If it paints (an orb) it returns how many
device pixels its picture is behind (a float) and the clock repaints it, together with the others that are nearly due,
only when some of them would look different. Anything else returns `None` and does its own work.
"""

import math
import os
import time
import weakref

import shiboken6
from PySide6.QtCore import QCoreApplication, QEasingCurve, QObject, Qt, QTimer

MIN_HZ = 30  # a screen that says 0 (or something odd) still gets a smooth enough interface
MAX_HZ = 1000  # a timer cannot go below 1 ms: the limit of the clock, not a cap of what is animated
DEFAULT_HZ = 60  # the cap of a subscriber that does not say: orbs working, typing, shimmer
REST_HZ = 30  # an orb at rest (only the calm motion): it turns for 36 s a loop, 30 is plenty
BRIEF_HZ = 120  # what lasts an instant (the entrance of a message, the smooth scrolling): worth the fluidity
OWN_RATE_RATIO = 1.25  # a monitor up to this times the cap (75 Hz for 60) goes at its own rate: 75 / 2 would look worse
VISIBLE_PX = 0.8  # a painter that would move less than this many device px is not repainted
NEARLY_DUE = 0.4  # ...but if another one is repainted, the ones this close to it go along: one flush for all
FORCE_HZ = "CLAUDE_PANEL_FORCE_HZ"  # only to measure with a rate the monitor does not have; not for the user


def animation_hz(refresh_rate, cap: float = DEFAULT_HZ) -> float:
    """The rate for a subscriber with that cap on a monitor with that refresh rate: the refresh rate divided by the
    smallest whole number that does not pass the cap (120 -> 60, 144 -> 48, 165 -> 55, 240 -> 60), but a monitor of up
    to `OWN_RATE_RATIO` times the cap just goes at its own rate (75 -> 75). Never under `MIN_HZ`."""
    try:
        monitor = float(refresh_rate)
    except (TypeError, ValueError):
        monitor = 0.0
    if not math.isfinite(monitor):
        monitor = 0.0
    monitor = float(min(MAX_HZ, max(MIN_HZ, round(monitor))))
    try:
        cap = float(cap)
    except (TypeError, ValueError):
        cap = float(DEFAULT_HZ)
    cap = min(MAX_HZ, max(MIN_HZ, cap)) if math.isfinite(cap) else float(DEFAULT_HZ)
    if monitor <= cap * OWN_RATE_RATIO:
        return monitor
    divisor = math.ceil(monitor / cap - 1e-9)
    if monitor / divisor < MIN_HZ:  # the cap is so low that the division would go under the minimum
        divisor = max(1, int(monitor // MIN_HZ))
    return monitor / divisor


def forced_hz() -> float | None:
    try:
        value = float(os.environ.get(FORCE_HZ, ""))
    except ValueError:
        return None
    return value if value > 0 else None


class AnimationClock(QObject):
    def __init__(self):
        super().__init__()
        self._subscribers: list = []
        self._widgets: dict[int, object] = {}  # id(subscriber) -> the widget whose screen sets the rate
        self._periods: dict[int, float] = {}  # id(subscriber) -> seconds between two of its own ticks
        self._due: dict[int, float] = {}  # id(subscriber) -> when its next tick is owed
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._windows = weakref.WeakSet()
        self._screens = weakref.WeakSet()
        self._rate = 0.0  # Hz it ticks at now: the fastest one asked
        self._period = 0.0  # seconds of one tick at that rate
        self._deadline = 0.0  # when the next tick should come (see `_tick`)

    @property
    def running(self) -> bool:
        return self._timer.isActive()

    @property
    def interval(self) -> int:
        """The whole milliseconds of the timer now (they alternate, see `_tick`: the mean is `hz`)."""
        return self._timer.interval()

    @property
    def monitor_hz(self) -> float:
        """The refresh rate of the monitor of the window (or what `CLAUDE_PANEL_FORCE_HZ` pretends), 0 if unknown."""
        forced = forced_hz()
        if forced is not None:
            return forced
        screen = self._screen()
        return float(screen.refreshRate()) if screen is not None else 0.0

    @property
    def hz(self) -> float:
        """The rate it ticks at now: the highest of what the subscribers ask (60 with none)."""
        return self._rate or animation_hz(self.monitor_hz, DEFAULT_HZ)

    def shutdown(self) -> None:
        if shiboken6.isValid(self._timer):
            self._timer.stop()
        self._subscribers.clear()
        self._widgets.clear()
        self._periods.clear()
        self._due.clear()
        self._rate = 0.0

    def has(self, subscriber) -> bool:
        return subscriber in self._subscribers

    def of_window(self, window) -> list:
        return [s for s in self._subscribers if self._belongs(s, window)]

    def _belongs(self, subscriber, window) -> bool:
        widget = self._widgets.get(id(subscriber))
        return widget is not None and shiboken6.isValid(widget) and widget.window() is window

    def add(self, subscriber, widget=None) -> None:
        """`widget`: the one on the screen whose rate it runs at (the subscriber itself if it is a widget). Adding
        again one that is already there only asks the clock to look at its cap again (an orb that starts working)."""
        if subscriber not in self._subscribers:
            self._subscribers.append(subscriber)
            self._due[id(subscriber)] = time.monotonic()  # its first tick is the next one
        if widget is None and isinstance(subscriber, QObject):
            widget = subscriber
        if widget is not None:
            self._widgets[id(subscriber)] = widget
            self._watch(widget)
        self._retune()

    def remove(self, subscriber) -> None:
        if subscriber in self._subscribers:
            self._forget(subscriber)
        self._retune()

    def _forget(self, subscriber) -> None:
        self._subscribers.remove(subscriber)
        for table in (self._widgets, self._periods, self._due):
            table.pop(id(subscriber), None)

    def _alive(self, subscriber) -> bool:
        widget = self._widgets.get(id(subscriber))
        if widget is not None and not shiboken6.isValid(widget):
            return False
        return not (isinstance(subscriber, QObject) and not shiboken6.isValid(subscriber))

    def _screen(self):
        for subscriber in self._subscribers:
            widget = self._widgets.get(id(subscriber))
            if widget is not None and shiboken6.isValid(widget) and hasattr(widget, "screen"):
                return widget.screen()
        return None

    def _watch(self, widget) -> None:
        """If the window goes to another monitor, or the monitor changes its rate, the clock is set again."""
        if not hasattr(widget, "window"):
            return
        handle = widget.window().windowHandle()
        if handle is not None and handle not in self._windows:
            self._windows.add(handle)
            handle.screenChanged.connect(self._screen_changed)
        screen = widget.screen() if hasattr(widget, "screen") else None
        if screen is not None and screen not in self._screens:
            self._screens.add(screen)
            screen.refreshRateChanged.connect(self._retune)

    def _screen_changed(self, screen) -> None:
        if screen is not None and screen not in self._screens:
            self._screens.add(screen)
            screen.refreshRateChanged.connect(self._retune)
        self._retune()

    def _retune(self, *_) -> None:
        """Set the pace of every subscriber and run the timer at the fastest one (or stop it with nobody left)."""
        if not shiboken6.isValid(self._timer):  # the app is closing: Qt took the timer already
            return
        for gone in [s for s in self._subscribers if not self._alive(s)]:
            self._forget(gone)
        if not self._subscribers:
            self._timer.stop()
            self._rate = 0.0
            return
        monitor = self.monitor_hz
        rate = 0.0
        for subscriber in self._subscribers:
            own = animation_hz(monitor, getattr(subscriber, "max_hz", DEFAULT_HZ))
            self._periods[id(subscriber)] = 1.0 / own
            rate = max(rate, own)
        if not self._timer.isActive() or rate != self._rate:  # the same rate does not restart the timer: no drift
            self._rate, self._period = rate, 1.0 / rate
            self._deadline = time.monotonic() + self._period
            self._timer.start(max(1, round(1000 * self._period)))

    def _tick(self) -> None:
        now = time.monotonic()  # what animates takes its state from the time, not from the number of ticks
        # The timer takes whole milliseconds: the next tick is set from a deadline that moves by exactly one period,
        # so the interval alternates (16 and 17 ms for 60 Hz) and the mean is the rate asked. Late by more than a
        # whole period (the machine stalled): start again from now instead of making up the lost ticks in a burst.
        self._deadline += self._period
        if self._deadline <= now:
            self._deadline = now + self._period
        wait = max(1, round(1000 * (self._deadline - now)))
        if wait != self._timer.interval():
            self._timer.setInterval(wait)
        tolerance = self._period / 2  # a tick that comes this early still is the one owed
        painters = []
        lost = False
        for subscriber in tuple(self._subscribers):
            if not self._alive(subscriber):
                lost = True
                continue
            key = id(subscriber)
            due = self._due.get(key, now)
            if now < due - tolerance:  # slower than the clock: this tick is not its own
                continue
            period = self._periods.get(key, self._period)
            self._due[key] = due + period if due + period > now - tolerance else now + period
            behind = subscriber.advance(now)
            if behind is not None:
                painters.append((subscriber, behind))
        if painters and max(behind for _, behind in painters) >= VISIBLE_PX:
            for subscriber, behind in painters:
                if behind >= VISIBLE_PX * NEARLY_DUE:
                    subscriber.paint()
        if lost:
            self._retune()


_clock: AnimationClock | None = None


def animation_clock() -> AnimationClock:
    global _clock
    if _clock is None:
        _clock = AnimationClock()
        app = QCoreApplication.instance()
        if app is not None:  # the clock does not outlive the application: it stops and lets go of what it drives
            app.aboutToQuit.connect(_clock.shutdown)
    return _clock


class Tween:
    """A value that goes from 0 to 1 in `duration_s` on the clock: `on_update(progress)` at every tick (eased with
    `easing`), then `on_finished()`. The progress comes from the time since `start()`, not from the ticks."""

    def __init__(
        self, widget, duration_s: float, on_update, on_finished=None, easing=QEasingCurve.OutCubic, max_hz=DEFAULT_HZ
    ):
        self.max_hz = max_hz  # what lasts an instant asks for more (`BRIEF_HZ`) and the clock goes down when it ends
        self._widget, self._duration = widget, max(duration_s, 1e-3)
        self._on_update, self._on_finished = on_update, on_finished
        self._curve = QEasingCurve(easing)
        self._started = 0.0

    @property
    def running(self) -> bool:
        return animation_clock().has(self)

    def start(self) -> None:
        self._started = time.monotonic()
        self._on_update(0.0)
        animation_clock().add(self, self._widget)

    def stop(self) -> None:
        animation_clock().remove(self)

    def advance(self, now: float) -> None:
        try:
            progress = min(1.0, max(0.0, (now - self._started) / self._duration))
            if not self._widget.isVisible():  # nobody sees it: it ends at once and the clock is free to stop
                progress = 1.0
            self._on_update(self._curve.valueForProgress(progress))
            if progress >= 1.0:
                self.stop()
                if self._on_finished is not None:
                    self._on_finished()
        except RuntimeError:  # the widget it moved is gone
            self.stop()

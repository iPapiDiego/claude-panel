"""The one clock of every animation of the interface.

A single `QTimer` (precise) ticks at the refresh rate of the monitor where the window is (`QScreen.refreshRate()`, at
least 30 Hz, whatever the monitor gives: 60, 120, 144, 240…) and only while something subscribed to it is animating.
With nothing to animate, or with the window hidden, there is no timer.

What animates takes its state from the *time* of the tick (`advance(now)`, `time.monotonic()`), never from how
many ticks came: the speed is the same at 60 or at 240 Hz and a late tick does not make anything drift. Nothing in `ui/`
animates with a timer of its own at a fixed rate: the orbs, the typing of an answer, the shimmer of the activity text,
the entrance of the messages and the smooth scrolling all subscribe here.

A subscriber is any object with `advance(now)`. If it paints (an orb) it returns how many device pixels its picture is
behind (a float) and the clock repaints it, together with the others that are nearly due, only when some of them would
look different: one flush of the window per tick at most. Anything else returns `None` and does its own work.
"""

import math
import os
import time
import weakref

import shiboken6
from PySide6.QtCore import QCoreApplication, QEasingCurve, QObject, Qt, QTimer

MIN_HZ = 30  # a screen that says 0 (or something odd) still gets a smooth enough interface
MAX_HZ = 1000  # a timer cannot go below 1 ms: this is not a cap of the screens, it is the limit of the clock
VISIBLE_PX = 0.8  # a painter that would move less than this many device px is not repainted
NEARLY_DUE = 0.4  # ...but if another one is repainted, the ones this close to it go along: one flush for all
FORCE_HZ = "CLAUDE_PANEL_FORCE_HZ"  # only to measure with a rate the monitor does not have; not for the user


def animation_hz(refresh_rate) -> int:
    """The rate of the clock for a screen: its refresh rate, `MIN_HZ` or more."""
    try:
        rate = float(refresh_rate)
    except (TypeError, ValueError):
        rate = 0.0
    if not math.isfinite(rate):
        rate = 0.0
    return int(min(MAX_HZ, max(MIN_HZ, round(rate))))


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
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._windows = weakref.WeakSet()
        self._screens = weakref.WeakSet()

    @property
    def running(self) -> bool:
        return self._timer.isActive()

    @property
    def interval(self) -> int:
        return self._timer.interval()

    @property
    def hz(self) -> int:
        """The rate it runs at now: the one the screen of the window asks for."""
        forced = forced_hz()
        if forced is not None:
            return animation_hz(forced)
        screen = self._screen()
        return animation_hz(screen.refreshRate() if screen is not None else 0.0)

    def shutdown(self) -> None:
        if shiboken6.isValid(self._timer):
            self._timer.stop()
        self._subscribers.clear()
        self._widgets.clear()

    def has(self, subscriber) -> bool:
        return subscriber in self._subscribers

    def of_window(self, window) -> list:
        return [s for s in self._subscribers if self._belongs(s, window)]

    def _belongs(self, subscriber, window) -> bool:
        widget = self._widgets.get(id(subscriber))
        return widget is not None and shiboken6.isValid(widget) and widget.window() is window

    def add(self, subscriber, widget=None) -> None:
        """`widget`: the one on the screen whose rate it runs at (the subscriber itself if it is a widget)."""
        if subscriber not in self._subscribers:
            self._subscribers.append(subscriber)
        if widget is None and isinstance(subscriber, QObject):
            widget = subscriber
        if widget is not None:
            self._widgets[id(subscriber)] = widget
            self._watch(widget)
        self._retune()

    def remove(self, subscriber) -> None:
        if subscriber in self._subscribers:
            self._subscribers.remove(subscriber)
            self._widgets.pop(id(subscriber), None)
        self._retune()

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
        if not shiboken6.isValid(self._timer):  # the app is closing: Qt took the timer already
            return
        for gone in [s for s in self._subscribers if not self._alive(s)]:
            self._subscribers.remove(gone)
            self._widgets.pop(id(gone), None)
        if not self._subscribers:
            self._timer.stop()
            return
        interval = max(1, round(1000 / self.hz))
        if not self._timer.isActive() or self._timer.interval() != interval:
            self._timer.start(interval)

    def _tick(self) -> None:
        now = time.monotonic()  # what animates takes its state from the time, not from the number of ticks
        painters = []
        lost = False
        for subscriber in tuple(self._subscribers):
            if not self._alive(subscriber):
                lost = True
                continue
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

    def __init__(self, widget, duration_s: float, on_update, on_finished=None, easing=QEasingCurve.OutCubic):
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

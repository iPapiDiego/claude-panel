"""The pause of the animations by inactivity: after a while without use the orbs at rest slow down and stop.

It is one single-shot timer that lives as long as the window: it is never restarted by the mouse. What the user does
only stamps the time of the last interaction (`note`); when the timer goes off it looks at the stamp and, if there is
time missing, it sets itself for what is missing; if not, the orbs stop (`apply(True)`). Any interaction, something
from the agent, a turn starting or the window being shown starts them again at once (`apply(False)`).

What counts as use (an event filter on the application, in Python, only while the window is shown): the mouse moving
(*to a new place*: a mouse that rests on the window does not count, nor the moves Qt makes up when something changes
under it), entering the window, a click, the wheel, a key, a drag, a touch or a pen, and the window or the app being
activated. It costs one Python call per event of the application: +0.25 us each (0.5 us a mouse move), measured; with
350 to 700 events a second while something animates that is under 0.02 % of a core (docs/decisiones.md).

While the agent works (`busy`, also waiting for a permission) it never pauses: the count starts when the turn ends.
Whatever stops the orbs at rest from moving (the setting «Animar el icono en reposo», «Reducir movimiento», the
window hidden, «Nunca») leaves the pause with nothing to do: no timer and no filter.
"""

import time

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication

from claude_panel.core.prefs import DEFAULT_PAUSE_MIN

_KIND = QEvent.Type
USE_EVENTS = frozenset(
    {
        _KIND.MouseButtonPress,
        _KIND.MouseButtonRelease,
        _KIND.MouseButtonDblClick,
        _KIND.Wheel,
        _KIND.KeyPress,
        _KIND.InputMethod,
        _KIND.TabletPress,
        _KIND.TouchBegin,
        _KIND.DragEnter,
        _KIND.DragMove,
        _KIND.Drop,
        _KIND.WindowActivate,
        _KIND.ApplicationActivate,
    }
)
MIN_REARM_MS = 50  # a rest shorter than this is not worth a timer: it is over


class IdlePause(QObject):
    """`IdlePause(window, apply, busy)`: `apply(paused)` stops or starts the orbs at rest; `busy()` says it works."""

    def __init__(self, window, apply, busy):
        super().__init__(window)
        self._window, self._apply, self._busy = window, apply, busy
        self._minutes = DEFAULT_PAUSE_MIN
        self._calm = True  # the orbs at rest are allowed to move (the setting and «Reducir movimiento»)
        self._last = time.monotonic()  # the last interaction
        self._mouse: tuple[float, float] | None = None  # where the mouse was seen last
        self._paused = False
        self._filtering = False
        self._on = False  # whatever is needed for the pause to do something is there
        self._timer = QTimer(self)  # the only one: created with the window, single shot
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._check)

    # ------------------------------------------------------------ state
    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def minutes(self) -> int:
        return self._minutes

    @property
    def armed(self) -> bool:
        """Its timer is set (it is not while paused, with the window hidden or when it has nothing to do)."""
        return self._timer.isActive()

    @property
    def filtering(self) -> bool:
        return self._filtering

    @property
    def idle_s(self) -> float:
        return time.monotonic() - self._last

    def configure(self, minutes: int | None = None, calm: bool | None = None) -> None:
        """A setting changed (the time, «Animar el icono en reposo», «Reducir movimiento»)."""
        if minutes is not None:
            self._minutes = max(0, int(minutes))
        if calm is not None:
            self._calm = bool(calm)
        self._refresh()

    def _refresh(self) -> None:
        self._on = self._calm and self._minutes > 0 and self._window.isVisible()
        self._timer.stop()
        if not self._on:
            self._unfilter()
            self._wake()  # nothing to pause: whatever was stopped runs
            return
        self._filter()
        self._last = time.monotonic()  # changing the setting is use
        self._wake()
        self._arm()

    # ------------------------------------------------------------ what the window tells
    def shown(self) -> None:
        self._refresh()

    def hidden(self) -> None:
        self._timer.stop()
        self._unfilter()
        self._on = False

    def turn(self, busy: bool) -> None:
        """A turn starts (the orbs run: they are working) or ends (the count of the rest starts now)."""
        self.note()
        if busy:
            self._timer.stop()  # nothing to count while it works
        elif self._on and not self._timer.isActive():
            self._arm()

    def note(self) -> None:
        """Something happened that is use of the app: the interface, the agent. Cheap: one stamp."""
        self._last = time.monotonic()
        if self._paused:
            self._wake()
            if self._on and not self._timer.isActive():
                self._arm()

    # ------------------------------------------------------------ the timer
    def _limit_s(self) -> float:
        return self._minutes * 60.0

    def _arm(self) -> None:
        if not self._on or self._busy():
            return  # at the end of the turn (`turn(False)`) the count starts
        remaining = self._limit_s() - (time.monotonic() - self._last)
        self._timer.start(max(MIN_REARM_MS, int(remaining * 1000)))

    def _check(self) -> None:
        if not self._on or self._busy():
            return
        remaining = self._limit_s() - (time.monotonic() - self._last)
        if remaining * 1000 > MIN_REARM_MS:  # there was use meanwhile: set it for what is missing
            self._timer.start(int(remaining * 1000))
            return
        self._timer.stop()
        self._paused = True
        self._apply(True)

    def _wake(self) -> None:
        if self._paused:
            self._paused = False
            self._apply(False)

    # ------------------------------------------------------------ the filter
    def _filter(self) -> None:
        app = QApplication.instance()
        if app is not None and not self._filtering:
            app.installEventFilter(self)
            self._filtering = True

    def _unfilter(self) -> None:
        app = QApplication.instance()
        if app is not None and self._filtering:
            app.removeEventFilter(self)
        self._filtering = False

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in USE_EVENTS:
            self.note()
        elif kind == _KIND.MouseMove:
            point = event.globalPosition()
            place = (point.x(), point.y())
            if place != self._mouse:  # a mouse that rests, or one that Qt moves in its mind, is not use
                self._mouse = place
                self.note()
        elif kind == _KIND.Enter and obj is self._window:
            self.note()
        return False

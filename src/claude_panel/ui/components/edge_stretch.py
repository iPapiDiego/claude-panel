"""Stretching the window by its edges on macOS, where the app does it itself: one new size per frame.

The mouse moves more often than the screen paints, and every new size lays the chat out again. So the mouse only leaves
its last point here; the common clock (ui/components/animation_clock.py) applies it at its next tick, and the end of
the drag applies it at once. It is on the clock only while an edge is held.
"""

from collections.abc import Callable

from PySide6.QtCore import QPoint

from claude_panel.ui.components.animation_clock import BRIEF_HZ, animation_clock


class EdgeStretch:
    max_hz = BRIEF_HZ  # it follows the hand: worth the fluidity, and it lasts as long as the drag

    def __init__(self, window, apply: Callable[[QPoint], None]):
        self._window, self._apply = window, apply
        self._point: QPoint | None = None  # the last one the mouse left
        self._applied: QPoint | None = None  # the one the window has the size of

    def start(self, pressed: QPoint) -> None:
        self._point = self._applied = pressed
        animation_clock().add(self, self._window)

    def move(self, point: QPoint) -> None:
        self._point = point

    def advance(self, now: float) -> None:
        if self._point != self._applied:
            self._applied = self._point
            self._apply(self._point)

    def stop(self, apply: bool = True) -> None:
        """Off the clock. `apply`: size the window to the last point first."""
        if apply:
            self.advance(0.0)
        animation_clock().remove(self)

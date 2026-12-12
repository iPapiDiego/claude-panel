"""Animated mouse-wheel scrolling for any scroll area (touchpads keep their native scrolling)."""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QAbstractScrollArea

from claude_panel.core import scrolling
from claude_panel.ui.components.animation_clock import BRIEF_HZ, Tween


class SmoothScroll(QObject):
    def __init__(self, area: QAbstractScrollArea):
        super().__init__(area)
        self._area = area
        self._bar = area.verticalScrollBar()
        self._target: int | None = None
        self._tween: Tween | None = None  # on the common clock of the interface, not on a timer of its own
        area.viewport().installEventFilter(self)

    @property
    def running(self) -> bool:
        return self._tween is not None and self._tween.running

    def eventFilter(self, obj, e):
        if e.type() != QEvent.Wheel:
            return False
        if not e.pixelDelta().isNull() or e.angleDelta().y() == 0:
            return False  # touchpad (already smooth) or horizontal: default handling
        base = self._target if self.running and self._target is not None else self._bar.value()
        self._target = scrolling.wheel_target(base, e.angleDelta().y(), self._bar.minimum(), self._bar.maximum())
        if self._tween is not None:
            self._tween.stop()
        start, target = self._bar.value(), self._target
        self._tween = Tween(
            self._area,
            scrolling.DURATION_MS / 1000,
            lambda progress: self._bar.setValue(round(start + (target - start) * progress)),
            self._done,
            max_hz=BRIEF_HZ,  # a scroll lasts a quarter of a second: worth the fluidity, and the clock goes down after
        )
        self._tween.start()
        return True

    def _done(self) -> None:
        self._target = None

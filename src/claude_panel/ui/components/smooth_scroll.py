"""Animated mouse-wheel scrolling for any scroll area (touchpads keep their native scrolling)."""

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QVariantAnimation
from PySide6.QtWidgets import QAbstractScrollArea

from claude_panel.core import scrolling


class SmoothScroll(QObject):
    def __init__(self, area: QAbstractScrollArea):
        super().__init__(area)
        self._bar = area.verticalScrollBar()
        self._target: int | None = None
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(scrolling.DURATION_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(lambda v: self._bar.setValue(round(v)))
        self._anim.finished.connect(self._done)
        area.viewport().installEventFilter(self)

    def eventFilter(self, obj, e):
        if e.type() != QEvent.Wheel:
            return False
        if not e.pixelDelta().isNull() or e.angleDelta().y() == 0:
            return False  # touchpad (already smooth) or horizontal: default handling
        running = self._anim.state() == QVariantAnimation.Running and self._target is not None
        base = self._target if running else self._bar.value()
        self._target = scrolling.wheel_target(base, e.angleDelta().y(), self._bar.minimum(), self._bar.maximum())
        self._anim.stop()
        self._anim.setStartValue(self._bar.value())
        self._anim.setEndValue(self._target)
        self._anim.start()
        return True

    def _done(self) -> None:
        self._target = None

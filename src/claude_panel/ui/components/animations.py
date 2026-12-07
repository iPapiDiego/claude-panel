"""Small entrance animations for chat items."""

from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, QVariantAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

FADE_MS = 260
SLIDE_PX = 14


def fade_in(widget: QWidget, duration: int = FADE_MS, slide: int = SLIDE_PX) -> None:
    """Fade the widget in while it slides up a few pixels. The effect is removed at the end
    (an opacity effect left on would make every repaint slower)."""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    group = QParallelAnimationGroup(widget)
    fade = QPropertyAnimation(effect, b"opacity", group)
    fade.setDuration(duration)
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    fade.setEasingCurve(QEasingCurve.OutCubic)
    group.addAnimation(fade)

    lay = widget.layout()
    if lay is not None and slide:
        m = lay.contentsMargins()
        move = QVariantAnimation(group)
        move.setDuration(duration)
        move.setStartValue(slide)
        move.setEndValue(0)
        move.setEasingCurve(QEasingCurve.OutCubic)
        move.valueChanged.connect(lambda v: lay.setContentsMargins(m.left(), m.top() + v, m.right(), m.bottom()))
        group.addAnimation(move)

    group.finished.connect(lambda: widget.setGraphicsEffect(None))
    group.start(QParallelAnimationGroup.DeleteWhenStopped)

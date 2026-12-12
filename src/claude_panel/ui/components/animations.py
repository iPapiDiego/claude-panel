"""Small entrance animations for chat items, on the common clock of the interface (animation_clock.py)."""

from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from claude_panel.ui.components.animation_clock import BRIEF_HZ, Tween

FADE_MS = 260
SLIDE_PX = 14


def fade_in(widget: QWidget, duration: int = FADE_MS, slide: int = SLIDE_PX) -> Tween:
    """Fade the widget in while it slides up a few pixels. The effect is removed at the end
    (an opacity effect left on would make every repaint slower)."""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    lay = widget.layout()
    margins = lay.contentsMargins() if lay is not None else None

    def update(progress: float) -> None:
        effect.setOpacity(progress)
        if lay is not None and slide:
            lay.setContentsMargins(
                margins.left(), margins.top() + round(slide * (1 - progress)), margins.right(), margins.bottom()
            )

    tween = Tween(widget, duration / 1000, update, lambda: widget.setGraphicsEffect(None), max_hz=BRIEF_HZ)
    tween.start()
    return tween

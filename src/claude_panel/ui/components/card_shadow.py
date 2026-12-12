"""The shadow around the card of the window, drawn once per size.

A QGraphicsDropShadowEffect on the card renders the whole card and blurs the shadow again at every repaint of anything
inside it: an orb at 6 fps cost ~13 % of a core. Here the shadow is a picture the window only paints.

It is made with a `QPainter` alone (a ramp of rounded rectangles that add their opacity), without any Qt object: the
first version made a `QGraphicsScene` with a `QGraphicsDropShadowEffect` from inside `paintEvent`, and making Qt objects
from Python inside an event handler crashed natively now and then (see `ui/helpers.py:_markdown_document`).
"""

import functools
from statistics import NormalDist

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from claude_panel.theme import palette

SIGMA = 3.0  # px of blur of the edge of the shadow (what the effect with a radius of 24 gave)
OFFSET_Y = 3
STEPS = 30  # rectangles of the ramp
STRENGTH = 150  # opacity (0-255) of the shadow under the card
_QUANTILES = [NormalDist().inv_cdf(1 - (i + 0.5) / STEPS) * SIGMA for i in range(STEPS)]  # how far each one reaches


@functools.lru_cache(maxsize=4)
def _render(width: int, height: int, ratio: float) -> QPixmap:
    margin = palette.SHADOW
    image = QImage(round(width * ratio), round(height * ratio), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.scale(ratio, ratio)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    card = QRectF(margin, margin, width - 2 * margin, height - 2 * margin)
    # Each rectangle reaches as far as one slice of a Gaussian edge and adds a bit of black: where more of them cover,
    # it is darker, so the opacity falls off outside the edge as a blurred edge does.
    painter.setCompositionMode(QPainter.CompositionMode_Plus)
    painter.setBrush(QColor(0, 0, 0))
    painter.setOpacity(STRENGTH / STEPS / 255)
    for grow in _QUANTILES:
        rect = card.translated(0, OFFSET_Y).adjusted(-grow, -grow, grow, grow)
        painter.drawRoundedRect(rect, palette.RADIUS + grow, palette.RADIUS + grow)
    painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
    painter.setOpacity(1.0)
    painter.setBrush(QColor(palette.BG))
    painter.drawRoundedRect(card, palette.RADIUS, palette.RADIUS)
    painter.end()
    picture = QPixmap.fromImage(image)
    picture.setDevicePixelRatio(ratio)
    return picture


def shadow(size: QSize, ratio: float = 1.0) -> QPixmap:
    """The picture (card body and shadow, transparent elsewhere) for a window of `size`."""
    return _render(size.width(), size.height(), round(ratio, 2))

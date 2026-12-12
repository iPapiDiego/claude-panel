"""The shadow around the card of the window: a small picture drawn once, stretched in 9 pieces to any size.

A QGraphicsDropShadowEffect on the card renders the whole card and blurs the shadow again at every repaint of anything
inside it: an orb at 6 fps cost ~13 % of a core. A picture of the size of the window cost ~20 ms for every new size,
which showed while stretching it. So the picture is only the four corners and a short stretch of each edge: the window
of any size is the corners as they are, the edges stretched along their own axis and the middle filled with
`palette.BG`. It looks the same, to the pixel.

It is made with a `QPainter` alone (a ramp of rounded rectangles that add their opacity), without any Qt object: the
first version made a `QGraphicsScene` with a `QGraphicsDropShadowEffect` from inside `paintEvent`, and making Qt objects
from Python inside an event handler crashed natively now and then (see `ui/helpers.py:_markdown_document`).
"""

import functools
import math
from statistics import NormalDist

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from claude_panel.theme import palette

SIGMA = 3.0  # px of blur of the edge of the shadow (what the effect with a radius of 24 gave)
OFFSET_Y = 3
STEPS = 30  # rectangles of the ramp
STRENGTH = 150  # opacity (0-255) of the shadow under the card
_QUANTILES = [NormalDist().inv_cdf(1 - (i + 0.5) / STEPS) * SIGMA for i in range(STEPS)]  # how far each one reaches
# px from each side of the window where something still changes along the edge: past them the edges are straight
CORNER = palette.SHADOW + palette.RADIUS + OFFSET_Y + 3
_BASE = 2 * CORNER + 2  # the side of the small picture: two corners and the stretch between them
_BODY = QColor(palette.BG)
# px from the sides of the window to where the card is one colour: inside its edge, and past its rounded corners
_EDGE = palette.SHADOW + 2
_ROUND = palette.SHADOW + palette.RADIUS


@functools.lru_cache(maxsize=32)  # one per ratio; a fractional one needs one per way a size falls on its pixels
def _tiles(width: int, height: int, ratio: float) -> QPixmap:
    """The whole card and shadow for a window of `width` x `height` (a small one, see `_tile_size`)."""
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
    return QPixmap.fromImage(image)  # in device pixels: `paint` places it pixel by pixel


def _side(length: int, ratio: float) -> int:
    """The side of the small picture for a window side of `length`. With a fractional ratio it keeps what is left over
    of the length, so that the far edge falls on the pixels the same way; a window shorter than two corners is drawn
    whole."""
    if length < _BASE:
        return length
    period = next((n for n in range(1, 100) if abs(n * ratio - round(n * ratio)) < 1e-9), 100)  # 1, 2 -> 1; 1.25 -> 4
    return _BASE + (length - _BASE) % period


def _tile_size(size: QSize, ratio: float) -> tuple[int, int]:
    return _side(size.width(), ratio), _side(size.height(), ratio)


def _spans(length: int, side: int, ratio: float) -> list[tuple[int, int, int, int]]:
    """Along one axis, in device pixels: (start in the small picture, its length, start in the window, its length)."""
    whole = round(side * ratio)
    if side == length:
        return [(0, whole, 0, whole)]
    near, far = math.ceil(CORNER * ratio), math.floor((side - CORNER) * ratio)
    shift = round((length - side) * ratio)
    return [
        (0, near, 0, near),
        (near, far - near, near, far + shift - near),  # the straight stretch: all its lines are the same
        (far, whole - far, far + shift, whole - far),
    ]


def paint(painter: QPainter, size: QSize, ratio: float = 1.0, exposed: QRect | None = None) -> None:
    """Paint the card body and its shadow (transparent elsewhere) for a window of `size`, only the pieces that touch
    `exposed` (logical px; all of them if None). `ratio`: device pixels per px of what is painted on."""
    if exposed is not None:  # what an orb asks at every frame: inside the card there is nothing but its colour
        w, h = size.width(), size.height()
        for across, down in ((_ROUND, _EDGE), (_EDGE, _ROUND)):
            if QRect(across, down, w - 2 * across, h - 2 * down).contains(exposed):
                painter.fillRect(exposed.adjusted(-1, -1, 1, 1), _BODY)  # a px over: fractional ratios round
                return
    ratio = round(ratio, 2)
    width, height = _tile_size(size, ratio)
    picture = _tiles(width, height, ratio)
    columns = _spans(size.width(), width, ratio)
    rows = _spans(size.height(), height, ratio)
    wanted = None
    if exposed is not None:
        left, top = math.floor(exposed.x() * ratio), math.floor(exposed.y() * ratio)
        right = math.ceil((exposed.x() + exposed.width()) * ratio)
        bottom = math.ceil((exposed.y() + exposed.height()) * ratio)
        wanted = QRect(left, top, right - left, bottom - top)
    painter.save()
    painter.scale(1 / ratio, 1 / ratio)  # from here on, device pixels
    for row, (source_y, source_height, y, tall) in enumerate(rows):
        for column, (source_x, source_width, x, wide) in enumerate(columns):
            target = QRect(x, y, wide, tall)
            if wanted is not None and not target.intersects(wanted):
                continue
            if row == column == 1 and len(rows) == len(columns) == 3:  # the middle of the card: one colour
                painter.fillRect(target if wanted is None else target & wanted, _BODY)
            else:
                painter.drawPixmap(target, picture, QRect(source_x, source_y, source_width, source_height))
    painter.restore()

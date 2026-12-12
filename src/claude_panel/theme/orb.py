"""The orb of Estrela, drawn with QPainter (the animated twin of `assets/estrela-icon.svg`, without the dark plate).

Nothing here needs QtWidgets. `paint_orb(painter, rect, phase)` draws one frame: `phase` is the position inside one
loop (0 to 1, it wraps) and `phase = 0` is the still picture of the icon. In one loop the magenta cloud turns 3 times,
the cyan one turns 2 times the other way and the blue one turns once; the core breathes 8 times and the halo glows 6
times, so the last frame joins the first one. `LOOP_S` is how long a loop lasts in the app. `simplified=True` is the
version for 18 to 24 px (the menu bar and the tray, always still, and the small orbs of the window): a disc of colour
that fills the square, no halo, a soft white glow in the middle.

`paint_orb` draws a frame from scratch with gradients: right for a still picture. The orbs that move in the window do
not do that at every frame (a gradient per frame at 120 Hz is expensive): `orb_layers` draws each layer ONCE per size
and pixel ratio (halo, the three clouds, the core, as pixmaps) and `paint_layers` only composes them with a rotation, a
scale and an opacity, which is what a frame needs.
"""

import functools
import math
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPixmap, QRadialGradient

from claude_panel.theme import palette

LOOP_S = 24.0  # seconds of one loop at normal speed (the reference orb: clouds of 8, 12 and 24 s, core of 3 s)
REST_PHASE = 0.0  # the still orb: what the icon of the app shows

_SPAN = 780.0  # the part of the 1024 box that has light: the halo reaches 380 from the middle
_SIMPLE_RADIUS = 300.0  # the simplified orb is a disc of this radius (box units) that takes 90 % of the square
_SIMPLE_FILL = 0.9
_CLOUDS = (  # (colour, centre x, centre y, rx, ry, tilt in degrees, turns per loop)
    (palette.ORB_MAGENTA, 440, 460, 250, 200, -25, 3),
    (palette.ORB_CYAN, 590, 560, 250, 190, 30, -2),
    (palette.ORB_BLUE, 480, 610, 220, 170, 0, 1),
)


def _color(name: str, alpha: float) -> QColor:
    color = QColor(name)
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


def _gradient(stops: tuple[tuple[float, str, float], ...]) -> QRadialGradient:
    """A radial gradient over the unit circle (the painter is scaled to the shape that gets it)."""
    gradient = QRadialGradient(QPointF(0, 0), 1.0)
    for offset, name, alpha in stops:
        gradient.setColorAt(offset, _color(name, alpha))
    return gradient


def _cloud(color: str) -> QRadialGradient:
    return _gradient(((0.0, color, 0.95), (0.55, color, 0.55), (1.0, color, 0.0)))


def _blob(painter: QPainter, gradient: QRadialGradient, x: float, y: float, rx: float, ry: float, tilt: float) -> None:
    painter.save()
    painter.translate(x, y)
    painter.rotate(tilt)
    painter.scale(rx, ry)
    painter.setBrush(QBrush(gradient))
    painter.drawEllipse(QPointF(0, 0), 1.0, 1.0)
    painter.restore()


def paint_orb(painter: QPainter, rect: QRectF, phase: float = REST_PHASE, simplified: bool = False) -> None:
    """One frame of the orb inside `rect` (it takes the largest square in the middle). `phase`: 0 to 1, wraps."""
    side = min(rect.width(), rect.height())
    if side <= 0:
        return
    phase %= 1.0
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.translate(rect.center())
    scale = _SIMPLE_FILL * side / (2 * _SIMPLE_RADIUS) if simplified else side / _SPAN
    painter.scale(scale, scale)
    painter.translate(-512, -512)  # from here on, the 1024 box of the SVG
    breathe = 1 + 0.07 * math.sin(2 * math.pi * 8 * phase)  # 0.93 to 1.07 around the still size
    if simplified:
        _paint_simplified(painter, phase, breathe)
    else:
        _paint_full(painter, phase, breathe)
    painter.restore()


def _turning_clouds(painter: QPainter, phase: float, gradient_of) -> None:
    for color, x, y, rx, ry, tilt, turns in _CLOUDS:
        painter.save()
        painter.translate(512, 512)  # each cloud turns around the middle of the orb
        painter.rotate(360 * turns * phase)
        painter.translate(-512, -512)
        _blob(painter, gradient_of(color), x, y, rx, ry, tilt)
        painter.restore()


def _paint_full(painter: QPainter, phase: float, breathe: float) -> None:
    glow = 0.775 + 0.225 * math.cos(2 * math.pi * 6 * phase)  # 1 at rest, down to 0.55
    _blob(painter, _gradient(((0.0, palette.ACCENT, 0.55 * glow), (1.0, palette.ACCENT, 0.0))), 512, 512, 380, 380, 0)
    _turning_clouds(painter, phase, _cloud)
    core = _gradient(
        (
            (0.0, "#ffffff", 1.0),
            (0.3, palette.ORB_ICE, 1.0),
            (0.7, palette.ORB_VIOLET, 0.7),
            (1.0, palette.ORB_VIOLET, 0.0),
        )
    )
    _blob(painter, core, 512, 512, 210 * breathe, 210 * breathe, 0)


def _solid_cloud(color: str) -> QRadialGradient:
    return _gradient(((0.0, color, 1.0), (0.75, color, 1.0), (1.0, color, 0.0)))


def _paint_simplified(painter: QPainter, phase: float, breathe: float) -> None:
    """For 18 to 24 px: no halo; a disc of colour that fills the square, with a soft glow in the middle, like the big
    orb but compact: white in the centre that melts into violet and into the clouds."""
    disc = QPainterPath()
    disc.addEllipse(QPointF(512, 512), _SIMPLE_RADIUS, _SIMPLE_RADIUS)
    painter.save()
    painter.setClipPath(disc)
    painter.setBrush(QColor(palette.ACCENT))  # no hole of transparency between the clouds
    painter.drawEllipse(QPointF(512, 512), _SIMPLE_RADIUS, _SIMPLE_RADIUS)
    _turning_clouds(painter, phase, _solid_cloud)
    glow = _gradient(
        (
            (0.0, "#ffffff", 1.0),
            (0.3, palette.ORB_ICE, 1.0),
            (0.65, palette.ORB_VIOLET, 0.75),
            (1.0, palette.ORB_VIOLET, 0.0),
        )
    )
    _blob(painter, glow, 512, 512, 230 * breathe, 230 * breathe, 0)
    painter.restore()


def render(size: int, phase: float = REST_PHASE, simplified: bool = False, ratio: int = 2) -> QPixmap:
    """The orb as a transparent square pixmap of `size` logical px (`size * ratio` device pixels)."""
    px = QPixmap(size * ratio, size * ratio)
    px.fill(Qt.transparent)
    painter = QPainter(px)
    paint_orb(painter, QRectF(0, 0, size * ratio, size * ratio), phase, simplified)
    painter.end()
    px.setDevicePixelRatio(ratio)
    return px


@functools.lru_cache(maxsize=8)
def tray_rest(size: int = 22) -> QIcon:
    """The orb of the tray and the menu bar: ONE still frame (simplified, in colour, never a template). Never moves."""
    return QIcon(render(size, REST_PHASE, simplified=True))


# ------------------------------------------------------------ layers: what the orbs that move are made of
class Layers(NamedTuple):
    """The pixmaps of an orb of `side` logical px, all of them the size of the orb and centred on its middle."""

    side: int
    simplified: bool
    halo: QPixmap | None  # full orb only: the violet glow (its opacity breathes)
    base: QPixmap | None  # simplified only: the disc of accent colour under the clouds
    clouds: tuple[QPixmap, ...]  # one per `_CLOUDS`, at rest; each turns around the middle
    core: QPixmap  # the white heart (scaled to breathe)


def _layer(pixels: int, ratio: float, draw, simplified: bool) -> QPixmap:
    """A transparent square of `pixels` device px where `draw(painter)` paints in the 1024 box of the SVG."""
    px = QPixmap(pixels, pixels)
    px.fill(Qt.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.translate(pixels / 2, pixels / 2)
    scale = _SIMPLE_FILL * pixels / (2 * _SIMPLE_RADIUS) if simplified else pixels / _SPAN
    painter.scale(scale, scale)
    painter.translate(-512, -512)
    draw(painter)
    painter.end()
    px.setDevicePixelRatio(ratio)
    return px


def _in_the_disc(painter: QPainter) -> None:
    disc = QPainterPath()
    disc.addEllipse(QPointF(512, 512), _SIMPLE_RADIUS, _SIMPLE_RADIUS)
    painter.setClipPath(disc)


@functools.lru_cache(maxsize=16)
def orb_layers(side: int, ratio: float = 1.0, simplified: bool = False, detail: float = 1.0) -> Layers:
    """The layers of an orb of `side` logical px, drawn once and kept. `ratio`: device pixels per logical px of the
    screen. `detail` (0 to 1): the share of those pixels the layers have; the clouds are soft, so a big orb can have
    fewer and be scaled up when composed, which makes every frame cheaper."""
    layer_ratio = max(0.5, ratio * min(1.0, detail))
    pixels = max(2, round(side * layer_ratio))
    layer_ratio = pixels / side  # exact: the pixmap covers the logical side
    halo = base = None
    if simplified:
        base = _layer(
            pixels,
            layer_ratio,
            lambda p: (
                p.setBrush(QColor(palette.ACCENT)),
                p.drawEllipse(QPointF(512, 512), _SIMPLE_RADIUS, _SIMPLE_RADIUS),
            ),
            True,
        )

        def cloud_of(spec):
            color, x, y, rx, ry, tilt, _ = spec

            def draw(p: QPainter) -> None:
                _in_the_disc(p)  # the disc is round: clipped here, it stays clipped while the layer turns
                _blob(p, _solid_cloud(color), x, y, rx, ry, tilt)

            return _layer(pixels, layer_ratio, draw, True)

        glow_stops = (
            (0.0, "#ffffff", 1.0),
            (0.3, palette.ORB_ICE, 1.0),
            (0.65, palette.ORB_VIOLET, 0.75),
            (1.0, palette.ORB_VIOLET, 0.0),
        )
        core = _layer(pixels, layer_ratio, lambda p: _blob(p, _gradient(glow_stops), 512, 512, 230, 230, 0), True)
    else:
        halo_stops = ((0.0, palette.ACCENT, 0.55), (1.0, palette.ACCENT, 0.0))
        halo = _layer(pixels, layer_ratio, lambda p: _blob(p, _gradient(halo_stops), 512, 512, 380, 380, 0), False)

        def cloud_of(spec):
            color, x, y, rx, ry, tilt, _ = spec
            return _layer(pixels, layer_ratio, lambda p: _blob(p, _cloud(color), x, y, rx, ry, tilt), False)

        core_stops = (
            (0.0, "#ffffff", 1.0),
            (0.3, palette.ORB_ICE, 1.0),
            (0.7, palette.ORB_VIOLET, 0.7),
            (1.0, palette.ORB_VIOLET, 0.0),
        )
        core = _layer(pixels, layer_ratio, lambda p: _blob(p, _gradient(core_stops), 512, 512, 210, 210, 0), False)
    return Layers(side, simplified, halo, base, tuple(cloud_of(spec) for spec in _CLOUDS), core)


def paint_layers(painter: QPainter, rect: QRectF, layers: Layers, phase: float = REST_PHASE) -> None:
    """One frame of the orb from its ready-made layers: only rotations, a scale and an opacity, no gradients."""
    side = min(rect.width(), rect.height())
    if side <= 0:
        return
    phase %= 1.0
    breathe = 1 + 0.07 * math.sin(2 * math.pi * 8 * phase)
    half = layers.side / 2
    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.translate(rect.center())
    painter.scale(side / layers.side, side / layers.side)
    corner = QPointF(-half, -half)
    if layers.base is not None:
        painter.drawPixmap(corner, layers.base)
    if layers.halo is not None:
        painter.setOpacity(0.775 + 0.225 * math.cos(2 * math.pi * 6 * phase))
        painter.drawPixmap(corner, layers.halo)
        painter.setOpacity(1.0)
    for cloud, spec in zip(layers.clouds, _CLOUDS, strict=True):
        painter.save()
        painter.rotate(360 * spec[6] * phase)
        painter.drawPixmap(corner, cloud)
        painter.restore()
    painter.scale(breathe, breathe)
    painter.drawPixmap(corner, layers.core)
    painter.restore()

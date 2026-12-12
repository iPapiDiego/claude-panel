"""La sombra de la ventana se dibuja una sola vez, en una imagen pequeña (las esquinas y un tramo de cada borde), y
con ella se compone la ventana de cualquier tamaño en 9 trozos. Un efecto sobre la tarjeta la desenfocaba de nuevo en
cada repintado de cualquier cosa dentro (un orbe a 6 fps costaba ~13 % de un núcleo), y una imagen del tamaño de la
ventana costaba ~20 ms por cada tamaño al estirarla."""

import pytest
from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from claude_panel.theme import palette
from claude_panel.ui.components import card_shadow
from test_memory_window import make_window  # noqa: F401 - the fixture

RATIOS = [1.0, 1.25, 1.5, 2.0]
# every remainder of the width and height by 4 (what a ratio of 1.25 depends on), the smallest window and big ones
SIZES = [(444, 460), (444, 624), (445, 625), (446, 627), (447, 626), (520, 901), (663, 461), (1000, 700)]
# smaller than two corners together, in one direction or in both, and just around that limit
SMALL = [(40, 30), (60, 500), (500, 50), (65, 66), (66, 65), (67, 70), (71, 444)]


def reference(width: int, height: int, ratio: float) -> QImage:
    """The whole picture drawn at once, as the window did before: what the 9 pieces must look like."""
    margin = palette.SHADOW
    image = QImage(round(width * ratio), round(height * ratio), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.scale(ratio, ratio)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    card = QRectF(margin, margin, width - 2 * margin, height - 2 * margin)
    painter.setCompositionMode(QPainter.CompositionMode_Plus)
    painter.setBrush(QColor(0, 0, 0))
    painter.setOpacity(card_shadow.STRENGTH / card_shadow.STEPS / 255)
    for grow in card_shadow._QUANTILES:
        rect = card.translated(0, card_shadow.OFFSET_Y).adjusted(-grow, -grow, grow, grow)
        painter.drawRoundedRect(rect, palette.RADIUS + grow, palette.RADIUS + grow)
    painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
    painter.setOpacity(1.0)
    painter.setBrush(QColor(palette.BG))
    painter.drawRoundedRect(card, palette.RADIUS, palette.RADIUS)
    painter.end()
    return image


def composed(width: int, height: int, ratio: float, exposed: QRect | None = None) -> QImage:
    image = QImage(round(width * ratio), round(height * ratio), QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    card_shadow.paint(painter, QSize(width, height), ratio, exposed)
    painter.end()
    return image


def worst_difference(a: QImage, b: QImage) -> int:
    """The biggest difference in any channel of any pixel."""
    assert a.size() == b.size() and a.format() == b.format()
    first, second = bytes(a.constBits()), bytes(b.constBits())
    if first == second:
        return 0
    return max(abs(x - y) for x, y in zip(first, second, strict=True) if x != y)


@pytest.mark.parametrize("ratio", RATIOS)
def test_the_pieces_look_like_the_whole_picture(qapp, ratio):
    for width, height in SIZES:
        difference = worst_difference(composed(width, height, ratio), reference(width, height, ratio))
        assert difference <= 1, f"{width}x{height} at {ratio}: {difference} levels"


@pytest.mark.parametrize("ratio", RATIOS)
def test_a_window_smaller_than_its_corners_still_looks_right(qapp, ratio):
    for width, height in SMALL:
        difference = worst_difference(composed(width, height, ratio), reference(width, height, ratio))
        assert difference <= 1, f"{width}x{height} at {ratio}: {difference} levels"


@pytest.mark.parametrize("ratio", RATIOS)
def test_a_partial_repaint_paints_what_was_asked(qapp, ratio):
    """An orb at the top, a corner, a border: inside the rectangle to repaint it looks like the whole picture."""
    width, height = 445, 626
    whole = reference(width, height, ratio)
    rects = [QRect(30, 30, 20, 20), QRect(0, 0, 40, 40), QRect(420, 600, 25, 26), QRect(200, 0, 9, 626)]
    rects += [QRect(26, 14, 9, 9), QRect(14, 26, 9, 9), QRect(410, 603, 9, 9), QRect(13, 13, 20, 20)]  # by the edges
    for exposed in rects:
        picture = composed(width, height, ratio, exposed)
        inside = QRect(  # the whole device pixels inside it
            -int(-exposed.x() * ratio // 1),
            -int(-exposed.y() * ratio // 1),
            int(exposed.width() * ratio) - 1,
            int(exposed.height() * ratio) - 1,
        )
        assert worst_difference(picture.copy(inside), whole.copy(inside)) <= 1, f"{exposed} at {ratio}"


def test_a_repaint_inside_the_card_needs_no_picture(qapp):
    """What an orb asks for at every frame: one colour, nothing looked up."""
    card_shadow._tiles.cache_clear()
    for exposed in (QRect(26, 24, 20, 20), QRect(100, 300, 120, 16), QRect(20, 200, 20, 20)):
        picture = composed(445, 626, 2.0, exposed)
        assert picture.pixelColor(exposed.center() * 2) == QColor(palette.BG)
    assert card_shadow._tiles.cache_info().misses == 0


@pytest.mark.parametrize("ratio", [1.0, 2.0])
def test_one_small_picture_per_ratio_whatever_the_size_of_the_window(qapp, ratio):
    card_shadow._tiles.cache_clear()
    for width, height in SIZES + [(444 + step, 600 + 3 * step) for step in range(30)]:
        composed(width, height, ratio)
    cache = card_shadow._tiles.cache_info()
    assert cache.misses == 1 and cache.currsize == 1
    picture = card_shadow._tiles(*card_shadow._tile_size(QSize(1000, 900), ratio), ratio)
    assert picture.width() < 100 * ratio and picture.height() < 100 * ratio  # corners and a strip, not the window


def test_the_shadow_fades_out_around_the_card(qapp):
    width, height, ratio = 420 + 2 * palette.SHADOW, 640, 2
    image = composed(width, height, ratio)
    corner = image.pixelColor(0, 0)
    below = image.pixelColor(width * ratio // 2, (height - 4) * ratio)  # in the margin under the card
    middle = image.pixelColor(width * ratio // 2, height * ratio // 2)
    assert corner.alpha() < below.alpha() < 255  # the shadow fades out and is darker next to the card
    assert middle.alpha() == 255  # the body of the card, which the real card covers


def test_the_card_has_no_effect_so_children_repaint_alone(make_window):  # noqa: F811
    win = make_window()
    win.show()
    assert win._card.graphicsEffect() is None
    assert win.grab().toImage().pixelColor(win.width() // 2, win.height() - 8).alpha() > 0  # the shadow is painted

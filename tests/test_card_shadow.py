"""La sombra de la ventana es una imagen hecha una vez por tamaño: un efecto sobre la tarjeta la desenfocaba de nuevo
en cada repintado de cualquier cosa dentro (un orbe a 6 fps costaba ~13 % de un núcleo)."""

from PySide6.QtCore import QSize

from claude_panel.theme import palette
from claude_panel.ui.components import card_shadow
from test_memory_window import make_window  # noqa: F401 - the fixture


def test_the_shadow_is_one_cached_picture_of_the_window_size(qapp):
    size = QSize(420 + 2 * palette.SHADOW, 640)
    picture = card_shadow.shadow(size, 2.0)
    assert card_shadow.shadow(size, 2.0) is picture  # drawn once per size
    assert picture.deviceIndependentSize().toSize() == size and picture.devicePixelRatio() == 2.0
    image = picture.toImage()
    ratio = 2
    corner = image.pixelColor(0, 0)
    below = image.pixelColor(size.width() * ratio // 2, (size.height() - 4) * ratio)  # in the margin under the card
    middle = image.pixelColor(size.width() * ratio // 2, size.height() * ratio // 2)
    assert corner.alpha() < below.alpha() < 255  # the shadow fades out and is darker next to the card
    assert middle.alpha() == 255  # the body of the card, which the real card covers


def test_the_card_has_no_effect_so_children_repaint_alone(make_window):  # noqa: F811
    win = make_window()
    win.show()
    assert win._card.graphicsEffect() is None
    assert win.grab().toImage().pixelColor(win.width() // 2, win.height() - 8).alpha() > 0  # the shadow is painted

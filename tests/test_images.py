import base64

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from claude_panel.core.images import image_message, prepare_image


def solid(w, h, alpha=False):
    img = QImage(w, h, QImage.Format_ARGB32 if alpha else QImage.Format_RGB32)
    img.fill(QColor(255, 0, 0, 128) if alpha else QColor(Qt.red))
    return img


def test_null_image(qapp):
    assert prepare_image(QImage()) is None


def test_large_opaque_image_is_scaled_jpeg(qapp):
    out = prepare_image(solid(4000, 2000), max_side=1000)
    assert out.media_type == "image/jpeg"
    decoded = QImage.fromData(base64.b64decode(out.data))
    assert (decoded.width(), decoded.height()) == (1000, 500)
    assert max(out.thumbnail.width(), out.thumbnail.height()) == 160


def test_transparent_image_stays_png(qapp):
    assert prepare_image(solid(10, 10, alpha=True)).media_type == "image/png"


def test_image_message_shape():
    m = image_message([("image/png", "AAA")], "")
    blocks = m["message"]["content"]
    assert blocks[0]["source"] == {"type": "base64", "media_type": "image/png", "data": "AAA"}
    assert blocks[-1] == {"type": "text", "text": "Mira esta imagen."}

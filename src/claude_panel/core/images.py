"""Prepare images for the API: scale down and encode as base64."""

import base64
from dataclasses import dataclass

from PySide6.QtCore import QBuffer, QByteArray, Qt
from PySide6.QtGui import QImage

from claude_panel.config import MAX_IMAGE_SIDE, THUMBNAIL_SIDE


@dataclass(frozen=True)
class PreparedImage:
    media_type: str  # image/png or image/jpeg
    data: str  # base64
    thumbnail: QImage

    def as_payload(self) -> tuple[str, str]:
        return self.media_type, self.data


def prepare_image(img: QImage, max_side: int = MAX_IMAGE_SIDE) -> PreparedImage | None:
    if img.isNull():
        return None
    if max(img.width(), img.height()) > max_side:
        img = img.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    raw = QByteArray()
    buf = QBuffer(raw)
    buf.open(QBuffer.WriteOnly)
    if img.hasAlphaChannel():
        img.save(buf, "PNG")
        media_type = "image/png"
    else:
        img.save(buf, "JPEG", 88)
        media_type = "image/jpeg"
    thumb = img.scaled(THUMBNAIL_SIDE, THUMBNAIL_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return PreparedImage(media_type, base64.b64encode(bytes(raw)).decode(), thumb)


def image_message(images: list[tuple[str, str]], text: str) -> dict:
    """SDK streaming-input message with image blocks followed by the text."""
    content = [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": data}} for mt, data in images]
    content.append({"type": "text", "text": text or "Mira esta imagen."})
    return {
        "type": "user",
        "message": {"role": "user", "content": content},
        "parent_tool_use_id": None,
        "session_id": "default",
    }

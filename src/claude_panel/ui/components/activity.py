"""Rows above the composer: what Claude is doing, and messages queued while it works."""

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from claude_panel.theme import fonts
from claude_panel.theme.palette import ACCENT, MUTED
from claude_panel.ui.helpers import icon_button

_FRAMES = ["✻", "✼", "✽", "✾", "✽", "✼"]  # pulsing star, like Claude's logo


def elapsed_text(seconds: float) -> str:
    s = int(seconds)
    return f"{s} s" if s < 60 else f"{s // 60} min {s % 60:02d} s"


class ActivityIndicator(QWidget):
    """`show_activity("Pensando")` starts the animation; `stop()` hides it."""

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 4, 22, 0)
        lay.setSpacing(8)
        self._star = QLabel(_FRAMES[0])
        self._star.setStyleSheet(f"color:{ACCENT}; font-size:{fonts.pt(12)}pt;")
        self._star.setAlignment(Qt.AlignCenter)
        side = round(20 * fonts.pt(1))
        self._star.setFixedSize(side, side)  # glyphs differ in size: a fixed box avoids jitter
        self._text = QLabel()
        self._text.setStyleSheet(f"color:{MUTED}; font-size:{fonts.pt(9)}pt;")
        self._text.setTextFormat(Qt.PlainText)
        lay.addWidget(self._star)
        lay.addWidget(self._text, 1)
        self.setFixedHeight(side + 6)
        self.activity = ""
        self._since = time.monotonic()
        self._frame = 0
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def show_activity(self, text: str) -> None:
        if text != self.activity:
            self._since = time.monotonic()
        self.activity = text
        self._render()
        self.show()
        self._timer.start()

    def stop(self) -> None:
        self.activity = ""
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        self._frame = (self._frame + 1) % len(_FRAMES)
        self._star.setText(_FRAMES[self._frame])
        self._render()

    def _render(self) -> None:
        dots = "." * (1 + self._frame % 3)
        elapsed = time.monotonic() - self._since
        suffix = f"  · {elapsed_text(elapsed)}" if elapsed >= 3 else ""
        self._text.setText(f"{self.activity}{dots}{suffix}")


class QueueBar(QWidget):
    """«En cola (2): texto…  ✕». The window sends the queue when Claude finishes."""

    cancel_requested = Signal()

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 2, 16, 0)
        lay.setSpacing(6)
        self._text = QLabel()
        self._text.setStyleSheet(f"color:{MUTED}; font-size:{fonts.pt(9)}pt;")
        self._text.setTextFormat(Qt.PlainText)
        cancel = icon_button("close", "Cancelar los mensajes en cola", "mini", 12)
        cancel.clicked.connect(self.cancel_requested.emit)
        lay.addWidget(self._text, 1)
        lay.addWidget(cancel)
        self.hide()

    def show_queue(self, texts: list[str], images: int) -> None:
        last = next((t for t in reversed(texts) if t), "")
        preview = last.replace("\n", " ")
        if len(preview) > 48:
            preview = preview[:47] + "…"
        extra = f" + {images} {'imagen' if images == 1 else 'imágenes'}" if images else ""
        self._text.setText(f"En cola ({len(texts)}): «{preview}»{extra} · se envía al terminar")
        self.show()

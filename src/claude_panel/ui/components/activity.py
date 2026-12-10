"""Rows above the composer: what Claude is doing, and messages queued while it works."""

import html
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from claude_panel.core import animation
from claude_panel.theme import fonts, palette
from claude_panel.theme.palette import MUTED, TEXT
from claude_panel.ui.helpers import icon_button

_FRAMES = ["✻", "✼", "✽", "✾", "✽", "✼"]  # pulsing star, like Claude's logo
_STAR_EVERY = 4  # star frame every 4 shimmer ticks (~240 ms)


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
        self.refresh_theme()
        self._star.setAlignment(Qt.AlignCenter)
        side = round(20 * fonts.pt(1))
        self._star.setFixedSize(side, side)  # glyphs differ in size: a fixed box avoids jitter
        self._text = QLabel()
        self._text.setStyleSheet(f"color:{MUTED}; font-size:{fonts.pt(9)}pt;")
        self._text.setTextFormat(Qt.RichText)  # per-letter colors for the shimmer
        lay.addWidget(self._star)
        lay.addWidget(self._text, 1)
        self.setFixedHeight(side + 6)
        self.activity = ""
        self._since = time.monotonic()
        self._frame = 0
        self._timer = QTimer(self)
        self._timer.setInterval(animation.SHIMMER_TICK_MS)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def refresh_theme(self) -> None:
        self._star.setStyleSheet(f"color:{palette.accent()}; font-size:{fonts.pt(12)}pt;")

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
        self._frame += 1
        if self._frame % _STAR_EVERY == 0:
            self._star.setText(_FRAMES[(self._frame // _STAR_EVERY) % len(_FRAMES)])
        self._render()

    def _render(self) -> None:
        # A soft glow sweeps over the text (like Claude Code), then the elapsed time in gray.
        weights = animation.shimmer_weights(len(self.activity), self._frame)
        letters = "".join(
            f'<span style="color:{_blend(MUTED, TEXT, w)}">{html.escape(ch)}</span>'
            for ch, w in zip(self.activity, weights, strict=True)
        )
        elapsed = time.monotonic() - self._since
        suffix = f"  · {elapsed_text(elapsed)}" if elapsed >= 3 else ""
        self._text.setText(f"{letters}…{html.escape(suffix)}")


def _blend(a: str, b: str, t: float) -> str:
    """Color between hex `a` (t=0) and `b` (t=1)."""
    ca = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb, strict=True))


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

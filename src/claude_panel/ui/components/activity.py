"""Rows above the composer: what Estrela is doing (the small orb moves), and messages queued while it works."""

import html
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from claude_panel.core import animation
from claude_panel.theme import fonts
from claude_panel.theme.palette import MUTED, TEXT
from claude_panel.ui.components.animation_clock import animation_clock
from claude_panel.ui.components.orb import Orb
from claude_panel.ui.helpers import icon_button

ORB_SIZE = 20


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
        side = round(ORB_SIZE * fonts.pt(1))
        self.orb = Orb(side, period_s=12.0)  # the small orb of Estrela, moving while this row is shown
        self._text = QLabel()
        self._text.setStyleSheet(f"color:{MUTED}; font-size:{fonts.pt(9)}pt;")
        self._text.setTextFormat(Qt.RichText)  # per-letter colors for the shimmer
        lay.addWidget(self.orb)
        lay.addWidget(self._text, 1)
        self.setFixedHeight(side + 6)
        self.activity = ""
        self._since = time.monotonic()
        self._glow_since = self._since  # the shimmer starts from here
        self._frame = 0.0  # where the glow is, in characters (it moves with the time, not with the ticks)
        self._step = -1  # the last position that was drawn, in halves of a character
        self.hide()

    def show_activity(self, text: str) -> None:
        if text != self.activity:
            self._since = time.monotonic()
        self.activity = text
        self._render()
        self.show()
        self.orb.set_active(True)
        self._follow_clock()

    def stop(self) -> None:
        self.activity = ""
        animation_clock().remove(self)
        self.orb.set_active(False)
        self.hide()

    @property
    def shimmering(self) -> bool:
        return animation_clock().has(self)

    def _follow_clock(self) -> None:
        """The shimmer runs on the common clock while the row is on screen, and not at all with the window hidden."""
        if self.activity and self.isVisible():
            self._glow_since = self._glow_since if animation_clock().has(self) else time.monotonic()
            animation_clock().add(self, self)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._follow_clock()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        animation_clock().remove(self)

    def advance(self, now: float) -> None:
        """A tick of the clock: the glow is where the time puts it; the text is drawn again only when it moved half a
        character (what a tick of a 240 Hz screen adds is not visible, and each drawing is a flush of the window)."""
        self._frame = (now - self._glow_since) / animation.SHIMMER_TICK_S
        step = int(self._frame * 2)
        if step != self._step:
            self._step = step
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

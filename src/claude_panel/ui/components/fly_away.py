"""Closing the panel: the window flies to its icon and then hides as it always did.

One snapshot of the window is taken and painted by a widget that covers it, shrinking and fading toward a point on the
edge of the window itself (`anchor_point`): up or down, to the menu bar or to the panel of the icon. The window does not
move nor change size (Wayland does not allow it, and on macOS it would save the new position), and nothing uses
`setWindowOpacity` (not on Wayland) nor a `QGraphicsEffect`. The cover is opaque for Qt and writes its transparent
background over what is in the window, so the card below is not painted again at every frame.

It lasts `DURATION_S`, on the common clock. When it ends, what was asked is done (hide or minimize) with the picture
still on, and only then the cover goes, so showing the window again never shows it.
"""

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from claude_panel.ui.components.animation_clock import BRIEF_HZ, Tween

DURATION_S = 0.18
END_SCALE = 0.08  # what is left of the window when it gets to the edge (and by then it has faded out)
TRAY_INSET = 48  # px from the corner: where the tray is along a panel, when nobody can say where the icon is
_TYPING = (QEvent.KeyPress, QEvent.KeyRelease, QEvent.InputMethod)


def anchor_point(window: QRect, icon: QRect, edge: str) -> QPointF:
    """The point of the window it flies to, in its own coordinates.

    With the rectangle of the icon (macOS; in screen coordinates, like `window`), the edge of the window that faces it,
    at the height of the icon. Without it (Linux), the `edge` of the screen where the panel is, toward the side of the
    system tray: the right of a horizontal panel, the bottom of a vertical one.
    """
    width, height = float(window.width()), float(window.height())
    if not icon.isEmpty():
        centre = QRectF(icon).center()
        x = min(max(centre.x() - window.x(), 0.0), width)
        return QPointF(x, 0.0 if centre.y() < window.y() + height / 2 else height)
    along, down = max(width - TRAY_INSET, width / 2), max(height - TRAY_INSET, height / 2)
    if edge == "bottom":
        return QPointF(along, height)
    if edge == "left":
        return QPointF(0.0, down)
    if edge == "right":
        return QPointF(width, down)
    return QPointF(along, 0.0)


class FlyAway(QWidget):
    """The cover that does the flight of `window`; `below` is what it covers and must not be painted meanwhile."""

    flying = Signal(bool)  # True as it leaves; False once it is over (hidden, or whole again)

    def __init__(self, window: QWidget, below: QWidget):
        super().__init__(window)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self._window, self._below = window, below
        self._picture: QPixmap | None = None
        self._done: Callable[[], None] | None = None  # what to do on arrival; only set while it flies
        self._anchor = QPointF()
        self._progress = 0.0
        self._tween = Tween(self, DURATION_S, self._step, self._finish, QEasingCurve.InCubic, BRIEF_HZ)
        self.hide()

    @property
    def running(self) -> bool:
        return self._done is not None

    @property
    def picture(self) -> QPixmap | None:
        return self._picture

    def start(self, anchor: QPointF, done: Callable[[], None]) -> bool:
        """Fly to `anchor` and then call `done`; False (and nothing changes) if the window cannot be photographed."""
        picture = self._window.grab()
        if picture.isNull():
            return False
        self._picture, self._anchor, self._done = picture, QPointF(anchor), done
        self._progress = 0.0
        self.setGeometry(self._window.rect())
        self.raise_()
        self.show()
        self._below.setUpdatesEnabled(False)  # its orbs do not paint under the picture
        QApplication.instance().installEventFilter(self)  # nor does what is typed reach the box
        self.flying.emit(True)
        self._tween.start()
        return True

    def cancel(self) -> None:
        """Drop the flight: the window is whole again and `done` is not called."""
        if self._done is None:
            return
        self._done = None
        self._tween.stop()
        self._uncover()

    def _finish(self) -> None:
        done, self._done = self._done, None  # from here on a cancel does nothing: hiding it sends a hide event
        if done is None:
            return
        try:
            done()
        finally:
            self._uncover()  # after hiding: the whole window is never seen again on the way out

    def _uncover(self) -> None:
        QApplication.instance().removeEventFilter(self)
        self.hide()
        self._picture = None
        self._below.setUpdatesEnabled(True)
        if self._window.isVisible():
            self._window.repaint()  # whole again now, not on the next turn of the loop
        self.flying.emit(False)

    def _frame(self) -> QRectF:
        """Where the picture is now: scaled about the anchor, so each frame lies inside the one before."""
        scale = 1.0 - self._progress * (1.0 - END_SCALE)
        size = self._picture.deviceIndependentSize()
        corner = self._anchor * (1.0 - scale)
        return QRectF(corner.x(), corner.y(), size.width() * scale, size.height() * scale)

    def _step(self, progress: float) -> None:
        if self.size() != self._window.size():  # the chat grew meanwhile
            self.resize(self._window.size())
        before = self._frame()
        self._progress = progress
        self.update(before.toAlignedRect())  # the new frame is inside the last one

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.fillRect(event.rect(), Qt.transparent)
        if self._picture is not None:
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            painter.setOpacity(1.0 - self._progress)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap(self._frame(), self._picture, QRectF(self._picture.rect()))
        painter.end()

    # ------------------------------------------------------------ nothing gets through to the card
    def eventFilter(self, obj, event):
        return event.type() in _TYPING and isinstance(obj, QWidget) and obj.window() is self._window

    def mousePressEvent(self, e):
        e.accept()

    def mouseReleaseEvent(self, e):
        e.accept()

    def mouseDoubleClickEvent(self, e):
        e.accept()

    def mouseMoveEvent(self, e):
        e.accept()

    def wheelEvent(self, e):
        e.accept()

    def contextMenuEvent(self, e):
        e.accept()

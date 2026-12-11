"""The row of controls under the text box of the composer: one row if it fits, two if it does not."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QWidget

ONE_ROW = ((("attach", "model", "effort"), ("mode", "send")),)  # (from the left, from the right) of each row
TWO_ROWS = ((("model", "effort"), ()), (("attach",), ("mode", "send")))
NAMES = ("attach", "model", "effort", "mode", "send")


class ControlsLayout(QLayout):
    """attach, model, effort, mode and send: all in one row when the width allows it (the usual case), and when it does
    not (a wide font at a large size) the model and the effort go on a row of their own above the other three.

    The choice depends only on the width (`two_rows(width)`): `heightForWidth` and `setGeometry` ask the same
    function, so the layout cannot loop (the same width always gives the same rows) and nothing flickers. The model is
    never cut (it keeps its size hint); the effort is what gives way, down to its minimum, if even a row of its own
    is too narrow.
    """

    def __init__(
        self, attach: QWidget, model: QWidget, effort: QWidget, mode: QWidget, send: QWidget, spacing: int = 2
    ):
        super().__init__()
        self._list = []
        self._gap = spacing
        for widget in (attach, model, effort, mode, send):
            self.addWidget(widget)
        self._by_name = dict(zip(NAMES, self._list, strict=True))
        self.setContentsMargins(0, 0, 0, 0)

    # ------------------------------------------------------------ QLayout
    def addItem(self, item) -> None:
        self._list.append(item)

    def count(self) -> int:
        return len(self._list)

    def itemAt(self, index: int):
        return self._list[index] if 0 <= index < len(self._list) else None

    def takeAt(self, index: int):
        return self._list.pop(index) if 0 <= index < len(self._list) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    # ------------------------------------------------------------ measures
    def _hint(self, name: str) -> QSize:
        return self._by_name[name].sizeHint()

    def _row_width(self, row) -> int:
        names = [*row[0], *row[1]]
        return sum(self._hint(name).width() for name in names) + self._gap * max(0, len(names) - 1)

    def two_rows(self, width: int) -> bool:
        """Whether the five controls, each at its size hint, do not fit in one row of this width."""
        return width < self._row_width(ONE_ROW[0])

    def _rows(self, width: int):
        return TWO_ROWS if self.two_rows(width) else ONE_ROW

    def _row_height(self, row) -> int:
        return max((self._hint(name).height() for name in (*row[0], *row[1])), default=0)

    def _height(self, rows) -> int:
        return sum(self._row_height(row) for row in rows) + self._gap * (len(rows) - 1)

    def heightForWidth(self, width: int) -> int:
        margins = self.contentsMargins()
        inner = width - margins.left() - margins.right()
        return self._height(self._rows(inner)) + margins.top() + margins.bottom()

    def sizeHint(self) -> QSize:
        margins = self.contentsMargins()
        return QSize(
            self._row_width(ONE_ROW[0]) + margins.left() + margins.right(),
            self._height(ONE_ROW) + margins.top() + margins.bottom(),
        )

    def minimumSize(self) -> QSize:
        """The narrowest it can be: the model whole and the effort at its minimum, over «+», the lock and the send."""
        margins = self.contentsMargins()
        top = self._hint("model").width() + self._gap + self._by_name["effort"].minimumSize().width()
        bottom = sum(self._hint(name).width() for name in ("attach", "mode", "send")) + 2 * self._gap
        return QSize(
            max(top, bottom) + margins.left() + margins.right(),
            self._height(TWO_ROWS) + margins.top() + margins.bottom(),
        )

    # ------------------------------------------------------------ placing
    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        y = area.y()
        for row in self._rows(area.width()):
            height = self._row_height(row)
            self._place(row, QRect(area.x(), y, area.width(), height))
            y += height + self._gap

    def _place(self, row, rect: QRect) -> None:
        left, right = row
        edge = rect.right() + 1  # «right» controls from the edge inwards
        for name in reversed(right):
            edge -= self._hint(name).width()
            self._put(name, edge, rect, self._hint(name).width())
            edge -= self._gap
        x = rect.x()
        for name in left:
            width = self._hint(name).width()
            if name == "effort":  # the one that gives way: what is left, but never less than its minimum
                width = max(self._by_name[name].minimumSize().width(), min(width, edge - x))
            self._put(name, x, rect, width)
            x += width + self._gap

    def _put(self, name: str, x: int, rect: QRect, width: int) -> None:
        height = self._hint(name).height()
        self._by_name[name].setGeometry(
            QRect(QPoint(x, rect.y() + (rect.height() - height) // 2), QSize(width, height))
        )

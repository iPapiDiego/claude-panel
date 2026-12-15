"""The row of controls under the text box of the composer: one row if it fits, two if it does not."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QWidget

ONE_ROW = ((("attach", "model", "effort"), ("mode", "send")),)  # (from the left, from the right) of each row
TWO_ROWS = ((("model", "effort"), ()), (("attach",), ("mode", "send")))
NAMES = ("attach", "model", "effort", "mode", "send")
SHRINK_ORDER = ("effort", "model")  # what gives way in a narrow row, first to last


class ControlsLayout(QLayout):
    """attach, model, effort, mode and send: all in one row while their minimums fit (the usual case), and when they do
    not (a very large font) the model and the effort go on a row of their own above the other three.

    In a narrow row the effort gives way first, down to its minimum, and only then the model, down to its own
    (`SHRINK_ORDER`); the other three keep their size hint.

    The choice depends only on the width (`two_rows(width)`): `heightForWidth` and `setGeometry` ask the same
    function, so the layout cannot loop (the same width always gives the same rows) and nothing flickers.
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

    def _narrowest(self, name: str) -> int:
        width = self._hint(name).width()
        return min(width, self._by_name[name].minimumSize().width()) if name in SHRINK_ORDER else width

    def _row_width(self, row, measure) -> int:
        names = [*row[0], *row[1]]
        return sum(measure(name) for name in names) + self._gap * max(0, len(names) - 1)

    def two_rows(self, width: int) -> bool:
        """Whether the five controls, each at its narrowest, do not fit in one row of this width."""
        return width < self._row_width(ONE_ROW[0], self._narrowest)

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
            self._row_width(ONE_ROW[0], lambda name: self._hint(name).width()) + margins.left() + margins.right(),
            self._height(ONE_ROW) + margins.top() + margins.bottom(),
        )

    def minimumSize(self) -> QSize:
        """The narrowest it can be: the model and the effort at their minimum, over «+», the lock and the send."""
        margins = self.contentsMargins()
        top = self._row_width(TWO_ROWS[0], self._narrowest)
        bottom = self._row_width(TWO_ROWS[1], self._narrowest)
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
        widths = {name: self._hint(name).width() for name in left}
        over = sum(widths.values()) + self._gap * (len(left) - 1) - (edge - rect.x())
        for name in SHRINK_ORDER:  # each gives what is missing, never going under its minimum
            if over > 0 and name in widths:
                cut = min(over, widths[name] - self._narrowest(name))
                widths[name] -= cut
                over -= cut
        x = rect.x()
        for name in left:
            self._put(name, x, rect, widths[name])
            x += widths[name] + self._gap

    def _put(self, name: str, x: int, rect: QRect, width: int) -> None:
        height = self._hint(name).height()
        self._by_name[name].setGeometry(
            QRect(QPoint(x, rect.y() + (rect.height() - height) // 2), QSize(width, height))
        )

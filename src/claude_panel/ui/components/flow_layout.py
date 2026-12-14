"""A layout that puts its widgets in rows and wraps to the next row when they do not fit (the buttons of a card)."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QPushButton


class FlowLayout(QLayout):
    """Rows of widgets: as many per row as the width allows. Its minimum width is that of its widest widget.

    `wrap_indent`: how far in the rows after the first start (a radio and its selector: the selector wraps under the
    text of the radio). `center`: the widgets of a row are centered vertically, not stuck to its top.
    """

    def __init__(self, parent=None, spacing: int = 8, wrap_indent: int = 0, center: bool = False):
        super().__init__(parent)
        self._items = []
        self._gap = spacing
        self._wrap_indent = wrap_indent
        self._center = center
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        widget = item.widget()
        if isinstance(widget, QPushButton):
            # Native style margins can make the layout item shorter than the button it places.
            widget.setAttribute(Qt.WA_LayoutUsesWidgetRect)
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        shown = [item for item in self._items if not item.isEmpty()]  # a hidden widget takes no room
        width = max((item.minimumSize().width() for item in shown), default=0)
        height = max((item.minimumSize().height() for item in shown), default=0)
        margins = self.contentsMargins()
        return QSize(width + margins.left() + margins.right(), height + margins.top() + margins.bottom())

    def _arrange(self, rect: QRect, apply: bool) -> int:
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        rows: list[list[tuple]] = [[]]
        x = area.x()
        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint()
            if rows[-1] and x + size.width() > area.right() + 1:  # does not fit: the next row
                rows.append([])
                x = area.x() + self._wrap_indent
            rows[-1].append((item, size))
            x += size.width() + self._gap
        y = area.y()
        for number, row in enumerate(rows):
            row_height = max((size.height() for _item, size in row), default=0)
            x = area.x() + (self._wrap_indent if number else 0)
            for item, size in row:
                if apply:
                    top = y + (row_height - size.height()) // 2 if self._center else y
                    item.setGeometry(QRect(QPoint(x, top), size))
                x += size.width() + self._gap
            y += row_height + (self._gap if number < len(rows) - 1 else 0)
        return y - rect.y() + margins.bottom()

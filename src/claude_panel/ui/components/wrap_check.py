"""A check box whose text wraps instead of making the page wider (a QCheckBox keeps its text on one line)."""

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QSizePolicy, QStyle, QStyleOptionButton

GAP = 8  # between the box and its text


class WrapCheckBox(QCheckBox):
    """Same API as a QCheckBox (`text()`, `isChecked()`, `toggled`…); the text is in a label that wraps.

    The label does not take the mouse: a click on the text toggles the box, as in any check box.
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._label = QLabel(text, self)
        self._label.setWordWrap(True)
        self._label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._label.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

    def text(self) -> str:
        return self._label.text()

    def setText(self, text: str) -> None:
        self._label.setText(text)
        self.updateGeometry()

    def _indent(self) -> int:
        option = QStyleOptionButton()
        self.initStyleOption(option)
        box = self.style().subElementRect(QStyle.SE_CheckBoxIndicator, option, self)
        return max(box.width(), self.style().pixelMetric(QStyle.PM_IndicatorWidth, option, self)) + GAP

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return max(self._label.heightForWidth(max(1, width - self._indent())), super().sizeHint().height())

    def sizeHint(self) -> QSize:
        return QSize(self._indent() + self._label.sizeHint().width(), self.heightForWidth(10_000))

    def minimumSizeHint(self) -> QSize:
        return QSize(self._indent() + 60, super().minimumSizeHint().height())  # it wraps: a few words are enough

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        indent = self._indent()
        self._label.setGeometry(QRect(indent, 0, max(1, self.width() - indent), self.height()))
        self.updateGeometry()

    def setEnabled(self, enabled: bool) -> None:
        super().setEnabled(enabled)
        self._label.setEnabled(enabled)

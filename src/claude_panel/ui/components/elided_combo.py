"""A combo that never cuts its text: it fills the width it is given, elides with «…» and keeps the full text."""

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QApplication, QComboBox, QSizePolicy, QStyle, QStyleOptionComboBox, QStylePainter

POPUP_MARGIN = 40  # room for the padding of the list and its scroll bar


class ElidedCombo(QComboBox):
    """For the settings: stretches to the width of its row; what does not fit is shown as «texto largo…».

    The full text of the current item is the tooltip (only when it is elided) and the list that opens shows every item
    whole, even if it has to be wider than the combo.
    """

    CHROME = 52  # what the sheet adds around the text: its padding (8 + 22), the arrow (18) and a little air

    def __init__(self, fit_items: bool = False):
        """`fit_items`: never narrower than its longest item (a short list, like Suscripción / API key)."""
        super().__init__()
        self._fit_items = fit_items
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(4)  # long labels must not widen the page
        self._tip = ""  # the tooltip the owner gave (what the combo is for)
        self.currentIndexChanged.connect(lambda _i: self._update_tip())

    def _field_width(self) -> int:
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        return self.style().subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField, self).width()

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        if self._fit_items and self.count():
            widest = max(self._width_of(self.itemText(i)) for i in range(self.count()))
            hint.setWidth(max(hint.width(), widest + self.CHROME))
        return hint

    def _text_room(self) -> int:
        return max(0, self._field_width() - 2)  # a little air before the arrow

    def _width_of(self, text: str) -> int:
        """Pixels `text` needs, fractions rounded up: `horizontalAdvance` of the whole-pixel metrics rounds them off,
        and the paint would cut with «…» a text measured as fitting."""
        return math.ceil(QFontMetricsF(self.font()).horizontalAdvance(text))

    def is_elided(self) -> bool:
        return self._width_of(self.currentText()) > self._text_room()

    def setToolTip(self, tip: str) -> None:
        self._tip = tip
        self._update_tip()

    def _update_tip(self) -> None:
        """The full text if it is cut, then what the combo is for."""
        parts = [self.currentText()] if self.is_elided() else []
        if self._tip:
            parts.append(self._tip)
        super().setToolTip("\n".join(parts))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_tip()

    def paintEvent(self, _event) -> None:
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        option.currentText = self.fontMetrics().elidedText(self.currentText(), Qt.ElideRight, self._text_room())
        painter.drawControl(QStyle.CE_ComboBoxLabel, option)

    def showPopup(self) -> None:
        view = self.view()
        widest = max((self.fontMetrics().horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        screen = self.screen() or QApplication.primaryScreen()
        limit = screen.availableGeometry().width() - POPUP_MARGIN if screen else widest
        view.setMinimumWidth(min(max(self.width(), widest + POPUP_MARGIN), limit))
        super().showPopup()

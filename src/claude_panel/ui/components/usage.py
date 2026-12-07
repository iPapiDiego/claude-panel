"""Usage gauges: a label, a percentage and a thin colored bar."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from claude_panel.core.usage import FIVE_HOUR, SEVEN_DAY, Gauge
from claude_panel.theme import fonts
from claude_panel.theme.palette import MUTED, TEXT, level_color


class UsageBar(QWidget):
    def __init__(self, label: str):
        super().__init__()
        self.label = label
        self.value: float | None = None
        self.setMinimumWidth(90)
        self._text_h = round(12 * fonts.pt(1))  # label row grows with the system font
        self.setFixedHeight(self._text_h + 14)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f"{label}: sin datos todavía")

    def set_gauge(self, gauge: Gauge) -> None:
        self.value = max(0.0, min(100.0, gauge.percent))
        extra = f"\n{gauge.detail}" if gauge.detail else ""
        self.setToolTip(f"{self.label}: {gauge.percent:.0f}% usado{extra}")
        self.update()

    def clear(self) -> None:
        self.value = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        p.setFont(fonts.ui(7.5))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(0, 1, w, self._text_h), Qt.AlignLeft | Qt.AlignVCenter, self.label)
        p.setPen(QColor(TEXT))
        p.setFont(fonts.ui(7.5, QFont.DemiBold))
        value = "–" if self.value is None else f"{self.value:.0f}%"
        p.drawText(QRectF(0, 1, w, self._text_h), Qt.AlignRight | Qt.AlignVCenter, value)
        track = QPainterPath()
        track.addRoundedRect(QRectF(0, self._text_h + 5, w, 4), 2, 2)
        p.fillPath(track, QColor("#3d3c38"))
        if self.value:
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(0, self._text_h + 5, max(4.0, w * self.value / 100), 4), 2, 2)
            p.fillPath(bar, QColor(level_color(self.value)))
        p.end()


class UsageStrip(QWidget):
    """Row with the three gauges: Contexto, 5 h, Semana."""

    def __init__(self):
        super().__init__()
        self.context = UsageBar("Contexto")
        self.bars = {FIVE_HOUR: UsageBar("5 h"), SEVEN_DAY: UsageBar("Semana")}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 2, 16, 8)
        lay.setSpacing(18)
        for bar in (self.context, *self.bars.values()):
            lay.addWidget(bar)

    def set_limits(self, gauges: dict[str, Gauge]) -> None:
        for key, gauge in gauges.items():
            if key in self.bars:
                self.bars[key].set_gauge(gauge)

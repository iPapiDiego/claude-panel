"""Usage gauges: a label, a percentage and a thin colored bar."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from claude_panel.core.usage import FIVE_HOUR, SEVEN_DAY, Gauge, Tokens, short_count, tokens_detail
from claude_panel.theme import fonts, palette
from claude_panel.theme.palette import MUTED, TEXT, level_color


class UsageBar(QWidget):
    def __init__(self, label: str, levels: bool = True):
        super().__init__()
        self.label = label
        self.levels = levels  # context: green/yellow/red; the plan limits: the provider's accent
        self.value: float | None = None
        self.setMinimumWidth(90)
        self._text_h = round(12 * fonts.pt(1))  # label row grows with the system font
        self.setFixedHeight(self._text_h + 14)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f"{label}: sin datos todavía")

    def set_gauge(self, gauge: Gauge) -> None:
        self.value = max(0.0, min(100.0, gauge.percent))
        extra = f"\n{gauge.detail}" if gauge.detail else ""
        self.setToolTip(f"{self.label}: {self.value:.0f}% usado{extra}")  # the bar never says more than 100 %
        self.update()

    def clear(self) -> None:
        self.value = None
        self.update()

    def refresh_theme(self) -> None:
        """The accent may have changed (another provider): the plan bars are painted with it."""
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
        p.fillPath(track, QColor(palette.USAGE_TRACK))
        if self.value:
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(0, self._text_h + 5, max(4.0, w * self.value / 100), 4), 2, 2)
            color = level_color(self.value) if self.levels else palette.accent()
            p.fillPath(bar, QColor(color))
        p.end()


class TokensLabel(QLabel):
    """«Tokens 12,3 k ↑ · 1,4 k ↓»: what the chat has sent and received. The arrows take the accent of the provider."""

    def __init__(self):
        super().__init__()
        self.tokens = Tokens()
        self.setFont(fonts.ui(7.5))
        self.setTextFormat(Qt.RichText)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setFixedHeight(round(12 * fonts.pt(1)) + 14)
        self.setAlignment(Qt.AlignRight | Qt.AlignTop)
        self.refresh_theme()

    def set_tokens(self, tokens: Tokens) -> None:
        self.tokens = tokens
        self.refresh_theme()

    def refresh_theme(self) -> None:
        """The text is drawn again: the arrows have the accent of the provider that is active now."""
        accent = palette.accent()
        sent, received = short_count(self.tokens.sent), short_count(self.tokens.output)
        self.setText(
            f"<span style='color:{MUTED}'>Tokens</span> <span style='color:{TEXT}'><b>{sent}</b></span>"
            f"<span style='color:{accent}'> ↑</span><span style='color:{MUTED}'> · </span>"
            f"<span style='color:{TEXT}'><b>{received}</b></span><span style='color:{accent}'> ↓</span>"
        )
        self.setToolTip(tokens_detail(self.tokens))


class UsageStrip(QWidget):
    """Row of gauges. With the Claude subscription: Contexto, 5 h and Semana (the limits of the plan).

    With any other provider (also Claude by API key) there are no such limits: Contexto and the tokens of the chat.
    """

    def __init__(self):
        super().__init__()
        self.context = UsageBar("Contexto")
        self.bars = {FIVE_HOUR: UsageBar("5 h", levels=False), SEVEN_DAY: UsageBar("Semana", levels=False)}
        self.tokens = TokensLabel()
        self.subscription = True
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 2, 16, 8)
        lay.setSpacing(18)
        for bar in (self.context, *self.bars.values()):
            lay.addWidget(bar)
        lay.addWidget(self.tokens)
        self.set_subscription(True)

    def set_subscription(self, subscription: bool) -> None:
        """Show the limits of the plan (subscription) or the tokens of the chat (anything else)."""
        self.subscription = subscription
        for bar in self.bars.values():
            bar.setVisible(subscription)
            if not subscription:
                bar.clear()
        self.tokens.setVisible(not subscription)
        if subscription:
            self.tokens.set_tokens(Tokens())

    def set_limits(self, gauges: dict[str, Gauge]) -> None:
        if not self.subscription:  # nothing of claude.ai applies to another provider
            return
        for key, gauge in gauges.items():
            if key in self.bars:
                self.bars[key].set_gauge(gauge)

    def set_tokens(self, tokens: Tokens) -> None:
        self.tokens.set_tokens(tokens)

    def refresh_theme(self) -> None:
        for bar in (self.context, *self.bars.values()):
            bar.refresh_theme()
        self.tokens.refresh_theme()

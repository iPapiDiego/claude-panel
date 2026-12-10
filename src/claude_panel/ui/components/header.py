"""Window header: logo, title, status and buttons. Drag it to move the window."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from claude_panel.core import providers
from claude_panel.theme import fonts, palette
from claude_panel.theme.icons import hover_icon, icon, provider_icon
from claude_panel.theme.palette import DISABLED, MUTED, TEXT
from claude_panel.ui.helpers import icon_button


class Header(QFrame):
    companion_toggled = Signal(bool)
    history_toggled = Signal(bool)
    settings_toggled = Signal(bool)
    new_chat = Signal()
    close_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("header")
        self._provider_name = "Claude"
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 6, 6)
        lay.setSpacing(0)  # tight: at the compact width a long status must fit beside five buttons
        self._provider = providers.CLAUDE
        self._logo = QLabel()
        self._logo.setPixmap(provider_icon(self._provider.id, 18).pixmap(18, 18))
        self._title = QLabel("Claude")
        self._title.setObjectName("title")
        self._dot = QLabel("●")
        self._status = QLabel("")
        self._status.setObjectName("status")
        self.companion = icon_button("eye", self._companion_tip())
        self.companion.setCheckable(True)
        self.companion.toggled.connect(self._companion_changed)
        self._eye_available = True
        self.history = icon_button("history", "Conversaciones anteriores")
        self.history.setCheckable(True)
        self.history.toggled.connect(self.history_toggled.emit)
        self.settings = icon_button("settings", "Ajustes y cuenta")
        self.settings.setCheckable(True)
        self.settings.toggled.connect(self.settings_toggled.emit)
        self.update_dot = QLabel("●", self.settings)  # there is a new version (see ui/app_updates.py)
        self._paint_dot()
        self.update_dot.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.update_dot.move(self.settings.sizeHint().width() - self.update_dot.sizeHint().width() - 2, 1)
        self.update_dot.hide()
        new = icon_button("plus", "Nuevo chat")
        new.clicked.connect(self.new_chat.emit)
        self.close_button = icon_button(
            "close", "Cerrar (el chat se termina)", "close", 16, MUTED, palette.LIGHT_ON_ACCENT
        )
        self.close_button.clicked.connect(self.close_requested.emit)
        lay.addWidget(self._logo)
        lay.addSpacing(6)
        lay.addWidget(self._title)
        lay.addSpacing(7)
        lay.addWidget(self._dot)
        lay.addSpacing(3)
        lay.addWidget(self._status)
        lay.addStretch()
        lay.addWidget(self.companion)
        lay.addWidget(self.history)
        lay.addWidget(self.settings)
        lay.addWidget(new)
        lay.addWidget(self.close_button)

    def _companion_tip(self) -> str:
        return f"Modo acompañar: {self._provider_name} sabe qué app tienes delante y puede mirarla"

    def set_provider(self, provider: providers.Provider) -> None:
        """The title and the logo say who is answering."""
        self._provider, self._provider_name = provider, provider.name
        self._title.setText(provider.name)
        self._logo.setPixmap(provider_icon(provider.id, 18).pixmap(18, 18))
        if self.companion.isEnabled():  # if it is off, the reason (set_vision) is the useful tooltip
            self.companion.setToolTip(self._companion_tip())

    def set_provider_name(self, name: str) -> None:
        """Only the title (for a name that is not in the registry)."""
        self._provider_name = name
        self._title.setText(name)
        if self.companion.isEnabled():
            self.companion.setToolTip(self._companion_tip())

    def set_vision(self, sees: bool, reason: str = "") -> None:
        """The eye takes screenshots: off, crossed out and dim, with the reason, when the model does not see images."""
        self._eye_available = sees
        self.companion.setEnabled(sees)
        self.companion.setCursor(Qt.PointingHandCursor if sees else Qt.ArrowCursor)
        self.companion.setToolTip(self._companion_tip() if sees else f"Modo acompañar apagado: {reason}")
        self._paint_eye()

    def _paint_eye(self) -> None:
        if not self._eye_available:
            off = icon("eye-off", DISABLED, 18)  # not the eye of a button that works: another shape and a dimmer grey
            self.companion.setIcon(off)
        else:
            accent = palette.accent()
            on = self.companion.isChecked()
            self.companion.setIcon(hover_icon("eye", *((accent, accent) if on else (MUTED, TEXT))))

    def _paint_dot(self) -> None:
        self.update_dot.setStyleSheet(f"color:{palette.accent()}; font-size:{fonts.pt(6)}pt; background:transparent;")

    def refresh_theme(self) -> None:
        """The accent changed (another provider): what is drawn with it, again."""
        self._paint_dot()
        self._paint_eye()

    def _companion_changed(self, on: bool) -> None:
        self._paint_eye()  # it stays in the accent while it is on
        self.companion_toggled.emit(on)

    def set_close_hint(self, text: str) -> None:
        self.close_button.setToolTip(text)

    def set_update_badge(self, visible: bool) -> None:
        self.update_dot.setVisible(visible)
        self.settings.setToolTip("Ajustes y cuenta · hay una versión nueva" if visible else "Ajustes y cuenta")

    def show_chat(self) -> None:
        """Uncheck history and settings (back to the conversation)."""
        self.history.setChecked(False)
        self.settings.setChecked(False)

    def set_status(self, text: str, color: str) -> None:
        self._status.setText(text)
        self._dot.setStyleSheet(f"color:{color}; font-size:{fonts.pt(8)}pt;")

    def mousePressEvent(self, e):
        handle = self.window().windowHandle()
        if e.button() == Qt.LeftButton and handle:
            handle.startSystemMove()
        super().mousePressEvent(e)

"""Window header: logo, title, status and buttons. Drag it to move the window."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from claude_panel.config import APP_ICON
from claude_panel.theme import fonts
from claude_panel.theme.icons import hover_icon
from claude_panel.theme.palette import ACCENT, MUTED, TEXT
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
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 6, 6)
        lay.setSpacing(0)  # tight: at the compact width a long status must fit beside five buttons
        logo = QLabel()
        logo.setPixmap(QIcon(str(APP_ICON)).pixmap(18, 18))
        title = QLabel("Claude")
        title.setObjectName("title")
        self._dot = QLabel("●")
        self._status = QLabel("")
        self._status.setObjectName("status")
        self.companion = icon_button("eye", "Modo acompañar: Claude sabe qué app tienes delante y puede mirarla")
        self.companion.setCheckable(True)
        self.companion.toggled.connect(self._companion_changed)
        self.history = icon_button("history", "Conversaciones anteriores")
        self.history.setCheckable(True)
        self.history.toggled.connect(self.history_toggled.emit)
        self.settings = icon_button("settings", "Ajustes y cuenta")
        self.settings.setCheckable(True)
        self.settings.toggled.connect(self.settings_toggled.emit)
        self.update_dot = QLabel("●", self.settings)  # there is a new version (see ui/app_updates.py)
        self.update_dot.setStyleSheet(f"color:{ACCENT}; font-size:{fonts.pt(6)}pt; background:transparent;")
        self.update_dot.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.update_dot.move(self.settings.sizeHint().width() - self.update_dot.sizeHint().width() - 2, 1)
        self.update_dot.hide()
        new = icon_button("plus", "Nuevo chat")
        new.clicked.connect(self.new_chat.emit)
        self.close_button = icon_button("close", "Cerrar (el chat se termina)", "close", 16, MUTED, "#ffffff")
        self.close_button.clicked.connect(self.close_requested.emit)
        lay.addWidget(logo)
        lay.addSpacing(6)
        lay.addWidget(title)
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

    def _companion_changed(self, on: bool) -> None:
        colors = (ACCENT, ACCENT) if on else (MUTED, TEXT)  # it stays orange while it is on
        self.companion.setIcon(hover_icon("eye", *colors))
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

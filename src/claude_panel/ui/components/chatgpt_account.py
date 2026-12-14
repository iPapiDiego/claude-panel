"""ChatGPT account controls shared by Settings and the chat sign-in card."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from claude_panel.core.text import soft_breaks
from claude_panel.system.codex_auth import SIGN_IN, ChatGPTStatus
from claude_panel.ui.components.flow_layout import FlowLayout
from claude_panel.ui.helpers import AccentIcon


class ChatGPTControls(QFrame):
    requested = Signal(str)

    def __init__(self, *, card: bool = False):
        super().__init__()
        self.setObjectName("permission" if card else "chatgptAccount")
        col = QVBoxLayout(self)
        margins = (14, 12, 14, 12) if card else (0, 0, 0, 0)
        col.setContentsMargins(*margins)
        col.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(AccentIcon("user"), 0, Qt.AlignTop)
        title = QLabel("Cuenta de ChatGPT")
        title.setObjectName("sectionTitle")
        head.addWidget(title, 1)
        col.addLayout(head)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        col.addWidget(self.status)
        buttons = QFrame()
        row = FlowLayout(buttons, spacing=8)
        self.buttons = {}
        for action, label, style in (
            ("login", "Iniciar sesión", "allow"),
            ("cancel", "Cancelar", "secondary"),
            ("check", "Comprobar sesión", "secondary"),
            ("logout", "Cerrar sesión en Estrela", "danger"),
        ):
            if card and action == "logout":
                continue
            button = QPushButton(label)
            button.setObjectName(style)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, action=action: self.requested.emit(action))
            self.buttons[action] = button
            row.addWidget(button)
        self._buttons_row = buttons
        col.addWidget(buttons)
        self.show_status(ChatGPTStatus())

    def show_status(self, status: ChatGPTStatus, *, chat_busy: bool = False) -> None:
        if status.signed_in:
            account = status.account
            name = soft_breaks(account.email) if account.email else "Sesión iniciada"
            self.status.setText(f"{name} · Plan {account.plan}" if account.plan else name)
        else:
            self.status.setText(status.message or SIGN_IN)
        action = {
            "signed_out": "login",
            "signing_in": "cancel",
            "signed_in": "logout",
            "suspended": "check",
            "error": "check",
        }.get(status.phase)
        for name, button in self.buttons.items():
            button.setVisible(name == action)
            button.setEnabled(name != "logout" or not chat_busy)
        self._buttons_row.setVisible(action in self.buttons)

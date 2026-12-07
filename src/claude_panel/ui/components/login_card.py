"""Card shown in the chat when this PC has no Claude Code login."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from claude_panel.theme import fonts
from claude_panel.theme.icons import icon
from claude_panel.theme.palette import ACCENT


class LoginCard(QFrame):
    login_requested = Signal()

    def __init__(self, detail: str = ""):
        super().__init__()
        self.setObjectName("permission")  # same look as the permission card
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        pic = QLabel()
        pic.setPixmap(icon("user", ACCENT, 16).pixmap(16, 16))
        title = QLabel("No has iniciado sesión en Claude")
        title.setFont(fonts.ui(10, QFont.DemiBold))
        head.addWidget(pic, 0, Qt.AlignTop)
        head.addWidget(title, 1)
        lay.addLayout(head)
        text = QLabel(
            detail
            or "El chat usa la cuenta de Claude Code de esta PC. Se abrirá Konsole y luego el "
            "navegador para entrar con tu cuenta; al cerrar Konsole el chat se conecta solo."
        )
        text.setWordWrap(True)
        text.setObjectName("muted")
        lay.addWidget(text)
        row = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("muted")
        row.addWidget(self.status)
        row.addStretch()
        self.button = QPushButton("Iniciar sesión")
        self.button.setObjectName("allow")
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.clicked.connect(self._clicked)
        row.addWidget(self.button)
        lay.addLayout(row)

    def _clicked(self) -> None:
        self.button.setEnabled(False)
        self.status.setText("Esperando a que termines en Konsole…")
        self.login_requested.emit()

    def reset(self, message: str) -> None:
        self.button.setEnabled(True)
        self.status.setText(message)

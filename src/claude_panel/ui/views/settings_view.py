"""Settings screen. For now: the Claude account section."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from claude_panel.core.account import AccountStatus
from claude_panel.theme.fonts import SERIF, pt
from claude_panel.theme.icons import icon
from claude_panel.theme.palette import ACCENT


class SettingsView(QWidget):
    login_requested = Signal()
    logout_requested = Signal()
    refresh_requested = Signal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 4, 16, 12)
        lay.setSpacing(12)
        title = QLabel("Ajustes")
        title.setStyleSheet(f"font-family:'{SERIF}'; font-size:{pt(12)}pt; padding: 4px 6px;")
        lay.addWidget(title)

        section = QFrame()
        section.setObjectName("section")
        col = QVBoxLayout(section)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = QLabel()
        pic.setPixmap(icon("user", ACCENT, 16).pixmap(16, 16))
        heading = QLabel("Cuenta de Claude")
        heading.setObjectName("sectionTitle")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        col.addLayout(head)
        self._email = QLabel("Comprobando…")
        self._email.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._details = QLabel("")
        self._details.setObjectName("muted")
        self._details.setWordWrap(True)
        col.addWidget(self._email)
        col.addWidget(self._details)
        note = QLabel(
            "Es la sesión de Claude Code de esta PC (la misma de la terminal). La app no guarda contraseñas ni claves."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        col.addWidget(note)

        buttons = QHBoxLayout()
        self._status = QLabel("")
        self._status.setObjectName("muted")
        buttons.addWidget(self._status, 1)
        self._logout = QPushButton("Cerrar sesión")
        self._logout.setObjectName("danger")
        self._logout.clicked.connect(self._logout_clicked)
        self._login = QPushButton("Iniciar sesión")
        self._login.setObjectName("allow")
        self._login.clicked.connect(self._login_clicked)
        for b in (self._logout, self._login):
            b.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(b)
        col.addLayout(buttons)
        lay.addWidget(section)
        lay.addStretch()
        self._confirming = False

    def show_status(self, status: AccountStatus) -> None:
        self._confirming = False
        self._logout.setText("Cerrar sesión")
        self._login.setEnabled(True)
        self._logout.setEnabled(True)
        self._status.setText(status.error)
        if status.logged_in:
            self._email.setText(status.email or "Sesión iniciada")
            parts = [p for p in (status.organization, f"Plan {status.plan}" if status.plan else "") if p]
            if status.expires_at:
                parts.append(f"sesión válida hasta el {status.expires_at:%d/%m/%Y}")
            self._details.setText(" · ".join(parts))
            self._login.setText("Cambiar de cuenta")
            self._logout.show()
        else:
            self._email.setText("Sin sesión")
            self._details.setText("Inicia sesión con tu cuenta de Claude (Pro, Max o Team).")
            self._login.setText("Iniciar sesión")
            self._logout.hide()

    def _login_clicked(self) -> None:
        self._login.setEnabled(False)
        self._status.setText("Esperando a que termines en Konsole…")
        self.login_requested.emit()

    def _logout_clicked(self) -> None:
        if not self._confirming:  # two clicks: avoid logging out by accident
            self._confirming = True
            self._logout.setText("¿Seguro? Confirmar")
            QTimer.singleShot(4000, self._cancel_confirm)
            return
        self._logout.setEnabled(False)
        self._status.setText("Cerrando sesión…")
        self.logout_requested.emit()

    def _cancel_confirm(self) -> None:
        if self._confirming:
            self._confirming = False
            self._logout.setText("Cerrar sesión")

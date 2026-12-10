"""Ajustes > Inicio: the box «Abrir al iniciar sesión», where there is no packaged app (Linux, macOS from the repo)."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from claude_panel.ui.components.wrap_check import WrapCheckBox
from claude_panel.ui.helpers import AccentIcon


class LoginSection(QFrame):
    login_toggled = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("section")
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        heading = QLabel("Inicio")
        heading.setObjectName("sectionTitle")
        head.addWidget(AccentIcon("download"))
        head.addWidget(heading, 1)
        col.addLayout(head)
        self.start_at_login = WrapCheckBox("Abrir al iniciar sesión")
        self.start_at_login.toggled.connect(self.login_toggled.emit)
        col.addWidget(self.start_at_login)
        self.note = QLabel("Arranca oculta: la ventana se abre con el icono de la bandeja o con el atajo.")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        col.addWidget(self.note)

    def set_start_at_login(self, enabled: bool) -> None:
        """Show what is really on disk, without sending `login_toggled`."""
        self.start_at_login.blockSignals(True)
        self.start_at_login.setChecked(enabled)
        self.start_at_login.blockSignals(False)

    def disable(self, reason: str) -> None:
        """It cannot work from here: the box is off and the reason is its tooltip (and the note)."""
        self.start_at_login.setEnabled(False)
        self.start_at_login.setToolTip(reason)
        self.note.setText(reason)

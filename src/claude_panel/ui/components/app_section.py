"""Ajustes > Aplicación, only in the packaged macOS app: start at login and updates."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from claude_panel.theme.icons import icon
from claude_panel.theme.palette import ACCENT

NOTES_LIMIT = 1500  # characters of the release notes


class AppSection(QFrame):
    login_toggled = Signal(bool)
    check_requested = Signal()
    install_requested = Signal()
    auto_update_toggled = Signal(bool)

    def __init__(self, current: str):
        super().__init__()
        self.setObjectName("section")
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = QLabel()
        pic.setPixmap(icon("download", ACCENT, 16).pixmap(16, 16))
        heading = QLabel("Aplicación")
        heading.setObjectName("sectionTitle")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        col.addLayout(head)
        self.start_at_login = QCheckBox("Abrir al iniciar sesión")
        self.start_at_login.toggled.connect(self.login_toggled.emit)
        col.addWidget(self.start_at_login)
        note = QLabel("Arranca oculta: solo el icono en la barra de menús.")
        self.auto_update = QCheckBox("Instalar actualizaciones automáticamente")
        self.auto_update.toggled.connect(self.auto_update_toggled.emit)
        auto_note = QLabel("Se descarga sola y se instala al salir o cuando Claude no está trabajando")
        self.version = QLabel(f"Versión {current}")
        self.status = QLabel("")
        self.notes = QLabel("")
        self.notes.setTextFormat(Qt.PlainText)  # the notes come from the internet
        self.notes.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.notes.hide()
        for label in (note, auto_note, self.notes):
            label.setObjectName("muted")
        for widget in (note, self.auto_update, auto_note, self.version, self.status, self.notes):
            if isinstance(widget, QLabel):
                widget.setWordWrap(True)
            col.addWidget(widget)
        buttons = QHBoxLayout()
        self.check = QPushButton("Buscar actualizaciones")
        self.check.setObjectName("secondary")
        self.check.clicked.connect(self.check_requested.emit)
        self.update_button = QPushButton("Actualizar")
        self.update_button.setObjectName("allow")
        self.update_button.clicked.connect(self.install_requested.emit)
        self.update_button.hide()
        buttons.addStretch()
        for button in (self.check, self.update_button):
            button.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(button)
        col.addLayout(buttons)

    def set_start_at_login(self, enabled: bool) -> None:
        self.start_at_login.blockSignals(True)
        self.start_at_login.setChecked(enabled)
        self.start_at_login.blockSignals(False)

    def set_auto_update(self, enabled: bool) -> None:
        self.auto_update.blockSignals(True)
        self.auto_update.setChecked(enabled)
        self.auto_update.blockSignals(False)

    def show_ready(self, version: str) -> None:
        """Downloaded and checked: only the restart is left."""
        self.show_status(f"Lista para instalar: versión {version}")
        self.set_installing(False)
        self.update_button.show()

    def show_status(self, text: str) -> None:
        self.status.setText(text)

    def set_checking(self, checking: bool) -> None:
        self.check.setEnabled(not checking)
        if checking:
            self.show_status("Buscando…")

    def set_installing(self, installing: bool) -> None:
        self.check.setEnabled(not installing)
        self.update_button.setEnabled(not installing)

    def show_available(self, version: str, notes: str) -> None:
        self.show_status(f"Versión {version} disponible")
        self.notes.setText(notes if len(notes) <= NOTES_LIMIT else notes[:NOTES_LIMIT] + "…")
        self.notes.setVisible(bool(notes))
        self.update_button.show()

    def show_up_to_date(self) -> None:
        self.show_status("Tienes la última versión.")
        self.notes.hide()
        self.update_button.hide()

    def disable(self, reason: str) -> None:
        """Nothing here works from where the app is."""
        self.show_status(reason)
        self.start_at_login.setEnabled(False)
        self.auto_update.setEnabled(False)
        self.check.setEnabled(False)

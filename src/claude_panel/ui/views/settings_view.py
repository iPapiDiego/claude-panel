"""Settings screen: Claude account and connectors (MCP)."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from claude_panel import config
from claude_panel.core import window_size
from claude_panel.core.account import AccountStatus
from claude_panel.theme.fonts import pt, serif_family
from claude_panel.theme.icons import icon
from claude_panel.theme.palette import ACCENT, GREEN, MUTED, YELLOW
from claude_panel.ui.components.smooth_scroll import SmoothScroll

_MCP_STATES = {
    "connected": ("conectado", GREEN),
    "needs-auth": ("falta autorizar", YELLOW),
    "pending": ("conectando", YELLOW),
    "disabled": ("desactivado", MUTED),
}


class SettingsView(QWidget):
    login_requested = Signal()
    logout_requested = Signal()
    refresh_requested = Signal()
    mcp_refresh_requested = Signal()
    auto_read_only_changed = Signal(bool)
    screen_settings_requested = Signal()  # macOS only
    window_size_changed = Signal(str, str)  # (width key, height mode)

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # content wraps to the width
        self._smooth = SmoothScroll(scroll)
        self._scroll = scroll
        body = QWidget()
        scroll.setWidget(body)
        outer.addWidget(scroll)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(16, 4, 16, 12)
        lay.setSpacing(12)
        title = QLabel("Ajustes")
        title.setStyleSheet(f"font-family:'{serif_family()}'; font-size:{pt(12)}pt; padding: 4px 6px;")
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
        lay.addWidget(self._build_window())
        lay.addWidget(self._build_permissions())
        if config.PLATFORM == "macos":  # Linux asks no permission to look at the screen
            lay.addWidget(self._build_screen())
        lay.addWidget(self._build_mcp())
        lay.addStretch()
        self._sections = lay
        self._confirming = False

    def add_section(self, section: QWidget) -> None:
        """Below the others (the packaged app adds its own)."""
        self._sections.insertWidget(self._sections.count() - 1, section)  # before the stretch

    def reveal(self, section: QWidget) -> None:
        """Scroll so that section is in sight (once the page has its size)."""
        QTimer.singleShot(0, lambda: self._scroll.ensureWidgetVisible(section))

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

    def _build_window(self) -> QFrame:
        section = QFrame()
        section.setObjectName("section")
        col = QVBoxLayout(section)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = QLabel()
        pic.setPixmap(icon("window", ACCENT, 16).pixmap(16, 16))
        heading = QLabel("Ventana")
        heading.setObjectName("sectionTitle")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        col.addLayout(head)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        self.width_combo = QComboBox()
        for key, (label, px) in window_size.WIDTHS.items():
            self.width_combo.addItem(f"{label} ({px} px)", key)
        self.height_combo = QComboBox()
        for key, label in window_size.HEIGHTS.items():
            self.height_combo.addItem(label, key)
        for combo in (self.width_combo, self.height_combo):
            combo.setObjectName("setting")
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)  # long labels must not widen the page
            combo.setCursor(Qt.PointingHandCursor)
            combo.currentIndexChanged.connect(self._window_size_changed)
        form.addRow("Ancho", self.width_combo)
        form.addRow("Alto", self.height_combo)
        col.addLayout(form)
        note = QLabel("También puedes estirarla con el mouse desde los bordes.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        col.addWidget(note)
        return section

    def set_window_size(self, width: str, height: str) -> None:
        for combo, value in ((self.width_combo, width), (self.height_combo, height)):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(value)))
            combo.blockSignals(False)

    def _window_size_changed(self) -> None:
        self.window_size_changed.emit(self.width_combo.currentData(), self.height_combo.currentData())

    def _build_permissions(self) -> QFrame:
        section = QFrame()
        section.setObjectName("section")
        col = QVBoxLayout(section)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = QLabel()
        pic.setPixmap(icon("lock", ACCENT, 16).pixmap(16, 16))
        heading = QLabel("Permisos")
        heading.setObjectName("sectionTitle")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        col.addLayout(head)
        self.auto_read_only = QCheckBox("Aprobar solos los comandos de solo lectura")
        self.auto_read_only.setChecked(True)
        self.auto_read_only.toggled.connect(self.auto_read_only_changed.emit)
        col.addWidget(self.auto_read_only)
        note = QLabel(
            f"Por ejemplo {config.READ_ONLY_EXAMPLES}. Lo que cambia algo "
            "(instalar, borrar, escribir archivos, reiniciar servicios) sigue pidiendo permiso. "
            "El modo general se elige con el candado junto a la caja de texto."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        col.addWidget(note)
        return section

    def _build_screen(self) -> QFrame:
        section = QFrame()
        section.setObjectName("section")
        col = QVBoxLayout(section)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = QLabel()
        pic.setPixmap(icon("eye", ACCENT, 16).pixmap(16, 16))
        heading = QLabel("Ver la pantalla")
        heading.setObjectName("sectionTitle")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        col.addLayout(head)
        row = QHBoxLayout()
        self.screen_status = QLabel("")
        self.screen_button = QPushButton("Abrir Ajustes")
        self.screen_button.setObjectName("secondary")
        self.screen_button.setCursor(Qt.PointingHandCursor)
        self.screen_button.clicked.connect(self.screen_settings_requested)
        row.addWidget(QLabel("Grabación de pantalla:"))
        row.addWidget(self.screen_status, 1)
        row.addWidget(self.screen_button)
        col.addLayout(row)
        note = QLabel(
            "Sin ese permiso Claude no ve los títulos de las ventanas ni puede mirar la pantalla. "
            "Después de concederlo, vuelve a abrir la app. Como no está firmada por Apple, tras actualizarla "
            "macOS puede volver a pedir el permiso."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        col.addWidget(note)
        return section

    def show_screen_access(self, granted: bool) -> None:
        self.screen_status.setText("concedido" if granted else "falta permiso")
        self.screen_status.setStyleSheet(f"color:{GREEN if granted else YELLOW};")

    def _build_mcp(self) -> QFrame:
        section = QFrame()
        section.setObjectName("section")
        col = QVBoxLayout(section)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = QLabel()
        pic.setPixmap(icon("tool", ACCENT, 16).pixmap(16, 16))
        heading = QLabel("Conectores (MCP)")
        heading.setObjectName("sectionTitle")
        refresh = QPushButton("Actualizar")
        refresh.setObjectName("secondary")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.request_mcp)
        head.addWidget(pic)
        head.addWidget(heading, 1)
        head.addWidget(refresh)
        col.addLayout(head)
        self._mcp = QLabel("Pulsa Actualizar para ver los conectores.")
        self._mcp.setWordWrap(True)
        self._mcp.setTextFormat(Qt.RichText)
        col.addWidget(self._mcp)
        note = QLabel(
            "Claude usa los conectores de tu cuenta de claude.ai (Ajustes > Conectores en claude.ai) "
            "y los que agregues en la terminal con «claude mcp add --scope user …». "
            "Los programas de terminal (gh, git, etc.) los usa directamente."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        col.addWidget(note)
        return section

    def request_mcp(self) -> None:
        self._mcp.setText("Consultando…")
        self.mcp_refresh_requested.emit()

    def show_mcp(self, servers: list[tuple[str, str]] | None) -> None:
        if servers is None:
            self._mcp.setText("No pude consultar los conectores (¿Claude está conectado?).")
            return
        if not servers:
            self._mcp.setText("No hay conectores.")
            return
        rows = []
        for name, status in sorted(servers, key=lambda s: (s[1] != "connected", s[0].lower())):
            text, color = _MCP_STATES.get(status, ("error", "#ff9f8f"))
            rows.append(f'{name.removeprefix("claude.ai ")} <span style="color:{color}">· {text}</span>')
        self._mcp.setText("<br>".join(rows))

    def _login_clicked(self) -> None:
        self._login.setEnabled(False)
        self._status.setText(config.LOGIN_WAITING)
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

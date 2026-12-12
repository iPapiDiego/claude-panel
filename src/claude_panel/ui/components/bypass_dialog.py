"""«Permiso global (Bypass)»: what Claude may do without asking, to be accepted before it can."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QLayout, QPushButton, QVBoxLayout, QWidget

from claude_panel import config
from claude_panel.system.bundle import APP_NAME
from claude_panel.theme.icons import icon
from claude_panel.theme.palette import RED

WIDTH = 380
TITLE = "Permiso global (Bypass)"
ACTIONS = (
    "Leer, crear, editar y borrar archivos.",
    "Ejecutar comandos.",
    "Controlar otras apps: escribir y enviar mensajes o hacer clic (por ejemplo, en WhatsApp o Word).",
    "Mirar tu pantalla.",
)


class BypassDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, who: str = APP_NAME):
        super().__init__(parent)
        self.setObjectName("bypass")
        self.setWindowTitle(TITLE)
        self.setWindowFlag(Qt.WindowStaysOnTopHint)  # as the chat window, which would cover it
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 18, 20, 16)
        col.setSpacing(10)
        col.setSizeConstraint(QLayout.SetFixedSize)  # as tall as the wrapped text needs

        head = QHBoxLayout()
        head.setSpacing(8)
        sign = QLabel()
        sign.setPixmap(icon("warning", RED, 20).pixmap(20, 20))
        title = QLabel(TITLE)
        title.setObjectName("sectionTitle")
        head.addWidget(sign)
        head.addWidget(title, 1)
        col.addLayout(head)

        items = "".join(f"<li>{action}</li>" for action in ACTIONS)
        for text in (
            f'{who} podrá, <b>SIN preguntarte</b>:<ul style="-qt-list-indent:0; margin:6px 0 0 14px">{items}</ul>',
            "Si lee una página, un archivo o un mensaje con instrucciones maliciosas, podría seguirlas. "
            "Al activarlo, aceptas esas consecuencias.",
            f"Los comandos de root ({config.ROOT_PROMPT}) seguirán pidiendo tu contraseña. "
            "Puedes volver a «Preguntar» cuando quieras con el candado.",
        ):
            label = QLabel(text)
            label.setTextFormat(Qt.RichText)
            label.setWordWrap(True)
            label.setFixedWidth(WIDTH)
            col.addWidget(label)

        self.accept_risks = QCheckBox("Entiendo los riesgos y los acepto")
        self.remember = QCheckBox("Recordarlo al abrir la app")
        self.remember.setChecked(True)
        col.addWidget(self.accept_risks)
        col.addWidget(self.remember)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.cancel = QPushButton("Cancelar")
        self.cancel.setObjectName("secondary")
        self.cancel.setDefault(True)  # Enter must not turn it on
        self.cancel.clicked.connect(self.reject)
        self.activate = QPushButton("Activar")
        self.activate.setObjectName("danger")
        self.activate.setAutoDefault(False)
        self.activate.setEnabled(False)
        self.activate.clicked.connect(self.accept)
        self.accept_risks.toggled.connect(self.activate.setEnabled)
        for button in (self.cancel, self.activate):
            button.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(button)
        col.addLayout(buttons)

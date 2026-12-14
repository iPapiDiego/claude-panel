"""«Usar <proveedor>»: what that provider does not support and where the data goes, shown before it is activated."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLayout, QPushButton, QVBoxLayout, QWidget

from claude_panel.core import providers
from claude_panel.theme.icons import icon
from claude_panel.theme.palette import YELLOW

WIDTH = 380


def privacy_text(provider: providers.Provider) -> str:
    if provider.engine == providers.CODEX_ENGINE:
        where = "OpenAI"
    else:
        where = "Anthropic" if provider.native_models else provider.name
    return (
        "Tus mensajes, las capturas de pantalla que se le muestren y las notas de memoria (lo que el panel aprende "
        f"de ti) se envían a <b>{where}</b>, con las condiciones y la privacidad de {where}."
    )


class LimitationsDialog(QDialog):
    """Accepted with «Usar <proveedor>», rejected with «Cancelar» (the default: Enter does not activate)."""

    def __init__(self, provider: providers.Provider, parent: QWidget | None = None):
        super().__init__(parent)
        self.provider = provider
        self.setObjectName("limits")
        self.setWindowTitle(f"Usar {provider.name}")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)  # as BypassDialog: the chat window would cover it
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 18, 20, 16)
        col.setSpacing(10)
        col.setSizeConstraint(QLayout.SetFixedSize)

        head = QHBoxLayout()
        head.setSpacing(8)
        sign = QLabel()
        sign.setPixmap(icon("info", YELLOW, 20).pixmap(20, 20))
        title = QLabel(f"Antes de usar {provider.name}")
        title.setObjectName("sectionTitle")
        head.addWidget(sign)
        head.addWidget(title, 1)
        col.addLayout(head)

        self.limits = providers.limitations(provider)
        parts = [privacy_text(provider)]
        if self.limits:
            items = "".join(f"<li>{text}</li>" for text in self.limits)
            style = "-qt-list-indent:0; margin:6px 0 0 14px"
            intro = "" if provider.engine == providers.CODEX_ENGINE else f"Con {provider.name} <b>no</b> tendrás:"
            parts.insert(0, f'{intro}<ul style="{style}">{items}</ul>')
        for text in parts:
            label = QLabel(text)
            label.setTextFormat(Qt.RichText)
            label.setWordWrap(True)
            label.setFixedWidth(WIDTH)
            # Qt's sizeHint for wrapped rich text can be shorter than what the text needs at this width (a wide
            # system font): SetFixedSize would cut the last lines. The height it asks for is the minimum.
            label.setMinimumHeight(label.heightForWidth(WIDTH))
            col.addWidget(label)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.cancel = QPushButton("Cancelar")
        self.cancel.setObjectName("secondary")
        self.cancel.setDefault(True)
        self.cancel.clicked.connect(self.reject)
        self.use = QPushButton(f"Usar {provider.name}")
        self.use.setObjectName("allow")
        self.use.setAutoDefault(False)
        self.use.clicked.connect(self.accept)
        for button in (self.cancel, self.use):
            button.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(button)
        col.addLayout(buttons)


def confirm(provider: providers.Provider, parent: QWidget | None = None) -> bool:
    """Ask the user; True if they chose «Usar <proveedor>»."""
    return LimitationsDialog(provider, parent).exec() == QDialog.Accepted

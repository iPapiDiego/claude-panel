"""Empty-chat screen: logo and a big greeting (in the system font)."""

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from claude_panel.config import USER_NAME
from claude_panel.core import providers
from claude_panel.theme.fonts import pt, ui_family
from claude_panel.theme.icons import provider_icon
from claude_panel.theme.palette import MUTED, TEXT


def greeting(hour: int) -> str:
    return "Buenos días" if hour < 12 else ("Buenas tardes" if hour < 20 else "Buenas noches")


def hint_text(sees_images: bool, no_images_reason: str = "") -> str:
    """What the empty chat offers: images and the eye only where the model can see them."""
    if sees_images:
        return (
            "Pregúntame lo que quieras, pídeme cambios en tu sistema o mándame una captura de pantalla. "
            "Con el ojo de arriba encendido, la miro yo."
        )
    return (
        "Pregúntame lo que quieras o pídeme cambios en tu sistema. "
        f"{no_images_reason or 'Este modelo no ve imágenes.'} Cambia de modelo si necesitas imágenes."
    )


class Welcome(QWidget):
    def __init__(self, provider: providers.Provider = providers.CLAUDE, sees_images: bool = True, reason: str = ""):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 36, 10, 10)
        lay.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(provider_icon(provider.id, 34).pixmap(34, 34))
        logo.setAlignment(Qt.AlignCenter)
        hello = QLabel(f"{greeting(datetime.now().hour)}, {USER_NAME}")
        hello.setAlignment(Qt.AlignCenter)
        hello.setWordWrap(True)
        hello.setStyleSheet(f"font-family:'{ui_family()}'; font-size:{pt(19)}pt; font-weight:600; color:{TEXT};")
        self.hint = hint = QLabel(hint_text(sees_images, reason))
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{MUTED}; font-size:{pt(9.5)}pt;")
        for w in (logo, hello, hint):
            lay.addWidget(w)

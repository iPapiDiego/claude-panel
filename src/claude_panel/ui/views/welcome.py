"""Empty-chat screen: the big orb of Estrela and a greeting (in the system font)."""

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from claude_panel.config import USER_NAME
from claude_panel.theme.fonts import pt, ui_family
from claude_panel.theme.palette import MUTED, TEXT
from claude_panel.ui.components.orb import Orb

ORB_SIZE = 170
ORB_REST_PERIOD_S = 36.0  # the big orb turns calmly: each frame of it is a flush of the window
ORB_DETAIL = 0.35  # share of the pixels of the screen the layers of the big orb have (see Orb)


def greeting(hour: int) -> str:
    return "Buenos días" if hour < 12 else ("Buenas tardes" if hour < 20 else "Buenas noches")


def hint_text(sees_images: bool, no_images_reason: str = "", screen: bool = True) -> str:
    """What the empty chat offers: images only where the model can see them, the eye only where it can look."""
    if sees_images:
        offer = "Pregúntame lo que quieras, pídeme cambios en tu sistema o mándame una captura de pantalla."
        return f"{offer} Con el ojo de arriba encendido, la miro yo." if screen else offer
    return (
        "Pregúntame lo que quieras o pídeme cambios en tu sistema. "
        f"{no_images_reason or 'Este modelo no ve imágenes.'} Cambia de modelo si necesitas imágenes."
    )


class Welcome(QWidget):
    def __init__(self, sees_images: bool = True, reason: str = "", screen: bool = True):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 36, 10, 10)
        lay.setSpacing(10)
        # alive while the screen is shown (it stops by itself when it is not), calmly
        self.orb = Orb(ORB_SIZE, rest_period_s=ORB_REST_PERIOD_S, detail=ORB_DETAIL)
        hello = QLabel(f"{greeting(datetime.now().hour)}, {USER_NAME}")
        hello.setAlignment(Qt.AlignCenter)
        hello.setWordWrap(True)
        hello.setStyleSheet(f"font-family:'{ui_family()}'; font-size:{pt(19)}pt; font-weight:600; color:{TEXT};")
        self.hint = hint = QLabel(hint_text(sees_images, reason, screen))
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{MUTED}; font-size:{pt(9.5)}pt;")
        lay.addWidget(self.orb, 0, Qt.AlignHCenter)
        for w in (hello, hint):
            lay.addWidget(w)

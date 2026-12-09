"""Empty-chat screen: logo and a big serif greeting."""

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from claude_panel.config import APP_ICON, USER_NAME
from claude_panel.theme.fonts import pt, serif_family
from claude_panel.theme.palette import MUTED, TEXT


def greeting(hour: int) -> str:
    return "Buenos días" if hour < 12 else ("Buenas tardes" if hour < 20 else "Buenas noches")


class Welcome(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 36, 10, 10)
        lay.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(QIcon(str(APP_ICON)).pixmap(34, 34))
        logo.setAlignment(Qt.AlignCenter)
        hello = QLabel(f"{greeting(datetime.now().hour)}, {USER_NAME}")
        hello.setAlignment(Qt.AlignCenter)
        hello.setWordWrap(True)
        hello.setStyleSheet(f"font-family:'{serif_family()}'; font-size:{pt(19)}pt; color:{TEXT};")
        hint = QLabel(
            "Pregúntame lo que quieras, pídeme cambios en tu sistema o mándame una captura de pantalla. "
            "Con el ojo de arriba encendido, la miro yo."
        )
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{MUTED}; font-size:{pt(9.5)}pt;")
        for w in (logo, hello, hint):
            lay.addWidget(w)

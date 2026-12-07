"""Empty-chat screen: logo and a big serif greeting."""

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from claude_panel.config import APP_ICON, USER_NAME
from claude_panel.theme.palette import MUTED, SERIF, TEXT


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
        hello.setStyleSheet(f"font-family:'{SERIF}'; font-size:19pt; color:{TEXT};")
        hint = QLabel("Pregúntame lo que quieras, pídeme cambios en tu sistema\no mándame una captura de pantalla.")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(f"color:{MUTED}; font-size:9.5pt;")
        for w in (logo, hello, hint):
            lay.addWidget(w)

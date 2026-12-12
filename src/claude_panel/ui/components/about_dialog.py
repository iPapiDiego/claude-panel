"""«Acerca de Estrela»: who made it, the links and the versions, to copy into a report."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from claude_panel import config
from claude_panel.core import about
from claude_panel.theme import palette
from claude_panel.theme.fonts import pt, ui_family

WIDTH = 340
ICON_SIDE = 64


def _link(url: str, text: str) -> str:
    return f'<a href="{url}" style="color:{palette.accent()}">{text}</a>'


class AboutDialog(QDialog):
    def __init__(self, version: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("about")
        self.setWindowTitle(f"Acerca de {about.APP_NAME}")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)  # as the chat window, which would cover it
        self.setFixedWidth(WIDTH)
        self._info: about.Info | None = None
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 18, 20, 16)
        col.setSpacing(6)
        logo = QLabel()
        logo.setPixmap(QIcon(str(config.APP_ICON)).pixmap(ICON_SIDE, ICON_SIDE))
        name = QLabel(about.APP_NAME)
        name.setStyleSheet(f"font-family:'{ui_family()}'; font-size:{pt(16)}pt; font-weight:600;")
        self._version = QLabel(f"Versión {version}")
        self._version.setObjectName("muted")
        for label in (logo, name, self._version):
            label.setAlignment(Qt.AlignHCenter)
            col.addWidget(label)
        meaning = QLabel(about.MEANING)
        meaning.setObjectName("muted")
        meaning.setWordWrap(True)
        meaning.setAlignment(Qt.AlignHCenter)
        col.addWidget(meaning)
        col.addSpacing(6)
        for text in (
            f"Creado por {_link(about.PROFILE_URL, f'{about.AUTHOR} ({about.AUTHOR_HANDLE})')}",
            _link(about.LICENSE_URL, "Licencia MIT"),
            _link(about.REPOSITORY_URL, "Código en GitHub"),
        ):
            label = QLabel(text)
            label.setTextFormat(Qt.RichText)
            label.setOpenExternalLinks(True)
            label.setAlignment(Qt.AlignHCenter)
            col.addWidget(label)
        col.addSpacing(6)
        self._versions = QLabel("Comprobando versiones…")
        self._versions.setObjectName("muted")
        self._versions.setTextFormat(Qt.PlainText)
        self._versions.setAlignment(Qt.AlignHCenter)
        self._versions.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self._versions)
        col.addSpacing(8)
        buttons = QHBoxLayout()
        self._copy = QPushButton("Copiar información")
        self._copy.setObjectName("allow")
        self._copy.setEnabled(False)
        self._copy.clicked.connect(self._copy_info)
        close = QPushButton("Cerrar")
        close.setObjectName("secondary")
        close.clicked.connect(self.close)
        buttons.addStretch()
        for button in (close, self._copy):
            button.setCursor(Qt.PointingHandCursor)
            button.setAutoDefault(False)
            buttons.addWidget(button)
        buttons.addStretch()
        col.addLayout(buttons)

    def set_info(self, info: about.Info) -> None:
        self._info = info
        self._version.setText(f"Versión {info.version}")
        self._versions.setText("\n".join(about.as_text(info).splitlines()[1:]))  # the first line is above
        self._copy.setEnabled(True)
        self.adjustSize()

    def _copy_info(self) -> None:
        QGuiApplication.clipboard().setText(about.as_text(self._info))
        self._copy.setText("Copiado")

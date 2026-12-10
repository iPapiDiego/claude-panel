"""Ajustes > Acerca de: version, author and the ways to get help. In every system."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from claude_panel.core import about
from claude_panel.ui.components.flow_layout import FlowLayout
from claude_panel.ui.helpers import AccentIcon

UPDATE_HINT = "Para actualizar, en la carpeta del repositorio: git pull && scripts/install.sh"


class AboutSection(QFrame):
    about_requested = Signal()
    release_notes_requested = Signal()
    report_requested = Signal()
    logs_requested = Signal()

    def __init__(self, version: str, packaged: bool):
        super().__init__()
        self.setObjectName("section")
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = AccentIcon("info")
        heading = QLabel("Acerca de")
        heading.setObjectName("sectionTitle")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        col.addLayout(head)
        labels = [
            QLabel(f"{about.APP_NAME} {version}"),
            QLabel(f"Creado por {about.AUTHOR} ({about.AUTHOR_HANDLE})"),
        ]
        if not packaged:  # nothing updates it by itself
            hint = QLabel(UPDATE_HINT)
            hint.setObjectName("muted")
            hint.setTextInteractionFlags(Qt.TextSelectableByMouse)
            labels.append(hint)
        for label in labels:
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            col.addWidget(label)
        buttons = FlowLayout(spacing=8)  # as many per row as fit: the font of the system may be large
        for text, signal in (
            ("Acerca de…", self.about_requested),
            ("Notas de la versión", self.release_notes_requested),
            ("Reportar un problema", self.report_requested),
            ("Abrir registros", self.logs_requested),
        ):
            button = QPushButton(text)
            button.setObjectName("secondary")
            button.setCursor(Qt.PointingHandCursor)
            button.setAttribute(Qt.WA_LayoutUsesWidgetRect)  # else macOS overlaps the two rows
            button.clicked.connect(signal)
            buttons.addWidget(button)
        col.addLayout(buttons)

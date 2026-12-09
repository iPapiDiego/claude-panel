"""«Corregir»: a small dialog to change the text of one thing the panel remembers."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from claude_panel.core.memory import TEXT_MAX

WIDTH = 360
TITLE = "Corregir lo que recuerdo"


class MemoryEditDialog(QDialog):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("memoryEdit")
        self.setWindowTitle(TITLE)
        self.setWindowFlag(Qt.WindowStaysOnTopHint)  # as the chat window, which would cover it
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 18, 20, 16)
        col.setSpacing(10)
        col.setSizeConstraint(QLayout.SetFixedSize)
        title = QLabel(TITLE)
        title.setObjectName("sectionTitle")
        note = QLabel(f"Una frase corta (hasta {TEXT_MAX} caracteres). Lo que corriges no caduca.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        note.setFixedWidth(WIDTH)
        self.field = QLineEdit(text)
        self.field.setMaxLength(TEXT_MAX)
        self.field.setFixedWidth(WIDTH)
        col.addWidget(title)
        col.addWidget(note)
        col.addWidget(self.field)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.cancel = QPushButton("Cancelar")
        self.cancel.setObjectName("secondary")
        self.cancel.setAutoDefault(False)
        self.cancel.clicked.connect(self.reject)
        self.save = QPushButton("Guardar")
        self.save.setObjectName("allow")
        self.save.setDefault(True)
        self.save.clicked.connect(self.accept)
        self.field.textChanged.connect(lambda value: self.save.setEnabled(bool(value.strip())))
        self.save.setEnabled(bool(text.strip()))
        for button in (self.cancel, self.save):
            button.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(button)
        col.addLayout(buttons)
        self.field.selectAll()

    def text(self) -> str:
        return " ".join(self.field.text().split())

"""Chat items: Claude's answer, the user's message and gray notes."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QSizePolicy, QVBoxLayout, QWidget

from claude_panel.core.markdown import code_blocks
from claude_panel.theme import fonts
from claude_panel.theme.icons import hover_icon, icon
from claude_panel.theme.palette import GREEN, MUTED, TEXT, USER_BUBBLE
from claude_panel.ui.helpers import copy_text, icon_button, markdown_to_html, rounded


class ClaudeText(QLabel):
    """Claude's text: no bubble, serif font, Markdown, right-click to copy."""

    def __init__(self, text: str = ""):
        super().__init__()
        self.raw = ""
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.setCursor(Qt.ArrowCursor)  # still selectable, but the pointer stays an arrow
        self.setOpenExternalLinks(True)
        self.setFont(fonts.serif(10))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.set_markdown(text)

    def set_markdown(self, text: str) -> None:
        self.raw = text
        self.setText(markdown_to_html(text) if text else f'<span style="color:{MUTED}">…</span>')

    def _menu(self, pos):
        menu = QMenu(self)
        if self.hasSelectedText():
            menu.addAction(icon("copy"), "Copiar selección", lambda: copy_text(self.selectedText()))
        menu.addAction(icon("copy"), "Copiar todo", lambda: copy_text(self.raw))
        code = code_blocks(self.raw)
        if code:
            menu.addAction(icon("code"), "Copiar código", lambda: copy_text(code))
        menu.exec(self.mapToGlobal(pos))


class ClaudeReply(QWidget):
    """ClaudeText plus copy buttons that show on hover once the answer is complete."""

    def __init__(self, text: str = ""):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(2)
        self.text = ClaudeText(text)
        lay.addWidget(self.text)

        self.actions = QWidget()
        row = QHBoxLayout(self.actions)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.copy_all = icon_button("copy", "Copiar respuesta", "mini", 15)
        self.copy_code = icon_button("code", "Copiar solo el código", "mini", 15)
        self.copy_all.clicked.connect(lambda: self._copy(self.raw, self.copy_all, "copy"))
        self.copy_code.clicked.connect(lambda: self._copy(code_blocks(self.raw), self.copy_code, "code"))
        row.addWidget(self.copy_all)
        row.addWidget(self.copy_code)
        row.addStretch()
        policy = self.actions.sizePolicy()
        policy.setRetainSizeWhenHidden(True)  # no layout jump on hover
        self.actions.setSizePolicy(policy)
        lay.addWidget(self.actions)
        self.actions.hide()
        self.copy_code.hide()
        self.complete = False
        if text:
            self.finish()

    @property
    def raw(self) -> str:
        return self.text.raw

    def append(self, delta: str) -> None:
        self.text.set_markdown(self.raw + delta)

    def finish(self) -> None:
        self.complete = True
        self.copy_code.setVisible(bool(code_blocks(self.raw)))

    def enterEvent(self, e):
        if self.complete:
            self.actions.show()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.actions.hide()
        super().leaveEvent(e)

    @staticmethod
    def _copy(text: str, button, icon_name: str) -> None:
        copy_text(text)
        button.setIcon(hover_icon("check", GREEN, GREEN, 15))
        QTimer.singleShot(1500, lambda: button.setIcon(hover_icon(icon_name, MUTED, TEXT, 15)))


class UserMessage(QWidget):
    """The user's message: dark rounded box on the right, thumbnails above."""

    def __init__(self, text: str, thumbnails: list[QPixmap], max_width: int):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        if thumbnails:
            row = QHBoxLayout()
            row.addStretch()
            for px in thumbnails:
                label = QLabel()
                label.setPixmap(rounded(px.scaled(110, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation), 10))
                row.addWidget(label)
            lay.addLayout(row)
        self.bubble: QLabel | None = None
        if text:
            row = QHBoxLayout()
            row.addStretch()
            self.bubble = QLabel(text)
            self.bubble.setWordWrap(True)
            self.bubble.setTextFormat(Qt.PlainText)
            self.bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.bubble.setFont(fonts.ui(10))
            self.bubble.setStyleSheet(f"background:{USER_BUBBLE}; color:{TEXT}; border-radius:14px; padding:9px 13px;")
            self.bubble.setMaximumWidth(max_width)
            self.bubble.setCursor(Qt.ArrowCursor)
            self.bubble.setContextMenuPolicy(Qt.CustomContextMenu)
            self.bubble.customContextMenuRequested.connect(self._menu)
            row.addWidget(self.bubble)
            lay.addLayout(row)

        # Copy button under the bubble, shown on hover (like Claude's answers).
        self.text = text
        self.actions = QWidget()
        actions = QHBoxLayout(self.actions)
        actions.setContentsMargins(0, 0, 4, 0)
        actions.addStretch()
        self.copy = icon_button("copy", "Copiar mensaje", "mini", 15)
        self.copy.clicked.connect(lambda: ClaudeReply._copy(self.text, self.copy, "copy"))
        actions.addWidget(self.copy)
        policy = self.actions.sizePolicy()
        policy.setRetainSizeWhenHidden(True)  # no layout jump on hover
        self.actions.setSizePolicy(policy)
        lay.addWidget(self.actions)
        self.actions.hide()

    def enterEvent(self, e):
        if self.text:
            self.actions.show()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.actions.hide()
        super().leaveEvent(e)

    def _menu(self, pos):
        menu = QMenu(self)
        if self.bubble.hasSelectedText():
            menu.addAction(icon("copy"), "Copiar selección", lambda: copy_text(self.bubble.selectedText()))
        menu.addAction(icon("copy"), "Copiar mensaje", lambda: copy_text(self.text))
        menu.exec(self.bubble.mapToGlobal(pos))

    def set_max_width(self, width: int) -> None:
        if self.bubble:
            self.bubble.setMaximumWidth(width)


class Note(QWidget):
    """Gray line with an icon: tool in use, setting changed, error…"""

    def __init__(self, text: str, icon_name: str = "tool", color: str = MUTED):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 6, 0)
        lay.setSpacing(7)
        pic = QLabel()
        pic.setPixmap(icon(icon_name, color, 13).pixmap(13, 13))
        pic.setFixedWidth(14)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(f"color:{color}; font-size:{fonts.pt(9)}pt;")
        lay.addWidget(pic, 0, Qt.AlignTop)
        lay.addWidget(label, 1)

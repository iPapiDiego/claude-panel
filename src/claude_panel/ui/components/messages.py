"""Chat items: Claude's answer, the user's message and gray notes."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QSizePolicy, QVBoxLayout, QWidget

from claude_panel.core import animation
from claude_panel.core.markdown import code_blocks
from claude_panel.core.text import soft_breaks
from claude_panel.theme import fonts, palette
from claude_panel.theme.icons import hover_icon, icon
from claude_panel.theme.palette import BG, GREEN, MUTED, TEXT, USER_BUBBLE
from claude_panel.ui.helpers import (
    copy_text,
    icon_button,
    markdown_to_html,
    no_window_drag,
    rounded,
    with_caret,
)


class ClaudeText(QLabel):
    """Claude's text: no bubble, system font, Markdown, right-click to copy."""

    def __init__(self, text: str = ""):
        super().__init__()
        self.raw = ""
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.setCursor(Qt.ArrowCursor)  # still selectable, but the pointer stays an arrow
        self.setOpenExternalLinks(True)
        self.setFont(fonts.ui(10))
        # Ignored horizontally: something that cannot wrap (a huge URL) gets cut inside its own
        # message instead of widening the whole chat and pushing the user's bubble out of view.
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.set_markdown(text)

    def set_markdown(self, text: str, caret: bool | None = None) -> None:
        """caret: None = no cursor; True / False = typing cursor visible / hidden (blink)."""
        self.raw = text
        if caret is None:
            self.setText(markdown_to_html(text) if text else f'<span style="color:{MUTED}">…</span>')
            return
        mark = f'<span style="color:{palette.accent() if caret else BG};">▍</span>'  # hidden = same as the background
        self.setText(with_caret(markdown_to_html(text), mark) if text else mark)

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
        # Typing effect: text arrives in chunks and is revealed a few characters per frame.
        self._target = text
        self._shown = len(text)
        self._ticks = 0
        self._typing = QTimer(self)
        self._typing.setInterval(animation.TYPE_TICK_MS)
        self._typing.timeout.connect(self._type)
        if text:  # from history: show at once
            self.finish()
        else:
            self.text.set_markdown("", caret=True)
            self._typing.start()

    @property
    def raw(self) -> str:
        return self._target  # everything received, even if not typed on screen yet

    @property
    def typing(self) -> bool:
        return self._typing.isActive()

    def append(self, delta: str) -> None:
        self._target += delta
        if not self._typing.isActive():
            self._typing.start()

    def finish(self) -> None:
        self.complete = True
        if self._shown >= len(self._target):
            self._done()

    def _type(self) -> None:
        self._ticks += 1
        step = animation.reveal_step(len(self._target) - self._shown)
        if step:
            self._shown += step
            self.text.set_markdown(self._target[: self._shown], caret=True)
        elif self.complete:
            self._done()
        elif self._ticks % animation.CARET_BLINK_TICKS == 0:  # waiting for more text: blink
            blink_on = (self._ticks // animation.CARET_BLINK_TICKS) % 2 == 0
            self.text.set_markdown(self._target, caret=blink_on)

    def _done(self) -> None:
        self._typing.stop()
        self._shown = len(self._target)
        self.text.set_markdown(self._target)
        self.copy_code.setVisible(bool(code_blocks(self._target)))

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
            self.bubble = QLabel(soft_breaks(text))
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
        self.context: QLabel | None = None  # companion mode, see set_context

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

    def set_context(self, context: str) -> None:
        """Companion mode: under the message, what went to Claude along with it."""
        if self.context is None:
            self.context = QLabel()
            self.context.setObjectName("muted")
            self.context.setTextFormat(Qt.PlainText)  # whoever made the window chose its title
            self.context.setWordWrap(True)
            self.context.setAlignment(Qt.AlignRight)
            self.context.setContentsMargins(6, 0, 6, 0)
            self.context.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout = self.layout()
            layout.insertWidget(layout.indexOf(self.actions), self.context)
            no_window_drag(self.context)
        self.context.setText(f"👁 {soft_breaks(context)}")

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
        label = QLabel(soft_breaks(text))
        label.setTextFormat(Qt.PlainText)  # tool summaries and errors come from Claude
        label.setWordWrap(True)
        label.setStyleSheet(f"color:{color}; font-size:{fonts.pt(9)}pt;")
        lay.addWidget(pic, 0, Qt.AlignTop)
        lay.addWidget(label, 1)

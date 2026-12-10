"""Scrollable conversation: welcome screen, messages, notes and permission cards."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from claude_panel.core import providers
from claude_panel.core.history import TranscriptItem
from claude_panel.core.scrolling import at_bottom
from claude_panel.core.tools import is_internal, summarize_tool
from claude_panel.theme.palette import MUTED
from claude_panel.ui.components.animations import fade_in
from claude_panel.ui.components.messages import ClaudeReply, Note, UserMessage
from claude_panel.ui.components.smooth_scroll import SmoothScroll
from claude_panel.ui.helpers import no_window_drag
from claude_panel.ui.views.welcome import Welcome, hint_text


class ChatView(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self._list = QVBoxLayout(content)
        self._list.setContentsMargins(16, 8, 16, 12)
        self._list.setSpacing(14)
        self._list.addStretch()
        self.setWidget(content)
        # Follow new text only while the user is at the bottom: scrolling up to read stays put.
        self._stick = True
        bar = self.verticalScrollBar()
        bar.valueChanged.connect(lambda v: setattr(self, "_stick", at_bottom(v, bar.maximum())))
        bar.rangeChanged.connect(lambda _lo, hi: self._stick and bar.setValue(hi))
        self._smooth = SmoothScroll(self)
        self._reply: ClaudeReply | None = None  # answer being streamed
        self._welcome: Welcome | None = None
        self._user_messages: list[UserMessage] = []

    # ------------------------------------------------------------ building blocks
    def add(self, widget: QWidget, animate: bool = True) -> None:
        self._list.insertWidget(self._list.count() - 1, widget)
        no_window_drag(widget)  # new messages too: dragging them must not move the window
        if animate:
            fade_in(widget)

    def clear(self) -> None:
        while self._list.count() > 1:
            item = self._list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._reply = None
        self._welcome = None
        self._user_messages = []

    @property
    def is_empty(self) -> bool:
        return self._welcome is not None

    def show_welcome(self, provider: providers.Provider = providers.CLAUDE, sees_images: bool = True, reason: str = ""):
        self._welcome = Welcome(provider, sees_images, reason)
        self.add(self._welcome)

    def update_welcome(self, sees_images: bool, reason: str = "") -> None:
        """The model changed while the empty chat is shown: its hint follows."""
        if self._welcome is not None:
            self._welcome.hint.setText(hint_text(sees_images, reason))

    def hide_welcome(self) -> None:
        if self._welcome is not None:
            self._welcome.deleteLater()
            self._welcome = None

    # ------------------------------------------------------------ messages
    def add_user_message(self, text: str, thumbnails: list[QPixmap] | None = None, animate: bool = True) -> None:
        self._stick = True  # sending a message always jumps back to the conversation's end
        msg = UserMessage(text, thumbnails or [], self._bubble_width())
        self._user_messages.append(msg)
        self.add(msg, animate)

    def add_context(self, context: str) -> None:
        """Companion mode: what went along with the latest message."""
        if self._user_messages:
            self._user_messages[-1].set_context(context)

    def add_note(self, text: str, icon_name: str = "tool", color: str = MUTED) -> None:
        self.finish_reply()
        self.add(Note(text, icon_name, color))

    def append_delta(self, text: str) -> bool:
        """Add streamed text; returns True when it started a new answer."""
        started = self._reply is None
        if started:
            self._reply = ClaudeReply("")
            self.add(self._reply)
        self._reply.append(text)
        return started

    def finish_reply(self) -> str:
        """Close the answer being streamed and return its text."""
        text = ""
        if self._reply is not None:
            text = self._reply.raw
            self._reply.finish()
        self._reply = None
        return text

    def load_transcript(self, items: list[TranscriptItem]) -> None:
        for item in items:  # an old conversation appears at once, without animations
            if item.kind == "user":
                self.add_user_message(item.text, animate=False)
            elif item.kind == "assistant":
                self.add(ClaudeReply(item.text), animate=False)
            elif not is_internal(item.tool_name):
                self.add(Note(summarize_tool(item.tool_name, item.tool_input or {})), animate=False)

    # ------------------------------------------------------------ layout
    def _bubble_width(self) -> int:
        return max(200, int(self.viewport().width() * 0.8))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        width = self._bubble_width()
        for msg in self._user_messages:
            msg.set_max_width(width)

"""Scrollable conversation: welcome screen, messages, notes and permission cards."""

from PySide6.QtCore import QCoreApplication, QEvent, QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from claude_panel.core.history import TranscriptItem
from claude_panel.core.scrolling import at_bottom
from claude_panel.theme.palette import MUTED
from claude_panel.ui.components.animations import SLIDE_PX, fade_in
from claude_panel.ui.components.messages import ClaudeReply, Note, ReplyTools, UserMessage
from claude_panel.ui.components.orb import Orb
from claude_panel.ui.components.smooth_scroll import SmoothScroll
from claude_panel.ui.helpers import no_window_drag
from claude_panel.ui.views.welcome import Welcome, hint_text

SPACING = 12  # between every two things of the list: the same whatever the size of the window
SIGNATURE_SIZE = 20
SIGNATURE_PERIOD_S = 48.0  # a calm loop: much slower than the orbs of «trabajando» (12 s)


class ChatContent(QWidget):
    """The widget inside the scroll area: its height is the one the list has for the width it has.

    The layout of the list keeps a minimum height (`minimumSizeHint`) from the last width it was computed for. The
    answers wrap their text, so that height is the one of the *narrow* window: made wider, the answers are shorter but
    the scroll area still gave the content the old height, and the difference stayed as an empty space under the
    last thing that grew with the window. Without a minimum height the scroll area asks the layout for its
    `heightForWidth` of the current width, which is always right."""

    def minimumSizeHint(self) -> QSize:
        return QSize(super().minimumSizeHint().width(), 0)


class ChatView(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = ChatContent()
        self._list = QVBoxLayout(content)
        self._list.setContentsMargins(16, 8, 16, 12)
        self._list.setSpacing(SPACING)
        self._list.addStretch()
        self.setWidget(content)
        self._tools = ReplyTools(content)  # the copy buttons: they float under the answer the mouse is on
        # Follow new text only while the user is at the bottom: scrolling up to read stays put.
        self._stick = True
        bar = self.verticalScrollBar()
        bar.valueChanged.connect(lambda v: setattr(self, "_stick", at_bottom(v, bar.maximum())))
        bar.valueChanged.connect(lambda _v: self.holding and self._hold_unseen())  # scrolled to a held one
        bar.rangeChanged.connect(lambda _lo, hi: self._stick and bar.setValue(hi))
        self._smooth = SmoothScroll(self)
        self._reply: ClaudeReply | None = None  # answer being streamed
        self._welcome: Welcome | None = None
        self._user_messages: list[UserMessage] = []
        self._idle_motion = True  # the calm motion of the orbs at rest (the setting and «Reducir movimiento»)
        self._paused = False  # the orbs at rest stopped by a while without use (see ui/components/idle_pause.py)
        self._signature: Orb | None = None  # the small orb under the last answer (at most one)
        # While the window is stretched by hand only the answers in sight are measured again (see `resizeEvent`).
        self.sized_by_hand = lambda: False  # the window says if the size it has now comes from the user's hand
        self.holding = False

    # ------------------------------------------------------------ building blocks
    def add(self, widget: QWidget, animate: bool = True) -> None:
        self._list.insertWidget(self._insert_index(), widget)
        no_window_drag(widget)  # new messages too: dragging them must not move the window
        if isinstance(widget, ClaudeReply):
            widget.hovered.connect(self._tools.show_for)
            widget.left.connect(self._tools.release)
        if animate:
            # an answer only fades in: a slide would change its height while the text of the answer is typed
            fade_in(widget, slide=0 if isinstance(widget, ClaudeReply) else SLIDE_PX)

    def _insert_index(self) -> int:
        """Before the stretch and, if there is one, before the signature: it always stays the last thing."""
        return self._list.count() - (2 if self._signature is not None else 1)

    # ------------------------------------------------------------ the signature of Estrela
    def show_signature(self) -> None:
        """The small, calm orb under the last answer. There is only one: it moves to the end if it was somewhere."""
        self.hide_signature()
        # its timer runs only while it is visible (the window shown) and the calm motion is allowed
        self._signature = Orb(SIGNATURE_SIZE, rest_period_s=SIGNATURE_PERIOD_S)
        self._signature.set_idle_motion(self._idle_motion)
        self._signature.set_paused(self._paused)
        self._list.insertWidget(self._list.count() - 1, self._signature, 0, Qt.AlignLeft)
        no_window_drag(self._signature)

    def hide_signature(self) -> None:
        if self._signature is not None:
            self._list.removeWidget(self._signature)
            self._signature.hide()
            self._signature.setParent(None)
            self._signature.deleteLater()
            self._signature = None

    @property
    def has_signature(self) -> bool:
        return self._signature is not None

    def clear(self) -> None:
        self._tools.hide()
        self.holding = False  # another chat: what was held goes away with it
        while self._list.count() > 1:
            item = self._list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._reply = None
        if self._welcome is not None:
            # deleteLater waits for the event loop, and until then it is painted over the welcome of the new chat.
            # Only this one: hiding every message that leaves made this five times slower in a long chat.
            self._welcome.hide()
        self._welcome = None
        self._user_messages = []
        self._signature = None

    @property
    def is_empty(self) -> bool:
        return self._welcome is not None

    def set_idle_motion(self, enabled: bool) -> None:
        """The orbs of the chat (welcome and signature) turn calmly at rest, or stay still."""
        self._idle_motion = enabled
        for widget in (self._signature, self._welcome and self._welcome.orb):
            if widget is not None:
                widget.set_idle_motion(enabled)

    def set_paused(self, paused: bool) -> None:
        """A while without use: the orbs of the chat (welcome and signature) stop, and start again where they were."""
        self._paused = paused
        for widget in (self._signature, self._welcome and self._welcome.orb):
            if widget is not None:
                widget.set_paused(paused)

    def show_welcome(self, sees_images: bool = True, reason: str = "", screen: bool = True):
        self._welcome = Welcome(sees_images, reason, screen)
        self._welcome.orb.set_idle_motion(self._idle_motion)
        self._welcome.orb.set_paused(self._paused)
        self.add(self._welcome)

    def update_welcome(self, sees_images: bool, reason: str = "", screen: bool = True) -> None:
        """The model changed while the empty chat is shown: its hint follows."""
        if self._welcome is not None:
            self._welcome.hint.setText(hint_text(sees_images, reason, screen))

    def hide_welcome(self) -> None:
        if self._welcome is not None:
            self._welcome.deleteLater()
            self._welcome = None

    # ------------------------------------------------------------ messages
    def add_user_message(self, text: str, thumbnails: list[QPixmap] | None = None, animate: bool = True) -> None:
        self.hide_signature()  # a new message: the signature comes back after the next answer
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
            # tool lines (kind "tool") are not drawn: the only row of tools is the one of the activity indicator
        if (
            any(item.kind == "assistant" for item in items)
            and [i for i in items if i.kind != "tool"][-1].kind == "assistant"
        ):
            self.show_signature()  # a chat that ends with an answer ends with the signature

    # ------------------------------------------------------------ layout
    def _bubble_width(self) -> int:
        return max(200, int(self.viewport().width() * 0.8))

    # ------------------------------------------------------------ stretching by hand
    def _hold_unseen(self) -> None:
        """Answers in sight (with a screen of margin above and below) are measured; the rest keep their height."""
        view, top = self.viewport().height(), self.verticalScrollBar().value()
        for reply in self._replies():
            if reply.y() < top + 2 * view and reply.y() + reply.height() > top - view:
                reply.release_height()
            else:
                reply.hold_height()

    def end_stretch(self) -> None:
        """The stretch is over: measure everything once, and leave on the screen what was being read where it was.
        Nothing to do if nothing was held."""
        if not self.holding:
            return
        self._settle_layout()  # the last size, as it is now, before looking at what is on screen
        self.holding = False
        bar, stick = self.verticalScrollBar(), self._stick
        first = next((w for w in self._widgets() if w.y() + w.height() > bar.value()), None)
        offset = first.y() - bar.value() if first is not None else 0
        for reply in self._replies():
            reply.release_height()
        self._settle_layout()
        if stick:
            bar.setValue(bar.maximum())
        elif first is not None:
            bar.setValue(first.y() - offset)

    def _settle_layout(self) -> None:
        """Do now the layout Qt has pending: each level asks for the next one with another event."""
        for _ in range(3):  # the message, the list and the scroll area
            QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        QCoreApplication.sendEvent(self, QEvent(QEvent.LayoutRequest))  # the scroll area sizes its content
        self._list.activate()

    def _widgets(self):
        for i in range(self._list.count()):
            if (widget := self._list.itemAt(i).widget()) is not None:
                yield widget

    def _replies(self):
        return (w for w in self._widgets() if isinstance(w, ClaudeReply))

    def resizeEvent(self, e):
        self.holding = self.holding or self.sized_by_hand()
        if self.holding:
            self._hold_unseen()  # before the content is laid out for this size
        super().resizeEvent(e)
        self._tools.hide()  # the answers moved: the bar shows again when the mouse is on one
        width = self._bubble_width()
        for msg in self._user_messages:
            msg.set_max_width(width)

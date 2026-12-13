"""Chat items: Claude's answer, the user's message and gray notes."""

import time

import shiboken6
from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QSizePolicy, QVBoxLayout, QWidget

from claude_panel.core import animation, streaming
from claude_panel.core.markdown import code_blocks
from claude_panel.core.text import soft_breaks
from claude_panel.theme import fonts, palette
from claude_panel.theme.icons import hover_icon, icon
from claude_panel.theme.palette import BG, GREEN, MUTED, TEXT, USER_BUBBLE
from claude_panel.ui.components.animation_clock import animation_clock
from claude_panel.ui.helpers import (
    caret_mark,
    copy_text,
    icon_button,
    markdown_body,
    markdown_to_html,
    no_window_drag,
    rounded,
    with_caret,
    wrap_html,
)

HEIGHTS_KEPT = 12  # widths whose height a text remembers: the layout asks for two or three per size, over and over


class ClaudeText(QLabel):
    """Claude's text: no bubble, system font, Markdown, right-click to copy.

    Asked for its height at a width, QLabel lays out the whole document again, several times per size of the window.
    The height of the last widths is remembered until the text, the font or the style change; and while the window is
    stretched by hand, a text out of sight can keep the height it has (`hold_height`)."""

    def __init__(self, text: str = ""):
        super().__init__()
        self._heights: dict[int, int] = {}  # width -> height, the most recently used last
        self._held: int | None = None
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
        self._settled = ""  # the units of the text typed that nothing will change anymore (core/streaming.py)...
        self._settled_html = ""  # ...rendered once
        self._open = ("", "")  # the open unit (as it was held back) and its HTML
        self._shown_html = None
        self.set_markdown(text)

    def set_markdown(self, text: str, caret: bool | None = None) -> None:
        """caret: None = no cursor; True / False = typing cursor visible / hidden (blink)."""
        self.raw = text
        if caret is None:
            self._set_html(markdown_to_html(text) if text else f'<span style="color:{MUTED}">…</span>')
            return
        mark = caret_mark(palette.ACCENT if caret else BG)  # hidden = same as the background
        html = self._typing_html(text)
        self._set_html(with_caret(html, mark) if html else mark)

    def _typing_html(self, text: str) -> str:
        """The HTML of a text that is being typed: the settled units are rendered once and the open one at each step,
        so what is already written does not move (see core/streaming.py)."""
        settled, open_unit = streaming.split(text)
        if settled != self._settled:
            if self._settled and settled.startswith(self._settled):
                self._settled_html += self._render(settled[len(self._settled) :])  # only the new units
            else:
                self._settled_html = self._render(settled)
            self._settled = settled
        held = streaming.hold_back(open_unit)
        if held != self._open[0]:
            self._open = (held, self._render(held))
        return wrap_html(self._settled_html + self._open[1])

    @staticmethod
    def _render(text: str) -> str:
        return markdown_body(text) if text.strip() else ""

    def _set_html(self, html: str) -> None:
        if (
            html != self._shown_html
        ):  # the same picture again (a held-back mark, a blink of the same state) costs nothing
            self._shown_html = html
            self._held = None
            self._heights.clear()
            self.setText(html)

    def heightForWidth(self, width: int) -> int:
        if self._held is not None:
            return self._held
        height = self._heights.pop(width, None)
        if height is None:
            height = super().heightForWidth(width)
            if len(self._heights) >= HEIGHTS_KEPT:
                del self._heights[next(iter(self._heights))]  # the one unused for longest
        self._heights[width] = height
        return height

    def changeEvent(self, e):
        if e.type() in (QEvent.FontChange, QEvent.StyleChange, QEvent.ContentsRectChange):
            self._heights.clear()
        super().changeEvent(e)

    def hold_height(self) -> None:
        """Answer the height it has now, whatever the width, until `release_height` (or a new text)."""
        if self._held is None and self.testAttribute(Qt.WA_Resized):  # one that never had a height is measured
            self._held = self.height()

    def release_height(self) -> bool:
        """True if it was held: the layout has to ask again."""
        if self._held is None:
            return False
        self._held = None
        self.updateGeometry()
        return True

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
    """ClaudeText with the typing effect. It keeps no row for its copy buttons: they float under it while the mouse
    is on it (`ReplyTools`, `hovered`/`left`), so what comes under the answer (the signature) goes right under it."""

    hovered = Signal(object)  # the mouse came in, with the answer complete
    left = Signal()

    def __init__(self, text: str = ""):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(0)
        self.text = ClaudeText(text)
        lay.addWidget(self.text, 0, Qt.AlignTop)
        # Its height is the one of its text, whatever the room there is: free space goes under the list, not in it.
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.complete = False
        # Typing effect: text arrives in chunks and is revealed a few characters per frame.
        self._target = text
        self._shown = len(text)
        self._ticks = 0
        self._owed = 0.0  # seconds of typing the clock has not paid yet
        self._last = 0.0
        if text:  # from history: show at once
            self.finish()
        else:
            self.text.set_markdown("", caret=True)
            self._start_typing()

    @property
    def raw(self) -> str:
        return self._target  # everything received, even if not typed on screen yet

    @property
    def typing(self) -> bool:
        return animation_clock().has(self)

    def hold_height(self) -> None:
        """Out of sight while the window is stretched: not measured again until it is over (see `ChatView`)."""
        if self.complete and not self.typing:  # one that is being written is always measured
            self.text.hold_height()

    def release_height(self) -> None:
        if self.text.release_height():
            self.updateGeometry()

    def _start_typing(self) -> None:
        if self.isVisible() or not self.complete:
            self._last = time.monotonic()
            self._owed = 0.0
            animation_clock().add(self, self)

    def append(self, delta: str) -> None:
        self._target += delta
        if not self.isVisible() and self.parent() is not None and self.window().isHidden():
            self._reveal_now()  # nobody sees it typing: no clock for that
        elif not self.typing:
            self._start_typing()

    def advance(self, now: float) -> None:
        """A tick of the common clock: the typing owes one step per `TYPE_TICK_MS` that went by, however fast the
        ticks come (60 or 240 Hz): the speed of the text is the same."""
        self._owed += now - self._last
        self._last = now
        step = animation.TYPE_TICK_MS / 1000
        done = 0
        while self._owed >= step and self.typing and done < 8:
            self._owed -= step
            self._type()
            done += 1
        if self._owed > 8 * step:
            self._owed = 0.0  # a long stall: do not run to catch up

    def _reveal_now(self) -> None:
        animation_clock().remove(self)
        self._shown = len(self._target)
        if self.complete:
            self._done()
        else:
            self.text.set_markdown(self._target, caret=True)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.typing:
            self._reveal_now()  # the window was hidden: what is left is shown at once and the clock is free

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
        animation_clock().remove(self)
        self._shown = len(self._target)
        self.text.set_markdown(self._target)

    @property
    def has_code(self) -> bool:
        return bool(code_blocks(self._target))

    def enterEvent(self, e):
        if self.complete:
            self.hovered.emit(self)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.left.emit()
        super().leaveEvent(e)

    @staticmethod
    def _copy(text: str, button, icon_name: str, size: int = 15) -> None:
        copy_text(text)
        button.setIcon(hover_icon("check", GREEN, GREEN, size))
        QTimer.singleShot(
            1500,
            lambda: button.setIcon(hover_icon(icon_name, MUTED, TEXT, size)) if shiboken6.isValid(button) else None,
        )


class ReplyTools(QWidget):
    """The copy buttons of an answer: one bar for the whole chat, over the strip under the answer the mouse is on.
    It is a child of the list (not in its layout): it does not take room, so nothing moves when it shows."""

    HIDE_MS = 160  # the mouse goes from the answer to the bar through a gap: a moment before it hides

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.copy_all = icon_button("copy", "Copiar respuesta", "minitool", 14)
        self.copy_code = icon_button("code", "Copiar solo el código", "minitool", 14)
        self.copy_all.clicked.connect(lambda: self._copy(lambda r: r.raw, self.copy_all, "copy"))
        self.copy_code.clicked.connect(lambda: self._copy(lambda r: code_blocks(r.raw), self.copy_code, "code"))
        lay.addWidget(self.copy_all)
        lay.addWidget(self.copy_code)
        self._reply: ClaudeReply | None = None
        self._timer = QTimer(self)  # not an animation: a short grace before it hides
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.HIDE_MS)
        self._timer.timeout.connect(self.hide)
        self.adjustSize()
        self.hide()

    @property
    def reply(self) -> "ClaudeReply | None":
        return self._reply if self._reply is not None and shiboken6.isValid(self._reply) else None

    def show_for(self, reply: "ClaudeReply") -> None:
        """Under `reply`, at its left, over the strip between it and what follows."""
        self._timer.stop()
        self._reply = reply
        self.copy_code.setVisible(reply.has_code)
        self.adjustSize()
        self.move(reply.mapTo(self.parentWidget(), QPoint(4, reply.height() - 2)))
        self.show()
        self.raise_()

    def release(self) -> None:
        self._timer.start()

    def enterEvent(self, e):
        self._timer.stop()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._timer.start()
        super().leaveEvent(e)

    def _copy(self, what, button, icon_name: str) -> None:
        reply = self.reply
        if reply is not None:
            ClaudeReply._copy(what(reply), button, icon_name, 14)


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

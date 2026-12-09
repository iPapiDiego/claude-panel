"""The chat column must never be wider than the window, whatever Claude's answer contains."""

import re

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QLabel

from claude_panel.ui.components.messages import ClaudeReply
from claude_panel.ui.helpers import markdown_to_html
from claude_panel.ui.views.chat_view import ChatView

CHAT_WIDTH = 420


def _fenced(*lines: str) -> str:
    return "```\n" + "\n".join(lines) + "\n```"


def _assert_chat_fits(answer: str) -> None:
    """A user bubble and an answer in a narrow chat: nothing may stick out of the viewport."""
    chat = ChatView()
    chat.resize(CHAT_WIDTH, 600)
    chat.show()
    try:
        chat.add_user_message("una pregunta corta", animate=False)
        chat.add(ClaudeReply(answer), animate=False)
        for _ in range(3):  # let the layout settle
            QCoreApplication.processEvents()
        viewport = chat.viewport().width()
        content = chat.widget()
        bubble = chat._user_messages[0].bubble
        assert content.width() <= viewport
        assert bubble.mapTo(content, bubble.rect().topRight()).x() + 1 <= viewport
    finally:
        chat.close()


def test_code_block_is_one_box(qapp):
    block = _fenced("line 1", "line 2", "line 3", "line 4")
    one = markdown_to_html(block)
    assert one.count("<table") == 1
    assert one.count("<pre") == 1
    two = markdown_to_html(f"{block}\n\ntext in between\n\n{block}")
    assert two.count("<table") == 2
    assert two.count("<pre") == 2


def test_code_block_keeps_blank_line_and_indent(qapp):
    html = markdown_to_html(_fenced("def f():", "    x = 1", "", "    return x"))
    assert "    x = 1" in html
    # A blank line is exactly one empty line, not two or three.
    lines = re.sub(r"<[^>]*>", "", html.replace("<br />", "\n")).strip("\n").split("\n")
    assert lines == ["def f():", "    x = 1", "", "    return x"]


def test_long_code_line_does_not_widen_chat(qapp):
    code = _fenced("echo " + "hola mundo " * 30, "ls")
    label = QLabel(markdown_to_html(code))
    label.setWordWrap(True)
    assert label.minimumSizeHint().width() < 200
    _assert_chat_fits(code)


def test_unbreakable_text_does_not_widen_chat(qapp):
    _assert_chat_fits("mira https://example.com/" + "a" * 300 + " ahora")

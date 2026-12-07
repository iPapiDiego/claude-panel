"""Text coming from Claude must be shown literally: rich text could hide part of a command."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from claude_panel.core.text import soft_breaks
from claude_panel.ui.components.messages import Note
from claude_panel.ui.components.permission_card import PermissionCard

# Valid bash that Qt renders as `echo "` when it reads it as HTML.
HIDDEN = """echo "<a title='" ; rm -rf ~/Documents ; echo "'>\""""


def formats(widget, text: str) -> list:
    return [label.textFormat() for label in widget.findChildren(QLabel) if label.text() in (text, soft_breaks(text))]


@pytest.mark.parametrize(
    "build",
    [
        lambda: PermissionCard("Claude quiere usar Bash", HIDDEN, lambda _ok: None),
        lambda: PermissionCard(HIDDEN, "ls", lambda _ok: None),
        lambda: Note(HIDDEN),
    ],
    ids=["detail", "title", "note"],
)
def test_shown_as_plain_text(qapp, build):
    assert formats(build(), HIDDEN) == [Qt.PlainText]

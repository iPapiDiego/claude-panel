"""The last chat used in this app, to reopen it on the next start.

Only this app writes it, so chats from other Claude CLIs never get picked up here.
"""

import re
from pathlib import Path

from claude_panel.config import LAST_SESSION_FILE

_SESSION_ID = re.compile(r"[0-9a-fA-F-]{8,64}")


def load(path: Path = LAST_SESSION_FILE) -> str | None:
    try:
        text = path.read_text().strip()
    except OSError:
        return None
    return text if _SESSION_ID.fullmatch(text) else None


def save(session_id: str | None, path: Path = LAST_SESSION_FILE) -> None:
    """None forgets it (a new chat starts empty next time)."""
    try:
        if session_id is None:
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(session_id)
    except OSError:
        pass


def saved_at(path: Path | None = None) -> float | None:
    """When the id of the last chat was written (the chat began about then); None if there is none."""
    try:
        return (path or LAST_SESSION_FILE).stat().st_mtime
    except OSError:
        return None

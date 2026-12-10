"""What the packaged macOS app does when it starts, in place of the install script.

It never replaces notes or preferences: the user's data lives outside the app.
(The skills are linked on every connection, see core/bridge.py.)
"""

import sys
from collections.abc import Callable
from pathlib import Path

from claude_panel import config
from claude_panel.core import prefs
from claude_panel.system import login_item
from claude_panel.system.session_notes import system_summary, write_session_notes


def setup(
    app: Path,
    misplaced: bool,
    *,
    home: Path = config.HOME,
    session: Path = config.SESSION_DIR,
    prefs_path: Path = config.PREFS_FILE,
    summary: Callable[[], str] = system_summary,
) -> None:
    try:
        if not (session / "CLAUDE.md").exists():
            template = config.ROOT / "templates" / "session-CLAUDE.macos.md"
            write_session_notes(session, template, config.USER_NAME, summary())
        if misplaced:  # the login item would point to a path that will be gone
            return
        saved = prefs.load(prefs_path, None)
        if saved.get("start_at_login", True) is not False:  # on the first time
            login_item.set_enabled(True, app, home, platform="macos")  # again each time: the user may move the app
            if "start_at_login" not in saved:
                prefs.save({**saved, "start_at_login": True}, prefs_path)
    except OSError as error:  # the chat still works
        print(f"claude-panel: no pude preparar el primer arranque: {error}", file=sys.stderr)

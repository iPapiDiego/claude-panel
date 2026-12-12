"""Desktop notifications: notify-send (with an «Abrir» action) or macOS Notification Center."""

import subprocess
import threading
from pathlib import Path

from claude_panel import config

OSASCRIPT = "/usr/bin/osascript"
# The texts reach AppleScript as arguments (`on run argv`), never inside its source, so
# nothing in a reply of Claude can be read as code.
_SHOW = "display notification (item 2 of argv) with title (item 1 of argv)"


def command(platform: str, title: str, body: str, icon: Path) -> list[str]:
    if platform == "macos":
        script = ["-e", "on run argv", "-e", _SHOW, "-e", "end run"]
        return [OSASCRIPT, *script, "--", title, body]  # `--`: a text starting with `-` is no option
    return [
        "notify-send",
        "-a",
        "Estrela",
        "-i",
        str(icon),
        "--action=open=Abrir",
        "--expire-time=15000",
        title,
        body,
    ]


def notify(title: str, body: str, icon: Path, on_open: Path | None = None) -> None:
    """Show a notification without blocking. Clicking «Abrir» runs `on_open` (Linux only).

    osascript cannot offer a button: on macOS the menu bar icon is the way back to the window.
    """
    platform = config.PLATFORM
    args = command(platform, title.replace("\0", ""), body.replace("\0", ""), icon)

    def worker():
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return
        if platform != "macos" and on_open and result.stdout.strip() == "open":
            subprocess.Popen([str(on_open)], start_new_session=True)

    threading.Thread(target=worker, daemon=True).start()

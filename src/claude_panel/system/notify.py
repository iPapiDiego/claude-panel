"""Desktop notifications through notify-send, with an «Abrir» action."""

import subprocess
import threading
from pathlib import Path


def notify(title: str, body: str, icon: Path, on_open: Path | None = None) -> None:
    """Show a notification without blocking. Clicking «Abrir» runs `on_open`."""

    def worker():
        try:
            result = subprocess.run(
                [
                    "notify-send",
                    "-a",
                    "Claude",
                    "-i",
                    str(icon),
                    "--action=open=Abrir",
                    "--expire-time=15000",
                    title,
                    body,
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError):
            return
        if on_open and result.stdout.strip() == "open":
            subprocess.Popen([str(on_open)], start_new_session=True)

    threading.Thread(target=worker, daemon=True).start()

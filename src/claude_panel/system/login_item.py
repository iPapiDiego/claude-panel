"""macOS: start at login, with a LaunchAgent that opens the app hidden."""

import plistlib
from pathlib import Path

from claude_panel.system.bundle import BUNDLE_ID, EXECUTABLE


def agent_path(home: Path) -> Path:
    return home / "Library" / "LaunchAgents" / f"{BUNDLE_ID}.plist"


def log_path(home: Path) -> Path:
    return home / "Library" / "Logs" / "claude-panel.log"


def launch_agent(app: Path, log: Path) -> dict:
    return {
        "Label": BUNDLE_ID,
        "ProgramArguments": [str(app / "Contents" / "MacOS" / EXECUTABLE), "--hidden"],
        "RunAtLoad": True,  # no KeepAlive: «Salir» means quit
        "LimitLoadToSessionType": "Aqua",
        "ProcessType": "Interactive",
        "AssociatedBundleIdentifiers": [BUNDLE_ID],  # shown with the app's name in Login Items
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }


def set_enabled(enabled: bool, app: Path, home: Path | None = None) -> None:
    """Write or remove the LaunchAgent; it takes effect at the next login.

    No `launchctl bootout`: it would kill the running app if that agent started it.
    """
    home = home or Path.home()
    agent = agent_path(home)
    if not enabled:
        agent.unlink(missing_ok=True)
        return
    data = plistlib.dumps(launch_agent(app, log_path(home)))
    log_path(home).parent.mkdir(parents=True, exist_ok=True)
    agent.parent.mkdir(parents=True, exist_ok=True)
    if not agent.is_file() or agent.read_bytes() != data:
        agent.write_bytes(data)

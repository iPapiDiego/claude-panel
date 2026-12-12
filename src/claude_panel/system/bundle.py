"""The macOS .app: its names, where it runs from and whether it can be replaced."""

import os
import plistlib
from collections.abc import Callable
from pathlib import Path
from xml.parsers.expat import ExpatError

BUNDLE_ID = "io.github.claudepanel"
APP_NAME = "Estrela"
LEGACY_APP_NAME = "Claude Panel"  # what the app was called until 1.0: older installs and .dmg files still use it
EXECUTABLE = "claude-panel"


def info(app: Path) -> dict:
    """Its Info.plist; empty if there is none that can be read."""
    try:
        data = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    except (OSError, ValueError, ExpatError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_only(path: Path) -> bool:
    try:
        return bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    except OSError:
        return False


def is_misplaced(app: Path, read_only: Callable[[Path], bool] = _read_only) -> bool:
    """Run from the .dmg, or translocated (macOS runs a downloaded app from a random read-only copy
    until the user moves it): that path will not be there next time."""
    if "AppTranslocation" in app.parts:
        return True
    return app.parts[1:2] == ("Volumes",) and read_only(app)


def is_writable(app: Path) -> bool:
    """Whether an update can swap it: its folder, to rename it, and itself, to delete it."""
    return os.access(app.parent, os.W_OK) and os.access(app, os.W_OK)

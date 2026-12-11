"""User preferences (model, effort, permission mode) stored as JSON."""

import json
from datetime import date
from pathlib import Path

from claude_panel.config import (
    BYPASS_MODE,
    DEFAULT_PERMISSION_MODE,
    LEGACY_PREFS_FILE,
    PERMISSION_MODES,
    PREFS_FILE,
)
from claude_panel.core.fileio import write_text_atomic


def load(path: Path = PREFS_FILE, legacy: Path | None = LEGACY_PREFS_FILE) -> dict:
    for candidate in (path, legacy):
        if candidate is None:
            continue
        try:
            data = json.loads(candidate.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    return {}


def startup_mode(data: dict) -> str:
    """The permission mode the app opens with.

    Bypass comes back only if the user accepted its warning and asked to remember it (`bypass_accepted`).
    """
    mode = data.get("permission_mode")
    if mode not in [value for _, value, _ in PERMISSION_MODES]:
        return DEFAULT_PERMISSION_MODE
    if mode == BYPASS_MODE:
        try:
            date.fromisoformat(data.get("bypass_accepted"))
        except (TypeError, ValueError):
            return DEFAULT_PERMISSION_MODE
    return mode


def save(data: dict, path: Path = PREFS_FILE) -> None:
    try:
        write_text_atomic(path, json.dumps(data))  # a crash while saving keeps the old preferences, not half a file
    except OSError:
        pass

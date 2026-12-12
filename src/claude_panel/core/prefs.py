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


PAUSE_CHOICES = (1, 5, 15, 60)  # minutes without use after which the resting orbs stop; 0 = never
DEFAULT_PAUSE_MIN = 5


def animation_pause_min(data: dict) -> int:
    """Minutes without use after which the orbs at rest stop (`animation_pause_min`): one of `PAUSE_CHOICES`, 0 for
    never, and `DEFAULT_PAUSE_MIN` for anything else (a missing, wrong or odd value, a bool, a float with decimals)."""
    value = data.get("animation_pause_min", DEFAULT_PAUSE_MIN)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return DEFAULT_PAUSE_MIN
    if isinstance(value, float) and not value.is_integer():  # 5.5, nan, inf
        return DEFAULT_PAUSE_MIN
    value = int(value)
    return value if value == 0 or value in PAUSE_CHOICES else DEFAULT_PAUSE_MIN


def save(data: dict, path: Path = PREFS_FILE) -> None:
    try:
        write_text_atomic(path, json.dumps(data))  # a crash while saving keeps the old preferences, not half a file
    except OSError:
        pass

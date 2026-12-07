"""User preferences (model, effort) stored as JSON."""

import json
from pathlib import Path

from claude_panel.config import LEGACY_PREFS_FILE, PREFS_FILE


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


def save(data: dict, path: Path = PREFS_FILE) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
    except OSError:
        pass

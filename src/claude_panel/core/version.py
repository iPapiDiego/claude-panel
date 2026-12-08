"""The version has one source, pyproject.toml; the packaged app carries it in its Info.plist."""

import plistlib
import tomllib
from pathlib import Path
from xml.parsers.expat import ExpatError

UNKNOWN = "0.0.0"


def read_version(root: Path, app: Path | None) -> str:
    """`app` is the packaged .app; without it, `root` is the repository."""
    try:
        if app is not None:
            return str(plistlib.loads((app / "Contents" / "Info.plist").read_bytes())["CFBundleShortVersionString"])
        return str(tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"])
    except (OSError, KeyError, ValueError, ExpatError):
        return UNKNOWN

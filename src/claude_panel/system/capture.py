"""Region screenshot: Spectacle on Linux, screencapture on macOS."""

import tempfile
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal
from PySide6.QtGui import QImage

from claude_panel import config

SCREENCAPTURE = "/usr/sbin/screencapture"


def capture_command(platform: str, path: Path) -> tuple[str, list[str]]:
    """The program that lets the user pick a region and writes it to `path` (nothing on Esc)."""
    if platform == "macos":
        return SCREENCAPTURE, ["-i", "-x", str(path)]  # interactive, no shutter sound
    return "spectacle", ["-b", "-n", "-r", "-o", str(path)]


class RegionCapture(QObject):
    """`start()` lets the user pick a region; `done` carries the image (null if cancelled)."""

    done = Signal(QImage)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path: Path | None = None
        self._proc: QProcess | None = None

    def start(self) -> None:
        self._path = Path(tempfile.gettempdir()) / f"claude-captura-{uuid.uuid4().hex[:8]}.png"
        self._proc = QProcess(self)
        self._proc.finished.connect(self._finished)
        self._proc.errorOccurred.connect(self._error)
        self._proc.start(*capture_command(config.PLATFORM, self._path))

    def _error(self, error):
        if error == QProcess.FailedToStart:  # e.g. spectacle not installed
            self.done.emit(QImage())

    def _finished(self, *_):
        img = QImage()
        if self._path and self._path.exists():
            img = QImage(str(self._path))
            self._path.unlink(missing_ok=True)
        self.done.emit(img)

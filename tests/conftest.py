import atexit
import functools
import os
import shutil
import tempfile
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _own_user_folders(tmp_path, monkeypatch):
    """Nothing a test does reaches the real memory or skills of whoever runs it."""
    from claude_panel import config

    monkeypatch.setattr(config, "MEMORY_DIR", tmp_path / "user-memory")
    monkeypatch.setattr(config, "USER_SKILLS_DIR", tmp_path / "user-skills")


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication  # widgets need QApplication, not just QGuiApplication

    return QApplication.instance() or QApplication([])


@functools.cache
def _runner() -> str:
    folder = Path(tempfile.mkdtemp(prefix="claude-panel-fakes-"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    (folder / "run").write_text('#!/bin/sh\n. "$0.body"\n')
    (folder / "run").chmod(0o755)
    return str(folder / "run")


def program(path: Path, body: str) -> str:
    """A fake program running `body` with sh.

    A link to one shared script: macOS checks every new executable the first time it runs (~0.1 s).
    """
    Path(f"{path}.body").write_text(body + "\n")
    path.unlink(missing_ok=True)
    path.symlink_to(_runner())
    return str(path)


def wait_for(condition, seconds=5.0):
    """Run Qt's events until `condition` holds (or the time runs out); returns its last value."""
    from PySide6.QtCore import QCoreApplication

    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.002)
    return condition()


def settle(seconds=0.05):
    """For checks that something does *not* happen: give it a chance to, with delays patched short."""
    wait_for(lambda: False, seconds)

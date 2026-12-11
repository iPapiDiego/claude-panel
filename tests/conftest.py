import atexit
import functools
import os
import shutil
import sys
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
    monkeypatch.setattr(config, "CHAT_PROVIDERS_FILE", tmp_path / "chat-providers.json")
    from claude_panel.core import last_session

    # `saved_at()` reads the date of this file: with the real one a test passed on a machine that had used the app
    # (an old file) and failed on CI (none). Now nobody has a last chat file unless the test writes it.
    monkeypatch.setattr(last_session, "LAST_SESSION_FILE", tmp_path / "last-session")


class FakeKeychain:
    """A keychain in memory (a keyring backend): no test reaches the real KWallet or Keychain of whoever runs it."""

    def __new__(cls):
        from keyring.backend import KeyringBackend
        from keyring.errors import PasswordDeleteError

        class Backend(KeyringBackend):
            priority = 1

            def __init__(self):
                self.items: dict[tuple[str, str], str] = {}

            def get_password(self, service, username):
                return self.items.get((service, username))

            def set_password(self, service, username, password):
                self.items[(service, username)] = password

            def delete_password(self, service, username):
                if (service, username) not in self.items:
                    raise PasswordDeleteError("not found")
                del self.items[(service, username)]

            def put(self, provider_id: str, key: str) -> None:
                """Leave a key as the app would (service «claude-panel»)."""
                self.items[("claude-panel", provider_id)] = key

        return Backend()


@pytest.fixture(autouse=True)
def login_home(monkeypatch, tmp_path_factory):
    """The login item (autostart entry, LaunchAgent, ~/Applications) of every test lives in a folder of its own."""
    home = tmp_path_factory.mktemp("login-home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    return home


@pytest.fixture(autouse=True)
def keychain():
    """The keychain of every test: an empty one in memory. Tests leave keys with `keychain.put(provider, key)`."""
    import keyring

    previous = keyring.get_keyring()
    fake = FakeKeychain()
    keyring.set_keyring(fake)
    yield fake
    keyring.set_keyring(previous)


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication  # widgets need QApplication, not just QGuiApplication

    return QApplication.instance() or QApplication([])


FONTS_DIR = Path(__file__).parent / "fonts"
DEJAVU = "DejaVu Sans"


@pytest.fixture(scope="session")
def dejavu(qapp):
    """DejaVu Sans from tests/fonts, registered: every machine measures the layout with the same font.

    It is the widest usual family (the one Ubuntu's CI had, where the old tests failed): the layout tests ask for
    it by name instead of whichever font is installed. The fontconfig of scripts/ci-local.sh is the other half on
    Linux; on macOS and without fontconfig, Qt gets it from here. Its license is next to it: tests/fonts/LICENSE.
    """
    from PySide6.QtGui import QFontDatabase

    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        path = FONTS_DIR / name
        assert path.is_file(), path
        QFontDatabase.addApplicationFont(str(path))
    assert DEJAVU in QFontDatabase.families()
    return DEJAVU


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


def stop_bridge(b) -> None:
    """Shut down the loop of a ClaudeBridge a test built, and leave nothing of it behind.

    Cancel what is still waiting, stop the loop, wait for its thread and close it: a loop that only gets `stop()`
    stays open with its thread, and tests that build one each (hundreds) pile them up. The module-level hooks of
    core/tools_server.py point at the newest bridge: a test must not leave them pointing at a dead one.
    """
    import asyncio

    from claude_panel.core import tools_server

    loop = b._loop

    async def drain():
        for _ in range(3):
            await asyncio.sleep(0)  # the answers the test gave reach their coroutines
        for task in asyncio.all_tasks():
            if task is not asyncio.current_task():
                task.cancel()
        await asyncio.sleep(0)

    try:
        b._connection.result(2)  # the constructor's _connect must have run before the loop stops
    except Exception:  # noqa: BLE001 - a test that replaced _submit has no real future
        pass
    if loop.is_running():
        try:
            asyncio.run_coroutine_threadsafe(drain(), loop).result(2)
        except Exception:  # noqa: BLE001 - whatever the test left, the loop stops anyway
            pass
        loop.call_soon_threadsafe(loop.stop)
    thread = getattr(b, "_thread", None)
    if thread is not None:
        thread.join(5)
    if not loop.is_running():
        loop.close()
    tools_server.set_host(None)
    tools_server.set_cover(None)
    tools_server.set_vision(None)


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


# ------------------------------------------------------------ a clean exit
# PySide6 can crash while the interpreter tears Qt down at exit (a segfault after all tests passed: exit code 139 on
# macOS and Ubuntu CI, a core dump with Python 3.15 that KDE reports as a crash). So the run ends here: close what is
# open, delete the QApplication before the garbage collector does it in any order, and leave with pytest's exit code.
_exit_status = [0]


def pytest_sessionfinish(session, exitstatus):
    _exit_status[0] = int(exitstatus)


def _close_qt() -> None:
    import gc

    try:
        import shiboken6
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtWidgets import QApplication
    except ImportError:  # no Qt: nothing to close
        return
    app = QCoreApplication.instance()
    if app is None:
        return
    if isinstance(app, QApplication):
        for widget in QApplication.topLevelWidgets():
            widget.close()
    for _ in range(3):
        QCoreApplication.processEvents()
    gc.collect()
    shiboken6.delete(app)
    gc.collect()


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config):
    """The very last hook, after the summary: close Qt cleanly and leave with the real exit code (1 on a failure)."""
    if os.environ.get("PYTEST_KEEP_PYTHON_EXIT") or hasattr(config, "workerinput"):  # opt out; xdist workers
        return
    _close_qt()
    atexit._run_exitfuncs()  # os._exit skips them (the folder of fake programs is deleted by one)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(_exit_status[0])

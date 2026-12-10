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
    monkeypatch.setattr(config, "CHAT_PROVIDERS_FILE", tmp_path / "chat-providers.json")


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

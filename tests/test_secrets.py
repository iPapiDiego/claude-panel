"""Las keys en el llavero (system/secrets.py), con un backend falso de keyring."""

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.backends import fail
from keyring.errors import KeyringError, PasswordDeleteError

from claude_panel.system import secrets

KEY = "sk-test-0123456789"


class FakeKeychain(KeyringBackend):
    priority = 1

    def __init__(self):
        self.items: dict[tuple[str, str], str] = {}
        self.locked = False

    def get_password(self, service, username):
        if self.locked:
            raise KeyringError("locked: " + KEY)  # an error text that must never reach the user
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        if self.locked:
            raise KeyringError("locked: " + KEY)
        self.items[(service, username)] = password

    def delete_password(self, service, username):
        if (service, username) not in self.items:
            raise PasswordDeleteError("not found")
        del self.items[(service, username)]


@pytest.fixture
def keychain():
    previous = keyring.get_keyring()
    fake = FakeKeychain()
    keyring.set_keyring(fake)
    yield fake
    keyring.set_keyring(previous)


@pytest.fixture
def no_keychain():
    previous = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())
    yield
    keyring.set_keyring(previous)


def test_a_key_is_saved_read_and_deleted(keychain):
    assert secrets.available() is True
    assert secrets.get_key("deepseek") is None
    secrets.set_key("deepseek", f"  {KEY}\n")  # pasted with spaces
    assert secrets.get_key("deepseek") == KEY
    assert keychain.items == {("claude-panel", "deepseek"): KEY}  # one entry per provider, service «claude-panel»
    secrets.delete_key("deepseek")
    assert secrets.get_key("deepseek") is None
    secrets.delete_key("deepseek")  # nothing there: no error


def test_each_provider_has_its_own_key(keychain):
    secrets.set_key("deepseek", "a" * 12)
    secrets.set_key("kimi", "b" * 12)
    assert secrets.get_key("deepseek") == "a" * 12 and secrets.get_key("kimi") == "b" * 12


def test_an_empty_key_is_not_saved(keychain):
    with pytest.raises(secrets.SecretsError, match="vacía"):
        secrets.set_key("deepseek", "   ")
    assert keychain.items == {}


def test_without_a_keychain_it_says_so_and_saves_nothing(no_keychain):
    assert secrets.available() is False
    for call in (
        lambda: secrets.set_key("deepseek", KEY),
        lambda: secrets.get_key("deepseek"),
        lambda: secrets.delete_key("deepseek"),
    ):
        with pytest.raises(secrets.SecretsError, match="llavero"):
            call()


def test_the_null_backend_does_not_count_as_a_keychain():
    from keyring.backends import null

    previous = keyring.get_keyring()
    keyring.set_keyring(null.Keyring())
    try:
        assert secrets.available() is False
    finally:
        keyring.set_keyring(previous)


def test_a_locked_keychain_gives_a_clear_error_without_the_key(keychain):
    keychain.locked = True
    for call in (lambda: secrets.set_key("deepseek", KEY), lambda: secrets.get_key("deepseek")):
        with pytest.raises(secrets.SecretsError) as caught:
            call()
        assert KEY not in str(caught.value) and "llavero" in str(caught.value)
        assert caught.value.__cause__ is None  # the backend error (which may carry the key) is not kept


def test_the_keychain_is_the_only_place(keychain, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    secrets.set_key("deepseek", KEY)
    assert list(tmp_path.iterdir()) == []  # no file next to it


@pytest.mark.parametrize("exception", [RuntimeError, OSError, ValueError, KeyError])
def test_any_failure_of_the_backend_is_the_same_clear_error(exception):
    """D-Bus gone, a broken plugin, a denied prompt: whatever it raises, there is no key in what the user reads."""

    class Broken(KeyringBackend):
        priority = 1

        def get_password(self, service, username):
            raise exception("backend said " + KEY)

        set_password = delete_password = get_password

    previous = keyring.get_keyring()
    keyring.set_keyring(Broken())
    try:
        for call in (
            lambda: secrets.get_key("deepseek"),
            lambda: secrets.set_key("deepseek", KEY),
            lambda: secrets.delete_key("deepseek"),
        ):
            with pytest.raises(secrets.SecretsError) as caught:
                call()
            assert KEY not in str(caught.value) and "llavero" in str(caught.value) and caught.value.__cause__ is None
    finally:
        keyring.set_keyring(previous)


def test_available_never_raises(monkeypatch):
    def boom():
        raise RuntimeError("the backends could not be loaded")

    monkeypatch.setattr(keyring, "get_keyring", boom)
    assert secrets.available() is False

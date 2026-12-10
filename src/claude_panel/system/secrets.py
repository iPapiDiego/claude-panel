"""The API keys of the providers, in the system keychain (Secret Service / KWallet on Linux, Keychain on macOS).

The keys live ONLY here: never in prefs.json, in a log, in `os.environ` or in an error message. Without a
keychain nothing is saved (there is no fallback to a file) and `SecretsError` says so.
"""

import threading

SERVICE = "claude-panel"
_LOCK = threading.RLock()  # the backends are not made for several threads at once (the window and the bridge ask)


class SecretsError(Exception):
    """The keychain cannot do it (message for the user, in Spanish; it never has a key in it)."""


NO_KEYCHAIN = (
    "No encontré un llavero del sistema donde guardar la key (en KDE: KWallet; en GNOME: Secret Service; en macOS: "
    "Llavero). Instálalo o desbloquéalo, y vuelve a intentarlo. La key no se guardó."
)


def _keyring():
    try:
        import keyring
    except ImportError as error:
        raise SecretsError("Falta el paquete «keyring» de Python: vuelve a correr scripts/install.sh.") from error
    return keyring


def available() -> bool:
    """Whether there is a keychain that can keep a key. Never raises: a backend that fails is no keychain."""
    try:
        with _LOCK:
            keyring = _keyring()
            from keyring.backends import fail, null

            backend = keyring.get_keyring()
            inner = getattr(backend, "backends", None)  # the Chainer lists the ones that can work here
            candidates = list(inner) if inner is not None else [backend]
            return any(not isinstance(each, fail.Keyring | null.Keyring) for each in candidates)
    except Exception:  # noqa: BLE001 - whatever the backends do while loading (D-Bus, plugins), it is "no keychain"
        return False


def _call(action, *args):
    """Run an operation of the keychain; any failure of the backend is a SecretsError, with no text of its own.

    The text of the original error is dropped on purpose (`from None`): a backend could put the key in it.
    """
    keyring = _keyring()
    try:
        with _LOCK:  # one operation at a time, whatever thread asks
            return action(keyring, *args)
    except Exception:  # noqa: BLE001 - NoKeyringError, locked, denied, D-Bus gone, a broken plugin…
        raise SecretsError(NO_KEYCHAIN) from None


def get_key(provider_id: str) -> str | None:
    """The key kept for this provider; None if there is none. SecretsError if the keychain cannot be read."""
    if not available():
        raise SecretsError(NO_KEYCHAIN)
    key = _call(lambda keyring, name: keyring.get_password(SERVICE, name), provider_id)
    return key or None


def set_key(provider_id: str, key: str) -> None:
    key = (key or "").strip()
    if not key:
        raise SecretsError("La key está vacía.")
    if not available():
        raise SecretsError(NO_KEYCHAIN)
    _call(lambda keyring, name, secret: keyring.set_password(SERVICE, name, secret), provider_id, key)


def _delete(keyring, name):
    try:
        keyring.delete_password(SERVICE, name)
    except keyring.errors.PasswordDeleteError:
        pass  # it was not there


def delete_key(provider_id: str) -> None:
    """Forget the key of this provider (nothing happens if there was none)."""
    if not available():
        raise SecretsError(NO_KEYCHAIN)
    _call(_delete, provider_id)

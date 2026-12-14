"""The helper the `claude` CLI runs to get an API key: `python -m claude_panel.keyhelper <provider id>`.

It is the `apiKeyHelper` of the CLI (core/providers.py:helper_settings) and the `auth.command` of the OpenAI provider
of Codex (core/codex_config.py). It reads the key of that provider from the
system keychain and prints it, nothing else. No Qt, no logs, and the key is never an argument: only the id of the
provider is. If it cannot, it prints nothing, says why on stderr (without any key) and exits with 1.

The packaged macOS app runs it as `<app executable> --key-helper <id>` (claude_panel/__main__.py). There stdout and
stderr can be None (a windowed PyInstaller app), so both are written by file descriptor: os.write works anyway.
"""

import os
import stat
import sys

from claude_panel import config
from claude_panel.core import providers
from claude_panel.system import secrets


def _fail(message: str, code: int) -> int:
    try:
        os.write(2, (message + "\n").encode(errors="replace"))
    except OSError:
        pass
    return code


def _is_socket(path: str) -> bool:
    try:
        return stat.S_ISSOCK(os.stat(path).st_mode)
    except OSError:
        return False


def _find_session_bus() -> None:
    """Linux: the keychain (Secret Service, KWallet) is reached through the session bus of D-Bus. Codex runs the
    helper with a bare environment (no DBUS_SESSION_BUS_ADDRESS), so it is set here to its standard place."""
    if config.PLATFORM != "linux" or os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "bus")
    if _is_socket(path):
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={path}"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    provider = providers.find(args[0]) if len(args) == 1 else None
    if provider is None or not provider.uses_key:
        return _fail("claude-panel: proveedor desconocido o sin key", 2)
    _find_session_bus()
    try:
        key = secrets.get_key(provider.id)
    except secrets.SecretsError as error:
        return _fail(f"claude-panel: {error}", 1)
    if not key:
        return _fail(f"claude-panel: {providers.missing_key_message(provider)}", 1)
    try:
        os.write(1, key.encode())  # straight to the pipe: no buffering, no sys.stdout (None in some bundles)
    except OSError:  # the CLI closed the pipe: no key on stderr, just fail
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

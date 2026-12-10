"""The helper the `claude` CLI runs to get an API key: `python -m claude_panel.keyhelper <provider id>`.

It is the `apiKeyHelper` of the CLI (core/providers.py:helper_settings). It reads the key of that provider from the
system keychain and prints it, nothing else. No Qt, no logs, and the key is never an argument: only the id of the
provider is. If it cannot, it prints nothing, says why on stderr (without any key) and exits with 1.

The packaged macOS app runs it as `<app executable> --key-helper <id>` (claude_panel/__main__.py). There stdout and
stderr can be None (a windowed PyInstaller app), so both are written by file descriptor: os.write works anyway.
"""

import os
import sys

from claude_panel.core import providers
from claude_panel.system import secrets


def _fail(message: str, code: int) -> int:
    try:
        os.write(2, (message + "\n").encode(errors="replace"))
    except OSError:
        pass
    return code


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    provider = providers.get(args[0]) if len(args) == 1 else None
    if provider is None or provider.id != args[0] or not provider.uses_key:
        return _fail("claude-panel: proveedor desconocido o sin key", 2)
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

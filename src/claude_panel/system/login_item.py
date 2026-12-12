"""Start at login, on both systems (the user ticks «Abrir al iniciar sesión»; `is_enabled()` says what is really there).

- macOS: a LaunchAgent that opens the .app hidden (the packaged one, or the one scripts/install/mac_setup.py makes).
- Linux: `~/.config/autostart/claude-panel.desktop` (`$XDG_CONFIG_HOME`), which runs `scripts/toggle.sh hidden`: the
  same start as Meta+C (KWin script and pid file included) but without showing the window. Only the user creates it.

`config` imports this module (for `log_path`), so it is imported inside the functions that need it.
"""

import os
import plistlib
import re
import tempfile
from pathlib import Path

from claude_panel.system.bundle import APP_NAME as BUNDLE_APP_NAME
from claude_panel.system.bundle import BUNDLE_ID, EXECUTABLE, LEGACY_APP_NAME, info

DESKTOP_NAME = "claude-panel.desktop"
APP_NAME = f"{BUNDLE_APP_NAME}.app"
LEGACY_APP = f"{LEGACY_APP_NAME}.app"  # where an install of 1.0 or earlier put it
HIDDEN_ARG = "hidden"  # of scripts/toggle.sh


def _platform() -> str:
    from claude_panel import config

    return config.PLATFORM


def _root() -> Path:
    from claude_panel import config

    return config.ROOT


def agent_path(home: Path) -> Path:
    return home / "Library" / "LaunchAgents" / f"{BUNDLE_ID}.plist"


def log_path(home: Path) -> Path:
    return home / "Library" / "Logs" / "claude-panel.log"


def launch_agent(app: Path, log: Path) -> dict:
    return {
        "Label": BUNDLE_ID,
        "ProgramArguments": [str(app / "Contents" / "MacOS" / EXECUTABLE), "--hidden"],
        "RunAtLoad": True,  # no KeepAlive: «Salir» means quit
        "LimitLoadToSessionType": "Aqua",
        "ProcessType": "Interactive",
        "AssociatedBundleIdentifiers": [BUNDLE_ID],  # shown with the app's name in Login Items
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }


# ------------------------------------------------------------ Linux: the autostart entry
def autostart_path(home: Path | None = None, env: dict | None = None) -> Path:
    """`$XDG_CONFIG_HOME/autostart/claude-panel.desktop` (only an absolute XDG path counts, as the spec says)."""
    env = os.environ if env is None else env
    configured = env.get("XDG_CONFIG_HOME", "")
    base = Path(configured) if configured and Path(configured).is_absolute() else (home or Path.home()) / ".config"
    return base / "autostart" / DESKTOP_NAME


_EXEC_SPECIAL = re.compile(r"[\s\"'\\<>~|&;$*?#()`]")


def quote_exec(arg: str) -> str:
    """One argument of an `Exec=` line (Desktop Entry spec): quoted if it needs it, reserved characters escaped.

    Inside the quotes `"`, backtick, `$` and `\\` take a backslash; as the value is also a string of the file, every
    backslash is doubled again. A `%` is `%%` (it would be a field code).
    """
    arg = arg.replace("%", "%%")
    if not arg or _EXEC_SPECIAL.search(arg):
        arg = re.sub(r'(["`$\\])', r"\\\1", arg)
        arg = '"' + arg + '"'
    return arg.replace("\\", "\\\\")


def exec_line(root: Path) -> str:
    """The command of the entry: `toggle.sh hidden` of this repository (the real path, with the quotes it needs)."""
    return f"{quote_exec(str(root / 'scripts' / 'toggle.sh'))} {HIDDEN_ARG}"


def desktop_entry(root: Path, enabled: bool = True) -> str:
    icon = str(root / "assets" / "estrela-icon.svg").replace("\\", "\\\\")  # a string value: backslashes doubled
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={BUNDLE_APP_NAME}\n"
        f"Comment=Abre {BUNDLE_APP_NAME} oculto al iniciar sesión\n"
        f"Exec={exec_line(root)}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "NoDisplay=true\n"
        f"X-GNOME-Autostart-enabled={'true' if enabled else 'false'}\n"
    )


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".claude-panel-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def _linux_enabled(path: Path) -> bool:
    """The entry exists and no desktop switched it off (`Hidden=true` or `X-GNOME-Autostart-enabled=false`)."""
    try:
        lines = [line.strip().lower() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()]
    except OSError:
        return False
    return not ("hidden=true" in lines or "x-gnome-autostart-enabled=false" in lines)


def refresh(home: Path | None = None, root: Path | None = None, env: dict | None = None) -> str:
    """Linux, from the installer: if the entry exists, point it at this repository (still on or off as it was).

    Returns «actualizado», or «» if there was none (the installer never creates it).
    """
    path = autostart_path(home, env)
    if not path.is_file():
        return ""
    _write_atomic(path, desktop_entry(root or _root(), _linux_enabled(path)))
    return "actualizado"


# ------------------------------------------------------------ macOS: which .app
def find_app(home: Path | None = None, packaged: Path | None = None) -> Path | None:
    """The .app a LaunchAgent can open: the packaged one, or the one the install script made (checked: it is ours)."""
    if packaged:
        return packaged
    for name in (APP_NAME, LEGACY_APP):
        app = (home or Path.home()) / "Applications" / name
        if info(app).get("CFBundleIdentifier") == BUNDLE_ID:
            return app
    return None


def unavailable_reason(app: Path | None = None, platform: str | None = None, root: Path | None = None) -> str:
    """Why the box cannot work here («» if it can). Shown as the tooltip of the disabled box."""
    if (platform or _platform()) == "macos":
        if app is None:
            return f"No encuentro {APP_NAME}: corre scripts/install.sh para crearla."
        return ""
    if not ((root or _root()) / "scripts" / "toggle.sh").is_file():
        return "No encuentro scripts/toggle.sh: vuelve a correr scripts/install.sh."
    return ""


# ------------------------------------------------------------ both
def is_enabled(home: Path | None = None, platform: str | None = None, env: dict | None = None) -> bool:
    """What is really on disk, not what a preference remembers."""
    if (platform or _platform()) == "macos":
        return agent_path(home or Path.home()).is_file()
    return _linux_enabled(autostart_path(home, env))


def set_enabled(
    enabled: bool,
    app: Path | None = None,
    home: Path | None = None,
    platform: str | None = None,
    root: Path | None = None,
    env: dict | None = None,
) -> None:
    """Write or remove the entry; it takes effect at the next login. OSError (in Spanish) if it cannot be done.

    macOS: no `launchctl bootout`: it would kill the running app if that agent started it. `app` is the .app to open.
    """
    home = home or Path.home()
    if (platform or _platform()) == "macos":
        _set_agent(enabled, app, home)
        return
    path = autostart_path(home, env)
    if not enabled:
        path.unlink(missing_ok=True)
        return
    root = root or _root()
    if (reason := unavailable_reason(platform="linux", root=root)) != "":
        raise OSError(reason)
    text = desktop_entry(root)
    if not path.is_file() or path.read_text(encoding="utf-8", errors="replace") != text:
        _write_atomic(path, text)


def _set_agent(enabled: bool, app: Path | None, home: Path) -> None:
    agent = agent_path(home)
    if not enabled:
        agent.unlink(missing_ok=True)
        return
    if app is None:
        raise OSError(unavailable_reason(None, "macos"))
    data = plistlib.dumps(launch_agent(app, log_path(home)))
    log_path(home).parent.mkdir(parents=True, exist_ok=True)
    agent.parent.mkdir(parents=True, exist_ok=True)
    if not agent.is_file() or agent.read_bytes() != data:
        agent.write_bytes(data)

"""Resident KWin script that says which window the user has in front, and where the panel is (Linux, Wayland).

The app loads it on start and unloads it on quit; it reports to window_dbus.SetActiveWindow.
A kill leaves it loaded, calling nobody, until the next start replaces it. `run_once` loads a
throwaway script the same way (desktop_actions uses it to bring a window to the front).
"""

import json

from PySide6.QtDBus import QDBus, QDBusConnection, QDBusMessage

from claude_panel import config
from claude_panel.system import window_dbus

NAME = "claude-panel-watch"
ONE_SHOT_NAME = "claude-panel-once"
CALL_TIMEOUT_MS = 2000

# Besides activations: the title (another tab or file) and place of the window in front change too.
_SCRIPT = """\
let front = null;
const watched = [];

function report(data) {
  callDBus(SERVICE, PATH, INTERFACE, "SetActiveWindow", JSON.stringify(data));
}

function send(w) {
  if (w !== front) return;
  if (w.minimized) { report(null); return; }
  const g = w.frameGeometry, v = workspace.virtualScreenGeometry;
  report({ caption: String(w.caption), resourceClass: String(w.resourceClass), pid: w.pid,
           x: g.x, y: g.y, width: g.width, height: g.height,
           vx: v.x, vy: v.y, vw: v.width, vh: v.height });
}

function watch(w) {
  if (!w || !w.normalWindow || String(w.resourceClass) === APP_ID) return;
  front = w;
  if (watched.indexOf(w) < 0) {
    watched.push(w);
    w.captionChanged.connect(function () { send(w); });
    w.minimizedChanged.connect(function () { send(w); });
    w.frameGeometryChanged.connect(function () { if (!w.move && !w.resize) send(w); });
    w.interactiveMoveResizeFinished.connect(function () { send(w); });
  }
  send(w);
}

workspace.windowRemoved.connect(function (w) {
  const index = watched.indexOf(w);
  if (index >= 0) watched.splice(index, 1);
  if (w === front) { front = null; report(null); }
});
workspace.windowActivated.connect(watch);
watch(workspace.activeWindow);

// Where our own window is: a capture only needs it out of the way when it covers what is taken.
function reportPanel(w) {
  const g = w.frameGeometry;
  callDBus(SERVICE, PATH, INTERFACE, "SetPanelGeometry",
           JSON.stringify(w.minimized ? null : { x: g.x, y: g.y, width: g.width, height: g.height }));
}

function own(w) {
  if (!w || !w.normalWindow || String(w.resourceClass) !== APP_ID) return;
  w.frameGeometryChanged.connect(function () { reportPanel(w); });
  w.minimizedChanged.connect(function () { reportPanel(w); });
  reportPanel(w);
}

workspace.windowAdded.connect(own);
for (const w of workspace.windowList()) own(w);
"""


def script() -> str:
    constants = {
        "APP_ID": config.APP_ID,
        "SERVICE": window_dbus.SERVICE,
        "PATH": window_dbus.PATH,
        "INTERFACE": window_dbus.INTERFACE,
    }
    return "".join(f"const {name} = {json.dumps(value)};\n" for name, value in constants.items()) + _SCRIPT


def _call(path: str, interface: str, method: str, *args) -> list | None:
    """What KWin answers, or None (no KWin, no D-Bus)."""
    message = QDBusMessage.createMethodCall("org.kde.KWin", path, interface, method)
    message.setArguments(list(args))
    reply = QDBusConnection.sessionBus().call(message, QDBus.CallMode.Block, CALL_TIMEOUT_MS)
    return reply.arguments() if reply.type() == QDBusMessage.MessageType.ReplyMessage else None


def _start(name: str, source: str) -> bool:
    """Write a script and have KWin run it (replacing an older one of that name); False without KWin."""
    path = config.CACHE_DIR / f"{name}.js"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    except OSError:
        return False
    _unload(name)
    loaded = _call("/Scripting", "org.kde.kwin.Scripting", "loadScript", str(path), name)
    if not loaded or loaded[0] < 0:
        return False
    return _call(f"/Scripting/Script{loaded[0]}", "org.kde.kwin.Script", "run") is not None


def _unload(name: str) -> None:
    _call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", name)


def unminimize_script(pid: int) -> str:
    """A script that brings a minimized window of that process back without taking the keyboard.

    Only the window that was in front when it runs gets it again (the user's app, not the panel).
    """
    return (
        "const previous = workspace.activeWindow;\n"
        "for (const w of workspace.windowList()) {\n"
        f"  if (w.pid === {int(pid)}) w.minimized = false;\n"
        "}\n"
        f"if (previous && previous.pid !== {int(pid)}) workspace.activeWindow = previous;\n"
    )


def show_script(pid: int) -> str:
    """A script that brings the windows of that process to the front: unminimized, visible, focused."""
    return (
        "for (const w of workspace.windowList()) {\n"
        f"  if (w.pid !== {int(pid)}) continue;\n"
        "  w.minimized = false; w.opacity = 1; workspace.activeWindow = w;\n"
        "}\n"
    )


def opacity_script(pid: int, opacity: int) -> str:
    """A script that makes the windows of that process invisible (0) or visible again (1).

    They stay where they are, unminimized and with the keyboard where it was: only captures stop seeing them.
    """
    return f"for (const w of workspace.windowList()) {{ if (w.pid === {int(pid)}) w.opacity = {int(opacity)}; }}\n"


def load() -> bool:
    """Run the resident script (replacing an older copy); False without KWin."""
    return _start(NAME, script())


def unload() -> None:
    _unload(NAME)


def run_once(source: str) -> bool:
    """Run a script that does its job when loaded (bring a window to the front) and unload it.

    Blocks on D-Bus: from the asyncio thread call it with asyncio.to_thread.
    """
    try:
        return _start(ONE_SHOT_NAME, source)
    finally:
        _unload(ONE_SHOT_NAME)


def start(app, endpoint: window_dbus.WindowDBus) -> bool:
    """Load it while `app` runs; not if nobody would receive what it says."""
    if not endpoint.registered or not load():
        return False
    app.aboutToQuit.connect(unload)
    return True

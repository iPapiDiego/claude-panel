"""The window in front: what Claude is told about it, on both platforms.

CoreGraphics and KWin are replaced by fakes, so no real window or D-Bus session is needed.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys

import pytest

from claude_panel import config
from claude_panel.system import active_window, kwin_watch, window_dbus
from claude_panel.system.active_window import WindowInfo
from conftest import program, wait_for


@pytest.fixture(autouse=True)
def forget_the_kwin_window(monkeypatch):
    monkeypatch.setattr(active_window, "_kwin_window", None)


# ------------------------------------------------------------ describe
@pytest.mark.parametrize(
    ("info", "line"),
    [
        (
            WindowInfo("Visual Studio Code", "main.py — claude-panel", 1),
            "Visual Studio Code — main.py — claude-panel",
        ),
        (
            WindowInfo("Finder", "Documentos", 1, location="/Users/x/Documents/"),
            "Finder — Documentos · carpeta: /Users/x/Documents/",
        ),
        (
            WindowInfo("Safari", "Inicio", 1, location="https://example.com/a"),
            "Safari — Inicio · URL: https://example.com/a",
        ),
        (WindowInfo("Safari", "", 1, location="about:blank"), "Safari · URL: about:blank"),
        (WindowInfo("Ajustes", "Ajustes", 1), "Ajustes"),
        (WindowInfo("", "", 1), "App desconocida"),
    ],
)
def test_describe(info, line):
    assert active_window.describe(info) == line


def test_describe_is_one_short_line():
    line = active_window.describe(WindowInfo("App", "uno\ndos\r\n\ttres" + "x" * 5000, 1))
    assert "\n" not in line and "\r" not in line and line.startswith("App — uno dos tres")
    assert len(line) <= 2 * active_window.MAX_FIELD + 3 and line.endswith("…")


# ------------------------------------------------------------ location
def test_location_script():
    assert "POSIX path of (target of front window as alias)" in active_window.location_script("Finder")
    assert "URL of front document" in active_window.location_script("Safari")
    for browser in ("Google Chrome", "Brave Browser", "Microsoft Edge", "Arc"):
        script = active_window.location_script(browser)
        assert script.startswith(f'tell application "{browser}"') and "URL of active tab" in script
    assert active_window.location_script("Terminal") is None
    assert active_window.location_script('Safari" to do shell script "id') is None


def fake_osascript(tmp_path, monkeypatch, body, platform="macos"):
    monkeypatch.setattr(config, "PLATFORM", platform)
    monkeypatch.setattr(active_window, "OSASCRIPT", program(tmp_path / "osascript", body))
    return asyncio.run(active_window.location(WindowInfo("Finder", "", 1)))


def test_location_returns_what_the_app_says(tmp_path, monkeypatch):
    assert fake_osascript(tmp_path, monkeypatch, "echo /Users/x/Desktop/") == "/Users/x/Desktop/"


@pytest.mark.parametrize("body", ["echo parcial; exit 1", "exit 0", "exec sleep 10"])
def test_location_gives_up(tmp_path, monkeypatch, body):
    monkeypatch.setattr(active_window, "LOCATION_TIMEOUT_S", 0.3)
    assert fake_osascript(tmp_path, monkeypatch, body) is None


def test_location_without_the_program(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(active_window, "OSASCRIPT", str(tmp_path / "missing"))
    assert asyncio.run(active_window.location(WindowInfo("Finder", "", 1))) is None


def test_location_asks_nothing_on_linux(tmp_path, monkeypatch):
    assert fake_osascript(tmp_path, monkeypatch, f'touch "{tmp_path}/ran"', platform="linux") is None
    assert not (tmp_path / "ran").exists()


@pytest.mark.skipif(shutil.which("osacompile") is None, reason="needs AppleScript (macOS)")
def test_the_finder_script_compiles(tmp_path):
    # Only Finder: compiling needs the app's dictionary, and the browsers may not be installed.
    script = active_window.location_script("Finder")
    subprocess.run(["osacompile", "-o", str(tmp_path / "a.scpt"), "-e", script], check=True, timeout=30)


# ------------------------------------------------------------ Linux: what KWin says
def kwin_json(**changes):
    data = {"caption": "main.py", "resourceClass": "code", "pid": 4321, "x": 10.4, "y": 20, "width": 800}
    data |= {"height": 600, "vx": 0, "vy": 0, "vw": 1920, "vh": 1080}
    return json.dumps(data | changes)


def test_set_active_window_slot(qapp, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    assert active_window.frontmost_window() is None  # no KWin yet
    endpoint = window_dbus.WindowDBus()
    endpoint.SetActiveWindow(kwin_json())
    info = active_window.frontmost_window()
    assert info == WindowInfo("code", "main.py", 4321, None, (10, 20, 800, 600), (0, 0, 1920, 1080))
    info.location = "/changed"
    assert active_window.frontmost_window().location is None  # a copy each time


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "{",
        "[]",
        "3",
        '"x"',
        "{}",
        kwin_json(pid="x"),
        kwin_json(x=None),
        kwin_json(width="800"),
        kwin_json(vw=float("inf")),
        kwin_json(vh=float("nan")),
        "[" * 100_000,
    ],
)
def test_set_active_window_ignores_what_it_cannot_read(qapp, monkeypatch, bad):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    endpoint = window_dbus.WindowDBus()
    endpoint.SetActiveWindow(kwin_json())
    endpoint.SetActiveWindow(bad)
    assert active_window.frontmost_window().title == "main.py"


@pytest.mark.parametrize("ours", [{"resourceClass": "claude-panel"}, {"pid": os.getpid()}])
def test_the_panel_is_never_the_window_in_front(monkeypatch, ours):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    active_window.update_from_kwin(kwin_json())
    active_window.update_from_kwin(kwin_json(caption="Claude", **ours))
    assert active_window.frontmost_window().title == "main.py"


def test_a_closed_window_is_forgotten(monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    active_window.update_from_kwin(kwin_json())
    active_window.update_from_kwin("null")
    assert active_window.frontmost_window() is None


def test_the_kwin_script():
    js = kwin_watch.script()
    assert '"SetActiveWindow"' in js and 'const APP_ID = "claude-panel";' in js
    assert "String(w.resourceClass) === APP_ID" in js and "!w.normalWindow" in js
    assert 'const SERVICE = "io.github.claudepanel";' in js and 'const PATH = "/Window";' in js
    assert "workspace.windowActivated.connect(watch);" in js and "watch(workspace.activeWindow);" in js
    keys = ("caption", "resourceClass", "pid", "x", "y", "width", "height", "vx", "vy", "vw", "vh")
    assert all(f"{key}:" in js for key in keys)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the JavaScript")
def test_the_kwin_script_reports_the_window_in_front(tmp_path, monkeypatch):
    """The real script with a fake `workspace`; its messages go through the real parser."""
    harness = """
const sent = [];
function callDBus(service, path, iface, method, data) { sent.push(data); }
function signal() { const all = []; return { connect: f => all.push(f), emit: a => all.forEach(f => f(a)) }; }
function win(resourceClass, caption) {
  return { resourceClass, caption, pid: 7, normalWindow: true, minimized: false, move: false, resize: false,
           frameGeometry: { x: 1, y: 2, width: 3, height: 4 }, captionChanged: signal(),
           minimizedChanged: signal(), frameGeometryChanged: signal(), interactiveMoveResizeFinished: signal() };
}
const editor = win("code", "a.py"), panel = win("claude-panel", "Claude"), dock = win("plasmashell", "");
dock.normalWindow = false;
const workspace = { activeWindow: editor, virtualScreenGeometry: { x: 0, y: 0, width: 100, height: 50 },
                    windowActivated: signal(), windowRemoved: signal(), windowAdded: signal(),
                    windowList: () => [editor] };
"""
    steps = """
workspace.windowActivated.emit(panel);
workspace.windowActivated.emit(dock);
workspace.windowActivated.emit(null);
editor.caption = "b.py"; editor.captionChanged.emit();
workspace.windowRemoved.emit(editor);
console.log(JSON.stringify(sent));
"""
    source = tmp_path / "watch.js"
    source.write_text(harness + kwin_watch.script() + steps)
    done = subprocess.run(["node", str(source)], capture_output=True, text=True, check=True, timeout=30)
    sent = json.loads(done.stdout)
    assert [json.loads(data) and json.loads(data)["caption"] for data in sent] == ["a.py", "b.py", None]
    monkeypatch.setattr(config, "PLATFORM", "linux")
    active_window.update_from_kwin(sent[1])
    assert active_window.frontmost_window() == WindowInfo("code", "b.py", 7, None, (1, 2, 3, 4), (0, 0, 100, 50))


@pytest.fixture
def kwin(tmp_path, monkeypatch):
    """A fake KWin: records the calls and answers what the test puts in `replies`."""
    calls, replies = [], {"loadScript": [3], "run": [], "unloadScript": [True]}
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")

    def call(path, _interface, method, *args):
        calls.append((path, method, *args))
        return replies[method]

    monkeypatch.setattr(kwin_watch, "_call", call)
    return calls, replies


class FakeApp:
    def __init__(self):
        self.on_quit = []
        self.aboutToQuit = self

    def connect(self, slot):
        self.on_quit.append(slot)


class Endpoint:
    def __init__(self, registered=True):
        self.registered = registered


def test_loads_on_start_and_unloads_on_quit(kwin, tmp_path):
    calls, _ = kwin
    app = FakeApp()
    assert kwin_watch.start(app, Endpoint())
    path = tmp_path / "cache" / "claude-panel-watch.js"
    assert path.read_text(encoding="utf-8") == kwin_watch.script()
    assert calls == [
        ("/Scripting", "unloadScript", "claude-panel-watch"),
        ("/Scripting", "loadScript", str(path), "claude-panel-watch"),
        ("/Scripting/Script3", "run"),
    ]
    del calls[:]
    app.on_quit[0]()
    assert calls == [("/Scripting", "unloadScript", "claude-panel-watch")]


@pytest.mark.parametrize("answer", [{"loadScript": None}, {"loadScript": [-1]}, {"run": None}])
def test_without_kwin_nothing_is_loaded(kwin, answer):
    kwin[1].update(answer)
    app = FakeApp()
    assert not kwin_watch.start(app, Endpoint()) and not app.on_quit


def test_not_loaded_if_nobody_would_listen(kwin):
    assert not kwin_watch.start(FakeApp(), Endpoint(registered=False))
    assert kwin[0] == []


# ------------------------------------------------------------ macOS: CoreGraphics
class FakeCoreFoundation:
    """CF objects are numbers that stand for Python values; counts what is left to release."""

    def __init__(self, windows):
        self.objects, self.owned = {}, []
        self.list = self._new(windows) if windows is not None else None

    def _new(self, value):
        if isinstance(value, dict):
            value = {key: self._new(item) for key, item in value.items()}
        elif isinstance(value, list):
            value = [self._new(item) for item in value]
        handle = len(self.objects) + 1
        self.objects[handle] = value
        return handle

    def CGWindowListCopyWindowInfo(self, option, relative_to):  # noqa: N802
        assert (option, relative_to) == (17, 0)  # on screen only, without desktop elements
        if self.list:
            self.owned.append(self.list)
        return self.list

    def CFArrayGetCount(self, array):  # noqa: N802
        return len(self.objects[array])

    def CFArrayGetValueAtIndex(self, array, index):  # noqa: N802
        return self.objects[array][index]

    def CFStringCreateWithCString(self, _allocator, text, _encoding):  # noqa: N802
        handle = self._new(text.decode())
        self.owned.append(handle)
        return handle

    def CFDictionaryGetValue(self, dictionary, key):  # noqa: N802
        return self.objects[dictionary].get(self.objects[key])

    def CFStringGetLength(self, string):  # noqa: N802
        return len(self.objects[string])

    def CFStringGetMaximumSizeForEncoding(self, length, _encoding):  # noqa: N802
        return length * 3

    def CFStringGetCString(self, string, buffer, _size, _encoding):  # noqa: N802
        buffer.value = self.objects[string].encode()
        return True

    def CFNumberGetValue(self, number, kind, out):  # noqa: N802
        out._obj.value = self.objects[number] if kind == 13 else int(self.objects[number])
        return True

    def CFRelease(self, handle):  # noqa: N802
        self.owned.remove(handle)


def cg_window(owner, pid, layer=0, name="", number=1):
    window = {"kCGWindowOwnerName": owner, "kCGWindowOwnerPID": pid, "kCGWindowLayer": layer}
    window |= {"kCGWindowNumber": number, "kCGWindowBounds": {"X": 5.0, "Y": 25.0, "Width": 640.0, "Height": 480.0}}
    return window | ({"kCGWindowName": name} if name else {})


def mac_front(monkeypatch, windows):
    fake = FakeCoreFoundation(windows)
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(active_window, "_frameworks", lambda: (fake, fake))
    info = active_window.frontmost_window()
    assert fake.owned == []  # everything we created or copied is released
    return info


def test_mac_takes_the_first_app_window_that_is_not_ours(monkeypatch):
    windows = [
        cg_window("Window Server", 100, layer=25),
        cg_window("Claude Panel", os.getpid(), name="Claude"),
        cg_window("Código", 200, name="día.py — claude-panel", number=77),
        cg_window("Finder", 300),
    ]
    info = mac_front(monkeypatch, windows)
    assert info == WindowInfo("Código", "día.py — claude-panel", 200, 77, (5, 25, 640, 480))


def test_mac_without_screen_recording_there_is_no_title(monkeypatch):
    info = mac_front(monkeypatch, [cg_window("Finder", 300)])
    assert (info.app, info.title) == ("Finder", "")


@pytest.mark.parametrize("windows", [None, [], [cg_window("Dock", 1, layer=20)]])
def test_mac_with_no_window_in_front(monkeypatch, windows):
    assert mac_front(monkeypatch, windows) is None


def test_linux_needs_no_screen_permission(monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    monkeypatch.setattr(active_window, "_frameworks", lambda: pytest.fail("loaded CoreGraphics"))
    assert active_window.screen_access() and active_window.request_screen_access()


def test_open_screen_settings_goes_to_screen_recording(tmp_path, monkeypatch):
    asked = tmp_path / "asked"
    monkeypatch.setattr(active_window, "OPEN", program(tmp_path / "open", f'printf "%s" "$1" > "{asked}"'))
    active_window.open_screen_settings()
    expected = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
    assert wait_for(lambda: asked.is_file() and asked.read_text() == expected)


@pytest.mark.skipif(sys.platform != "darwin", reason="needs CoreGraphics (macOS)")
def test_real_window_list(monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    assert isinstance(active_window.screen_access(), bool)
    info = active_window.frontmost_window()  # None on a machine with nothing open (CI)
    if info:
        assert info.app and info.pid != os.getpid() and info.window_id > 0 and len(info.geometry) == 4

"""System services: screen capture, notifications and the Claude login, on both platforms.

The system programs are replaced by small shell scripts, so nothing opens on screen.
"""

import asyncio
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage

from claude_panel import config
from claude_panel.system import active_window, capture, claude_auth, notify
from claude_panel.system.active_window import WindowInfo
from conftest import program, settle, wait_for


# ------------------------------------------------------------ capture
def test_linux_capture_still_uses_spectacle():
    assert capture.capture_command("linux", Path("/t/a.png")) == ("spectacle", ["-b", "-n", "-r", "-o", "/t/a.png"])


@pytest.mark.parametrize("cancelled", [False, True])
def test_mac_capture(qapp, tmp_path, monkeypatch, cancelled):
    png = tmp_path / "shot.png"
    image = QImage(4, 3, QImage.Format_RGB32)
    image.fill(QColor("red"))
    assert image.save(str(png))
    # Esc in screencapture: no file is written
    body = f'echo "$@" > "{tmp_path}/args"\n' + ("exit 1" if cancelled else f'cp "{png}" "$3"')
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(capture, "SCREENCAPTURE", program(tmp_path / "screencapture", body))
    region = capture.RegionCapture()
    got = []
    region.done.connect(got.append)
    region.start()
    assert wait_for(lambda: got)
    flags, interactive, target = (tmp_path / "args").read_text().split()
    assert (flags, interactive) == ("-i", "-x") and target.endswith(".png")
    assert got[0].isNull() if cancelled else (got[0].width(), got[0].height()) == (4, 3)
    assert not Path(target).exists()


# ------------------------------------------------------------ capture without asking
def test_window_capture_commands():
    info = WindowInfo("App", "", 1, window_id=42)
    path = Path("/t/a.png")
    command = capture.window_capture_command
    assert command("macos", path, info, "window") == (capture.SCREENCAPTURE, ["-x", "-o", "-l", "42", "/t/a.png"])
    assert command("macos", path, None, "screen") == (capture.SCREENCAPTURE, ["-x", "-m", "/t/a.png"])
    for scope in ("window", "screen"):
        assert command("linux", path, info, scope) == ("spectacle", ["-b", "-n", "-f", "-o", "/t/a.png"])


@pytest.mark.parametrize(
    ("geometry", "screen", "size", "rect"),
    [
        ((100, 50, 800, 600), (0, 0, 1920, 1080), (1920, 1080), (100, 50, 800, 600)),
        ((100, 40, 800, 600), (0, 0, 1536, 864), (1920, 1080), (125, 50, 1000, 750)),  # scaled 125 %
        ((2000, 0, 500, 500), (0, 0, 3840, 1080), (7680, 2160), (4000, 0, 1000, 1000)),  # 2nd screen, 200 %
        ((-1900, 10, 100, 100), (-1920, 0, 3840, 1080), (3840, 1080), (20, 10, 100, 100)),
        ((-50, -20, 200, 100), (0, 0, 1000, 500), (1000, 500), (0, 0, 150, 80)),  # partly outside
        ((900, 450, 500, 500), (0, 0, 1000, 500), (1000, 500), (900, 450, 100, 50)),
        ((2000, 0, 10, 10), (0, 0, 1000, 500), (1000, 500), None),  # outside
        ((0, 0, 0, 10), (0, 0, 1000, 500), (1000, 500), None),
        ((0, 0, 10, 10), (0, 0, 0, 0), (1000, 500), None),
    ],
)
def test_crop_rect(geometry, screen, size, rect):
    assert capture.crop_rect(geometry, screen, size) == rect


def fake_grab(tmp_path, monkeypatch, platform, scope, info=None, body=None):
    """`grab` with a fake screenshot program that writes an 40x20 image: left half red, right blue."""
    shot = QImage(40, 20, QImage.Format_RGB32)
    shot.fill(QColor("red"))
    for x in range(20, 40):
        for y in range(20):
            shot.setPixelColor(x, y, QColor("blue"))
    assert shot.save(str(tmp_path / "shot.png"))
    # the file is the last argument
    body = body or f'for last; do :; done; cp "{tmp_path}/shot.png" "$last"'
    fake = program(tmp_path / "shooter", f'echo "$@" > "{tmp_path}/args"\n{body}')
    monkeypatch.setattr(config, "PLATFORM", platform)
    monkeypatch.setattr(capture, "SCREENCAPTURE" if platform == "macos" else "SPECTACLE", fake)
    return asyncio.run(capture.grab(scope, info))


def captured_args(tmp_path):
    *flags, target = (tmp_path / "args").read_text().split()
    assert not Path(target).exists() and not Path(target).parent.exists()  # nothing left behind
    return flags


def test_grab_mac_window(qapp, tmp_path, monkeypatch):
    front = WindowInfo("App", "", 1, window_id=9)
    monkeypatch.setattr(active_window, "frontmost_window", lambda: front)
    image = fake_grab(tmp_path, monkeypatch, "macos", "window")
    assert (image.width(), image.height()) == (40, 20)
    assert captured_args(tmp_path) == ["-x", "-o", "-l", "9"]


def test_grab_mac_screen_needs_no_window(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(active_window, "frontmost_window", lambda: pytest.fail("not needed"))
    assert fake_grab(tmp_path, monkeypatch, "macos", "screen").width() == 40
    assert captured_args(tmp_path) == ["-x", "-m"]


def test_grab_linux_crops_the_window(qapp, tmp_path, monkeypatch):
    # the right half of a 20x10 desktop, captured at 200 %
    info = WindowInfo("code", "", 1, geometry=(10, 0, 10, 10), screen=(0, 0, 20, 10))
    image = fake_grab(tmp_path, monkeypatch, "linux", "window", info)
    assert (image.width(), image.height()) == (20, 20)
    assert {image.pixelColor(x, 0).name() for x in range(20)} == {"#0000ff"}
    assert captured_args(tmp_path) == ["-b", "-n", "-f", "-o"]


def test_grab_linux_screen_is_not_cropped(qapp, tmp_path, monkeypatch):
    assert fake_grab(tmp_path, monkeypatch, "linux", "screen").width() == 40


@pytest.mark.parametrize(
    ("platform", "info"),
    [
        ("macos", None),
        ("macos", WindowInfo("App", "", 1)),
        ("linux", None),
        ("linux", WindowInfo("App", "", 1)),
    ],
)
def test_grab_never_shows_more_than_the_window_asked(qapp, tmp_path, monkeypatch, platform, info):
    monkeypatch.setattr(active_window, "frontmost_window", lambda: None)
    assert fake_grab(tmp_path, monkeypatch, platform, "window", info) is None
    assert not (tmp_path / "args").exists()  # nothing was captured
    assert fake_grab(tmp_path, monkeypatch, platform, "otra cosa", info) is None  # unknown scope: the window


def test_grab_linux_window_out_of_the_capture(qapp, tmp_path, monkeypatch):
    info = WindowInfo("code", "", 1, geometry=(500, 0, 10, 10), screen=(0, 0, 20, 10))
    assert fake_grab(tmp_path, monkeypatch, "linux", "window", info) is None


@pytest.mark.parametrize("body", ["exit 1", "exit 0", "exec sleep 10"])
def test_grab_fails_quietly(qapp, tmp_path, monkeypatch, body):
    monkeypatch.setattr(capture, "GRAB_TIMEOUT_S", 0.3)
    assert fake_grab(tmp_path, monkeypatch, "macos", "screen", body=body) is None
    captured_args(tmp_path)


# ------------------------------------------------------------ notifications
HOSTILE = 'dijo "hola"; \\ "; do shell script "touch PWNED" --'


def test_linux_notification_is_unchanged():
    assert notify.command("linux", "T", "B", Path("/i.svg")) == [
        "notify-send",
        "-a",
        "Estrela",
        "-i",
        "/i.svg",
        "--action=open=Abrir",
        "--expire-time=15000",
        "T",
        "B",
    ]


def test_mac_notification_passes_the_texts_as_arguments():
    quiet = notify.command("macos", "a", "b", Path("/i.svg"))
    loud = notify.command("macos", "-e", HOSTILE, Path("/i.svg"))
    assert loud[:-2] == quiet[:-2] and loud[-2:] == ["-e", HOSTILE]  # the script never changes
    assert loud[-3] == "--" and loud[0] == "/usr/bin/osascript"
    assert not any(HOSTILE in part for part in loud[:-1])


@pytest.mark.skipif(shutil.which("osascript") is None, reason="needs AppleScript (macOS)")
def test_applescript_does_not_run_the_text(tmp_path, monkeypatch):
    # The real script, with the line that shows the banner replaced by one that returns the texts.
    monkeypatch.setattr(notify, "_SHOW", "return (item 1 of argv) & linefeed & (item 2 of argv)")
    cmd = notify.command("macos", "-e", HOSTILE, Path("/i.svg"))
    done = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp_path, check=True, timeout=30)
    assert done.stdout == f"-e\n{HOSTILE}\n"
    assert list(tmp_path.iterdir()) == []


def test_mac_notify_runs_osascript(tmp_path, monkeypatch):
    log = tmp_path / "args"
    fake = program(tmp_path / "osascript", f'printf "%s\\n" "$@" > "{log}.part"; mv "{log}.part" "{log}"; echo open')
    opened = program(tmp_path / "open-app", f'touch "{tmp_path}/opened"')
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(notify, "OSASCRIPT", fake)
    notify.notify("Claude terminó", "listo\0!", Path("/i.svg"), on_open=Path(opened))
    assert wait_for(log.exists)
    assert log.read_text().splitlines()[-2:] == ["Claude terminó", "listo!"]
    settle(0.1)
    assert not (tmp_path / "opened").exists()  # osascript has no «Abrir» button


# ------------------------------------------------------------ login
LOGGED_OUT = '{"loggedIn": false}'


def account(email):
    return f'{{"loggedIn": true, "email": "{email}"}}'


@pytest.fixture
def mac_login(qapp, tmp_path, monkeypatch):
    """A fake `claude` and a fake `open` that runs the .command file as Terminal would."""
    state = tmp_path / "state.json"
    state.write_text(LOGGED_OUT)
    on_login = tmp_path / "on-login"
    on_login.write_text(f"sleep 0.05; echo '{account('ana@example.com')}' > \"{state}\"")
    claude = program(tmp_path / "claude", f'case "$2" in status) cat "{state}" ;; login) . "{on_login}" ;; esac')
    opened = tmp_path / "opened"
    terminal = program(
        tmp_path / "open",
        f'echo "$1 $2 $3" > "{opened}"; ls -ld "$(dirname "$3")" >> "{opened}"\nsh "$3" >/dev/null 2>&1 &',
    )
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(claude_auth, "CLAUDE_BIN", Path(claude))
    monkeypatch.setattr(claude_auth, "OPEN", terminal)
    monkeypatch.setattr(claude_auth, "POLL_MS", 20)
    auth = claude_auth.ClaudeAuth()
    finished = []
    auth.login_finished.connect(lambda: finished.append(state.read_text().strip()))

    def folder():
        return Path(opened.read_text().splitlines()[0].split(" ", 2)[2]).parent

    yield auth, finished, state, on_login, opened, folder


def test_mac_login_waits_for_the_session(mac_login):
    auth, finished, _state, _on_login, opened, folder = mac_login
    auth.login()
    assert wait_for(lambda: finished)
    settle()  # a couple more polls
    assert finished == [account("ana@example.com")]  # once, and after signing in
    first, listing = opened.read_text().splitlines()
    assert first.startswith("-a Terminal ") and first.endswith(".command")
    assert listing.startswith("drwx------")  # private folder
    assert not folder().exists()


def test_mac_switching_accounts_does_not_end_at_once(mac_login):
    auth, finished, state, on_login, _opened, _folder = mac_login
    state.write_text(account("old@example.com"))
    # long enough for several polls that still see the old account
    on_login.write_text(f"sleep 0.1; echo '{account('new@example.com')}' > \"{state}\"; sleep 1")
    auth.login()
    assert wait_for(lambda: finished)
    assert finished == [account("new@example.com")]


@pytest.mark.parametrize("before", [LOGGED_OUT, account("old@example.com")])
def test_mac_login_ends_when_the_terminal_command_does(mac_login, before):
    auth, finished, state, on_login, _opened, folder = mac_login
    state.write_text(before)
    on_login.write_text("exit 1")  # cancelled, or the same account again
    auth.login()
    assert wait_for(lambda: finished)
    settle()  # a couple more polls
    assert finished == [before] and not folder().exists()


def test_mac_login_gives_up_after_the_time_limit(mac_login, tmp_path, monkeypatch):
    auth, finished, *_ = mac_login
    log = tmp_path / "never-ran"
    monkeypatch.setattr(claude_auth, "OPEN", program(tmp_path / "idle", f'echo "$3" > "{log}"'))
    monkeypatch.setattr(claude_auth, "LOGIN_TIMEOUT_MS", 60)
    auth.login()
    assert wait_for(lambda: finished)
    settle()  # a couple more polls
    assert finished == [LOGGED_OUT]
    assert not Path(log.read_text().strip()).parent.exists()


@pytest.mark.parametrize("opener", ["/no/such/open", "/usr/bin/false"])
def test_mac_login_ends_if_terminal_does_not_open(mac_login, monkeypatch, opener):
    auth, finished, *_ = mac_login
    monkeypatch.setattr(claude_auth, "OPEN", opener)
    auth.login()
    assert wait_for(lambda: finished)
    settle()  # a couple more polls
    assert finished == [LOGGED_OUT]


def test_linux_login_still_uses_konsole(qapp, monkeypatch):
    ran = []
    monkeypatch.setattr(config, "PLATFORM", "linux")
    auth = claude_auth.ClaudeAuth()
    monkeypatch.setattr(auth, "_run", lambda program, args, on_done: ran.append((program, args)))
    auth.login()
    assert ran == [("konsole", ["--separate", "-e", str(claude_auth.CLAUDE_BIN), "auth", "login"])]


QUIT_DURING_A_CHECK = """
import gc, sys, time
from pathlib import Path
from PySide6.QtCore import QCoreApplication
from claude_panel.system import claude_auth

claude_auth.CLAUDE_BIN = Path(sys.argv[1])
app = QCoreApplication([])

def spin(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)

for _ in range(2):
    auth = claude_auth.ClaudeAuth()
    auth.check()
    auth.check()
    spin(0.02)
    del auth  # with both `claude auth status` still running
    gc.collect()
    spin(0.15)
"""


@pytest.mark.slow
def test_destroying_the_auth_during_a_check_does_not_crash(tmp_path):
    # Qt destroys the running processes with their parent and still emits `finished`.
    # The script's own `sleep` outlives it: the spin after `del` must last longer than that sleep.
    claude = program(tmp_path / "claude", "sleep 0.1")
    done = subprocess.run([sys.executable, "-c", QUIT_DURING_A_CHECK, claude], capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr[-500:]

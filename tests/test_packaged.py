"""The .app built by scripts/build-dmg.sh: its folders, its first start and its section in Settings."""

import os
import plistlib
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from claude_panel import config
from claude_panel.core import version
from claude_panel.system import bundle, first_run, login_item, session_notes

PYPROJECT = tomllib.loads((config.ROOT / "pyproject.toml").read_text())["project"]


# ------------------------------------------------------------ one version, one place
def test_the_version_comes_from_pyproject():
    assert PYPROJECT["version"] == config.VERSION and config.FROZEN is False and config.APP_BUNDLE is None
    assert "__version__" not in (config.ROOT / "src" / "claude_panel" / "__init__.py").read_text()


def test_a_half_written_info_plist_is_not_an_error(tmp_path):
    from claude_panel.core.version import UNKNOWN, read_version
    from claude_panel.system import bundle

    app = tmp_path / "Claude Panel.app"
    (app / "Contents").mkdir(parents=True)
    (app / "Contents" / "Info.plist").write_text('<?xml version="1.0"?><plist><dict><key>')
    assert bundle.info(app) == {} and read_version(tmp_path, app) == UNKNOWN


def test_the_version_of_the_app_comes_from_its_info_plist(tmp_path):
    (tmp_path / "Contents").mkdir()
    (tmp_path / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "9.8.7"}))
    assert version.read_version(tmp_path / "nowhere", tmp_path) == "9.8.7"
    assert version.read_version(tmp_path / "nowhere", None) == "0.0.0"


FROZEN = """
import sys
app = sys.argv[1] + "/Contents"
sys.frozen, sys._MEIPASS, sys.executable = True, app + "/Frameworks", app + "/MacOS/claude-panel"
from claude_panel import config
for value in (config.FROZEN, config.ROOT, config.SKILLS_DIR, config.APP_ICON, config.APP_BUNDLE, config.VERSION):
    print(value)
"""


@pytest.mark.skipif(sys.platform != "darwin", reason="only macOS is packaged")
def test_a_packaged_app_looks_for_its_files_inside_itself(tmp_path):
    app = tmp_path / "Claude Panel.app"
    (app / "Contents").mkdir(parents=True)
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "9.8.7"}))
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "PYTHONPATH": str(config.ROOT / "src")}
    out = subprocess.run([sys.executable, "-c", FROZEN, app], env=env, capture_output=True, text=True, check=True)
    frameworks = f"{app}/Contents/Frameworks"
    assert out.stdout.splitlines() == [
        "True",
        frameworks,
        f"{frameworks}/templates/skills",
        f"{frameworks}/assets/claude-chat.svg",
        str(app),
        "9.8.7",
    ]


# ------------------------------------------------------------ where the app is
@pytest.mark.parametrize(
    ("path", "read_only", "misplaced"),
    [
        ("/Applications/Claude Panel.app", False, False),
        ("/Users/x/Applications/Claude Panel.app", False, False),
        ("/private/var/folders/a/T/AppTranslocation/1234/d/Claude Panel.app", True, True),
        ("/Volumes/Claude Panel/Claude Panel.app", True, True),  # still inside the .dmg
        ("/Volumes/Disco/Applications/Claude Panel.app", False, False),  # installed on another disk
    ],
)
def test_misplaced(path, read_only, misplaced):
    assert bundle.is_misplaced(Path(path), read_only=lambda _: read_only) is misplaced


def test_writable(tmp_path):
    app = tmp_path / "Apps" / "Claude Panel.app"
    app.mkdir(parents=True)
    assert bundle.is_writable(app)
    if os.getuid() != 0:
        app.parent.chmod(0o555)
        try:
            assert not bundle.is_writable(app)
        finally:
            app.parent.chmod(0o755)


# ------------------------------------------------------------ start at login
def test_login_item(tmp_path):
    app = tmp_path / "Claude Panel.app"
    agent = login_item.agent_path(tmp_path)
    assert agent == tmp_path / "Library" / "LaunchAgents" / "io.github.claudepanel.plist"
    login_item.set_enabled(True, app, tmp_path, platform="macos")
    data = plistlib.loads(agent.read_bytes())
    assert data["ProgramArguments"] == [f"{app}/Contents/MacOS/claude-panel", "--hidden"]
    assert data["RunAtLoad"] is True and "KeepAlive" not in data
    assert data["StandardOutPath"] == str(tmp_path / "Library" / "Logs" / "claude-panel.log")
    assert login_item.is_enabled(tmp_path, platform="macos")
    login_item.set_enabled(False, app, tmp_path, platform="macos")
    assert not agent.exists() and not login_item.is_enabled(tmp_path, platform="macos")
    login_item.set_enabled(False, app, tmp_path, platform="macos")  # already off: no error


# ------------------------------------------------------------ first start
class Start:
    def __init__(self, tmp: Path):
        self.home, self.app = tmp / "home", tmp / "Claude Panel.app"
        self.session, self.prefs = tmp / "session", tmp / "prefs.json"
        self.summaries = []

    def run(self, misplaced: bool = False) -> None:
        def summary():
            self.summaries.append(1)
            return "macOS 27, RAM 16 GB."

        first_run.setup(
            self.app, misplaced, home=self.home, session=self.session, prefs_path=self.prefs, summary=summary
        )

    def saved(self) -> dict:
        from claude_panel.core import prefs

        return prefs.load(self.prefs, None)


@pytest.fixture
def start(tmp_path):
    return Start(tmp_path)


def test_the_first_start_does_what_the_installer_did(start):
    start.run()
    notes = (start.session / "CLAUDE.md").read_text()
    assert "- Sistema: macOS 27, RAM 16 GB." in notes and "{" not in notes
    assert login_item.agent_path(start.home).is_file() and start.saved() == {"start_at_login": True}


def test_the_next_starts_keep_what_the_user_has(start):
    start.run()
    (start.session / "CLAUDE.md").write_text("mis notas")
    start.app = start.app.parent / "otra carpeta" / "Claude Panel.app"  # the user moved it
    start.run()
    assert (start.session / "CLAUDE.md").read_text() == "mis notas" and len(start.summaries) == 1
    data = plistlib.loads(login_item.agent_path(start.home).read_bytes())
    assert data["ProgramArguments"][0].startswith(str(start.app))


def test_start_at_login_turned_off_stays_off(start):
    start.prefs.write_text('{"start_at_login": false, "model": "haiku"}')
    start.run()
    assert not login_item.agent_path(start.home).exists()
    assert start.saved() == {"start_at_login": False, "model": "haiku"}


def test_a_misplaced_app_does_not_start_at_login(start):
    start.run(misplaced=True)  # a path inside the .dmg would break at the next login
    assert (start.session / "CLAUDE.md").is_file()
    assert not login_item.agent_path(start.home).exists() and start.saved() == {}


def test_the_installer_script_writes_the_same_notes():
    script = (config.ROOT / "scripts" / "install" / "mac_setup.py").read_text()
    assert "claude_panel.system.session_notes" in script and "def write_session_notes" not in script
    assert "claude_panel.system.login_item" in script and "def launch_agent" not in script
    assert session_notes.write_session_notes


# ------------------------------------------------------------ the smoke test of the build
def test_self_test_in_this_process(qapp, capsys):
    from claude_panel import selftest

    assert selftest.run() == 0 and f"self-test OK {config.VERSION}" in capsys.readouterr().out


@pytest.mark.slow  # a whole new app, as the build runs it
def test_self_test_from_the_command_line(tmp_path):
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(config.ROOT / "src"), "QT_QPA_PLATFORM": "offscreen"}
    code = "import sys; sys.argv = ['claude-panel', '--self-test']; from claude_panel.app import main; main()"
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"self-test OK {config.VERSION}" in done.stdout
    assert list(tmp_path.glob(".config/claude-panel/*")) == []  # it writes none of the user's data


def test_self_test_reports_what_is_missing(monkeypatch, qapp, tmp_path):
    from claude_panel import selftest

    monkeypatch.setattr(config, "SKILLS_DIR", tmp_path)
    monkeypatch.setattr(config, "APP_ICON", tmp_path / "no.svg")
    problems = selftest.check()
    assert any("skills" in p for p in problems) and any("icono" in p for p in problems)


# ------------------------------------------------------------ the build
def test_the_packaged_app_carries_keyring_its_backends_and_the_provider_logos():
    spec = (config.ROOT / "scripts" / "claude-panel.spec").read_text()
    assert 'copy_metadata("keyring")' in spec  # its entry points: without them no backend is found
    assert 'collect_submodules("keyring.backends")' in spec  # macOS: keyring.backends.macOS (+ api, _macos)
    assert 'collect_submodules("claude_panel")' in spec  # includes keyhelper, the apiKeyHelper
    assert '(str(ROOT / "assets"), "assets")' in spec  # includes assets/providers/*.svg
    assert 'collect_data_files("certifi")' in spec  # the CAs of the key test on macOS


def test_the_macos_installer_checks_the_keyring_backend_in_the_venv():
    text = (config.ROOT / "scripts" / "install" / "macos.sh").read_text()
    assert "from keyring.backends import macOS" in text and '"$VPY" -c' in text


def test_the_info_plist_does_not_quarantine_downloads():
    import importlib.util

    spec = importlib.util.spec_from_file_location("mac_setup", config.ROOT / "scripts" / "install" / "mac_setup.py")
    mac_setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mac_setup)
    assert "LSFileQuarantineEnabled" not in mac_setup.info_plist("1.0.0", icon=True)


def test_build_script_parses_with_the_bash_of_macos():
    subprocess.run(["/bin/bash", "-n", config.ROOT / "scripts" / "build-dmg.sh"], check=True)
    assert os.access(config.ROOT / "scripts" / "build-dmg.sh", os.X_OK)

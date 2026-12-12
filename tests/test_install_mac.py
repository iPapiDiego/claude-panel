"""scripts/install.sh and uninstall.sh on macOS, and what they generate.

The scripts run for real inside a copy of the repo with a fake HOME; `uname`, `uv`, `launchctl`
and `system_profiler` are stand-ins that only write down what they were asked.
"""

import importlib.util
import os
import plistlib
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from claude_panel import config
from claude_panel.system import login_item, session_notes

spec = importlib.util.spec_from_file_location("mac_setup", config.ROOT / "scripts" / "install" / "mac_setup.py")
mac_setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mac_setup)

TEMPLATE = config.ROOT / "templates" / "session-CLAUDE.macos.md"
LABEL = "io.github.claudepanel"
# A python.org (framework) Python is another app to macOS: the installer rightly rebuilds a venv made from it.
framework_python = pytest.mark.skipif(
    bool(sysconfig.get_config_var("PYTHONFRAMEWORK")), reason="the tests' Python is a framework build"
)


# ------------------------------------------------------------ what is generated
def test_session_notes_are_filled_in(tmp_path):
    session = tmp_path / "se & ss|ion"
    assert session_notes.write_session_notes(session, TEMPLATE, "Ana & Co", "macOS 27, RAM 16 GB.")
    notes = (session / "CLAUDE.md").read_text()
    assert "{NAME}" not in notes and "{SYSTEM}" not in notes and "{SESSION}" not in notes
    assert "Ana & Co la usa" in notes and "- Sistema: macOS 27, RAM 16 GB." in notes
    assert f"cd '{session}/.claude/skills/diagnostico' && python3 memoria-por-app.py" in notes


def test_notes_the_user_edited_are_left_alone(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("mis notas")
    assert not session_notes.write_session_notes(tmp_path, TEMPLATE, "Ana", "macOS")
    assert (tmp_path / "CLAUDE.md").read_text() == "mis notas"


def test_system_summary():
    answers = {
        ("sw_vers", "-productVersion"): "27.2.1\n",
        ("sysctl", "-n", "machdep.cpu.brand_string"): "Apple M4\n",
        ("sysctl", "-n", "hw.memsize"): f"{16 * 1024**3}\n",
    }
    assert session_notes.system_summary(lambda *a: answers.get(a, "")) == "macOS 27.2.1, CPU Apple M4, RAM 16 GB."
    answers[("system_profiler", "SPDisplaysDataType")] = "  Chipset Model: AMD Radeon Pro 5500M\n"
    assert "GPU AMD Radeon Pro 5500M" in session_notes.system_summary(lambda *a: answers.get(a, ""))


def test_info_plist():
    info = mac_setup.info_plist("1.2.3", icon=True)
    assert info["CFBundleIdentifier"] == LABEL and info["LSUIElement"] is True
    assert info["CFBundleExecutable"] == "claude-panel" and info["CFBundlePackageType"] == "APPL"
    assert info["CFBundleShortVersionString"] == "1.2.3" and info["CFBundleIconFile"] == "AppIcon"
    # what Claude does from this app (osascript to Finder, files) is asked in the app's name
    assert info["NSAppleEventsUsageDescription"] and info["NSDocumentsFolderUsageDescription"]
    assert "pantalla" in info["NSScreenCaptureUsageDescription"]  # companion mode and captures
    assert "CFBundleIconFile" not in mac_setup.info_plist("1", icon=False)


def test_launch_agent():
    agent = login_item.launch_agent(Path("/Users/x/Applications/Estrela.app"), Path("/Users/x/l.log"))
    assert agent["Label"] == LABEL
    assert agent["ProgramArguments"] == [
        "/Users/x/Applications/Estrela.app/Contents/MacOS/claude-panel",
        "--hidden",
    ]
    assert agent["RunAtLoad"] is True and "KeepAlive" not in agent  # «Salir» means quit
    assert agent["StandardOutPath"] == agent["StandardErrorPath"] == "/Users/x/l.log"


def fake_bundle(app: Path, identifier: str) -> Path:
    (app / "Contents").mkdir(parents=True)
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": identifier}))
    return app


def test_the_app_is_called_estrela():
    info = mac_setup.info_plist("1", icon=True)
    assert info["CFBundleName"] == info["CFBundleDisplayName"] == "Estrela"
    assert mac_setup.APP_NAME == "Estrela" and mac_setup.LEGACY_APP_NAME == "Claude Panel"


def test_the_old_app_of_this_project_is_removed(tmp_path):
    app = tmp_path / "Estrela.app"
    legacy = fake_bundle(tmp_path / "Claude Panel.app", LABEL)
    assert mac_setup.remove_legacy(app) is True and not legacy.exists()
    assert mac_setup.remove_legacy(app) is False  # nothing left


def test_an_old_app_name_of_somebody_else_is_never_removed(tmp_path):
    legacy = fake_bundle(tmp_path / "Claude Panel.app", "com.other.app")
    assert mac_setup.remove_legacy(tmp_path / "Estrela.app") is False and legacy.is_dir()
    (tmp_path / "Claude Panel.app" / "Contents" / "Info.plist").unlink()  # not even a readable app
    assert mac_setup.remove_legacy(tmp_path / "Estrela.app") is False and legacy.is_dir()


def test_the_old_app_is_forgotten_by_launch_services(tmp_path):
    calls = tmp_path / "calls.log"
    lsregister = tmp_path / "lsregister"
    lsregister.write_text(f'#!/bin/sh\necho "$@" >> "{calls}"\n')
    lsregister.chmod(0o755)
    legacy = fake_bundle(tmp_path / "Claude Panel.app", LABEL)
    assert mac_setup.remove_legacy(tmp_path / "Estrela.app", lsregister) is True
    assert calls.read_text().strip() == f"-u {legacy}"
    # not ours: nothing is deleted and nothing is forgotten
    calls.unlink()
    fake_bundle(tmp_path / "other" / "Claude Panel.app", "com.other.app")
    assert mac_setup.remove_legacy(tmp_path / "other" / "Estrela.app", lsregister) is False and not calls.exists()


def test_a_missing_or_broken_lsregister_does_not_stop_the_installer(tmp_path):
    fake_bundle(tmp_path / "Claude Panel.app", LABEL)
    assert mac_setup.remove_legacy(tmp_path / "Estrela.app", tmp_path / "no-such-lsregister") is True
    broken = tmp_path / "lsregister"
    broken.write_text("not a program")  # exec fails
    broken.chmod(0o755)
    fake_bundle(tmp_path / "Claude Panel.app", LABEL)
    assert mac_setup.remove_legacy(tmp_path / "Estrela.app", broken) is True


def test_a_link_to_our_old_app_is_unlinked_not_followed(tmp_path):
    real = fake_bundle(tmp_path / "elsewhere" / "Mi app.app", LABEL)
    link = tmp_path / "Claude Panel.app"
    link.symlink_to(real)
    assert mac_setup.remove_legacy(tmp_path / "Estrela.app", tmp_path / "none") is True
    assert not link.is_symlink() and not link.exists()
    assert real.is_dir()  # what the link pointed to stays


def test_a_link_to_somebody_elses_app_is_left_alone(tmp_path):
    real = fake_bundle(tmp_path / "elsewhere" / "Otra.app", "com.other.app")
    link = tmp_path / "Claude Panel.app"
    link.symlink_to(real)
    assert mac_setup.remove_legacy(tmp_path / "Estrela.app", tmp_path / "none") is False
    assert link.is_symlink() and real.is_dir()


def test_an_old_app_that_cannot_be_deleted_does_not_raise(tmp_path):
    legacy = fake_bundle(tmp_path / "Claude Panel.app", LABEL)
    tmp_path.chmod(0o555)  # its folder cannot be written: removing it fails
    try:
        if os.access(tmp_path, os.W_OK):
            pytest.skip("running as a user that can write anywhere")
        assert mac_setup.remove_legacy(tmp_path / "Estrela.app", tmp_path / "none") is False
    finally:
        tmp_path.chmod(0o755)
    assert legacy.is_dir()


def test_the_installed_app_is_never_taken_for_the_old_one(tmp_path):
    app = fake_bundle(tmp_path / "Claude Panel.app", LABEL)  # the app asked for has the old name: it is the one to keep
    assert mac_setup.remove_legacy(app) is False and app.is_dir()


@pytest.mark.slow
def test_the_launcher_runs_the_venv_python_from_inside_the_bundle(tmp_path):
    app = tmp_path / "My App.app"
    venv_python = tmp_path / "it's here" / "venv" / "bin" / "python"
    venv_python.parent.mkdir(parents=True)
    venv_python.write_text('#!/bin/sh\necho "$0|$__PYVENV_LAUNCHER__|$*"\n')
    venv_python.chmod(0o755)
    mac_setup.write_bundle(app, venv_python, "1", config.ROOT / "assets" / "missing.svg")
    inside = app / "Contents" / "MacOS"
    # a copy, not a link: macOS follows a link and would see uv's Python, not this app
    assert not (inside / "python").is_symlink() and (inside / "python").read_bytes() == venv_python.read_bytes()
    out = subprocess.run([inside / "claude-panel", "--hidden"], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == f"{inside}/python|{venv_python}|-u -m claude_panel --hidden"
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert "CFBundleIconFile" not in info  # no logo to draw: no icon


def test_a_bundle_that_is_not_ours_is_never_replaced(tmp_path):
    app = tmp_path / "Estrela.app"
    (app / "Contents").mkdir(parents=True)
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.other.app"}))
    with pytest.raises(SystemExit):
        mac_setup.write_bundle(app, Path("/v/python"), "1", config.APP_ICON)
    assert not (app / "Contents" / "MacOS").exists()


@pytest.mark.skipif(shutil.which("codesign") is None, reason="needs codesign (macOS)")
@pytest.mark.slow
def test_the_bundle_is_signed_as_this_app(tmp_path):
    app = tmp_path / "Estrela.app"
    mac_setup.write_bundle(app, Path(sys.executable), "1", config.APP_ICON)
    subprocess.run(["codesign", "--verify", "--deep", app], check=True)
    program = app / "Contents" / "MacOS" / "python"
    details = subprocess.run(["codesign", "-dv", program], capture_output=True, text=True, check=True).stderr
    assert f"Identifier={LABEL}\n" in details


@pytest.mark.skipif(shutil.which("iconutil") is None, reason="needs iconutil (macOS)")
@pytest.mark.slow
def test_the_icon_is_made_from_the_logo(tmp_path):
    assert mac_setup.make_icns(config.ROOT / "assets" / "estrela-icon.svg", tmp_path / "AppIcon.icns")
    assert (tmp_path / "AppIcon.icns").read_bytes()[:4] == b"icns"


# ------------------------------------------------------------ the scripts
mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="the scripts are for macOS")


def stub(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(0o755)


class Machine:
    def __init__(self, tmp: Path):
        self.home, self.repo, self.bin = tmp / "home", tmp / "repo", tmp / "bin"
        self.log, self.tmp = tmp / "calls.log", tmp / "t"
        self.home.mkdir()
        self.tmp.mkdir()
        for folder in ("scripts", "templates", "assets", "src"):
            shutil.copytree(config.ROOT / folder, self.repo / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(config.ROOT / "pyproject.toml", self.repo)
        # The venv python is the one running the tests, with a fake SDK that has the bundled CLI.
        self.wrapper = tmp / "python-wrapper"
        stub(
            self.wrapper,
            f'SITE="${{0%/bin/python}}/site"\nPYTHONPATH="$SITE:{self.repo}/src" exec "{sys.executable}" "$@"\n',
        )
        stub(
            self.bin / "uv",
            f"""echo "uv $*" >> "{self.log}"
case "$1" in
  venv)
    V="${{@: -1}}"; mkdir -p "$V/bin" "$V/site/claude_agent_sdk/_bundled"
    cp "{self.wrapper}" "$V/bin/python"; touch "$V/site/claude_agent_sdk/__init__.py" ;;
esac
""",
        )
        stub(self.bin / "uname", "echo Darwin\n")  # what the dispatcher reads
        stub(self.bin / "claude", "exit 0\n")
        stub(self.bin / "launchctl", f'echo "launchctl $*" >> "{self.log}"\n')
        stub(self.bin / "system_profiler", "exit 0\n")
        self.app = self.home / "Applications" / "Estrela.app"
        self.legacy_app = self.home / "Applications" / "Claude Panel.app"  # the name before 1.0
        self.agent = self.home / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        self.session = self.home / ".local" / "state" / "claude-panel" / "session"
        self.app_log = self.home / "Library" / "Logs" / "claude-panel.log"

    def run(self, script: str, *args: str, path: str | None = None) -> subprocess.CompletedProcess:
        env = {"HOME": str(self.home), "PATH": path or f"{self.bin}:/usr/bin:/bin:/usr/sbin:/sbin"}
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["TMPDIR"] = f"{self.tmp}/"
        command = ["/bin/bash", str(self.repo / "scripts" / script), *args]  # bash 3.2, as on any Mac
        return subprocess.run(command, env=env, capture_output=True, text=True, timeout=120)

    def calls(self) -> str:
        return self.log.read_text() if self.log.exists() else ""


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


@mac_only
@pytest.mark.slow
@pytest.mark.parametrize(("missing", "hint"), [("claude", "claude.ai/install.sh"), ("uv", "astral.sh/uv")])
def test_a_missing_tool_installs_nothing(machine, missing, hint):
    if any((Path(d) / missing).exists() for d in ("/opt/homebrew/bin", "/usr/local/bin")):
        pytest.skip(f"{missing} is installed system-wide")
    if missing == "uv" and any((Path(d) / "brew").exists() for d in ("/opt/homebrew/bin", "/usr/local/bin")):
        hint = "brew install uv"  # with Homebrew it offers that instead
    (machine.bin / missing).unlink()
    out = machine.run("install.sh")
    assert out.returncode == 1 and hint in out.stdout, out.stdout + out.stderr
    assert list(machine.home.iterdir()) == [] and not (machine.repo / "venv").exists()


@mac_only
@pytest.mark.slow
def test_install(machine):
    out = machine.run("install.sh")
    assert out.returncode == 0, out.stdout + out.stderr
    calls = machine.calls()
    assert f"pip install --quiet --python {machine.repo}/venv/bin/python -e {machine.repo}" in calls
    assert "--system-site-packages" not in calls
    assert "uv venv --quiet --managed-python" in calls  # a framework Python would be another app
    assert not (machine.repo / "venv" / "site" / "claude_agent_sdk" / "_bundled").exists()
    assert "python3 memoria-por-app.py" in (machine.session / "CLAUDE.md").read_text()
    assert (machine.session / ".claude" / "skills" / "macos-ajustes").is_symlink()
    program = machine.app / "Contents" / "MacOS" / "python"
    assert program.is_file() and not program.is_symlink()
    assert (machine.app / "Contents" / "Resources" / "AppIcon.icns").is_file()
    assert plistlib.loads(machine.agent.read_bytes())["StandardOutPath"] == str(machine.app_log)
    uid = os.getuid()
    assert calls.index(f"launchctl bootout gui/{uid}/{LABEL}") < calls.index(
        f"launchctl bootstrap gui/{uid} {machine.agent}"
    )
    for text in ("Abrir app", "Raycast", "muestra o la oculta", "Permitir"):
        assert text in out.stdout


@mac_only
@pytest.mark.slow
@framework_python
def test_running_it_again_updates_without_touching_the_notes(machine):
    assert machine.run("install.sh").returncode == 0
    (machine.session / "CLAUDE.md").write_text("mis notas")
    out = machine.run("install.sh")
    assert out.returncode == 0, out.stdout + out.stderr
    assert (machine.session / "CLAUDE.md").read_text() == "mis notas"
    assert machine.calls().count("uv venv") == 1  # the venv is kept


@mac_only
@pytest.mark.slow
def test_no_autostart_is_remembered(machine):
    assert machine.run("install.sh").returncode == 0
    assert machine.run("install.sh", "--no-autostart").returncode == 0
    assert not machine.agent.exists() and machine.app.is_dir()
    machine.log.write_text("")
    assert machine.run("install.sh").returncode == 0  # an update keeps the choice
    assert not machine.agent.exists() and "bootstrap" not in machine.calls()
    assert machine.run("install.sh", "--autostart").returncode == 0
    assert machine.agent.is_file() and "bootstrap" in machine.calls()


@mac_only
@pytest.mark.slow
def test_install_replaces_the_app_of_the_old_name(machine):
    fake_bundle(machine.legacy_app, LABEL)
    machine.agent.parent.mkdir(parents=True)
    machine.agent.write_bytes(plistlib.dumps({"Label": LABEL}))  # it was installed with the start at login
    out = machine.run("install.sh")
    assert out.returncode == 0, out.stdout + out.stderr
    assert machine.app.is_dir() and not machine.legacy_app.exists()
    assert plistlib.loads(machine.agent.read_bytes())["ProgramArguments"][0].startswith(str(machine.app))


@mac_only
@pytest.mark.slow
def test_install_leaves_an_old_name_that_is_not_ours(machine):
    fake_bundle(machine.legacy_app, "com.other.app")
    assert machine.run("install.sh").returncode == 0
    assert machine.app.is_dir() and machine.legacy_app.is_dir()


@mac_only
@pytest.mark.slow
def test_an_install_of_the_old_name_without_autostart_stays_without(machine):
    fake_bundle(machine.legacy_app, LABEL)  # installed with --no-autostart: no LaunchAgent
    assert machine.run("install.sh").returncode == 0
    assert not machine.agent.exists() and "bootstrap" not in machine.calls()


@mac_only
@pytest.mark.slow
def test_unknown_option(machine):
    out = machine.run("install.sh", "--nope")
    assert out.returncode == 2 and not machine.app.exists()


def user_data(machine) -> list[Path]:
    files = [machine.session / "CLAUDE.md"]
    for folder in (".config", ".cache"):
        files.append(machine.home / folder / "claude-panel" / "file")
        files[-1].parent.mkdir(parents=True, exist_ok=True)
        files[-1].write_text("x")
    for mine in ("skills/mi-skill/SKILL.md", "memory/memoria.json"):  # the user's skills and what the panel learned
        files.append(machine.home / ".config" / "claude-panel" / mine)
        files[-1].parent.mkdir(parents=True, exist_ok=True)
        files[-1].write_text("x")
    return files


@mac_only
@pytest.mark.slow
def test_uninstall_keeps_the_users_data(machine):
    assert machine.run("install.sh").returncode == 0
    kept = user_data(machine)
    machine.app_log.parent.mkdir(parents=True, exist_ok=True)
    machine.app_log.write_text("x")
    socket = machine.tmp / f"claude-panel-{os.getuid()}"  # left when launchd kills the app
    socket.write_text("")
    out = machine.run("uninstall.sh")
    assert out.returncode == 0, out.stdout + out.stderr
    for gone in (machine.app, machine.agent, machine.repo / "venv", machine.app_log, socket):
        assert not gone.exists(), gone
    assert all(path.is_file() for path in kept)
    assert f"launchctl bootout gui/{os.getuid()}/{LABEL}" in machine.calls()
    assert machine.run("uninstall.sh").returncode == 0  # nothing left: no error


@mac_only
@pytest.mark.slow
def test_uninstall_can_remove_the_data_too(machine):
    assert machine.run("install.sh").returncode == 0
    mine = user_data(machine)[-2:]  # skills/ and memory/ of the user
    assert machine.run("uninstall.sh", "--purge-data").returncode == 0
    assert not any(path.exists() for path in mine)
    for folder in (".local/state", ".config", ".cache"):
        assert not (machine.home / folder / "claude-panel").exists()
    assert (machine.home / ".config").is_dir()


@mac_only
@pytest.mark.slow
def test_uninstall_leaves_another_app_with_the_same_name(machine):
    (machine.app / "Contents").mkdir(parents=True)
    (machine.app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.other.app"}))
    out = machine.run("uninstall.sh")
    assert out.returncode == 0 and machine.app.is_dir() and "no es de claude-panel" in out.stdout


@mac_only
@pytest.mark.slow
def test_uninstall_also_removes_the_app_of_the_old_name(machine):
    assert machine.run("install.sh").returncode == 0
    fake_bundle(machine.legacy_app, LABEL)
    out = machine.run("uninstall.sh")
    assert out.returncode == 0, out.stdout + out.stderr
    assert not machine.app.exists() and not machine.legacy_app.exists()


@mac_only
@pytest.mark.slow
def test_uninstall_leaves_an_old_name_that_is_not_ours(machine):
    fake_bundle(machine.legacy_app, "com.other.app")
    out = machine.run("uninstall.sh")
    assert out.returncode == 0 and machine.legacy_app.is_dir() and "no es de claude-panel" in out.stdout


@mac_only
@pytest.mark.slow
def test_purge_forgets_the_provider_keys_before_removing_the_venv(machine):
    assert machine.run("install.sh").returncode == 0
    stub(machine.repo / "venv" / "bin" / "python", f'echo "venv-python $1" >> "{machine.log}"\nexit 0\n')
    out = machine.run("uninstall.sh", "--purge-data")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "venv-python -I" in machine.calls() and not (machine.repo / "venv").exists()
    assert "keys de los proveedores borradas" in out.stdout


@mac_only
@pytest.mark.slow
def test_uninstall_without_purge_leaves_the_keys(machine):
    assert machine.run("install.sh").returncode == 0
    stub(machine.repo / "venv" / "bin" / "python", f'echo "venv-python $1" >> "{machine.log}"\nexit 0\n')
    assert machine.run("uninstall.sh").returncode == 0
    assert "venv-python" not in machine.calls()


@mac_only
@pytest.mark.slow
def test_purge_without_a_venv_warns_that_the_keys_stay(machine):
    out = machine.run("uninstall.sh", "--purge-data")
    assert out.returncode == 0 and "No hay venv" in out.stdout and "llavero" in out.stdout

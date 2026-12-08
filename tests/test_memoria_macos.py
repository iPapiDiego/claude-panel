"""RAM per app on macOS: the diagnostic skill's script."""

import importlib.util
import os
import subprocess
import sys

import pytest

from claude_panel import config

SCRIPT = config.SKILLS_DIR / "macos" / "diagnostico" / "memoria-por-app.py"
darwin_only = pytest.mark.skipif(sys.platform != "darwin", reason="uses libproc")


@pytest.fixture(scope="module")
def memoria():
    spec = importlib.util.spec_from_file_location("memoria_por_app_macos", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # no __pycache__ inside the skill
    try:
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


CHROME = "/Applications/Google Chrome.app/Contents"
WEBKIT = "/System/Library/Frameworks/WebKit.framework/XPCServices/com.apple.WebKit.WebContent.xpc/Contents/MacOS"
PYTHON = "/Library/Frameworks/Python.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python"
CLI = "/Users/x/.local/share/claude/versions/2.1.0"


def grouped(memoria, *procs):
    table = {p[0]: memoria.Proc(*p[1:]) for p in procs}
    return memoria.group(table)


def test_helpers_count_for_their_app(memoria):
    helper = f"{CHROME}/Frameworks/X.framework/Helpers/Google Chrome Helper.app/Contents/MacOS/Google Chrome Helper"
    totals = grouped(
        memoria,
        # pid, parent, executable, command line, footprint, responsible pid
        (10, 1, f"{CHROME}/MacOS/Google Chrome", "chrome", 100, 10),
        (11, 10, helper, "helper --type=renderer", 200, 10),
    )
    assert totals == {"Google Chrome": (300, 2)}


def test_system_services_count_for_the_app_that_uses_them(memoria):
    totals = grouped(
        memoria,
        (20, 1, "/System/Applications/Mail.app/Contents/MacOS/Mail", "Mail", 10, 20),
        (21, 1, f"{WEBKIT}/com.apple.WebKit.WebContent", "web", 30, 20),
        (22, 1, f"{WEBKIT}/com.apple.WebKit.WebContent", "web", 5, 999),  # owner not ours
    )
    assert totals == {"Mail": (40, 2), "com.apple.WebKit.WebContent": (5, 1)}


def test_the_panel_and_a_terminal_claude_are_separate(memoria):
    totals = grouped(
        memoria,
        (30, 1, PYTHON, "python -m claude_panel", 100, 30),
        (31, 30, CLI, "claude --output-format stream-json", 200, 30),
        (40, 1, "/Applications/Terminal.app/Contents/MacOS/Terminal", "Terminal", 1, 40),
        (41, 40, CLI, "claude", 50, 40),  # its responsible app is Terminal, but it is Claude Code
        (42, 40, "/usr/local/bin/node", "node server.js", 7, 40),
        (43, 40, PYTHON, "python /Users/x/claude-panel/other.py", 3, 40),
    )
    assert totals == {
        "Panel de Claude": (300, 2),
        "Claude Code (terminal)": (50, 1),
        "Terminal": (1, 1),
        "node": (7, 1),
        "Python": (3, 1),
    }


def test_report_is_sorted_and_totalled(memoria):
    text = memoria.report({"Chico": (5 * 1048576, 1), "Grande": (2 * 1073741824, 3)}, top=15)
    lines = text.splitlines()
    assert lines[1].split() == ["Grande", "2.00", "GB", "3"]
    assert lines[2].split() == ["Chico", "5", "MB", "1"]
    assert lines[-1] == "Total de tus procesos: 2.00 GB"
    assert "Chico" not in memoria.report({"Chico": (1, 1), "Grande": (2, 1)}, top=1)


@darwin_only
def test_footprint_of_own_and_foreign_processes(memoria):
    assert memoria.footprint(os.getpid()) > 1048576
    if os.getuid() != 0:
        assert memoria.footprint(1) is None  # launchd is root's: skipped, no error


@darwin_only
def test_script_runs():
    out = subprocess.run([sys.executable, "-B", str(SCRIPT), "3"], capture_output=True, text=True, check=True).stdout
    assert out.startswith("Aplicación") and "Total de tus procesos:" in out
    assert len(out.strip().splitlines()) == 6  # header, 3 apps, blank, total

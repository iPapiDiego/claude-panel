"""What tests/conftest.py guarantees: no test runs the real CLI, touches the folders of whoever runs the suite,
reaches Anthropic or talks to an app that is open.

It is set before the first import of claude_panel: config computes its folders and CLAUDE_BIN at import time, and
two real CLI processes with the real session were seen during `pytest -m ""`.
"""

import os
import pwd
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from claude_agent_sdk import ClaudeAgentOptions
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

from claude_panel import config
from claude_panel.core import bridge
from claude_panel.system import claude_auth, macos, single_instance
from conftest import SANDBOX

FAKE_CLI = SANDBOX / "bin" / "claude"


def test_the_cli_of_every_test_is_a_fake():
    assert config.CLAUDE_BIN == bridge.CLAUDE_BIN == claude_auth.CLAUDE_BIN == FAKE_CLI
    assert shutil.which("claude") == str(FAKE_CLI)
    done = subprocess.run([FAKE_CLI, "--version"], capture_output=True, text=True, timeout=30)
    assert done.returncode == 1 and "CLI falsa" in done.stderr


def test_the_sdk_without_a_path_gets_the_fake_too():
    # memory_review gives no cli_path: the SDK would take the copy it brings, or the installed one
    transport = SubprocessCLITransport(prompt="x", options=ClaudeAgentOptions())
    assert transport._find_cli() == str(FAKE_CLI)


def test_no_folder_of_the_user_is_used():
    real_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    folders = (config.STATE_DIR, config.CONFIG_DIR, config.CACHE_DIR, config.SESSION_DIR, config.PREFS_FILE)
    for path in (*folders, Path(os.environ["CLAUDE_CONFIG_DIR"])):
        assert path.is_relative_to(SANDBOX) and not path.is_relative_to(real_home), path


def test_a_python_started_by_a_test_gets_the_same(tmp_path):
    code = "from claude_panel import config; print(config.CLAUDE_BIN); print(config.SESSION_DIR)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=tmp_path)
    cli, session = done.stdout.splitlines()
    assert cli == str(FAKE_CLI) and Path(session).is_relative_to(SANDBOX)


@pytest.mark.parametrize("host", ["api.anthropic.com", "console.anthropic.com", "claude.ai", "platform.claude.com"])
def test_anthropic_cannot_be_reached(host):
    with pytest.raises(OSError, match="una prueba no habla con Anthropic"):
        socket.getaddrinfo(host, 443)


def test_the_single_instance_socket_is_not_the_one_of_an_open_app():
    # a test that ran app.main() would otherwise hide or show the user's window, or take its socket
    assert f"claude-panel-{os.getuid()}" != single_instance.SERVER_NAME


def test_reduce_motion_is_off_in_the_tests_whatever_the_machine_says(monkeypatch):
    # GitHub's macOS runners have «Reducir movimiento» on: the tests of the orbs passed here and failed there
    monkeypatch.setattr(macos, "_message", lambda target, selector, restype, args: True)  # the system says yes
    assert macos.reduce_motion() is False

"""scripts/ci-local.sh: the local run of what CI does, with Python 3.13, PySide6 from PyPI and the tests' DejaVu."""

import os
import subprocess

import pytest

from claude_panel import config

pytestmark = pytest.mark.slow  # it runs bash on a script of the repo: CI, and `pytest -m ""` when scripts/ change

SCRIPT = config.ROOT / "scripts" / "ci-local.sh"


def test_the_local_ci_script_exists_and_bash_reads_it():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK), "scripts/ci-local.sh is not executable"
    done = subprocess.run(["/bin/bash", "-n", str(SCRIPT)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr


def test_the_local_ci_script_is_the_ci_run():
    text = SCRIPT.read_text()
    for piece in ('pytest -q -m ""', "QT_QPA_PLATFORM=offscreen", "FONTCONFIG_FILE", "tests/fonts", "pyside6"):
        assert piece in text, piece

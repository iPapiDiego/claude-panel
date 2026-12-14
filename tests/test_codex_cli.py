"""Finding the `codex` of the user (system/codex_cli.py): an app opened from Finder has not the PATH of the terminal."""

from pathlib import Path

import pytest

from claude_panel.system import codex_cli
from conftest import program


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A HOME and a PATH with nothing, and no Homebrew of this machine."""
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setattr(codex_cli, "SYSTEM_DIRS", (str(tmp_path / "brew"), str(tmp_path / "usr-local")))
    monkeypatch.setattr(codex_cli.Path, "home", lambda: tmp_path / "home")
    return tmp_path


def install(folder, body="echo codex-cli 0.177.4"):
    folder.mkdir(parents=True, exist_ok=True)
    program(folder / "codex", body)
    return folder / "codex"


def test_nothing_installed(home):
    assert codex_cli.find_codex() is None


def test_the_one_in_the_path_wins(home, monkeypatch):
    install(home / "brew")
    mine = install(home / "mine")
    monkeypatch.setenv("PATH", str(home / "mine"))
    assert codex_cli.find_codex() == mine


@pytest.mark.parametrize("folder", ["brew", "usr-local", "home/.local/bin", "home/.npm-global/bin"])
def test_the_usual_folders_without_the_path_of_the_terminal(home, folder):
    assert codex_cli.find_codex() is None
    codex = install(home / folder)
    assert codex_cli.find_codex() == codex


def test_with_nvm_the_newest_node_wins(home):
    nvm = home / "home/.nvm/versions/node"
    for version in ("v9.11.2", "v22.14.0", "v18.20.0"):
        install(nvm / version / "bin")
    (nvm / "v24.0.0" / "bin").mkdir(parents=True)  # a newer node without codex
    assert codex_cli.find_codex() == nvm / "v22.14.0" / "bin" / "codex"


def test_a_file_that_cannot_run_is_not_codex(home):
    (home / "brew").mkdir()
    (home / "brew" / "codex").write_text("not a program")
    assert codex_cli.find_codex() is None


def test_version(home):
    assert codex_cli.version(install(home / "a")) == "0.177.4"
    assert codex_cli.version(install(home / "b", "echo 'codex-cli 1.2.0-alpha.3'")) == "1.2.0"
    assert codex_cli.version(install(home / "c", "echo nothing")) == ""
    assert codex_cli.version(install(home / "d", "exit 1")) == ""
    assert codex_cli.version(home / "missing") == ""


def test_version_has_a_time_limit(home, monkeypatch):
    monkeypatch.setattr(codex_cli, "VERSION_TIMEOUT_S", 0.3)
    assert codex_cli.version(install(home / "a", "exec /bin/sleep 30")) == ""


def test_version_runs_with_the_folder_of_codex_in_the_path(home):
    """`codex` of npm is a Node script: with nvm, `node` is next to it."""
    codex = install(home / "a", 'case ":$PATH:" in *":' + str(home / "a") + ':"*) echo codex-cli 0.177.4;; esac')
    assert codex_cli.version(codex) == "0.177.4"


def test_looking_at_the_version_does_not_touch_the_codex_folder_of_the_user(home, monkeypatch):
    monkeypatch.delenv("CODEX_HOME", raising=False)
    seen = home / "seen"
    codex_cli.version(install(home / "a", f'[ -d "$CODEX_HOME" ] && echo "$CODEX_HOME" > "{seen}"'))
    used = Path(seen.read_text().strip())
    assert not used.exists()  # a folder of its own, gone afterwards


def test_path_for_codex(home):
    codex = home / "node/bin/codex"
    assert codex_cli.path_with(codex, "/usr/bin:/bin") == f"{home / 'node/bin'}:/usr/bin:/bin"
    assert codex_cli.path_with(codex, f"/usr/bin:{home / 'node/bin'}") == f"{home / 'node/bin'}:/usr/bin"
    assert codex_cli.path_with(codex, "") == str(home / "node/bin")


@pytest.mark.parametrize(
    "version,ok",
    [
        ("0.177.4", True),
        ("0.177.10", True),
        ("0.178.0", True),
        ("1.0.0", True),
        ("0.177.3", False),
        ("0.99.9", False),
        ("", False),
    ],
)
def test_the_minimum_version(version, ok):
    assert codex_cli.MIN_VERSION == "0.177.4"
    assert codex_cli.is_supported(version) is ok


# ------------------------------------------------------------ whether GPT can run with what is installed
def test_problem_without_codex_says_how_to_install_it(home):
    assert codex_cli.problem() == codex_cli.MISSING_MESSAGE
    for command in ("npm install -g @openai/codex", "brew install --cask codex"):
        assert command in codex_cli.MISSING_MESSAGE


def test_problem_with_an_old_codex_says_which_one_and_how_to_update_it(home):
    install(home / "brew", "echo codex-cli 0.100.0")
    message = codex_cli.problem()
    assert "0.100.0" in message and codex_cli.MIN_VERSION in message
    assert "npm install -g @openai/codex" in message and "brew upgrade --cask codex" in message


def test_problem_with_a_codex_that_does_not_say_its_version(home):
    install(home / "brew", "exit 1")
    assert "No pude leer la versión" in codex_cli.problem()


def test_no_problem_with_the_version_that_was_checked(home):
    install(home / "brew", f"echo codex-cli {codex_cli.MIN_VERSION}")
    assert codex_cli.problem() == ""

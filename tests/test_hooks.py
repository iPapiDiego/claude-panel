"""The repo's Claude Code hooks (.claude/hooks), with GNU (Fedora) and BSD (macOS) tools."""

import json
import os
import shutil
import subprocess

import pytest

from claude_panel import config
from conftest import program

HOOKS = config.ROOT / ".claude" / "hooks"
TOOLS = ("bash", "cat", "git", "grep", "jq", "rm", "sort", "tail", "touch", "xargs")

pytestmark = [
    pytest.mark.skipif(shutil.which("jq") is None, reason="the hooks need jq"),
    pytest.mark.slow,  # every test runs the real hook scripts and git: CI, and `pytest -m ""` when they change
]

# a `stat` that understands only one of the two syntaxes, whatever this machine has (`date -r` is in both)
STAT = """[ "$1" = "{option}" ] || exit 1
format=$2
shift 2
for path in "$@"; do
    [ -e "$path" ] || exit 1
    mtime=$({date} -r "$path" +%s)
    if [ "$format" = "{mtime}" ]; then echo "$mtime"; else echo "$path $mtime"; fi
done
"""
FLAVORS = {"gnu": {"option": "-c", "mtime": "%Y"}, "bsd": {"option": "-f", "mtime": "%m"}}


class Repo:
    """A throwaway repository and a PATH with only what a hook may count on."""

    def __init__(self, tmp, flavor: str):
        self.dir, self.run_dir, self.bin = tmp / "repo", tmp / "run", tmp / "bin"
        for folder in (self.dir, self.run_dir, self.bin):
            folder.mkdir()
        for tool in TOOLS:
            (self.bin / tool).symlink_to(shutil.which(tool))
        program(self.bin / "stat", STAT.format(date=shutil.which("date"), **FLAVORS[flavor]))
        hasher = "sha1sum" if flavor == "gnu" else "shasum"  # older macOS has only shasum
        (self.bin / hasher).symlink_to(shutil.which(hasher))
        self.log = tmp / "indexed.log"
        program(self.bin / "codebase-memory-mcp", f'echo "$@" >> "{self.log}"')
        subprocess.run(["git", "init", "-q", self.dir], check=True)
        self.marker = self.run_dir / "claude-panel-detect-changes.ok"

    def file(self, name: str, mtime: int) -> None:
        (self.dir / name).write_text("x")
        os.utime(self.dir / name, (mtime, mtime))

    def hook(self, name: str, stdin: str = "") -> str:
        env = {
            "PATH": str(self.bin),
            "CLAUDE_PROJECT_DIR": str(self.dir),
            "XDG_RUNTIME_DIR": str(self.run_dir),
            "HOME": str(self.run_dir),
        }
        done = subprocess.run(
            [str(self.bin / "bash"), str(HOOKS / name)],
            env=env,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        return done.stdout

    def denies(self, command: str = "git commit -m x") -> bool:
        out = self.hook("guard-commit.sh", json.dumps({"tool_input": {"command": command}}))
        return bool(out) and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.fixture(params=["gnu", "bsd"])
def repo(request, tmp_path):
    if shutil.which("sha1sum" if request.param == "gnu" else "shasum") is None:
        pytest.skip("no such hasher here")
    return Repo(tmp_path, request.param)


def test_commit_waits_for_detect_changes(repo):
    repo.file("a file.py", 1_000_000_000)
    assert repo.denies()
    repo.hook("detect-changes-done.sh")
    assert not repo.denies()


def test_a_change_after_detect_changes_asks_again(repo):
    repo.hook("detect-changes-done.sh")
    os.utime(repo.marker, (1_000_000_000, 1_000_000_000))
    repo.file("old.py", 999_999_000)
    assert not repo.denies()
    repo.file("new.py", 1_000_000_500)
    assert repo.denies()


def test_other_commands_are_left_alone(repo):
    repo.file("a.py", 1_000_000_000)
    assert not repo.denies("git status")


def test_the_graph_is_reindexed_only_after_a_change(repo):
    def times() -> int:
        repo.hook("reindex-if-changed.sh")
        return len(repo.log.read_text().splitlines())

    repo.file("a.py", 1_000_000_000)
    assert times() == 1
    assert times() == 1
    os.utime(repo.dir / "a.py", (1_000_000_500, 1_000_000_500))  # same status, newer file
    assert times() == 2


def test_a_new_session_forgets_detect_changes(repo):
    repo.hook("detect-changes-done.sh")
    context = json.loads(repo.hook("session-start.sh"))["hookSpecificOutput"]["additionalContext"]
    assert "detect_changes" in context and not repo.marker.exists()

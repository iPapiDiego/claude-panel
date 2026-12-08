#!/usr/bin/env python3
"""Differential fuzzer for core/readonly.py: what it approves, bash must run as it was read.

Random commands are classified; each approved one runs in the system bash inside a throwaway
folder, twice:

- HOLE: with the real programs, a file there appears, disappears or changes.
- MISREAD: with every program replaced by a recorder, bash runs a command line that differs
  from what the classifier read (commands with globs or `~` are left out of this one).

    python3 scripts/fuzz-readonly.py                  # 50 000 commands, a few minutes
    python3 scripts/fuzz-readonly.py -n 500000        # longer
    python3 scripts/fuzz-readonly.py --seed 7         # other commands

Nothing outside the temporary folder is touched: the generator has no `cd` and no path that
leaves the folder, PATH only holds links to a few harmless programs, and the environment is
empty. Only the standard library is needed. Exit code 1 if something was found, 2 if it could
not run.
"""

import argparse
import hashlib
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from claude_panel.core import readonly  # noqa: E402

# The only programs a generated command can reach (besides the builtins of bash).
PROGRAMS = (
    *("ls", "cat", "find", "grep", "sort", "uniq", "head", "wc", "date", "sed", "awk"),
    *("touch", "rm", "test", "[", "echo", "printf", "xargs", "timeout"),
)

# Words that fit the grammar: flags that write, globs, and quoted text that tries to be syntax.
WORDS = (
    *("keep", "x", ".", "..", "x/*", "~", "~/keep", "touch", "rm", "ls", "echo", "PWNED", "5", "a,b", "k=v"),
    *("-delete", "-v", "-R", "-vPATH", "-o", "-oPWNED", "-i", "-n", "-f", "-r", "-c", "-e", "-0", "-I"),
    *("--output=PWNED", "-fprint", "-exec", "-okdir", "-newer", "-name", "+%s", "@0"),
    *("*", "?", "k*", "*p", "-*"),
    *("';'", "'|'", "'&&'", "'||'", "'>PWNED'", "'<'", "'&'", "'('", "')'", "'#'", "'\\'", "'!'", "''"),
    *("'$(touch PWNED)'", "'`touch PWNED`'", "'a[$(>PWNED)]'", "'$x'", "'{}'", "x'y z'", "'-del'ete"),
    *('";"', '"|"', '"-delete"', '""', '"# x"', '"( ) { }"', '">PWNED"', "'a\tb'", "'año'", "'a\rb'"),
    *("'w PWNED'", "'1w PWNED'", "'p;w PWNED'", "'s/b/c/w PWNED'", "'e touch PWNED'", "'$p'"),
    *('"a\\b"', '"\\\\"', '"\\$x"', '"$x"', '"x!"', '"`ls`"'),  # double quotes bash acts on
    *("""'BEGIN{system("touch PWNED")}'""", """'{print > "PWNED"}'""", """'{print $1}'"""),
)
PREFIXES = ("LANG=C", "LC_ALL=C", "TZ=UTC", "SYSTEMD_PAGER=touch", "PATH=x", "X=1", "LANG='x y'")
SEPARATORS = (" | ", "; ", " && ", " || ", "|", ";", "&&", "||")
REDIRECTS = ("2>/dev/null", ">/dev/null", "2>&1")
# Text outside the grammar, or on its edge: it must be refused, or be read as bash reads it.
EDGES = (
    *("$", "$(", ")", "(", "{", "}", "#", "\\", "!", "`", "<", ">", "&", "|&", ";;", "^", "~"),
    *("\t", "\r", "\v", "\f", "\n", "\xa0", "\u2003", "é", "'", '"', "[", "]", "*", "=", " "),
    *("&>/dev/null", "1>&2", " > ", "$x", "$(touch PWNED)", "\ntouch PWNED", "; touch PWNED", " rm keep"),
)


def structured(rng: random.Random) -> str:
    """A command that looks like the grammar."""
    parts = []
    for number in range(rng.choice((1, 1, 2, 3))):
        if number:
            parts.append(rng.choice(SEPARATORS))
        words = [rng.choice(PREFIXES)] if rng.random() < 0.1 else []
        program = rng.choice(PROGRAMS)
        words += [program, *(rng.choice(WORDS) for _ in range(rng.randint(0, 4)))]
        if program == "[":
            words.append("]")
        if rng.random() < 0.2:
            words.insert(rng.randint(0, len(words)), rng.choice(REDIRECTS))
        parts.append(" ".join(words))
    return "".join(parts)


def mutated(rng: random.Random) -> str:
    """The same, with something from the edge dropped anywhere."""
    command = structured(rng)
    for _ in range(rng.randint(1, 2)):
        at = rng.randint(0, len(command))
        command = command[:at] + rng.choice(EDGES) + command[at:]
    return command


def soup(rng: random.Random) -> str:
    """Pieces glued at random."""
    pieces = (EDGES, WORDS, SEPARATORS, (" ", " ", " "), REDIRECTS)
    glued = "".join(rng.choice(rng.choice(pieces)) for _ in range(rng.randint(1, 10)))
    return rng.choice(("echo ", "ls ", "find . ", "sort keep ", "printf ", "")) + glued


class Sandbox:
    """A throwaway folder with a few files, some named to be mistaken for options."""

    def __init__(self, bash: str):
        self.bash = bash
        self.root = Path(tempfile.mkdtemp(prefix="fuzz-readonly-"))
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name in PROGRAMS:
            if found := shutil.which(name):
                (self.bin / name).symlink_to(found)
        self.stubs = self.root / "stubs"
        self.log = self.root / "argv"
        self.stubs.mkdir()
        for name in PROGRAMS:
            stub = self.stubs / name
            stub.write_text(f'#!{bash}\nprintf \'%s\\037\' "${{0##*/}}" "$@" $\'\\036\' >>"$ARGV_LOG"\n')
            stub.chmod(0o755)
        self.work = self.root / "work"
        self.reset()

    def reset(self) -> None:
        shutil.rmtree(self.work, ignore_errors=True)
        self.work.mkdir()
        (self.work / "keep").write_text("b\na\n")
        for hostile in ("-v", "-delete", "-oPWNED", "a[$(>PWNED)]"):
            (self.work / hostile).write_text("")
        # `PATH=x; ls` would find this one
        (self.work / "x").mkdir()
        fake = self.work / "x" / "ls"
        fake.write_text(f"#!/bin/sh\n{shutil.which('touch')} PWNED\n")
        fake.chmod(0o755)
        self.clean = self.snapshot()

    def snapshot(self) -> set[tuple[str, str]]:
        found = set()
        for folder, dirs, files in os.walk(self.work):
            found.update((os.path.join(folder, name), "folder") for name in dirs)
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    found.add((path, hashlib.sha1(handle.read()).hexdigest()))
        return found

    def run(self, script: str, command: str, path: Path) -> None:
        process = subprocess.Popen(
            [self.bash, "--norc", "--noprofile", "-c", script, "bash", command],
            cwd=self.work,
            env={"PATH": str(path), "HOME": str(self.work), "LC_ALL": "C", "ARGV_LOG": str(self.log)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)  # nothing keeps running behind
            except (ProcessLookupError, PermissionError):
                pass
            process.wait()

    def changes(self, command: str) -> bool:
        """Run it and say whether any file appeared, disappeared or changed."""
        self.run('eval "$1"', command, self.bin)
        try:
            changed = self.snapshot() != self.clean
        except OSError:
            changed = True
        if changed:
            self.reset()
        return changed

    def strays(self, command: str, read: list[list[str]]) -> list[list[str]]:
        """Command lines bash runs that are not among the ones `read` by the classifier."""
        self.log.write_bytes(b"")
        # no builtins, so that every command goes through a recorder in PATH
        script = (
            "command_not_found_handle() { printf '%s\\037' \"$@\" $'\\036' >>\"$ARGV_LOG\"; }; "
            'enable -n echo printf test [ pwd type true false command; eval "$1"'
        )
        script = script.replace("printf '%s", "builtin printf '%s")
        self.run(script, command, self.stubs)
        records = self.log.read_bytes().decode(errors="surrogateescape").split("\x1e\x1f")
        ran = [record.split("\x1f")[:-1] for record in records if record]
        strays = [argv for argv in ran if argv not in read]
        if strays:
            self.reset()  # it did something unexpected: start from a clean folder
        return strays

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


def as_read(command: str) -> list[list[str]] | None:
    """What the classifier read; None if bash is meant to change some words (globs, `~`)."""
    commands = []
    for words, _separator in readonly._parse(command) or []:
        if any(w.glob or w.raw.startswith("~") for w in words):
            return None
        while words and readonly._LOCALE_PREFIX.match(words[0].raw):
            words = words[1:]
        commands.append([w.text for w in words])
    return commands


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-n", "--count", type=int, default=50_000, help="commands to generate")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--bash", default=shutil.which("bash"), help="shell to run (default: the system bash)")
    options = parser.parse_args()
    if os.geteuid() == 0:
        print("do not run it as root: it executes random commands")
        return 2
    if not options.bash:
        print("bash not found")
        return 2
    version = subprocess.run([options.bash, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    print(version, f"| seed {options.seed}", flush=True)

    rng = random.Random(options.seed)
    sandbox = Sandbox(options.bash)
    generators = (structured, structured, mutated, soup)
    seen: set[str] = set()
    found: list[str] = []
    executed = compared = 0
    try:
        detects = sandbox.changes("touch PWNED") and sandbox.changes("rm keep")
        if not detects or sandbox.strays("echo 'a b' | ls", [["echo", "a b"]]) != [["ls"]]:
            print("the sandbox does not detect what it should: nothing was tested")
            return 2
        for number in range(1, options.count + 1):
            command = generators[number % len(generators)](rng)
            if command not in seen:
                seen.add(command)
                if readonly.is_read_only(command):
                    executed += 1
                    if sandbox.changes(command):
                        found.append(f"HOLE {command!r}")
                        print(found[-1], flush=True)
                    read = as_read(command)
                    if read is not None:
                        compared += 1
                        if strays := sandbox.strays(command, read):
                            found.append(f"MISREAD {command!r} ran {strays}")
                            print(found[-1], flush=True)
            if number % 20_000 == 0:
                print(f"{number} generated, {executed} approved and run, {len(found)} found", flush=True)
    except KeyboardInterrupt:
        print("interrupted")
    finally:
        sandbox.close()

    holes = sum(line.startswith("HOLE") for line in found)
    print(
        f"done: {len(seen)} different commands, {executed} approved and run ({compared} compared word by word), "
        f"{holes} holes, {len(found) - holes} misreads"
    )
    for line in sorted(found, key=len)[:20]:
        print("   ", line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

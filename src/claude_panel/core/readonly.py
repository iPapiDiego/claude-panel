"""Decide if a shell command only reads information, so it can run without asking.

Conservative on purpose: anything not clearly read-only (unknown programs, writing
redirections, command substitution, risky flags) returns False and the user is asked.
"""

import os
import re
import shlex
from pathlib import Path

from claude_panel.config import SESSION_DIR, SKILLS_DIR

# Programs that only read, whatever their arguments (except the flags in _RISKY_FLAGS).
SAFE = {
    "cat",
    "head",
    "tail",
    "less",
    "wc",
    "grep",
    "egrep",
    "rg",
    "cut",
    "sort",
    "uniq",
    "tr",
    "column",
    "ls",
    "tree",
    "stat",
    "file",
    "du",
    "df",
    "findmnt",
    "lsblk",
    "blkid",
    "mount",
    "free",
    "uptime",
    "ps",
    "pgrep",
    "top",
    "vmstat",
    "iostat",
    "sensors",
    "nproc",
    "lscpu",
    "lspci",
    "lsusb",
    "lsmod",
    "inxi",
    "uname",
    "hostname",
    "hostnamectl",
    "whoami",
    "id",
    "groups",
    "date",
    "cal",
    "locale",
    "echo",
    "printf",
    "pwd",
    "which",
    "type",
    "whereis",
    "realpath",
    "basename",
    "dirname",
    "env",
    "printenv",
    "true",
    "false",
    "test",
    "[",
    "ip",
    "ss",
    "nmcli",
    "ping",
    "dig",
    "host",
    "resolvectl",
    "glxinfo",
    "vulkaninfo",
    "nvidia-smi",
    "xrandr",
    "kscreen-doctor",
    "wpctl",
    "pactl",
    "upower",
    "rpm",
    "kreadconfig6",
    "kreadconfig5",
    "plasmashell",
    "kinfo",
    "fastfetch",
    "neofetch",
    "systemd-analyze",
    "loginctl",
    "timedatectl",
    "localectl",
    "w",
    "last",
    "pdfinfo",
    "pdftotext",
    "exiftool",
    "identify",
    "md5sum",
    "sha256sum",
    "fdupes",
    "jq",
    "diff",
    "find",
    "sed",
    "journalctl",
    "systemctl",
    "dnf",
    "flatpak",
    "git",
    "timeout",
    "xargs",
    "awk",
    "gawk",
    "nl",
    "fold",
    "paste",
    "comm",
    "od",
    "hexdump",
    "strings",
    "readlink",
    "getent",
    "lsof",
    "dmesg",
    "gsettings",
    "xdg-mime",
    "seq",
    "sleep",
    "numfmt",
    "bc",
    "expr",
    "read",
    "cd",  # only moves the shell; is_read_only follows it to resolve skill scripts
}
# program -> first argument that must be one of these (others ask)
SUBCOMMANDS = {
    "systemctl": {
        "status",
        "list-units",
        "list-unit-files",
        "list-timers",
        "is-active",
        "is-enabled",
        "is-failed",
        "show",
        "cat",
        "--failed",
    },
    "dnf": {
        "list",
        "info",
        "search",
        "provides",
        "repoquery",
        "repolist",
        "history",
        "check-update",
        "updateinfo",
        "--version",
    },
    "flatpak": {"list", "info", "search", "remote-ls", "remotes", "history", "--version"},
    "git": {"status", "log", "diff", "show", "branch", "remote", "rev-parse", "ls-files", "blame"},
    "plasmashell": {"--version"},
    "gsettings": {"get", "list-schemas", "list-keys", "list-recursively", "range", "describe"},
    "xdg-mime": {"query"},
    "nmcli": {"device", "connection", "general", "radio", "-t", "-f", "dev", "con", "g"},
    "ip": {"addr", "a", "link", "route", "r", "-br", "-c", "-4", "-6"},
}
# flags that make an otherwise safe program write, delete or run things
_RISKY_FLAGS = {
    "find": {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls"},
    "sed": {"-i", "--in-place"},
    "sort": {"-o", "--output"},
    "journalctl": {"--vacuum-time", "--vacuum-size", "--vacuum-files", "--rotate", "--flush"},
    "dnf": {"-y", "--assumeyes"},
    "git": {"-d", "-D", "--delete", "-m", "-M"},
    "rpm": {"-i", "-U", "-e", "--install", "--upgrade", "--erase", "-F", "--freshen"},
    "mount": {"-o", "-t", "-a", "--bind"},
    "dmesg": {"-C", "--clear", "-c", "--read-clear", "-D", "--console-off", "-E", "--console-on", "-n"},
    "timeout": set(),
    "xargs": set(),
}
_SAFE_REDIRECT = re.compile(r"\s(?:[12]?>\s*/dev/null|2>&1|[12]>&[12])")


_SUBSTITUTION = re.compile(r"\$\(([^()]*)\)")


def _flatten_substitutions(command: str) -> str | None:
    """Replace each $(…) by a plain word if its inner command is read-only; else None."""
    for _ in range(10):  # nested levels
        match = _SUBSTITUTION.search(command)
        if not match:
            return None if "$(" in command else command
        if not is_read_only(match.group(1)):
            return None
        command = command[: match.start()] + "SUBST" + command[match.end() :]
    return None


def _safe_awk(args: list[str]) -> bool:
    """awk/gawk only printing: no system(), pipes, redirections, getline or -f script files."""
    for a in args:
        if a in ("-f", "--file", "-i", "--include", "-E", "--exec") or a.startswith(("-f", "-i")):
            return False
        # comparisons like NR>1 are fine; "print > file", pipes and commands are not
        if not a.startswith("-") and re.search(r"system|getline|\||printf?\b[^;{}]*>", a):
            return False
    return True


def _segments(command: str) -> list[list[str]] | None:
    """Words of each simple command (split on ; && || | outside quotes).

    None if the command has constructs we do not judge: substitutions, writing
    redirections, heredocs, background jobs or unbalanced quotes.
    """
    if "`" in command or "<(" in command or ">(" in command:
        return None
    command = _flatten_substitutions(command)
    if command is None:
        return None
    cleaned = _SAFE_REDIRECT.sub(" ", " " + command.replace("\n", " ; "))
    lexer = shlex.shlex(cleaned, posix=True, punctuation_chars=";&|<>()")
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    segments, current = [], []
    for token in tokens:
        if token in (";", "&&", "||", "|", ";;", "(", ")", "((", "))", ");", ")|"):
            if current:
                segments.append(current)
            current = []
        elif set(token) <= set(";&|<>()"):
            return None  # >, >>, <, <<, &, |&…
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


# Scripts shipped with the skills that only read, relative to the skills folder.
_SKILL_SCRIPTS = {"diagnostico/memoria-por-app.py"}


def _read_only_scripts() -> set[str]:
    """Absolute paths: through the session's .claude/skills link and the repo folder it points to."""
    roots = (SESSION_DIR / ".claude" / "skills", SKILLS_DIR)
    return {os.path.normpath(root / script) for root in roots for script in _SKILL_SCRIPTS}


def _resolve(path: str, cwd: Path | None) -> str | None:
    """Absolute, normalized path; None if it depends on something we cannot know."""
    if "$" in path or "*" in path:
        return None
    if path == "~" or path.startswith("~/"):
        return os.path.normpath(Path.home() / path[2:])
    if path.startswith("/"):
        return os.path.normpath(path)
    return None if cwd is None else os.path.normpath(cwd / path)


def _cd(words: list[str], cwd: Path | None) -> Path | None:
    """Where `cd …` leaves the shell. Relative targets keep it unknown: Claude Code keeps the
    shell's directory between calls, so we never know where a command starts."""
    args = [a for a in words[1:] if not a.startswith("-")]
    if not args:
        return Path.home()
    target = _resolve(args[-1], cwd)
    return Path(target) if target else None


def _is_read_only_script(words: list[str], cwd: Path | None) -> bool:
    """`python3 <skill script> [N]`: e.g. the exact RAM per app of the diagnostic skill."""
    if words[0].rsplit("/", 1)[-1] not in ("python3", "python") or not 2 <= len(words) <= 3:
        return False
    path = _resolve(words[1], cwd)
    return path in _read_only_scripts() and (len(words) == 2 or words[2].isdigit())


# Shell keywords: `for x in …; do …; done`, `while …`, `if …; then …; else …; fi`.
# The commands inside are judged one by one, like any other.
_LEADING_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!"}
_CLOSING_KEYWORDS = {"done", "fi"}


def _strip_keywords(words: list[str]) -> list[str]:
    while words and words[0] in _LEADING_KEYWORDS:
        words = words[1:]
    if words and words[0] in _CLOSING_KEYWORDS and len(words) == 1:
        return []
    return words


def _is_for_header(words: list[str]) -> bool:
    """`for NAME in WORDS`: the list is only data (substitutions were already checked)."""
    return (
        words[0] == "for"
        and len(words) >= 2
        and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", words[1]) is not None
        and (len(words) == 2 or words[2] == "in")
    )


def _is_safe_words(words: list[str], cwd: Path | None = None) -> bool:
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
        words = words[1:]  # VAR=value prefix
    if not words:
        return True
    if _is_read_only_script(words, cwd):
        return True
    prog = words[0].rsplit("/", 1)[-1]
    if prog not in SAFE:
        return False
    args = words[1:]
    if prog in ("timeout", "xargs"):  # judge the wrapped command
        rest = [a for a in args if not a.startswith("-") and not re.fullmatch(r"\d+[smhd]?", a)]
        return bool(rest) and _is_safe_words(rest, cwd)
    if prog == "env" and args:
        return _is_safe_words([a for a in args if "=" not in a], cwd)
    if prog in ("awk", "gawk") and not _safe_awk(args):
        return False
    risky = _RISKY_FLAGS.get(prog, set())
    if any(a in risky or a.split("=", 1)[0] in risky for a in args):
        return False
    if prog == "sed" and any(a.startswith("-i") or re.search(r"(^|;)\s*[wWe]\b|/[wWe]\s*\S*$", a) for a in args):
        return False
    allowed = SUBCOMMANDS.get(prog)
    if allowed is not None:
        first = next((a for a in args if a in allowed or not a.startswith("-")), None)
        if first is None or first not in allowed:
            return False
    return True


def is_read_only(command: str) -> bool:
    segments = _segments(command)
    if not segments:
        return False
    cwd: Path | None = None  # unknown until an absolute `cd` in this same command
    for words in segments:
        words = _strip_keywords(words)
        if not words:
            continue
        if _is_for_header(words):
            continue
        if words[0] == "cd":
            cwd = _cd(words, cwd)
            continue
        if not _is_safe_words(words, cwd):
            return False
    return True

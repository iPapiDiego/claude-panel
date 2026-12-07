"""Decide if a shell command only reads information, so it can run without asking.

Conservative on purpose: anything not clearly read-only (unknown programs, writing
redirections, command substitution, risky flags) returns False and the user is asked.
"""

import re
import shlex

from claude_panel.config import SESSION_DIR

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


# Scripts shipped with the skills that only read (exact paths: relative to the session or absolute).
_SKILL_SCRIPTS = {".claude/skills/diagnostico/memoria-por-app.py"}
_READ_ONLY_SCRIPTS = _SKILL_SCRIPTS | {str(SESSION_DIR / p) for p in _SKILL_SCRIPTS}


def _is_read_only_script(words: list[str]) -> bool:
    """`python3 <skill script> [N]`: e.g. the exact RAM per app of the diagnostic skill."""
    if words[0].rsplit("/", 1)[-1] not in ("python3", "python") or not 2 <= len(words) <= 3:
        return False
    path = words[1].removeprefix("./")
    return path in _READ_ONLY_SCRIPTS and (len(words) == 2 or words[2].isdigit())


def _is_safe_words(words: list[str]) -> bool:
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
        words = words[1:]  # VAR=value prefix
    if not words:
        return True
    if _is_read_only_script(words):
        return True
    prog = words[0].rsplit("/", 1)[-1]
    if prog not in SAFE:
        return False
    args = words[1:]
    if prog in ("timeout", "xargs"):  # judge the wrapped command
        rest = [a for a in args if not a.startswith("-") and not re.fullmatch(r"\d+[smhd]?", a)]
        return bool(rest) and _is_safe_words(rest)
    if prog == "env" and args:
        return _is_safe_words([a for a in args if "=" not in a])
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
    return bool(segments) and all(_is_safe_words(words) for words in segments)

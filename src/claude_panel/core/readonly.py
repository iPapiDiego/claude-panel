"""Decide if a shell command only reads information, so it can run without asking.

Conservative on purpose: anything not clearly read-only (unknown programs, writing
redirections, command substitution, risky flags) returns False and the user is asked.
"""

import re
import shlex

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
    "timeout": set(),
    "xargs": set(),
}
_SAFE_REDIRECT = re.compile(r"\s(?:[12]?>\s*/dev/null|2>&1|[12]>&[12])")


def _segments(command: str) -> list[list[str]] | None:
    """Words of each simple command (split on ; && || | outside quotes).

    None if the command has constructs we do not judge: substitutions, writing
    redirections, heredocs, background jobs or unbalanced quotes.
    """
    if "`" in command or "$(" in command or "<(" in command or ">(" in command:
        return None
    cleaned = _SAFE_REDIRECT.sub(" ", " " + command.replace("\n", " ; "))
    lexer = shlex.shlex(cleaned, posix=True, punctuation_chars=";&|<>")
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    segments, current = [], []
    for token in tokens:
        if token in (";", "&&", "||", "|", ";;"):
            if current:
                segments.append(current)
            current = []
        elif set(token) <= set(";&|<>"):
            return None  # >, >>, <, <<, &, |&…
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


def _is_safe_words(words: list[str]) -> bool:
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
        words = words[1:]  # VAR=value prefix
    if not words:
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

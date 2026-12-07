"""Decide if a shell command only reads information, so it can run without asking.

Conservative on purpose: anything not clearly read-only (unknown programs, writing
redirections, command substitution, unknown flags) returns False and the user is asked.

Two kinds of programs:
- SAFE: only read, whatever their arguments (`cat`, `ls`, `ps`…).
- _CHECKS: can read and change things (`git`, `sed`, `nmcli`…). Each has a validator that
  accepts only the known read-only forms. A flag we do not know means "ask".
"""

import os
import re
import shlex
from collections.abc import Callable
from pathlib import Path

from claude_panel.config import SESSION_DIR, SKILLS_DIR

# Programs that only read, whatever their arguments (except _RISKY_FLAGS).
SAFE = {
    "cat",
    "head",
    "tail",
    "wc",
    "grep",
    "egrep",
    "cut",
    "tr",
    "column",
    "ls",
    "stat",
    "du",
    "df",
    "findmnt",
    "lsblk",
    "blkid",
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
    "uname",
    "hostname",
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
    "printenv",
    "true",
    "false",
    "test",
    "[",
    "ping",
    "dig",
    "host",
    "glxinfo",
    "vulkaninfo",
    "upower",
    "kreadconfig6",
    "kreadconfig5",
    "kinfo",
    "w",
    "last",
    "pdfinfo",
    "md5sum",
    "sha256sum",
    "jq",
    "diff",
    "find",
    "journalctl",
    "timeout",
    "xargs",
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
    "seq",
    "sleep",
    "numfmt",
    "bc",
    "expr",
    "lsb_release",
    "getenforce",
    "sestatus",
    "tty",
    "read",  # its variable names are checked in _is_safe_words
    "cd",  # only moves the shell; is_read_only follows it to resolve skill scripts
}
# flags that make an otherwise safe program write, delete or run things
_RISKY_FLAGS = {
    "find": {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"},
    "journalctl": {
        "--vacuum-time",
        "--vacuum-size",
        "--vacuum-files",
        "--rotate",
        "--flush",
        "--sync",
        "--setup-keys",
        "--update-catalog",
        "--relinquish-var",
        "--smart-relinquish-var",
    },
    "dnf": {"-y", "--assumeyes"},
    "dmesg": {"-C", "--clear", "-c", "--read-clear", "-D", "--console-off", "-E", "--console-on", "-n"},
}
# The redirection must end the word: `> /dev/nullx` is a different file.
_SAFE_REDIRECT = re.compile(r"\s(?:[12]?>\s*/dev/null|2>&1|[12]>&[12])(?=[\s;&|)]|$)")

# Where a program may live when it is called with a path: anything else could be a planted file.
_SYSTEM_BIN_DIRS = {"/usr/bin", "/bin", "/usr/sbin", "/sbin"}


# ------------------------------------------------------------ small helpers
def _has_short(args: list[str], chars: str) -> bool:
    """Any single-dash flag cluster (`-rno`) that contains one of `chars`."""
    return any(a.startswith("-") and not a.startswith("--") and any(c in a[1:] for c in chars) for a in args)


def _flag_name(arg: str) -> str:
    return arg.split("=", 1)[0]


_ENV_OK = {"LANG", "LANGUAGE", "TZ", "COLUMNS", "LINES", "NO_COLOR", "TERM", "SYSTEMD_PAGER", "SYSTEMD_COLORS"}
# Variables the shell itself uses, and families that change how programs behave.
_SHELL_SPECIAL = {
    "IFS",
    "CDPATH",
    "GLOBIGNORE",
    "ENV",
    "PS4",
    "PROMPT_COMMAND",
    "TIMEFORMAT",
    "FIGNORE",
    "HISTFILE",
    "SHELLOPTS",
    "FUNCNEST",
    "MAIL",
    "MAILPATH",
    "TMOUT",
}
_RISKY_VAR_PREFIXES = ("BASH", "GIT_", "LD_", "LESS", "RIPGREP", "AWK", "XDG_", "SYSTEMD_", "PYTHON", "PERL", "RUBY")


def _plain_var(name: str) -> bool:
    """A variable that only holds data: not one the shell or the programs read.

    Anything already in the environment is excluded, because a child process would see the
    new value (`PATH=/tmp/x; ls`). A name that is not exported stays inside the shell.
    """
    return (
        re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) is not None
        and name not in os.environ
        and name not in _SHELL_SPECIAL
        and not name.startswith(_RISKY_VAR_PREFIXES)
    )


def _dollar_ok(arg: str) -> bool:
    """False if the word starts with a variable we cannot see: it could expand to a flag."""
    if not arg.startswith("$"):
        return True
    match = re.match(r"\$\{?([A-Za-z_]\w*)", arg)
    return match is not None and match.group(1) in os.environ


_COMMON_FLAGS = {
    "--user",
    "--system",
    "--no-pager",
    "--no-legend",
    "--no-ask-password",
    "--plain",
    "--full",
    "--all",
    "-a",
    "-l",
    "-q",
    "--quiet",
}


def _verb(args: list[str], allowed: set[str], flags: set[str]) -> str | None:
    """The first word that is not a flag. "" if there is none; None if a flag we do not know comes first.

    Flags that take a separate value (`-p Id show`) are unknown on purpose: the value would
    be taken for the verb. Only valueless flags and `--flag=value` are skipped.
    """
    for a in args:
        if a in allowed:
            return a
        if a.startswith("-"):
            if a in flags or (a.startswith("--") and "=" in a):
                continue
            return None
        return a
    return ""


def _verbs(allowed: set[str], flags: set[str] = _COMMON_FLAGS, bare: bool = True) -> Callable[[list[str]], bool]:
    """Validator: the first word (the verb) must be one of `allowed`."""

    def check(args: list[str]) -> bool:
        verb = _verb(args, allowed, flags)
        if verb is None:
            return False
        return bare if verb == "" else verb in allowed

    return check


def _subset(allowed: set[str]) -> Callable[[list[str]], bool]:
    """Validator: every argument must be one of `allowed` (the program takes no data)."""
    return lambda args: all(a in allowed for a in args)


def _deny(names: set[str]) -> Callable[[list[str]], bool]:
    """Validator: none of these flags (also as `--flag=value`)."""
    return lambda args: not any(_flag_name(a) in names for a in args)


# ------------------------------------------------------------ validators
_SED_ADDR = r"(?:\d+~\d+|\d+|\$|/[^/]*/I?)"
# One command: optional address(es), then print/delete/quit/line-number, or s/…/…/flags, or y/…/…/.
# No w, W, e, r, R, a, i, c, labels or blocks. s flags allow neither `w` nor `e`.
_SED_COMMAND = re.compile(
    rf"\s*(?:{_SED_ADDR}(?:,(?:{_SED_ADDR}|\+\d+))?)?\s*!?\s*"
    r"(?:[pdqQ=]|s(.)(?:(?!\1).)*\1(?:(?!\1).)*\1[gpiImM0-9]*|y(.)(?:(?!\2).)*\2(?:(?!\2).)*\2)\s*"
)
_SED_FLAGS = {
    "--quiet",
    "--silent",
    "--regexp-extended",
    "--separate",
    "--null-data",
    "--unbuffered",
    "--posix",
    "--sandbox",
    "--version",
    "--help",
}


def _sed_script_ok(script: str) -> bool:
    commands = [c for c in re.split(r"[;\n]", script) if c.strip()]
    return bool(commands) and all(_SED_COMMAND.fullmatch(c) for c in commands)


def _safe_sed(args: list[str]) -> bool:
    """sed only printing or substituting on its output: no -i, no w/e commands, no script files."""
    scripts: list[str] = []
    expression_given = False
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in ("-e", "--expression"):
            if i >= len(args):
                return False
            scripts.append(args[i])
            i += 1
            expression_given = True
        elif a.startswith("--expression="):
            scripts.append(a.split("=", 1)[1])
            expression_given = True
        elif a.startswith("-") and a != "-":
            if a not in _SED_FLAGS and not re.fullmatch(r"-[nErszu]+", a):
                return False
        elif not expression_given and not scripts:
            scripts.append(a)  # the script itself; the grammar below judges it
        elif not _dollar_ok(a):
            return False  # a file argument that could expand to `-i`
    return bool(scripts) and all(_sed_script_ok(s) for s in scripts)


_GIT_READ = {"status", "log", "diff", "show", "rev-parse", "ls-files", "blame", "describe", "shortlog", "rev-list"}
_GIT_BRANCH_FLAGS = {"-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--list", "--show-current", "-i"}
_GIT_BRANCH_PREFIXES = ("--sort=", "--format=", "--contains=", "--merged=", "--no-merged=", "--points-at=")


def _safe_git(args: list[str]) -> bool:
    i = 0
    while i < len(args):  # the only global options we accept
        if args[i] in ("--no-pager", "-P", "--no-optional-locks"):
            i += 1
        elif args[i] == "-C" and i + 1 < len(args):
            i += 2
        else:
            break
    if i >= len(args):
        return False
    verb, rest = args[i], args[i + 1 :]
    if any(a.startswith("--output") or a in ("--ext-diff", "--textconv", "--open-files-in-pager") for a in rest):
        return False  # writes a file or runs a program
    if verb in _GIT_READ:
        return True
    if verb == "branch":  # listing only: a bare name would create a branch
        listing = "--list" in rest
        return all(
            a in _GIT_BRANCH_FLAGS or a.startswith(_GIT_BRANCH_PREFIXES) or (listing and not a.startswith("-"))
            for a in rest
        )
    if verb == "remote":
        return rest in ([], ["-v"], ["--verbose"]) or rest[:1] in (["show"], ["get-url"])
    if verb == "tag":
        return rest == [] or rest[0] in ("-l", "--list")
    if verb == "stash":
        return rest[:1] in (["list"], ["show"])
    if verb == "config":
        return rest[:1] in (["--get"], ["--get-all"], ["--get-regexp"], ["--list"], ["-l"], ["--show-origin"])
    return False


def _safe_sort(args: list[str]) -> bool:
    """No -o/--output (writes a file) and no --compress-program (runs one)."""
    return not _has_short(args, "o") and _deny({"--output", "--compress-program"})(args)


def _safe_uniq(args: list[str]) -> bool:
    """`uniq INPUT OUTPUT` writes OUTPUT: at most one file argument."""
    return len([a for a in args if not a.startswith("-")]) <= 1


def _safe_pdftotext(args: list[str]) -> bool:
    """Without an explicit `-` it writes FILE.txt next to the PDF."""
    return bool(args) and args[-1] == "-"


# -p / -printformat and -if evaluate perl; -o and -w write files
_EXIF_BAD = {
    "-o",
    "-p",
    "-printformat",
    "-config",
    "-use",
    "-if",
    "-execute",
    "-tagsfromfile",
    "-geotag",
    "-stay_open",
    "-api",
    "-@",
}


def _safe_exiftool(args: list[str]) -> bool:
    """Reading tags only: no tag assignment (`-Tag=value`), no output files, no perl hooks."""
    for a in args:
        if not a.startswith("-"):
            continue
        low = a.lower()
        if "=" in a or "<" in a or low in _EXIF_BAD or re.fullmatch(r"-w[!+]*", low):
            return False
        if low.startswith(("-overwrite_original", "-delete_original", "-restore_original")):
            return False
    return True


_FDUPES_LONG = {
    "--recurse",
    "--size",
    "--summarize",
    "--quiet",
    "--noempty",
    "--nohidden",
    "--hardlinks",
    "--omitfirst",
}


def _safe_fdupes(args: list[str]) -> bool:
    """Listing duplicates only: -d / -N / -L would delete or link them."""
    for a in args:
        if a.startswith("--"):
            if a not in _FDUPES_LONG:
                return False
        elif a.startswith("-") and len(a) > 1 and not set(a[1:]) <= set("rRSmqnAH1s"):
            return False
    return True


def _safe_nmcli(args: list[str]) -> bool:
    """Show states and lists only; connecting, modifying, deleting or switching radios asks."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        if re.fullmatch(r"-[tp]+|--terse|--pretty", a):
            i += 1
        elif re.fullmatch(r"-[tp]*[fgmcwe]|--fields|--get-values|--mode|--colors|--wait|--escape", a):
            i += 2  # the flag and its value
        elif a.startswith("--") and "=" in a:
            i += 1
        else:
            return False
    if i >= len(args):
        return False
    obj, rest = args[i], args[i + 1 :]
    if obj in ("device", "dev", "d"):
        return (
            rest in ([], ["status"]) or rest[:1] == ["show"] or (rest[:1] == ["wifi"] and rest[1:2] in ([], ["list"]))
        )
    if obj in ("connection", "con", "c"):
        return rest == [] or rest[:1] == ["show"]
    if obj in ("general", "g"):
        return rest in ([], ["status"], ["permissions"], ["hostname"], ["logging"])
    if obj in ("radio", "r"):
        return rest in ([], ["all"], ["wifi"], ["wwan"])
    if obj in ("networking", "n"):
        return rest in ([], ["connectivity"])
    return False


_IP_FLAGS = {
    "-4",
    "-6",
    "-br",
    "-brief",
    "-c",
    "-color",
    "-s",
    "-stats",
    "-d",
    "-details",
    "-j",
    "-json",
    "-o",
    "-oneline",
    "-p",
    "-pretty",
    "-h",
    "-human",
    "-r",
    "-resolve",
}
_IP_OBJECTS = {"addr", "address", "a", "link", "l", "route", "r", "neigh", "neighbor", "n", "rule", "maddress"}
_IP_SHOW = {"show", "s", "sh", "list", "ls", "lst", "get"}


def _safe_ip(args: list[str]) -> bool:
    """`ip OBJECT [show|list|get …]`: `set`, `add`, `del`, `flush` ask."""
    words = []
    for a in args:
        if a in _IP_FLAGS:
            continue
        if a.startswith("-"):
            return False  # -n NETNS and friends
        words.append(a)
    if not words or words[0] not in _IP_OBJECTS:
        return False
    return len(words) == 1 or words[1] in _IP_SHOW


def _safe_iw(args: list[str]) -> bool:
    """Wi-Fi information: `iw dev`, `iw dev IF link|info|station dump|get …`, `iw list`."""
    if args in ([], ["list"], ["--version"], ["reg", "get"], ["phy"]):
        return True
    if args[:1] != ["dev"]:
        return False
    rest = args[2:]  # after `dev IF`
    return (
        len(args) <= 2
        or rest in (["link"], ["info"], ["station", "dump"], ["survey", "dump"], ["scan", "dump"])
        or rest[:1] == ["get"]
        or rest[:2] == ["station", "get"]
    )


_RPM_BAD = {
    "-i",
    "-U",
    "-e",
    "-F",
    "--install",
    "--upgrade",
    "--erase",
    "--freshen",
    "--reinstall",
    "--import",
    "--setperms",
    "--setugids",
    "--restore",
    "--rebuilddb",
    "--initdb",
    "--addsign",
    "--resign",
    "--define",
    "-D",
    "--macros",
    "--rcfile",
    "--pipe",
}


def _safe_rpm(args: list[str]) -> bool:
    """Queries and verification. `--eval` runs macros (`%(cmd)`), so only plain `%name` is accepted."""
    if not args:
        return False
    first = args[0]
    if first in ("-E", "--eval"):
        return len(args) > 1 and all(re.fullmatch(r"%\{?[A-Za-z_]\w*\}?", a) for a in args[1:])
    if not (first.startswith("-q") or first in ("--query", "-V", "-Va", "--verify", "-K", "--checksig", "--version")):
        return False
    return not any(_flag_name(a) in _RPM_BAD for a in args)


_AWK_BAD_FLAGS = (
    "-f",
    "-i",
    "-l",
    "-E",
    "-p",
    "-o",
    "-d",
    "--file",
    "--include",
    "--load",
    "--exec",
    "--profile",
    "--dump-variables",
    "--pretty-print",
    "--debug",
    "--source",
)


def _safe_awk(args: list[str]) -> bool:
    """awk/gawk only printing: no system(), pipes, redirections, getline, extensions or script/profile files."""
    for a in args:
        if a.startswith(_AWK_BAD_FLAGS):
            return False
        if a.startswith("$") and not re.match(r"\$[\d(]", a) and not _dollar_ok(a):
            return False  # `$prog` could be anything; `$1` and `$(NF-1)` are awk fields
        # comparisons like NR>1 are fine; "print > file", pipes and commands are not
        if not a.startswith("-") and re.search(r"system|getline|\||@load|@include|printf?\b[^;{}]*>", a):
            return False
    return True


def _safe_rg(args: list[str]) -> bool:
    return _deny({"--pre", "--hostname-bin"})(args)


def _safe_identify(args: list[str]) -> bool:
    return "-write" not in args


_NVIDIA_BAD = {
    "-f",
    "--filename",
    "-pl",
    "--power-limit",
    "-pm",
    "--persistence-mode",
    "-r",
    "--gpu-reset",
    "-lgc",
    "--lock-gpu-clocks",
    "-rgc",
    "--reset-gpu-clocks",
    "-lmc",
    "--lock-memory-clocks",
    "-rmc",
    "--reset-memory-clocks",
    "-ac",
    "--applications-clocks",
    "-rac",
    "--reset-applications-clocks",
    "-e",
    "--ecc-config",
    "-c",
    "--compute-mode",
    "-dm",
    "--driver-model",
    "-mig",
    "-gom",
    "--gom",
}


def _safe_fetch(args: list[str]) -> bool:
    """fastfetch/neofetch: a config file can run commands, and --gen-config writes one."""
    return not any(_flag_name(a).startswith(("--gen-config", "--config")) or a == "-c" for a in args)


def _safe_command(args: list[str]) -> bool:
    return args[:1] in (["-v"], ["-V"])


_DNF_VERBS = {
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
}
_DNF_FLAGS = {"-q", "--quiet", "--refresh", "-C", "--cacheonly", "--assumeno"}


def _safe_dnf(args: list[str]) -> bool:
    verb = _verb(args, _DNF_VERBS, _DNF_FLAGS)
    if verb is None:
        return False
    if verb == "history":  # undo / rollback / redo change the system
        after = args[args.index("history") + 1 :]
        sub = next((a for a in after if not a.startswith("-")), None)
        return sub in (None, "list", "info", "userinstalled")
    return verb == "" or verb in _DNF_VERBS


_CHECKS: dict[str, Callable[[list[str]], bool]] = {
    "sed": _safe_sed,
    "git": _safe_git,
    "sort": _safe_sort,
    "uniq": _safe_uniq,
    "tree": lambda args: not _has_short(args, "o"),
    "pdftotext": _safe_pdftotext,
    "exiftool": _safe_exiftool,
    "fdupes": _safe_fdupes,
    "identify": _safe_identify,
    "rg": _safe_rg,
    "file": lambda args: not _has_short(args, "C") and "--compile" not in args,
    "env": lambda args: args == [],  # `env` alone prints the environment; `env CMD` runs CMD
    "awk": _safe_awk,
    "gawk": _safe_awk,
    "ss": lambda args: not _has_short(args, "K") and "--kill" not in args,
    "inxi": lambda args: not _has_short(args, "U!") and "--update" not in args,
    "nvidia-smi": _deny(_NVIDIA_BAD),
    "fastfetch": _safe_fetch,
    "neofetch": _safe_fetch,
    "rpm": _safe_rpm,
    "nmcli": _safe_nmcli,
    "ip": _safe_ip,
    "iw": _safe_iw,
    "mount": _subset({"-l", "--show-labels"}),
    "kscreen-doctor": _subset({"-o", "--outputs", "-j", "--json", "-i", "--info"}),
    "xrandr": _subset(
        {
            "--query",
            "-q",
            "--verbose",
            "--listmonitors",
            "--listactivemonitors",
            "--listproviders",
            "--prop",
            "--properties",
            "--current",
            "--version",
        }
    ),
    "command": _safe_command,
    "printf": lambda args: "-v" not in args,  # `printf -v NAME` assigns a shell variable
    "vulkaninfo": _deny({"--json", "-j", "--html", "--text", "--output", "-o"}),  # these write a file
    "dnf": _safe_dnf,
    "systemctl": _verbs(
        {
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
        }
    ),
    "flatpak": _verbs({"list", "info", "search", "remote-ls", "remotes", "history", "--version"}, bare=False),
    "gsettings": _verbs({"get", "list-schemas", "list-keys", "list-recursively", "range", "describe"}, bare=False),
    "xdg-mime": _verbs({"query"}, bare=False),
    "plasmashell": _verbs({"--version"}, bare=False),
    "loginctl": _verbs(
        {
            "list-sessions",
            "list-users",
            "list-seats",
            "show-session",
            "show-user",
            "show-seat",
            "session-status",
            "user-status",
            "seat-status",
            "status",
        }
    ),
    "timedatectl": _verbs({"status", "show", "list-timezones", "timesync-status", "show-timesync"}),
    "localectl": _verbs(
        {"status", "list-locales", "list-keymaps", "list-x11-keymap-models", "list-x11-keymap-layouts"}
    ),
    "hostnamectl": _verbs({"status"}),
    "resolvectl": _verbs(
        {"status", "query", "statistics", "show-cache", "show-server-state", "monitor", "service", "openpgp", "tlsa"}
    ),
    "systemd-analyze": _verbs(
        {"time", "blame", "critical-chain", "plot", "dump", "security", "calendar", "timespan", "unit-paths", "verify"}
    ),
    "wpctl": _verbs({"status", "inspect", "get-volume", "help"}, flags=set(), bare=False),
    "pactl": _verbs(
        {
            "list",
            "info",
            "stat",
            "get-sink-volume",
            "get-source-volume",
            "get-sink-mute",
            "get-source-mute",
            "get-default-sink",
            "get-default-source",
            "help",
        },
        flags=set(),
        bare=False,
    ),
    "rfkill": _verbs({"list"}, flags=set()),
    "powerprofilesctl": _verbs({"get", "list"}, flags=set()),
    "bluetoothctl": _verbs({"devices", "show", "info", "paired-devices", "list"}, flags=set(), bare=False),
}
# Programs where a flag we cannot see (`F=-delete; find . $F`) could turn a read into a write.
_GUARDED = {
    "find",
    "journalctl",
    "dmesg",
    "git",
    "sort",
    "tree",
    "exiftool",
    "fdupes",
    "identify",
    "rg",
    "file",
    "inxi",
    "nvidia-smi",
    "fastfetch",
    "neofetch",
    "ss",
    "rpm",
}


# ------------------------------------------------------------ parsing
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
    return words[0] == "for" and len(words) >= 2 and _plain_var(words[1]) and (len(words) == 2 or words[2] == "in")


_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=.*", re.DOTALL)


def _strip_assignments(words: list[str]) -> list[str] | None:
    """Drop leading `VAR=value`. None if one of them could change what the command does.

    Before a command only harmless locale/terminal variables pass (`GIT_EXTERNAL_DIFF=… git diff`
    runs a program). Alone (`CON=$(…)`) any plain data variable passes, see `_plain_var`.
    """
    i = 0
    while i < len(words) and _ASSIGNMENT.fullmatch(words[i]):
        i += 1
    rest = words[i:]
    for word in words[:i]:
        name = word.split("=", 1)[0]
        ok = (name in _ENV_OK or name.startswith("LC_")) if rest else _plain_var(name)
        if not ok:
            return None
    return rest


_XARGS_VALUE_FLAGS = {"-n", "-P", "-L", "-s", "-d", "-E", "-I", "--max-args", "--max-procs", "--delimiter"}


def _wrapped_command(prog: str, args: list[str]) -> list[str] | None:
    """The command that `timeout` or `xargs` runs, flags included.

    Only the wrapper's own options are skipped. None if one is unknown: we could not tell
    where the wrapped command starts, and dropping its flags would hide `-delete` or `-i`.
    """
    i = 0
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        if prog == "timeout":
            if a in ("-s", "-k", "--signal", "--kill-after"):
                i += 2
            elif a in ("--foreground", "--preserve-status", "-v", "--verbose") or (a.startswith("--") and "=" in a):
                i += 1
            else:
                return None
        elif a in ("-0", "-r", "-t", "--null", "--no-run-if-empty", "--verbose"):
            i += 1
        elif a in _XARGS_VALUE_FLAGS:
            i += 2
        elif re.fullmatch(r"-[nPLsdEI].+", a) or (a.startswith("--") and "=" in a):
            i += 1  # value attached: -n1, -I{}, --max-args=1
        else:
            return None
    if prog == "timeout":
        if i >= len(args) or not re.fullmatch(r"\d+(\.\d+)?[smhd]?", args[i]):
            return None
        i += 1  # the duration
    return args[i:] or None


def _is_safe_words(words: list[str], cwd: Path | None = None) -> bool:
    stripped = _strip_assignments(words)
    if not stripped:
        return stripped is not None
    words = stripped
    if _is_read_only_script(words, cwd):
        return True
    if "/" in words[0] and words[0].rsplit("/", 1)[0] not in _SYSTEM_BIN_DIRS:
        return False  # ./ls or /tmp/x/git could be any file with that name
    prog = words[0].rsplit("/", 1)[-1]
    if prog not in SAFE and prog not in _CHECKS:
        return False
    args = words[1:]
    if prog in ("timeout", "xargs"):  # judge the wrapped command, with its own flags
        wrapped = _wrapped_command(prog, args)
        return wrapped is not None and _is_safe_words(wrapped, cwd)
    if prog == "read":  # `read PATH` would overwrite a variable the shell uses
        return all(_plain_var(a) for a in args if not a.startswith("-"))
    risky = _RISKY_FLAGS.get(prog, set())
    if any(_flag_name(a) in risky for a in args):
        return False
    if prog in _GUARDED and not all(_dollar_ok(a) for a in args):
        return False
    check = _CHECKS.get(prog)
    return check(args) if check else True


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

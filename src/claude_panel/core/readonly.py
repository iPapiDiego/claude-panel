"""Decide if a shell command only reads information, so it can run without asking.

Conservative on purpose: anything not clearly read-only (unknown programs, unknown flags,
any shell syntax beyond the small grammar below) returns False and the user is asked.

The shell level accepts only simple commands joined by `|`, `;`, `&&`, `||` (see `_parse`).
Then each program is judged. Two kinds of programs:
- SAFE: only read, whatever their arguments (`cat`, `ls`, `ps`…).
- _CHECKS: can read and change things (`sed`, `nmcli`, `ip`…). Each has a validator that
  accepts only the known read-only forms. A flag we do not know means "ask".
"""

import ipaddress
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from claude_panel.config import PLATFORM, SESSION_DIR, SKILLS_DIR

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
    "free",
    "uptime",
    "ps",
    "pgrep",
    "top",
    "vmstat",
    "iostat",
    "nproc",
    "lscpu",
    "lspci",
    "lsusb",
    "lsmod",
    "uname",
    "whoami",
    "id",
    "groups",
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
        "--cursor-file",
        "--smart-relinquish-var",
    },
    "dnf": {"-y", "--assumeyes"},
    "dmesg": {
        "-C",
        "--clear",
        "-c",
        "--read-clear",
        "-D",
        "--console-off",
        "-E",
        "--console-on",
        "-n",
        "--console-level",
    },
}
# Where a program may live when it is called with a path: anything else could be a planted file.
_SYSTEM_BIN_DIRS = {"/usr/bin", "/bin", "/usr/sbin", "/sbin"}


# ------------------------------------------------------------ small helpers
def _has_short(args: list[str], chars: str) -> bool:
    """Any single-dash flag cluster (`-rno`) that contains one of `chars`."""
    return any(a.startswith("-") and not a.startswith("--") and any(c in a[1:] for c in chars) for a in args)


def _flag_name(arg: str) -> str:
    return arg.split("=", 1)[0]


def _long_matches(arg: str, names: set[str]) -> bool:
    """`arg` is one of `names`, also abbreviated: GNU tools accept `--outp` for `--output`."""
    name = _flag_name(arg)
    if name in names:
        return True
    return name.startswith("--") and len(name) > 2 and any(n.startswith("--") and n.startswith(name) for n in names)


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


# `--flag=value` that systemctl and its siblings take without acting or leaving the machine.
# getopt takes a unique prefix too (`--pro=Id`), so `_long_matches` is used with it.
_VALUE_FLAGS = {"--property", "--type", "--state", "--output", "--lines", "--legend", "--json", "--timestamp"}
# They point the tool at another host, container, directory or image: never without asking.
_REMOTE_FLAGS = {"--host", "--machine", "--root", "--image", "--directory"}


def _verb(args: list[str], allowed: set[str], flags: set[str]) -> str | None:
    """The first word that is not a flag. "" if there is none; None if a flag we do not know comes first.

    Flags that take a separate value (`-p Id show`) are unknown on purpose: the value would
    be taken for the verb. Only valueless flags and `--flag=value` for the names in `_VALUE_FLAGS`
    (or a prefix of one) are skipped: `--host=NAME` would connect to NAME, `--root=` and `--image=` look elsewhere.
    """
    flag_verb = ""
    for a in args:
        if a.startswith("-"):
            if a in allowed:  # `--failed`, `--version`: the verb only if no real one follows
                flag_verb = a
                continue
            if a in flags or (a.startswith("--") and "=" in a and _long_matches(a, _VALUE_FLAGS)):
                continue
            return None
        return a
    return flag_verb


def _verbs(allowed: set[str], flags: set[str] = _COMMON_FLAGS, bare: bool = True) -> Callable[[list[str]], bool]:
    """Validator: the first word (the verb) must be one of `allowed`."""

    def check(args: list[str]) -> bool:
        # anywhere, not only before the verb: `systemctl status x --host=NAME`; getopt accepts `--ho=`
        if _has_short(args, "HM") or any(_long_matches(a, _REMOTE_FLAGS) for a in args):
            return False
        verb = _verb(args, allowed, flags)
        if verb is None:
            return False
        return bare if verb == "" else verb in allowed

    return check


def _subset(allowed: set[str]) -> Callable[[list[str]], bool]:
    """Validator: every argument must be one of `allowed` (the program takes no data)."""
    return lambda args: all(a in allowed for a in args)


def _deny(names: set[str]) -> Callable[[list[str]], bool]:
    """Validator: none of these flags (also as `--flag=value` or abbreviated)."""
    return lambda args: not any(_long_matches(a, names) for a in args)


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
    return bool(scripts) and all(_sed_script_ok(s) for s in scripts)


def _safe_sort(args: list[str]) -> bool:
    """No -o/--output (writes a file) and no --compress-program (runs one)."""
    return not _has_short(args, "o") and _deny({"--output", "--compress-program"})(args)


def _safe_uniq(args: list[str]) -> bool:
    """`uniq INPUT OUTPUT` writes OUTPUT: at most one file argument (`-`, the input, counts).

    BSD uniq (macOS) stops reading options at the input: in `uniq in -o` the output is `-o`.
    """
    files = []
    options = True
    for a in args:
        if options and a == "--":
            options = False
        elif not options or a == "-" or not a.startswith("-"):
            files.append(a)
            options = options and PLATFORM != "macos"
    return len(files) <= 1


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
        if low.startswith(("-overwrite_original", "-delete_original", "-restore_original", "-efile")):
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
    """Show states and lists only; connecting, modifying, deleting or switching radios asks.

    Showing secrets (wifi passwords) asks too.
    """
    if any(a == "-s" or _long_matches(a, {"--show-secrets", "--ask"}) for a in args):
        return False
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
    "-E",
    "--eval",
}


def _safe_rpm(args: list[str]) -> bool:
    """Queries and verification. `--eval` runs macros (`%(cmd)`), so only plain `%name` is accepted."""
    if not args or any("://" in a for a in args):  # a URL is downloaded
        return False
    first = args[0]
    if first in ("-E", "--eval"):
        return len(args) > 1 and all(re.fullmatch(r"%\{?[A-Za-z_]\w*\}?", a) for a in args[1:])
    if not (first.startswith("-q") or first in ("--query", "-V", "-Va", "--verify", "-K", "--checksig", "--version")):
        return False
    if any(_flag_name(a) in _RPM_BAD for a in args):  # `--eval=...` too; popt takes no abbreviations
        return False
    # Short flags travel together (`-qE`, `-qD`, `-Dx`): E and D run macros, e, U and F change packages.
    # `i` is `--info` right after `-q` (`-qi`) and an install anywhere else.
    for n, a in enumerate(args):
        if a.startswith("-") and not a.startswith("--") and any(c in a[1:] for c in ("EDeUF" if n == 0 else "EDeUFi")):
            return False
    return True


# gawk takes abbreviations of long options (`--inclu`) and `-W name`: only these flags are accepted.
_AWK_PLAIN = {"--version", "--posix", "--sandbox", "--traditional"}
_AWK_UNSAFE_TEXT = re.compile(r"system|getline|\||@")


def _awk_text_ok(text: str) -> bool:
    # comparisons like NR>1 are fine; "print > file", pipes and commands are not. Any `>` after
    # a print counts: a string ("a;" or "}") could hide where the print ends. `@f()` calls by name.
    return not (_AWK_UNSAFE_TEXT.search(text) or re.search(r"\bprintf?\b.*>", text, re.S))


def _safe_awk(args: list[str]) -> bool:
    """awk/gawk only printing: no system(), pipes, redirections, getline, extensions or script/profile files.

    Before the program only `-F SEP`, `-v VAR=VALUE`, `--` and the flags of `_AWK_PLAIN` are accepted.
    """
    options = True
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("-") and a != "-":
            if not options:
                return False  # after the program: a file named like an option, or one we do not know
            if a == "--":
                options = False
            elif a in ("-F", "-v"):
                if i >= len(args) or "\n" in args[i]:
                    return False
                i += 1  # its separate value: a separator or an assignment, never the program
            elif a[:2] in ("-F", "-v") and "\n" not in a:
                pass  # `-F:`, `-F'|'`, `-vFS=|`
            elif a not in _AWK_PLAIN:
                return False
            continue
        options = False
        if not _awk_text_ok(a):
            return False
    return True


def _safe_rg(args: list[str]) -> bool:
    return _deny({"--pre", "--hostname-bin"})(args)


def _safe_identify(args: list[str]) -> bool:
    """`-write` saves a file. `msl:x` runs a script that writes and `ephemeral:x` deletes its input."""
    return "-write" not in args and not any(re.match(r"[A-Za-z0-9]+:", a) for a in args if not a.startswith("-"))


_NVIDIA_FLAGS = {
    "-L",
    "--list-gpus",
    "-q",
    "--query",
    "-x",
    "--xml-format",
    "-u",
    "--unit",
    "-h",
    "--help",
    "--version",
}
_NVIDIA_VALUE = {"-d", "--display", "-i", "--id", "-l", "--loop", "-lms", "--loop-ms"}
_NVIDIA_PREFIXES = (
    "--query-gpu=",
    "--query-compute-apps=",
    "--query-accounted-apps=",
    "--query-supported-clocks=",
    "--query-retired-pages=",
    "--query-remapped-rows=",
    "--format=",
    "--display=",
    "--id=",
    "--loop=",
    "--loop-ms=",
)


def _safe_nvidia(args: list[str]) -> bool:
    """Queries only: clocks, power limits, modes, resets and subcommands (`drain`, `mig`…) ask."""
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in _NVIDIA_VALUE:
            i += 1
        elif a not in _NVIDIA_FLAGS and not a.startswith(_NVIDIA_PREFIXES):
            return False
    return True


def _safe_date(args: list[str]) -> bool:
    """Showing the date: `-s`, `--set` and a bare MMDDhhmm… set the clock."""
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("+"):  # output format
            continue
        if a.startswith("--"):
            if _long_matches(a, {"--set"}):
                return False
            if _flag_name(a) in ("--date", "--reference", "--file") and "=" not in a:
                i += 1
            continue
        if not a.startswith("-") or a == "-":
            return False  # `date 010100002020` sets the clock
        if a.startswith("-I"):  # -I[FMT]
            continue
        for k, c in enumerate(a[1:]):
            if c == "s":
                return False
            if c in "drf":  # takes a value: attached or the next word
                if k == len(a) - 2:
                    i += 1
                break
    return True


def _safe_hostname(args: list[str]) -> bool:
    """Flags only: a bare name, `-F FILE` or `-b` set the hostname."""
    return (
        all(a.startswith("-") for a in args)
        and not _has_short(args, "Fb")
        and not any(_long_matches(a, {"--file", "--boot"}) for a in args)
    )


def _safe_blkid(args: list[str]) -> bool:
    """`-g` cleans the cache and `-c FILE` writes one (`-c /dev/null` is the usual way to skip it)."""
    if _has_short(args, "g") or any(_long_matches(a, {"--garbage-collect"}) for a in args):
        return False
    return all(args[k + 1 : k + 2] == ["/dev/null"] for k, a in enumerate(args) if a in ("-c", "--cache-file"))


# ------------------------------------------------------------ network: where queries may go
# ping, dig and host send what is in their arguments to a server: a name like
# `<secret>.attacker.example` would leak data. Only local addresses, well-known public
# resolvers and a few well-known hosts are queried without asking.
_LOCAL_NETS = [
    ipaddress.ip_network(n)
    for n in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "::1/128")
    + ("fe80::/10", "fc00::/7")
]
_PUBLIC_RESOLVERS = {
    "1.1.1.1",
    "1.0.0.1",
    "8.8.8.8",
    "8.8.4.4",
    "9.9.9.9",
    "149.112.112.112",
    "2606:4700:4700::1111",
    "2001:4860:4860::8888",
}
_KNOWN_HOSTS = {
    "localhost",
    "_gateway",  # systemd-resolved: the default gateway
    "google.com",
    "www.google.com",
    "dns.google",
    "cloudflare.com",
    "one.one.one.one",
    "fedoraproject.org",
    "getfedora.org",
    "kde.org",
    "github.com",
    "anthropic.com",
    "api.anthropic.com",
    "claude.ai",
    "steampowered.com",
    "store.steampowered.com",
    "protondb.com",
}
_DNS_TYPES = {"a", "aaaa", "mx", "txt", "ns", "cname", "soa", "ptr", "srv", "caa", "any", "https", "ds", "dnskey"}


def _known_destination(arg: str) -> bool:
    host = arg.lower().rstrip(".")
    try:
        ip = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return host in _KNOWN_HOSTS
    return host in _PUBLIC_RESOLVERS or any(ip.version == n.version and ip in n for n in _LOCAL_NETS)


def _safe_ping(args: list[str]) -> bool:
    """One known destination; no `-p` (it fills the packets with any data) or flood options."""
    targets = []
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in ("-c", "-i", "-W", "-w", "-s", "-t", "-I"):
            i += 1
        elif re.fullmatch(r"-[46qnDOav]+|-[ciWwst]\d+(\.\d+)?", a):
            continue
        elif a.startswith("-"):
            return False
        else:
            targets.append(a)
    return len(targets) == 1 and _known_destination(targets[0])


def _safe_dig(args: list[str]) -> bool:
    """Queries for known names and servers; no `-f` (batch file) or `-k` (key file)."""
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("+") or a in ("-4", "-6"):
            continue
        if a in ("-t", "-x") and i < len(args):
            if a == "-x" and not _known_destination(args[i]):
                return False
            i += 1
        elif a.startswith("-"):
            return False
        elif a.startswith("@"):
            if not _known_destination(a[1:]):
                return False
        elif a.lower() not in _DNS_TYPES and a.upper() != "IN" and not _known_destination(a):
            return False
    return True


def _safe_host(args: list[str]) -> bool:
    """`host NAME [SERVER]`, both known."""
    names = []
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in ("-t", "-W", "-c"):
            i += 1
        elif re.fullmatch(r"-[46aCdlrsTUv]+", a):
            continue
        elif a.startswith("-"):
            return False
        else:
            names.append(a)
    return 1 <= len(names) <= 2 and all(_known_destination(n) for n in names)


_GETENT_LOCAL = {"passwd", "group", "services", "protocols"}
_GETENT_NAMES = {"hosts", "ahosts", "ahostsv4", "ahostsv6", "networks"}


def _safe_getent(args: list[str]) -> bool:
    """Local databases freely. `hosts` and `networks` resolve names through DNS: only known destinations."""
    if not args or any(a.startswith("-") for a in args):  # -s loads other NSS modules
        return False
    if args[0] in _GETENT_LOCAL:
        return True
    return args[0] in _GETENT_NAMES and all(_known_destination(a) for a in args[1:])


def _safe_fetch(args: list[str]) -> bool:
    """fastfetch/neofetch: a config file or --command-* can run commands, and --gen-config writes one."""
    return not any(_flag_name(a).startswith(("--gen-config", "--config", "--command")) or a == "-c" for a in args)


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
    if any("://" in a or _long_matches(a, {"--repofrompath", "--setopt"}) for a in args):
        return False  # extra repositories download from any URL
    verb = _verb(args, _DNF_VERBS, _DNF_FLAGS)
    if verb is None:
        return False
    if verb == "history":  # undo / rollback / redo change the system
        after = args[args.index("history") + 1 :]
        sub = next((a for a in after if not a.startswith("-")), None)
        return sub in (None, "list", "info", "userinstalled")
    return verb == "" or verb in _DNF_VERBS


def _safe_test(args: list[str]) -> bool:
    """bash >= 4.3 evaluates the subscript of the name after `-v` / `-R`: `test -v 'a[$(rm x)]'` runs it."""
    return "-v" not in args and "-R" not in args


# No `git`: a repository's own .git/config can make it run programs, even on `git status`.
_CHECKS: dict[str, Callable[[list[str]], bool]] = {
    "sed": _safe_sed,
    "sort": _safe_sort,
    "uniq": _safe_uniq,
    "tree": lambda args: not _has_short(args, "oR"),  # -R with -H writes 00Tree.html files
    "pdftotext": _safe_pdftotext,
    "exiftool": _safe_exiftool,
    "fdupes": _safe_fdupes,
    "identify": _safe_identify,
    "rg": _safe_rg,
    "file": lambda args: not _has_short(args, "C") and "--compile" not in args,
    "env": lambda args: args == [],  # `env` alone prints the environment; `env CMD` runs CMD
    "awk": _safe_awk,
    "gawk": _safe_awk,
    "ss": lambda args: not _has_short(args, "KD") and not any(_long_matches(a, {"--kill", "--diag"}) for a in args),
    "inxi": lambda args: not _has_short(args, "U!") and "--update" not in args,
    "nvidia-smi": _safe_nvidia,
    "date": _safe_date,
    "hostname": _safe_hostname,
    "sensors": lambda args: not _has_short(args, "s") and not any(_long_matches(a, {"--set"}) for a in args),
    "blkid": _safe_blkid,
    "ping": _safe_ping,
    "dig": _safe_dig,
    "host": _safe_host,
    "fastfetch": _safe_fetch,
    "neofetch": _safe_fetch,
    "getent": _safe_getent,
    "dmesg": lambda args: not _has_short(args, "CcDEn"),  # `-TC`: the clustered forms of the risky flags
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
    "printf": lambda args: not any(a.startswith("-v") for a in args),  # `-v NAME` (or `-vNAME`) assigns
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
        {"status", "statistics", "show-cache", "show-server-state", "monitor"}  # query/service: any name, see ping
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
# More programs whose flags can write: a glob could expand to one (a file named `--output=x`).
_GUARDED = {
    "find",
    "journalctl",
    "dmesg",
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


# ------------------------------------------------------------ macOS
# Consulted only when PLATFORM is "macos": elsewhere the same name is another program, or none.
_MACOS_SAFE = {"sw_vers", "system_profiler", "vm_stat", "mdfind", "ioreg", "md5", "shasum"}
# Homebrew lives outside the system folders; these are the two places its installer uses.
_BREW_PATHS = {"/opt/homebrew/bin/brew", "/usr/local/bin/brew"}


def _safe_bsd_date(args: list[str]) -> bool:
    """macOS date: an operand that is not `+format` sets the clock, unless `-j` came before it."""
    no_set = False
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] not in ("-", "--"):
        flags = args[i][1:]
        i += 1
        for k, c in enumerate(flags):
            if c in "jnRu":
                no_set = no_set or c == "j"
            elif c in "Irvzf":  # takes a value: attached or, except for -I, the next word
                if c != "I" and k == len(flags) - 1:
                    i += 1
                break
            else:
                return False  # -d, -t (they set kernel values) and anything unknown
    return no_set or all(a.startswith("+") for a in args[i:])


def _safe_top(args: list[str]) -> bool:
    """Only logging mode with a number of samples: plain `top` (or `-l 0`) never ends."""
    samples = []
    for i, a in enumerate(args):
        if a == "-l":
            samples.append("".join(args[i + 1 : i + 2]))
        elif a.startswith("-l"):
            samples.append(a[2:])
    return bool(samples) and all(s.isdigit() and int(s) > 0 for s in samples)


_PMSET_GET = {
    "live",
    "custom",
    "cap",
    "sched",
    "ups",
    "ps",
    "batt",
    "pslog",
    "rawlog",
    "therm",
    "thermlog",
    "assertions",
    "assertionslog",
    "sysload",
    "sysloadlog",
    "ac",
    "adapter",
    "log",
    "uuid",
    "uuidlog",
    "history",
    "historydetailed",
    "powerstate",
    "stats",
    "systemstate",
    "everything",
}


def _safe_pmset(args: list[str]) -> bool:
    """`pmset -g [what]` reads; every other form changes power settings or puts the Mac to sleep."""
    return args[:1] == ["-g"] and all(a in _PMSET_GET for a in args[1:])


def _safe_diskutil(args: list[str]) -> bool:
    """Listing and information. (`activity` never ends, so it asks too.)"""
    if args[:1] == ["quiet"]:
        args = args[1:]
    verb, sub = args[:1], args[1:2]
    if verb == ["apfs"]:
        return sub in (["list"], ["listSnapshots"], ["listUsers"], ["listCryptoUsers"], ["listVolumeGroups"])
    if verb in (["cs"], ["appleRAID"], ["ar"]):
        return sub == ["list"]
    return verb in (["list"], ["info"], ["information"], ["listFilesystems"])


def _safe_defaults(args: list[str]) -> bool:
    """Reading preferences: `write`, `delete`, `import`, `rename` and `export` (to a file) ask."""
    if args[:1] == ["-currentHost"]:
        args = args[1:]
    return args[:1] in (["read"], ["read-type"], ["domains"], ["find"])


_LAUNCHCTL_READ = {
    "list",
    "print",
    "print-cache",
    "print-disabled",
    "blame",
    "procinfo",
    "hostinfo",
    "getenv",
    "managerpid",
    "manageruid",
    "managername",
    "version",
    "variant",
    "error",
    "help",
}
_NETWORKSETUP_QUERY = re.compile(
    r"-(?:(?:get|list)\w+|showBondStatus|showpppoestatus|isBondSupported|version|help|printcommands)", re.IGNORECASE
)


def _safe_networksetup(args: list[str]) -> bool:
    """One query. It runs every command on its line, so no other word may start with `-`."""
    return (
        bool(args)
        and _NETWORKSETUP_QUERY.fullmatch(args[0]) is not None
        and not any(a.startswith("-") for a in args[1:])
    )


def _safe_scutil(args: list[str]) -> bool:
    """Reports only. Without arguments it takes commands from stdin; `--set` and `--renew` change things."""
    if args in (["--dns"], ["--proxy"], ["--nwi"]):
        return True
    if len(args) != 2:
        return False
    flag, value = args
    if flag == "--get":
        return not value.startswith("-")
    return flag == "-r" and _known_destination(value)  # it resolves the name: see ping


def _safe_sysctl(args: list[str]) -> bool:
    """Reading values: `-w`, `-f FILE` or any `name=value` writes them."""
    return all(re.fullmatch(r"-[aAbdeFhilnNoqtxWX]+|[A-Za-z_][\w.%-]*", a) for a in args)


_MDLS_FLAGS = {"-name", "-attr", "-n", "-raw", "-r", "-nullMarker", "-m"}


def _safe_mdls(args: list[str]) -> bool:
    """`-plist FILE` (`-p`) writes the attributes to a file: only the printing options pass."""
    return all(not a.startswith("-") or a in _MDLS_FLAGS for a in args)


_BREW_VERBS = {"list", "ls", "info", "search", "outdated", "config", "--version", "deps", "uses", "leaves", "doctor"}
_BREW_FLAGS = {
    "--cask",
    "--casks",
    "--formula",
    "--formulae",
    "--versions",
    "--installed",
    "--json",
    "--json=v1",
    "--json=v2",
    "--verbose",
    "-v",
    "--quiet",
    "-q",
    "-1",
    "-l",
    "-r",
    "-t",
    "--full-name",
    "--multiple",
    "--pinned",
    "--greedy",
    "--greedy-latest",
    "--greedy-auto-updates",
    "--tree",
    "--desc",
    "--recursive",
    "--include-build",
    "--include-optional",
    "--include-test",
    "--installed-on-request",
    "--installed-as-dependency",
}


def _safe_brew(args: list[str]) -> bool:
    """Queries only. A name with `/` or `.rb` is a file, URL or tap, and brew would load its Ruby."""
    if not args or args[0] not in _BREW_VERBS:
        return False
    for a in args[1:]:
        if a.startswith("-"):
            if a not in _BREW_FLAGS:
                return False
        elif args[0] == "search" and re.fullmatch(r"/[^/]*/", a):
            continue  # a regular expression
        elif "/" in a or a.endswith((".rb", ".json")):
            return False
    return True


def _safe_softwareupdate(args: list[str]) -> bool:
    """Listing only: installing, downloading and scheduling change the system."""
    listing = {"-l", "--list", "--list-full-installers", "--history"}
    return any(a in listing for a in args) and all(a in listing or a == "--no-scan" for a in args)


_TMUTIL_READ = {
    "status",
    "listbackups",
    "latestbackup",
    "destinationinfo",
    "listlocalsnapshots",
    "listlocalsnapshotdates",
    "isexcluded",
    "machinedirectory",
}


def _safe_tmutil(args: list[str]) -> bool:
    return bool(args) and args[0] in _TMUTIL_READ and not _has_short(args, "m")  # -m mounts the backups


def _safe_log(args: list[str]) -> bool:
    """`show` of a limited period, `stream` with a timeout, `stats`. `erase`, `config` and `collect` ask."""
    if not args:
        return False
    flags = {_flag_name(a) for a in args[1:]}
    if args[0] == "show":
        return bool(flags & {"--last", "--last24", "--today", "--yesterday", "--start"})
    if args[0] == "stream":
        return "--timeout" in flags
    return args[0] in ("stats", "help")


def _safe_sips(args: list[str]) -> bool:
    """Only `-g PROPERTY`: anything else may rewrite the image or write another file."""
    queried = False
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in ("-g", "--getProperty") and i < len(args) and not args[i].startswith("-"):
            queried = True
            i += 1
        elif a.startswith("-") and a not in ("-1", "--oneLine"):
            return False
    return queried


def _safe_plutil(args: list[str]) -> bool:
    """`-p` and `-lint` only read; `-convert`, `-extract`, `-replace`… write back into the file."""
    return args[:1] in (["-p"], ["-lint"]) and all(a in ("-s", "--") or not a.startswith("-") for a in args[1:])


_MACOS_CHECKS: dict[str, Callable[[list[str]], bool]] = {
    "brew": _safe_brew,
    "csrutil": lambda args: args in (["status"], ["authenticated-root", "status"]),
    "date": _safe_bsd_date,
    "defaults": _safe_defaults,
    "diskutil": _safe_diskutil,
    "fdesetup": lambda args: args in (["status"], ["isactive"]),
    "launchctl": lambda args: bool(args) and args[0] in _LAUNCHCTL_READ,
    "log": _safe_log,
    "mdls": _safe_mdls,
    "memory_pressure": lambda args: args in ([], ["-Q"]),  # -l, -p and -S create memory pressure
    "networksetup": _safe_networksetup,
    "plutil": _safe_plutil,
    "pmset": _safe_pmset,
    "scutil": _safe_scutil,
    "sips": _safe_sips,
    "softwareupdate": _safe_softwareupdate,
    "spctl": lambda args: args in (["--status"], ["--disable-status"]),
    "sysctl": _safe_sysctl,
    "tmutil": _safe_tmutil,
    "top": _safe_top,
}


def _checks() -> dict[str, Callable[[list[str]], bool]]:
    return {**_CHECKS, **_MACOS_CHECKS} if PLATFORM == "macos" else _CHECKS


# ------------------------------------------------------------ the grammar
# Only a command of this simple shape is judged; everything else asks. Reading bash by hand was
# a hole every time the two disagreed, so nothing here needs interpreting: no expansions,
# comments, escapes, braces, parentheses or compound commands. What a program receives is the
# text as written (a glob and a leading `~` aside).
#
# Outside quotes: this ASCII set only. In '…' anything; in "…" nothing bash would act on.
# No newline anywhere.
_TOKEN = re.compile(
    r"(?P<blank> +)"
    r"|(?P<redirect>(?<![^ ;|&])(?:2>&1|2?>/dev/null)(?![^ ;|&]))"  # these three, as whole words
    r"|(?P<separator>&&|\|\||[|;])"
    r"""|(?P<word>(?:[A-Za-z0-9_./:=,@%+~*?\[\]-]|'[^'\n]*'|"[^"$`\\!\n]*")+)"""
)
_PIECE = re.compile(r"""'([^']*)'|"([^"]*)"|([^'"]+)""")  # of a word: quoted, quoted, plain


class _Word(NamedTuple):
    text: str  # what the program receives
    raw: str  # as written, quotes included
    glob: bool  # an unquoted `*` or `?`: bash may turn it into any number of file names


def _word(raw: str) -> _Word | None:
    text, glob = "", False
    for piece in _PIECE.finditer(raw):
        single, double, plain = piece.groups()
        if plain is None:
            text += single if single is not None else double
            continue
        if "~" in plain and not (piece.start() == 0 and plain.count("~") == 1 and raw[:2] in ("~", "~/")):
            return None  # only `~` and `~/…`
        if ("[" in plain or "]" in plain) and raw not in ("[", "]"):
            return None  # only the two words of `[ … ]`
        glob = glob or "*" in plain or "?" in plain
        text += plain
    return _Word(text, raw, glob)


def _parse(command: str) -> list[tuple[list[_Word], str]] | None:
    """Each simple command and the separator after it ("" for the last). None: off the grammar."""
    commands: list[tuple[list[_Word], str]] = []
    words: list[_Word] = []
    position = 0
    while position < len(command):
        token = _TOKEN.match(command, position)
        if token is None:
            return None
        position = token.end()
        if token["word"]:
            word = _word(token["word"])
            if word is None:
                return None
            words.append(word)
        elif token["separator"]:
            if not words:
                return None
            commands.append((words, token["separator"]))
            words = []
    if words:
        commands.append((words, ""))
    elif commands and commands[-1][1] != ";":
        return None  # `ls &&`, `ls |`: unfinished
    return commands


# ------------------------------------------------------------ judging a command
# Scripts shipped with the skills that only read, relative to the skills folder.
_SKILL_SCRIPTS = {"diagnostico/memoria-por-app.py"}


def _read_only_scripts() -> set[str]:
    """Absolute paths: through the session's .claude/skills links and the repo folder they point to."""
    roots = (SESSION_DIR / ".claude" / "skills", SKILLS_DIR / PLATFORM)
    return {os.path.normpath(root / script) for root in roots for script in _SKILL_SCRIPTS}


def _resolve(word: _Word, cwd: Path | None) -> str | None:
    """Absolute, normalized path; None if it depends on something we cannot know."""
    if word.glob:
        return None
    if word.raw.startswith("~"):
        return os.path.normpath(Path.home() / word.text[2:])
    if word.text.startswith("~"):
        return None  # a quoted `~` is a folder with that name
    if word.text.startswith("/"):
        return os.path.normpath(word.text)
    return None if cwd is None else os.path.normpath(cwd / word.text)


def _is_built_in(path: str) -> bool:
    """A script that exists must really be in the repo's skills of this system, not behind a session link
    to the user's own. One that does not exist cannot run, so it is not a way in."""
    real = os.path.realpath(path)
    return real.startswith(os.path.realpath(SKILLS_DIR / PLATFORM) + os.sep) or not os.path.exists(real)


def _is_read_only_script(words: list[_Word], cwd: Path | None) -> bool:
    """`python3 <skill script> [N]`: e.g. the exact RAM per app of the diagnostic skill."""
    name = words[0].text
    if name.rsplit("/", 1)[-1] not in ("python3", "python") or not 2 <= len(words) <= 3:
        return False
    if "/" in name and name.rsplit("/", 1)[0] not in _SYSTEM_BIN_DIRS:
        return False  # /tmp/x/python3 could be any file with that name
    path = _resolve(words[1], cwd)
    return path in _read_only_scripts() and _is_built_in(path) and (len(words) == 2 or words[2].text.isdigit())


# The only assignments allowed before a command: they change how it prints, not what it does.
_LOCALE_PREFIX = re.compile(r"(?:LANG|LANGUAGE|TZ|COLUMNS|LINES|NO_COLOR|TERM|SYSTEMD_COLORS|LC_[A-Z_]+)=")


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
            i += 1  # value attached: -n1, -I%, --max-args=1
        else:
            return None
    if prog == "timeout":
        if i >= len(args) or not re.fullmatch(r"\d+(\.\d+)?[smhd]?", args[i]):
            return None
        i += 1  # the duration
    return args[i:] or None


def _flag_sensitive(prog: str) -> bool:
    """Programs whose behavior depends on their arguments: a glob could add a flag or a second file."""
    name = prog.rsplit("/", 1)[-1]
    return name in _GUARDED or name in _checks() or name in _RISKY_FLAGS or name in ("timeout", "xargs", "test", "[")


def _is_safe_words(words: list[_Word], cwd: Path | None = None) -> bool:
    while words and _LOCALE_PREFIX.match(words[0].raw):
        words = words[1:]
    if not words:
        return False
    brackets = [i for i, w in enumerate(words) if w.raw in ("[", "]")]
    if brackets and not (brackets == [0, len(words) - 1] and (words[0].raw, words[-1].raw) == ("[", "]")):
        return False
    if _is_read_only_script(words, cwd):
        return True
    name = words[0].text
    mac = PLATFORM == "macos"
    if "/" in name and name.rsplit("/", 1)[0] not in _SYSTEM_BIN_DIRS and not (mac and name in _BREW_PATHS):
        return False  # ./ls or /tmp/x/git could be any file with that name
    prog = name.rsplit("/", 1)[-1]
    checks = _checks()
    if prog not in SAFE and prog not in checks and not (mac and prog in _MACOS_SAFE):
        return False
    args = [w.text for w in words[1:]]
    if prog in ("timeout", "xargs"):  # judge the wrapped command, with its own flags and globs
        wrapped = _wrapped_command(prog, args)
        if wrapped is None or _LOCALE_PREFIX.match(wrapped[0]):
            return False  # the wrapper would run `LANG=C` as a program
        if any(w.glob for w in words[1 : len(words) - len(wrapped)]):
            return False  # a glob among the wrapper's own options
        if prog == "xargs" and _flag_sensitive(wrapped[0]):
            return False  # xargs adds its input as arguments: it could be a flag or a host
        return _is_safe_words(words[len(words) - len(wrapped) :], cwd)
    if _flag_sensitive(prog) and any(w.glob for w in words[1:]):
        return False
    risky = _RISKY_FLAGS.get(prog, set())
    if any(_long_matches(a, risky) for a in args):
        return False
    if prog in ("test", "["):
        return _safe_test(args)
    check = checks.get(prog)
    return check(args) if check else True


def is_read_only(command: str) -> bool:
    commands = _parse(command)
    if not commands:
        return False
    cwd: Path | None = None  # unknown: Claude Code keeps the shell's directory between calls
    for number, (words, after) in enumerate(commands):
        if words[0].text == "cd":
            # Followed only as the first command and before `&&` or `;`: elsewhere it may not run.
            target = _resolve(words[1], None) if len(words) == 2 else None
            cwd = Path(target) if target and number == 0 and after in ("&&", ";") else None
            continue
        if not _is_safe_words(words, cwd):
            return False
        if after == "||":
            cwd = None  # what follows runs when the `cd` may have failed
    return True

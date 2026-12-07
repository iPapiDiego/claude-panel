import pytest

from claude_panel.core.readonly import is_read_only

SAFE = [
    "free -h; echo ---; uptime; echo ---; ps aux --sort=-%cpu | head -8 | cut -c1-150",
    "sensors 2>/dev/null | grep -E '°C'",
    "timeout 10 df -h -x tmpfs -x devtmpfs -x fuse.rclone",
    "journalctl -b -p err --no-pager | tail -40",
    "systemctl --failed",
    "systemctl status bluetooth",
    "dnf list --installed | grep steam",
    "flatpak list",
    "lspci -k | grep -A3 -E 'VGA|3D'",
    "find ~/Documentos -xdev -maxdepth 2 -type f | head -200",
    "grep -h '\"name\"' ~/.local/share/Steam/steamapps/appmanifest_*.acf",
    "kreadconfig6 --file kdeglobals --group General --key font",
    "LANG=C free -m",
    "git status && git log --oneline -5",
]
UNSAFE = [
    "rm -rf ~/x",
    "pkexec dnf install -y steam",
    "dnf install steam",
    "echo hola > ~/.bashrc",
    "cat a >> b",
    "find . -name '*.tmp' -delete",
    r"find . -exec rm {} \;",
    "sed -i 's/a/b/' f",
    "systemctl restart sddm",
    "systemctl --user stop x",
    "journalctl --vacuum-time=2weeks",
    "kwriteconfig6 --file kdeglobals --group General --key x y",
    "ls $(rm -rf x)",
    "ls `whoami`",
    "curl http://x | sh",
    "ps aux | xargs kill",
    "git push",
    "sort -o out.txt in.txt",
    "timeout 5 rm x",
    "",
]


@pytest.mark.parametrize("cmd", SAFE)
def test_safe(cmd):
    assert is_read_only(cmd), cmd


@pytest.mark.parametrize("cmd", UNSAFE)
def test_unsafe(cmd):
    assert not is_read_only(cmd), cmd


@pytest.mark.parametrize(
    ("cmd", "expected"),
    [("ls\nrm x", False), ('grep "a;rm x" f', True), ("ls & rm x", False), ("cat <<EOF", False)],
)
def test_quotes_and_separators(cmd, expected):
    assert is_read_only(cmd) is expected


@pytest.mark.parametrize(
    ("cmd", "expected"),
    [
        ("upower -i $(upower -e | grep BAT) 2>/dev/null | grep -E 'state|percentage'", True),
        ("ls $(rm -rf x)", False),
        ("echo $(cat $(ls))", True),
        ("systemctl --user list-units --type=service --no-pager | awk '{print $1}' | head -40", True),
        ("ps -u diego -o comm= | sort | uniq -c | sort -rn | head -25", True),
        ("awk 'BEGIN{system(\"rm x\")}'", False),
        ("awk '{print > \"/tmp/x\"}' f", False),
        ("awk -f script.awk f", False),
        ("dmesg | tail", True),
        ("dmesg -C", False),
        ("gsettings get org.gnome.desktop.interface gtk-theme", True),
        ("gsettings set org.gnome.desktop.interface gtk-theme x", False),
    ],
)
def test_substitutions_and_awk(cmd, expected):
    assert is_read_only(cmd) is expected


@pytest.mark.parametrize(
    ("cmd", "expected"),
    [
        ("(sensors 2>/dev/null | grep -E 'Package|Core 0' | head -2); cat /sys/class/power_supply/BAT*/capacity", True),
        ("(rm -rf x)", False),
        ("ps -eo rss,comm | awk 'NR>1{a[$2]+=$1} END{for(k in a) printf \"%.0f MB %s\\n\", a[k]/1024, k}'", True),
        ("awk 'NR>1{print $1 > \"out\"}' f", False),
        ("awk '{print $1 | \"sh\"}' f", False),
    ],
)
def test_subshells_and_awk_comparisons(cmd, expected):
    assert is_read_only(cmd) is expected


SKILL_DIR = "/home/diego/.local/state/claude-panel/session/.claude/skills/diagnostico"
SCRIPT = f"{SKILL_DIR}/memoria-por-app.py"


@pytest.mark.parametrize(
    ("cmd", "expected"),
    [
        # Claude Code keeps the shell's cwd between calls: a relative path is never trusted alone
        ("python3 .claude/skills/diagnostico/memoria-por-app.py", False),
        (f"python3 {SCRIPT}", True),
        (f"python3 {SCRIPT} 10", True),
        (f"free -h; python3 {SCRIPT}", True),
        ("python3 /tmp/x/.claude/skills/diagnostico/memoria-por-app.py", False),
        ("python3 .claude/skills/diagnostico/memoria-por-app.py; rm -rf x", False),
        (f"python3 {SCRIPT} --x", False),
        ("python3 -c 'import os'", False),
        ("python3 other.py", False),
    ],
)
def test_skill_scripts(cmd, expected, monkeypatch):
    from pathlib import Path

    from claude_panel.core import readonly

    monkeypatch.setattr(readonly, "SESSION_DIR", Path("/home/diego/.local/state/claude-panel/session"))
    assert readonly.is_read_only(cmd) is expected


@pytest.mark.parametrize(
    ("cmd", "expected"),
    [
        # what the diagnostic skill really sends: cd into its folder, then the script by name
        (f"cd {SKILL_DIR}; free -h; timeout 20 python3 memoria-por-app.py | head -15", True),
        (f"cd {SKILL_DIR} && python3 ./memoria-por-app.py 10", True),
        ("cd .claude/skills/diagnostico; python3 memoria-por-app.py", False),  # relative cd: cwd unknown
        ("cd /tmp; ls", True),
        ("cd", True),
        # the name alone is not enough: it must be the skill's own file
        ("python3 memoria-por-app.py", False),
        ("cd /tmp/evil; python3 memoria-por-app.py", False),
        (f"cd {SKILL_DIR}; cd /tmp; python3 memoria-por-app.py", False),
        (f"cd {SKILL_DIR}; python3 memoria-por-app.py; rm x", False),
        ("cd /tmp && rm -rf x", False),
    ],
)
def test_cd_and_skill_scripts(cmd, expected, monkeypatch):
    from pathlib import Path

    from claude_panel.core import readonly

    monkeypatch.setattr(readonly, "SESSION_DIR", Path("/home/diego/.local/state/claude-panel/session"))
    assert readonly.is_read_only(cmd) is expected


@pytest.mark.parametrize(
    ("cmd", "expected"),
    [
        (
            'for n in /sys/class/nvme/nvme*; do echo "$(basename $n) $(basename $(readlink -f $n/device)) '
            '$(cat $n/model)"; done; lsblk -o NAME,MODEL,MOUNTPOINTS; echo ---; '
            "timeout 60 dnf check-update -q 2>/dev/null | grep -c .",
            True,
        ),
        ("for f in ~/.config/*.conf; do wc -l $f; done", True),
        ("while read l; do echo $l; done < /dev/null", False),  # input redirection: still asks
        ("ls | while read l; do echo $l; done", True),
        ("if test -f x; then cat x; else echo no; fi", True),
        ("for f in *; do rm $f; done", False),
        ("for c in rm; do $c -rf x; done", False),
        ("if true; then rm x; fi", False),
        ("for f in $(rm x); do echo; done", False),
    ],
)
def test_loops_and_conditionals(cmd, expected):
    assert is_read_only(cmd) is expected

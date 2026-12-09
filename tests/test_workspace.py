import shutil
from pathlib import Path

import pytest

from claude_panel import config
from claude_panel.core import workspace
from claude_panel.core.workspace import (
    extra_dirs,
    link_skills,
    mac_remote_mounts,
    read_remote_mounts,
    remote_mounts,
    steam_library_dirs,
)
from conftest import program

VDF = """"libraryfolders"
{
\t"0"\t{ "path"\t"%s" }
\t"1"\t{ "path"\t"%s" }
\t"2"\t{ "path"\t"/no/existe" }
}"""


def test_steam_libraries(tmp_path):
    home = tmp_path / "home"
    games = tmp_path / "juegos"
    steam = home / ".local/share/Steam"
    (steam / "steamapps").mkdir(parents=True)
    games.mkdir()
    (steam / "steamapps/libraryfolders.vdf").write_text(VDF % (steam, games))
    assert steam_library_dirs(home) == [steam, games]
    assert extra_dirs(home) == [home, games]  # libraries inside home are already covered


def test_steam_on_a_mac(tmp_path):
    home = tmp_path / "home"
    games = tmp_path / "juegos"
    steam = home / "Library/Application Support/Steam"
    (steam / "steamapps").mkdir(parents=True)
    games.mkdir()
    (steam / "steamapps/libraryfolders.vdf").write_text(VDF % (steam, games))
    assert extra_dirs(home) == [home, games]


def test_no_steam(tmp_path):
    assert extra_dirs(tmp_path) == [tmp_path]


MARK = ".claude-panel-managed"
LINUX_SKILLS = {
    "organizar-documentos",
    "apps-y-documentos",
    "kde-plasma",
    "fedora-paquetes",
    "juegos",
    "protondb",
    "diagnostico",
}
MACOS_SKILLS = {"organizar-documentos", "apps-y-documentos", "macos-ajustes", "homebrew", "diagnostico"}


def make_skill(root, group, name):
    folder = root / group / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
    return folder


@pytest.fixture
def skills(tmp_path):
    root = tmp_path / "repo/skills"
    make_skill(root, "common", "organizar")
    make_skill(root, "linux", "kde")
    make_skill(root, "macos", "brew")
    return root


def links(session):
    return {p.name: p.resolve() for p in (session / ".claude/skills").iterdir() if p.is_symlink()}


@pytest.mark.parametrize(("platform", "own"), [("linux", "kde"), ("macos", "brew")])
def test_link_skills_common_plus_platform(tmp_path, skills, platform, own):
    session = tmp_path / "session"
    expected = {"organizar": skills / "common/organizar", own: skills / platform / own}
    for _ in range(2):  # idempotent
        assert link_skills(session, skills, platform) == sorted(expected)
        folder = session / ".claude/skills"
        assert folder.is_dir() and not folder.is_symlink()
        assert (folder / MARK).is_file()
        assert links(session) == expected


@pytest.mark.parametrize("old", ["link", "broken link", "file"])
def test_link_skills_migrates_the_old_layout(tmp_path, skills, old):
    session = tmp_path / "session"
    target = session / ".claude/skills"
    target.parent.mkdir(parents=True)
    if old == "file":
        target.write_text("x")
    else:
        target.symlink_to(skills if old == "link" else tmp_path / "gone", target_is_directory=True)
    assert link_skills(session, skills, "linux") == ["kde", "organizar"]
    assert target.is_dir() and not target.is_symlink()
    assert not (skills / MARK).exists()  # nothing written through the old link into the repo
    assert sorted(p.name for p in skills.iterdir()) == ["common", "linux", "macos"]


def test_link_skills_keeps_the_users_own_folder(tmp_path, skills):
    session = tmp_path / "session"
    own = make_skill(session / ".claude", "skills", "mia")
    assert link_skills(session, skills, "linux") is None
    assert [p.name for p in own.parent.iterdir()] == ["mia"]
    assert own.is_dir() and not own.is_symlink()


def test_link_skills_removes_stale_links_and_repoints(tmp_path, skills):
    session = tmp_path / "session"
    link_skills(session, skills, "linux")
    folder = session / ".claude/skills"
    (folder / "organizar").unlink()
    (folder / "organizar").symlink_to(tmp_path / "old-repo", target_is_directory=True)  # repo moved
    (folder / "extra").mkdir()  # something the user dropped in: not a link, not ours to delete
    shutil.rmtree(skills / "linux/kde")
    make_skill(skills, "linux", "juegos")
    assert link_skills(session, skills, "linux") == ["juegos", "organizar"]
    assert links(session) == {"juegos": skills / "linux/juegos", "organizar": skills / "common/organizar"}
    assert (folder / "extra").is_dir()


def test_platform_skill_wins_over_common(tmp_path, skills):
    make_skill(skills, "common", "diagnostico")
    mine = make_skill(skills, "macos", "diagnostico")
    link_skills(tmp_path / "s", skills, "macos")
    assert links(tmp_path / "s")["diagnostico"] == mine


@pytest.mark.parametrize(("platform", "names"), [("linux", LINUX_SKILLS), ("macos", MACOS_SKILLS)])
def test_repo_skills_per_platform(tmp_path, platform, names):
    assert set(link_skills(tmp_path, config.SKILLS_DIR, platform)) == names


def test_every_repo_skill_has_frontmatter():
    found = sorted(config.SKILLS_DIR.rglob("SKILL.md"))
    assert found
    for path in found:
        assert path.parent.parent.name in ("common", "linux", "macos"), path
        assert path.read_text().startswith(f"---\nname: {path.parent.name}\ndescription: "), path


def test_macos_skills_use_the_native_root_window():
    for path in (config.SKILLS_DIR / "macos").rglob("SKILL.md"):
        text = path.read_text()
        assert "pkexec" not in text and "gio trash" not in text, path


def test_session_options_link_the_platform_skills(tmp_path, monkeypatch):
    from claude_panel.core import bridge as bridge_mod

    monkeypatch.setattr(bridge_mod, "SESSION_DIR", tmp_path / "s")
    monkeypatch.setattr(bridge_mod, "PLATFORM", "macos")
    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_submit", lambda self, coro: coro.close())  # no CLI
    bridge = bridge_mod.ClaudeBridge("haiku", "low")
    try:
        bridge._options()
        assert set(links(tmp_path / "s")) == MACOS_SKILLS
    finally:
        bridge._loop.call_soon_threadsafe(bridge._loop.stop)


MOUNTS = """/dev/nvme0n1p3 / btrfs rw 0 0
portal /run/user/1000/doc fuse.portal rw 0 0
GoogleDrive: /home/diego/GoogleDrive fuse.rclone rw 0 0
srv:/x /mnt/Mis\\040Juegos nfs4 rw 0 0
"""


def test_remote_mounts():
    mounts = remote_mounts(MOUNTS)
    assert mounts == [Path("/home/diego/GoogleDrive"), Path("/mnt/Mis Juegos")]


MAC_MOUNTS = """/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)
devfs on /dev (devfs, local, nobrowse)
map auto_home on /System/Volumes/Data/home (autofs, automounted, nobrowse)
//ana@nas.local/Fotos on /Volumes/Mis Fotos (2) (smbfs, nodev, nosuid, mounted by ana)
nas:/export/music on /Volumes/music (nfs, nodev, nosuid)
//ana@old/Share on /Volumes/Share (afpfs, nodev, nosuid, mounted by ana)
https://dav.example.com/ on /Volumes/dav.example.com (webdav, nodev, noexec, nosuid)
sshfs@host:/ on /Users/ana/server (macfuse, nodev, nosuid, synchronous, mounted by ana)
drive on /Users/ana/drive (osxfuse, nodev)
/dev/disk4s1 on /Volumes/USB on the go (exfat, local, nodev)
"""
MAC_REMOTE = [
    "/Volumes/Mis Fotos (2)",
    "/Volumes/music",
    "/Volumes/Share",
    "/Volumes/dav.example.com",
    "/Users/ana/server",
    "/Users/ana/drive",
]


def test_mac_remote_mounts():
    assert mac_remote_mounts(MAC_MOUNTS) == [Path(p) for p in MAC_REMOTE]


def test_read_remote_mounts_on_a_mac(tmp_path, monkeypatch):
    text = tmp_path / "mounts.txt"
    text.write_text(MAC_MOUNTS)
    monkeypatch.setattr(workspace, "MAC_MOUNT", program(tmp_path / "mount", f'cat "{text}"'))
    home = tmp_path / "home"
    assert read_remote_mounts("macos", home) == [Path(p) for p in MAC_REMOTE]  # no cloud folders yet
    cloud = home / "Library/CloudStorage"
    for name in ("OneDrive-Personal", "Dropbox"):
        (cloud / name).mkdir(parents=True)
    (cloud / ".DS_Store").write_text("")
    (home / "Library/Mobile Documents").mkdir()
    found = read_remote_mounts("macos", home)
    assert found[len(MAC_REMOTE) :] == [
        cloud / "Dropbox",
        cloud / "OneDrive-Personal",
        home / "Library/Mobile Documents",
    ]
    monkeypatch.setattr(workspace, "MAC_MOUNT", "/no/such/mount")
    assert read_remote_mounts("macos", home)[0] == cloud / "Dropbox"


def test_read_remote_mounts_on_linux(tmp_path):
    mounts = tmp_path / "mounts"
    mounts.write_text(MOUNTS)
    (tmp_path / "Library/CloudStorage/x").mkdir(parents=True)  # only looked at on a Mac
    assert read_remote_mounts("linux", tmp_path, mounts) == remote_mounts(MOUNTS)
    assert read_remote_mounts("linux", tmp_path, tmp_path / "missing") == []

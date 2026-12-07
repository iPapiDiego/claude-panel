from claude_panel.core.workspace import extra_dirs, link_skills, steam_library_dirs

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


def test_no_steam(tmp_path):
    assert extra_dirs(tmp_path) == [tmp_path]


def test_link_skills(tmp_path):
    skills = tmp_path / "repo/skills"
    skills.mkdir(parents=True)
    session = tmp_path / "session"
    link_skills(session, skills)
    link = session / ".claude/skills"
    assert link.is_symlink() and link.resolve() == skills
    link_skills(session, skills)  # idempotent
    assert link.resolve() == skills


def test_link_keeps_real_folder(tmp_path):
    session = tmp_path / "session"
    own = session / ".claude/skills"
    own.mkdir(parents=True)
    link_skills(session, tmp_path / "repo")
    assert own.is_dir() and not own.is_symlink()


MOUNTS = """/dev/nvme0n1p3 / btrfs rw 0 0
portal /run/user/1000/doc fuse.portal rw 0 0
GoogleDrive: /home/diego/GoogleDrive fuse.rclone rw 0 0
srv:/x /mnt/Mis\\040Juegos nfs4 rw 0 0
"""


def test_remote_mounts():
    from pathlib import Path

    from claude_panel.core.workspace import remote_mounts

    mounts = remote_mounts(MOUNTS)
    assert mounts == [Path("/home/diego/GoogleDrive"), Path("/mnt/Mis Juegos")]

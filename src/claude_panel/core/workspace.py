"""Folders the assistant can work in, folders it must ignore, and the skills it loads."""

import re
from pathlib import Path

# Cloud and network filesystems: slow (each stat may hit the network). The assistant
# ignores them unless the user asks for them explicitly.
REMOTE_FS_TYPES = {
    "fuse.rclone",
    "fuse.sshfs",
    "sshfs",
    "nfs",
    "nfs4",
    "cifs",
    "smb3",
    "fuse.s3fs",
    "fuse.gvfsd-fuse",
    "fuse.onedriver",
}
MOUNTS_FILE = Path("/proc/self/mounts")


def remote_mounts(mounts_text: str) -> list[Path]:
    """Mount points of cloud/network filesystems, from /proc/self/mounts text."""
    found = []
    for line in mounts_text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] in REMOTE_FS_TYPES:
            target = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parts[1]))
            if target not in found:
                found.append(target)
    return found


def read_remote_mounts(mounts_file: Path = MOUNTS_FILE) -> list[Path]:
    try:
        return remote_mounts(mounts_file.read_text())
    except OSError:
        return []


def steam_library_dirs(home: Path) -> list[Path]:
    """Steam libraries listed in libraryfolders.vdf (games on other disks)."""
    dirs = []
    for vdf in (
        home / ".local/share/Steam/steamapps/libraryfolders.vdf",
        home / ".var/app/com.valvesoftware.Steam/data/Steam/steamapps/libraryfolders.vdf",
    ):
        try:
            text = vdf.read_text(errors="replace")
        except OSError:
            continue
        for raw in re.findall(r'"path"\s+"([^"]+)"', text):
            path = Path(raw.replace("\\\\", "\\"))
            if path.is_dir() and path not in dirs:
                dirs.append(path)
    return dirs


def extra_dirs(home: Path) -> list[Path]:
    """The whole home plus Steam libraries outside it (e.g. a games disk)."""
    dirs = [home]
    for path in steam_library_dirs(home):
        if not path.is_relative_to(home):
            dirs.append(path)
    return dirs


def link_skills(session_dir: Path, skills_dir: Path) -> None:
    """SESSION/.claude/skills -> repo templates/skills, so `git pull` updates them."""
    target = session_dir / ".claude" / "skills"
    if target.is_symlink() and target.resolve() == skills_dir.resolve():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():  # a real folder (user's own skills): leave it alone
        return
    target.symlink_to(skills_dir, target_is_directory=True)

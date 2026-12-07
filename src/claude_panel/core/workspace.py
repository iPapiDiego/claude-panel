"""Folders the assistant can work in, and the skills it loads."""

import re
from pathlib import Path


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

"""Small files written safely."""

import contextlib
import os
import tempfile
from pathlib import Path


def write_text_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` through a temporary file next to it and `os.replace`: a crash or a full disk
    never leaves half a file, and a reader sees the old content or the new one. Raises OSError; the caller decides.

    A symbolic link is followed: the content goes to its target (the temporary file in the target's folder), so the
    link stays a link, as with the dotfiles a user keeps in a repository.
    """
    path = Path(os.path.realpath(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise

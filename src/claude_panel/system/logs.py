"""The packaged app's log: opened from Finder, what it prints would be lost."""

import os
import sys
from pathlib import Path

MAX_BYTES = 1_000_000


def trim(log: Path, max_bytes: int = MAX_BYTES) -> None:
    """Once past `max_bytes`, keep the last half, from the start of a line. In place: launchd may
    have the file open."""
    try:
        if log.stat().st_size <= max_bytes:
            return
        with log.open("rb+") as file:
            file.seek(-(max_bytes // 2), os.SEEK_END)
            tail = file.read().split(b"\n", 1)[-1]
            file.seek(0)
            file.write(tail)
            file.truncate()
    except OSError:
        pass


def redirect_output(log: Path) -> None:
    """Append stdout and stderr to `log`, unless a terminal is reading them."""
    if os.isatty(1):
        return
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        trim(log)
        handle = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    except OSError:
        return  # the app works the same without a log
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.flush()
    os.dup2(handle, 1)  # also what the programs it starts print
    os.dup2(handle, 2)
    os.close(handle)
    # the packaged app may have no sys.stdout at all
    options = {"mode": "w", "buffering": 1, "closefd": False, "encoding": "utf-8", "errors": "replace"}
    sys.stdout = open(1, **options)  # noqa: SIM115 - they live as long as the process
    sys.stderr = open(2, **options)  # noqa: SIM115

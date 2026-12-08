#!/usr/bin/env python3
"""RAM real por aplicación en macOS (phys_footprint, la «Memoria» de Monitor de Actividad).

Uso: python3 memoria-por-app.py [N]   (N = cuántas apps mostrar, 15 por defecto)

Solo lee y no necesita root: ve los procesos del usuario. Sumar la columna RSS de `ps` no
sirve, porque cuenta las bibliotecas compartidas una vez por proceso y no ve la memoria
comprimida.
"""

from __future__ import annotations  # also runs on the python3 of the Command Line Tools (3.9)

import ctypes
import os
import re
import subprocess
import sys
from collections import namedtuple

Proc = namedtuple("Proc", "ppid path cmd footprint responsible")

PANEL = re.compile(r"-m\s+claude_panel\b|/bin/claude-panel(\s|$)")


class RusageInfo(ctypes.Structure):  # rusage_info_v0 in <sys/resource.h>
    _fields_ = [("ri_uuid", ctypes.c_uint8 * 16)] + [
        (name, ctypes.c_uint64)
        for name in (
            "ri_user_time",
            "ri_system_time",
            "ri_pkg_idle_wkups",
            "ri_interrupt_wkups",
            "ri_pageins",
            "ri_wired_size",
            "ri_resident_size",
            "ri_phys_footprint",
            "ri_proc_start_abstime",
            "ri_proc_exit_abstime",
        )
    ]


def libproc() -> ctypes.CDLL:
    return ctypes.CDLL("/usr/lib/libproc.dylib")


def footprint(pid: int) -> int | None:
    """Bytes; None if the process ended or belongs to another user."""
    info = RusageInfo()
    if libproc().proc_pid_rusage(pid, 0, ctypes.byref(info)) != 0:
        return None
    return info.ri_phys_footprint


def executable(pid: int) -> str:
    buffer = ctypes.create_string_buffer(4096)
    found = libproc().proc_pidpath(pid, buffer, len(buffer)) > 0
    return buffer.value.decode(errors="replace") if found else ""


def responsible(pid: int) -> int:
    """The app macOS runs this process for (how Activity Monitor groups); itself if unknown."""
    try:
        owner = ctypes.CDLL(None).responsibility_get_pid_responsible_for_pid(pid)
    except AttributeError:
        return pid
    return owner if owner > 0 else pid


def read_processes() -> dict[int, Proc]:
    listing = subprocess.run(
        ["/bin/ps", "-axww", "-o", "pid=,ppid=,uid=,command="],
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    ).stdout
    me = os.getuid()
    procs = {}
    for line in listing.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4 or int(parts[2]) != me:
            continue
        pid = int(parts[0])
        used = footprint(pid)
        if used is not None:
            procs[pid] = Proc(int(parts[1]), executable(pid), parts[3], used, responsible(pid))
    return procs


def is_panel(proc: Proc) -> bool:
    return os.path.basename(proc.path).lower().startswith("python") and bool(PANEL.search(proc.cmd))


def is_claude_cli(proc: Proc) -> bool:
    names = (os.path.basename(proc.path), os.path.basename(proc.cmd.split(" ")[0]))
    return "claude" in names or "/claude/versions/" in proc.path


def started_by_panel(pid: int, procs: dict[int, Proc]) -> bool:
    seen = set()
    while pid in procs and pid not in seen:
        if is_panel(procs[pid]):
            return True
        seen.add(pid)
        pid = procs[pid].ppid
    return False


def app_of(pid: int, procs: dict[int, Proc]) -> str:
    proc = procs[pid]
    if is_panel(proc) or (is_claude_cli(proc) and started_by_panel(proc.ppid, procs)):
        return "Panel de Claude"  # the window and its CLI
    if is_claude_cli(proc):
        return "Claude Code (terminal)"
    bundle = re.search(r"/([^/]+)\.app/", proc.path)  # the outermost: helpers count for their app
    if bundle:
        return bundle.group(1)
    owner = procs.get(proc.responsible)
    if ".xpc/" in proc.path and owner and ".xpc/" not in owner.path:  # e.g. the web pages of Safari or Mail
        return app_of(proc.responsible, procs)
    return os.path.basename(proc.path or proc.cmd.split(" ")[0])


def group(procs: dict[int, Proc]) -> dict[str, tuple[int, int]]:
    """App name -> (bytes, number of processes)."""
    totals = {}
    for pid, proc in procs.items():
        name = app_of(pid, procs)
        used, count = totals.get(name, (0, 0))
        totals[name] = (used + proc.footprint, count + 1)
    return totals


def size(used: int) -> str:
    return f"{used / 1073741824:.2f} GB" if used >= 1073741824 else f"{used / 1048576:.0f} MB"


def report(totals: dict[str, tuple[int, int]], top: int) -> str:
    lines = [f"{'Aplicación':32}{'RAM real':>12}{'Procesos':>10}"]
    for name, (used, count) in sorted(totals.items(), key=lambda item: item[1][0], reverse=True)[:top]:
        lines.append(f"{name[:31]:32}{size(used):>12}{count:>10}")
    lines += ["", f"Total de tus procesos: {size(sum(used for used, _ in totals.values()))}"]
    return "\n".join(lines)


def main() -> None:
    top = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    print(report(group(read_processes()), top))


if __name__ == "__main__":
    main()

"""macOS: the notes for Claude (SESSION/CLAUDE.md).

Written by the install script and by the packaged app on its first start.
"""

import subprocess
from collections.abc import Callable
from pathlib import Path


def write_session_notes(session: Path, template: Path, name: str, system: str) -> bool:
    """SESSION/CLAUDE.md from the template; one that already exists is the user's and stays."""
    notes = session / "CLAUDE.md"
    if notes.exists():
        return False
    # {SESSION} is the absolute session folder: with it the RAM script runs without asking.
    text = template.read_text().replace("{NAME}", name).replace("{SYSTEM}", system)
    session.mkdir(parents=True, exist_ok=True)
    notes.write_text(text.replace("{SESSION}", str(session)))
    return True


def _output(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def system_summary(output: Callable[..., str] = _output) -> str:
    cpu = output("sysctl", "-n", "machdep.cpu.brand_string").strip()
    memory = output("sysctl", "-n", "hw.memsize").strip()
    parts = [f"macOS {output('sw_vers', '-productVersion').strip()}", f"CPU {cpu}"]
    lines = output("system_profiler", "SPDisplaysDataType").splitlines()
    graphics = [line.split(":", 1)[1].strip() for line in lines if "Chipset Model:" in line]
    if graphics and graphics != [cpu]:  # on Apple silicon the GPU is the chip itself
        parts.append(f"GPU {'; '.join(graphics)}")
    if memory.isdigit():
        parts.append(f"RAM {round(int(memory) / 1024**3)} GB")
    return ", ".join(parts) + "."

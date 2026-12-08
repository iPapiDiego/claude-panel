"""What scripts/install-mac.sh writes: the session notes, the skills, the .app and the LaunchAgent.

Run with the venv's Python. Kept out of the shell so that paths never need escaping, and testable.
"""

import argparse
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path

BUNDLE_ID = "io.github.claudepanel"
APP_NAME = "Claude Panel"
EXECUTABLE = "claude-panel"
ICON_NAME = "AppIcon"


def ok(text: str) -> None:
    print(f"  \033[32m✓\033[0m {text}")  # as the shell script prints it


# ------------------------------------------------------------ notes for Claude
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


# ------------------------------------------------------------ the application bundle
def info_plist(version: str, icon: bool) -> dict:
    asks = "Claude lo usa solo para lo que le pidas en el chat."
    info = {
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleExecutable": EXECUTABLE,
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": version,
        "CFBundleShortVersionString": version,
        "LSUIElement": True,  # menu bar only, no Dock icon
        "NSHighResolutionCapable": True,
        "NSPrincipalClass": "NSApplication",
        # What the assistant does is asked by macOS in the name of this app.
        "NSAppleEventsUsageDescription": asks,
        "NSDesktopFolderUsageDescription": asks,
        "NSDocumentsFolderUsageDescription": asks,
        "NSDownloadsFolderUsageDescription": asks,
    }
    if icon:
        info["CFBundleIconFile"] = ICON_NAME
    return info


def launcher(venv_python: Path) -> str:
    """The bundle's executable.

    macOS only treats a process as this app (name, notifications, permissions) if the program
    it runs is a file inside the bundle: a copy of uv's Python (a link would be followed).
    __PYVENV_LAUNCHER__ makes that copy use the venv; Python removes the variable itself.
    """
    return f"""#!/bin/sh
# Written by scripts/install-mac.sh: run it again after moving the repository.
export __PYVENV_LAUNCHER__={shlex.quote(str(venv_python))}
exec "${{0%/*}}/python" -u -m claude_panel "$@"
"""


def make_icns(logo: Path, dest: Path) -> bool:
    """AppIcon.icns drawn from the SVG logo; False (no icon) if that is not possible."""
    if shutil.which("iconutil") is None or not logo.is_file():
        return False
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(logo))
    if not renderer.isValid():
        return False
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / f"{ICON_NAME}.iconset"
        iconset.mkdir()
        for side in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                image = QImage(side * scale, side * scale, QImage.Format_ARGB32)
                image.fill(Qt.transparent)
                painter = QPainter(image)
                renderer.render(painter)
                painter.end()
                image.save(str(iconset / f"icon_{side}x{side}{suffix}.png"))
        command = ["iconutil", "--convert", "icns", "--output", str(dest), str(iconset)]
        return subprocess.run(command, capture_output=True).returncode == 0


def _sign(app: Path) -> None:
    """Local ("ad hoc") signature, so macOS knows the program in the bundle as this app."""
    if shutil.which("codesign") is None:
        return
    program = app / "Contents" / "MacOS" / "python"
    for command in (["--identifier", BUNDLE_ID, program], [app]):
        done = subprocess.run(["codesign", "--force", "--sign", "-", *command], capture_output=True, text=True)
        if done.returncode:
            print(f"  ! No se pudo firmar la aplicación: {done.stderr.strip()}")
            return


def _is_ours(app: Path) -> bool:
    try:
        return plistlib.loads((app / "Contents" / "Info.plist").read_bytes())["CFBundleIdentifier"] == BUNDLE_ID
    except (OSError, KeyError, plistlib.InvalidFileException):
        return False


def write_bundle(app: Path, venv_python: Path, version: str, logo: Path) -> bool:
    """(Re)create the .app; returns whether it has an icon. Never replaces somebody else's."""
    if app.exists():
        if not _is_ours(app):
            sys.exit(f"  ✗ {app} ya existe y no es de claude-panel: no se toca.")
        shutil.rmtree(app)
    programs, resources = app / "Contents" / "MacOS", app / "Contents" / "Resources"
    programs.mkdir(parents=True)
    resources.mkdir()
    icon = make_icns(logo, resources / f"{ICON_NAME}.icns")
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info_plist(version, icon)))
    shutil.copy(venv_python.resolve(), programs / "python")
    (programs / EXECUTABLE).write_text(launcher(venv_python))
    (programs / EXECUTABLE).chmod(0o755)
    _sign(app)
    app.touch()  # so Finder re-reads the icon
    return icon


# ------------------------------------------------------------ start at login
def launch_agent(app: Path, log: Path) -> dict:
    return {
        "Label": BUNDLE_ID,
        "ProgramArguments": [str(app / "Contents" / "MacOS" / EXECUTABLE), "--hidden"],
        "RunAtLoad": True,  # no KeepAlive: «Salir» means quit
        "LimitLoadToSessionType": "Aqua",
        "ProcessType": "Interactive",
        "AssociatedBundleIdentifiers": [BUNDLE_ID],  # shown with the app's name in Login Items
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--agent", type=Path, help="LaunchAgent to write (omit: no start at login)")
    parser.add_argument("--log", type=Path)
    args = parser.parse_args(argv)

    from claude_panel.config import SKILLS_DIR, USER_NAME
    from claude_panel.core.workspace import link_skills

    print(f"== Notas para Claude ({args.session}/CLAUDE.md)")
    template = args.root / "templates" / "session-CLAUDE.macos.md"
    created = write_session_notes(args.session, template, USER_NAME, system_summary())
    ok("creadas" if created else "ya existían, no se tocan")

    print("== Habilidades (skills)")
    # Same function the app uses on every start: a skills folder of your own is never touched.
    linked = link_skills(args.session, SKILLS_DIR, "macos")
    ok("ya tienes tu propia carpeta de skills, no se toca" if linked is None else f"{len(linked)} skills enlazados")

    print(f"== Aplicación ({args.app})")
    version = tomllib.loads((args.root / "pyproject.toml").read_text())["project"]["version"]
    venv_python = args.root / "venv" / "bin" / "python"
    icon = write_bundle(args.app, venv_python, version, args.root / "assets" / "claude-panel-icon.svg")
    ok("creada" if icon else "creada (sin icono)")

    if args.agent:
        args.agent.parent.mkdir(parents=True, exist_ok=True)
        args.log.parent.mkdir(parents=True, exist_ok=True)
        args.agent.write_bytes(plistlib.dumps(launch_agent(args.app, args.log)))


if __name__ == "__main__":
    main()

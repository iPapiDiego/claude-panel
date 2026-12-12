"""What scripts/install/macos.sh writes: the session notes, the skills, the .app and the LaunchAgent.

Run with the venv's Python. Kept out of the shell so that paths never need escaping, and testable.
The notes and the LaunchAgent are the same as the packaged app writes (claude_panel.system), and
scripts/claude-panel.spec takes the Info.plist and the icon from here.
"""

import argparse
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from claude_panel.system.bundle import APP_NAME, BUNDLE_ID, EXECUTABLE, LEGACY_APP_NAME
from claude_panel.system.login_item import launch_agent
from claude_panel.system.session_notes import system_summary, write_session_notes

ICON_NAME = "AppIcon"
LSREGISTER = Path(
    "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
)


def ok(text: str) -> None:
    print(f"  \033[32m✓\033[0m {text}")  # as the shell script prints it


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
        "NSScreenCaptureUsageDescription": "Claude mira tu pantalla para ayudarte con lo que tienes delante: "
        "cuando lo apruebas o con el modo acompañar encendido. No graba de forma continua.",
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
# Written by scripts/install.sh: run it again after moving the repository.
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


def remove_legacy(app: Path, lsregister: Path = LSREGISTER) -> bool:
    """Delete the «Claude Panel.app» of an install made before the rename, next to the new `app`; True if it did.

    Only if its CFBundleIdentifier is ours: an app of somebody else with that name is never touched. A link to our
    app is unlinked, not followed. It never raises: this must not stop the installer, so a failure leaves the old app.
    LaunchServices is told to forget it, or Spotlight and Shortcuts keep offering «Claude Panel».
    """
    legacy = app.parent / f"{LEGACY_APP_NAME}.app"
    try:
        if legacy == app or not legacy.is_dir() or not _is_ours(legacy):
            return False
        if legacy.is_symlink():
            legacy.unlink()
        else:
            shutil.rmtree(legacy)
    except OSError:
        return False
    if lsregister.is_file():
        try:
            subprocess.run([str(lsregister), "-u", str(legacy)], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
    return True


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
    icon = write_bundle(args.app, venv_python, version, args.root / "assets" / "estrela-icon.svg")
    ok("creada" if icon else "creada (sin icono)")
    if remove_legacy(args.app):
        ok(f"quitada la app vieja «{LEGACY_APP_NAME}»")

    if args.agent:
        args.agent.parent.mkdir(parents=True, exist_ok=True)
        args.log.parent.mkdir(parents=True, exist_ok=True)
        args.agent.write_bytes(plistlib.dumps(launch_agent(args.app, args.log)))


if __name__ == "__main__":
    main()

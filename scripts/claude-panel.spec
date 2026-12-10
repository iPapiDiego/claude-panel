# PyInstaller spec of the macOS app. Run by scripts/build-dmg.sh, which also signs and tests it.
# The Info.plist and the icon are the ones of the install script (install/mac_setup.py).
import importlib.util
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))

loader = importlib.util.spec_from_file_location("mac_setup", ROOT / "scripts" / "install" / "mac_setup.py")
mac_setup = importlib.util.module_from_spec(loader)
loader.loader.exec_module(mac_setup)

VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
ICON = Path(workpath) / "AppIcon.icns"
ICON.parent.mkdir(parents=True, exist_ok=True)
if not mac_setup.make_icns(ROOT / "assets" / "claude-panel-icon.svg", ICON):
    sys.exit("No se pudo crear el icono.")

# Qt parts that no module of the app uses but PySide6's plugins would pull in, its translations,
# and the copy of the claude CLI inside the SDK (~400 MB; the app runs the installed one).
UNUSED = ("QtPdf", "QtQml", "QtQuick", "QtVirtualKeyboard", "qtvirtualkeyboard", "libqpdf", "QtWebEngine",
          "Qt3D", "QtMultimedia", "/translations/", "claude_agent_sdk/_bundled")


def used(entries):
    return [entry for entry in entries if not any(part in entry[0] for part in UNUSED)]


a = Analysis(
    [str(ROOT / "src" / "claude_panel" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    # keyring finds its backends (Keychain on macOS) through the entry points of its metadata;
    # certifi carries the CAs the key test uses on macOS (the bundled OpenSSL does not read the Keychain)
    datas=[
        (str(ROOT / "assets"), "assets"),
        (str(ROOT / "templates"), "templates"),
        *copy_metadata("keyring"),
        *collect_data_files("certifi"),
    ],
    # --self-test imports every module of the app; keyring loads its backends by name (system/secrets.py)
    hiddenimports=collect_submodules("claude_panel") + collect_submodules("keyring.backends"),
    excludes=["tkinter"],
)
a.binaries = used(a.binaries)
a.datas = used(a.datas)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name=mac_setup.EXECUTABLE,
    console=False,
    target_arch="arm64",
)
coll = COLLECT(exe, a.binaries, a.datas, name=mac_setup.EXECUTABLE)
app = BUNDLE(
    coll,
    name=f"{mac_setup.APP_NAME}.app",
    icon=str(ICON),
    bundle_identifier=mac_setup.BUNDLE_ID,
    version=VERSION,
    info_plist=mac_setup.info_plist(VERSION, icon=True),
)

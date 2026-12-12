"""The visible name is «Estrela»; the internal ids stay claude-panel; the old name only serves the transition."""

import re
import tomllib
from pathlib import Path

import pytest

from claude_panel import config
from claude_panel.core import about
from claude_panel.system import bundle

ROOT = config.ROOT
# Where «Claude Panel» may still appear, and why: the old name of the app (the transition), the name of the signing
# certificate (changing it would change the designated requirement and macOS would ask for the permissions again) and
# the notes of a release that was already published.
OLD_NAME = {
    "src/claude_panel/system/bundle.py",  # LEGACY_APP_NAME
    "src/claude_panel/system/updater.py",  # the .dmg of the old name
    "scripts/build-dmg.sh",  # the hidden link in the .dmg
    "scripts/install/macos.sh",  # LEGACY_APP
    "scripts/install/mac_setup.py",  # removes the old app
    "scripts/uninstall/macos.sh",
    "README.md",  # the note of the rename
    "CLAUDE.md",
    "docs/arquitectura.md",
    "docs/componentes.md",
    "docs/notas-version/1.0.0.md",  # already published
    "docs/notas-version/1.5.0.md",  # tells who comes from 1.0.0 that the app was renamed
    "docs/notas-version/1.5.1.md",  # the same, for who skips the 1.5.0
    "docs/revision-1.0-macos-rendimiento.md",  # its title
}
CERTIFICATE = "Claude Panel Self-Signed"


def tracked_text() -> list[Path]:
    files = [ROOT / "README.md", ROOT / "CLAUDE.md", ROOT / "pyproject.toml"]
    for folder, pattern in (
        ("src", "*.py"),
        ("scripts", "*"),
        ("templates", "*.md"),
        (".github", "*.yml"),
        ("docs", "*.md"),
    ):
        files += [p for p in (ROOT / folder).rglob(pattern) if p.is_file() and "__pycache__" not in p.parts]
    return files


def test_the_old_name_is_only_where_the_transition_needs_it():
    stray = []
    for path in tracked_text():
        relative = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if "Claude Panel" in line.replace(CERTIFICATE, "") and relative not in OLD_NAME:
                stray.append(f"{relative}:{number}: {line.strip()[:80]}")
    assert not stray, "\n".join(stray)


def test_the_names():
    assert (bundle.APP_NAME, bundle.LEGACY_APP_NAME, about.APP_NAME) == ("Estrela", "Claude Panel", "Estrela")
    # nothing internal changed: macOS, Linux and the data folders keep finding what they had
    assert (bundle.BUNDLE_ID, bundle.EXECUTABLE, config.APP_ID) == (
        "io.github.claudepanel",
        "claude-panel",
        "claude-panel",
    )


def test_the_package_keeps_its_name_and_says_what_estrela_means():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["name"] == "claude-panel"
    assert "Estrela" in project["description"] and "star" in project["description"]
    readme = (ROOT / "README.md").read_text()
    assert readme.startswith("# Estrela\n") and about.MEANING.removeprefix("Estrela ") in readme


def test_the_install_icon_is_estrela_and_the_old_one_is_gone():
    assert (ROOT / "assets" / "estrela-icon.svg").is_file()
    assert not (ROOT / "assets" / "claude-panel-icon.svg").exists()
    assert (ROOT / "assets" / "claude-chat.svg").is_file()  # the tray icon is not changed
    uses = [
        p.relative_to(ROOT).as_posix() for p in tracked_text() if "claude-panel-icon" in p.read_text(errors="replace")
    ]
    assert sorted(uses) == ["scripts/install/linux.sh", "scripts/uninstall/linux.sh"]  # only to remove the old copy


def test_the_scripts_use_the_new_icon_and_name():
    spec = (ROOT / "scripts" / "claude-panel.spec").read_text()
    assert 'assets" / "estrela-icon.svg"' in spec and "mac_setup.APP_NAME" in spec
    assert 'assets" / "estrela-icon.svg"' in (ROOT / "scripts" / "install" / "mac_setup.py").read_text()
    linux = (ROOT / "scripts" / "install" / "linux.sh").read_text()
    for expected in (
        "Name=Estrela",
        "Name=Cerrar Estrela",
        "Icon=$ICONS_DIR/estrela-icon.svg",
        'cp "$ROOT/assets/claude-chat.svg"',
    ):
        assert expected in linux
    assert 'DESKTOP="$APPS_DIR/claude-panel.desktop"' in linux  # the id of the shortcut Meta+C
    release = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    assert "build/dist/Estrela.app/Contents/MacOS/claude-panel" in release and '--title "Estrela ' in release
    assert "dist/claude-panel-*-arm64.dmg" in release  # the assets keep their name: installed versions look for it


def test_the_dmg_carries_a_hidden_link_for_the_old_updater():
    script = (ROOT / "scripts" / "build-dmg.sh").read_text()
    assert 'ditto "$APP" "$BUILD/dmg/Estrela.app"' in script
    assert 'ln -s Estrela.app "$BUILD/dmg/Claude Panel.app"' in script
    assert 'make_dmg "$BUILD/dmg" "$ROOT/dist/$DMG" "Estrela" "Claude Panel.app"' in script
    assert 'chflags -h hidden "$mount/$name"' in script  # hdiutil -srcfolder drops the flag: it is set on the volume
    assert 'DMG="claude-panel-$VERSION-arm64.dmg"' in script


@pytest.mark.parametrize("platform", ["linux", "macos"])
def test_the_autostart_texts_name_estrela(platform):
    from claude_panel.system import login_item

    if platform == "linux":
        entry = login_item.desktop_entry(ROOT)
        assert "Name=Estrela\n" in entry and "Comment=Abre Estrela oculto" in entry
    else:
        assert "Estrela.app" in login_item.unavailable_reason(None, "macos")
    assert not re.search("Claude Panel", entry if platform == "linux" else login_item.unavailable_reason(None, "macos"))

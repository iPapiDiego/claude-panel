"""La versión sale de pyproject.toml, sus notas existen y el Release las usa; y el hueco de Ajustes."""

import re
import tomllib

from claude_panel import config
from claude_panel.core import about
from claude_panel.core.version import read_version
from claude_panel.system import login_item
from claude_panel.ui.components.provider_section import ProviderSection

ROOT = config.ROOT


def pyproject_version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def test_the_version_is_1_5_0_and_has_one_source():
    assert pyproject_version() == "1.5.0"
    assert config.VERSION == read_version(ROOT, None) == "1.5.0"
    spec = (ROOT / "scripts" / "claude-panel.spec").read_text()
    assert 'tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]' in spec  # the .dmg takes it too
    for path in (ROOT / "src").rglob("*.py"):
        assert not re.search(r'["\']1\.5\.0["\']', path.read_text()), path  # no other copy of the number


def test_the_release_has_its_notes_in_spanish_and_short():
    notes = ROOT / "docs" / "notas-version" / f"{config.VERSION}.md"
    text = notes.read_text(encoding="utf-8")
    assert text.startswith(f"## Estrela {config.VERSION}: ")
    assert len(text.splitlines()) <= 20 and len(text) <= 1800  # short: it is what shows next to «Versión X disponible»
    for word in ("Claude Panel", "orbe", "Ajustes › Ventana", "1.0.0"):
        assert word in text
    assert "$" not in text  # no money: the app shows tokens, not prices


def test_the_release_workflow_puts_those_notes_first_and_keeps_the_generated_ones():
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert 'notes="docs/notas-version/${GITHUB_REF_NAME#v}.md"' in workflow
    assert "--notes-file" in workflow and "--generate-notes" in workflow


def test_the_release_notes_button_opens_the_release_page_of_the_version():
    assert about.release_notes_url(config.VERSION, True).endswith("/releases/tag/v1.5.0")


def test_every_launcher_and_the_mac_icon_come_from_the_same_svg():
    icon = ROOT / "assets" / "estrela-icon.svg"
    assert f"Icon={icon}" in login_item.desktop_entry(ROOT).splitlines()  # the autostart entry of Linux
    linux = (ROOT / "scripts" / "install" / "linux.sh").read_text()
    assert "Icon=$ICONS_DIR/estrela-icon.svg" in linux  # the launcher of the app, with the copy it makes of that file
    assert 'cp "$ROOT/assets/claude-chat.svg" "$ROOT/assets/estrela-icon.svg" "$ICONS_DIR/"' in linux
    for script in ("claude-panel.spec", "install/mac_setup.py"):  # make_icns of the .dmg and of the repo's .app
        assert 'assets" / "estrela-icon.svg"' in (ROOT / "scripts" / script).read_text()
    assert "make_icns(" in (ROOT / "scripts" / "claude-panel.spec").read_text()


def test_the_subscription_leaves_no_gap_under_its_text(qapp):
    section = ProviderSection("claude")
    section.show()
    for hidden in (section.key_field, section.stored, section.message, section.buttons_row):
        assert hidden.isHidden()  # nothing that takes room is left under «No hace falta ninguna key.»
    section.radios["deepseek"].click()  # a provider with a key: the field and its buttons are back
    assert section.key_field.isVisible() and section.buttons_row.isVisible() and section.save.isVisible()
    section.close()


def test_a_message_gives_its_room_back_when_it_is_cleared(qapp):
    section = ProviderSection("claude")
    section.show()
    section.show_message("La key funciona.", ok=True)
    assert section.message.isVisible()
    section.show_message("")
    assert not section.message.isVisible()
    section.close()

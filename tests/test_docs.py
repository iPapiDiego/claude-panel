"""What CLAUDE.md promises the agents that work on this repo."""

import re

from claude_panel import config
from claude_panel.core.tools import ACTION_TOOLS, MEMORY_TOOLS, PANEL_TOOLS, SKILL_TOOLS
from claude_panel.core.tools_server import TOOLS

NOTES = (config.ROOT / "CLAUDE.md").read_text(encoding="utf-8")


def section(title: str) -> str:
    return NOTES.split(f"\n## {title}", 1)[1].split("\n## ", 1)[0]


def test_the_architecture_names_every_module_that_uses_the_sdk():
    package = config.ROOT / "src" / "claude_panel"
    users = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if re.search(r"^\s*from claude_agent_sdk import", path.read_text(encoding="utf-8"), re.MULTILINE)
    }
    assert "core/tools_server.py" in users
    summary = section("Arquitectura")
    assert [user for user in sorted(users) if user.rsplit("/", 1)[1] not in summary] == []


def test_the_permission_rules_cover_the_panel_tools():
    rules = section("Reglas")
    assert "mcp__panel__" in rules
    for tool in PANEL_TOOLS + ACTION_TOOLS + SKILL_TOOLS + MEMORY_TOOLS:
        assert tool.rsplit("__", 1)[1] in rules


def test_the_permission_rules_say_what_the_actions_need():
    rules = " ".join(section("Reglas").split())
    assert "ACTION_TOOLS" in rules and "Auto y Bypass" in rules
    assert "ni el ojo" in rules  # the eye (companion mode) does not approve them


def test_the_permission_rules_say_that_the_memory_tool_only_reads():
    rules = " ".join(section("Reglas").split())
    assert "consultar_memoria" in rules and "solo lectura" in rules and "memoria apagada" in rules
    assert not set(MEMORY_TOOLS) & set(ACTION_TOOLS)


def test_the_permission_rules_say_that_creating_a_skill_always_asks():
    rules = " ".join(section("Reglas").split())
    assert "crear_skill" in rules and "siempre pregunta" in rules and "Bypass" in rules
    assert not set(SKILL_TOOLS) & set(ACTION_TOOLS)  # in ACTION_TOOLS it would run alone in Auto and Bypass


def test_the_server_gives_exactly_the_tools_the_rules_know():
    known = PANEL_TOOLS + ACTION_TOOLS + SKILL_TOOLS + MEMORY_TOOLS
    assert {tool.name for tool in TOOLS} == {name.rsplit("__", 1)[1] for name in known}


def test_the_permission_rules_say_that_the_session_configuration_is_protected():
    rules = " ".join(section("Reglas").split())
    assert "_protect_session" in rules and ".mcp.json" in rules and "deniega" in rules
    assert "Write|Edit|MultiEdit|NotebookEdit" in rules

"""The permission decision shared by every engine (core/permissions.py): what runs without a card."""

import subprocess
import sys

import pytest

from claude_panel import config
from claude_panel.core import permissions
from claude_panel.core.tools import (
    ACTIVE_CONTEXT,
    CONSULT_MEMORY,
    CREATE_SKILL,
    LOOK_AT_SCREEN,
    PRESS_KEYS,
    TYPE_TEXT,
    WHATSAPP_SEND,
)

MODES = [value for _label, value, _help in config.PERMISSION_MODES]
SWITCHES = (False, True)


# When each call runs without a card: (mode, auto_read_only, companion) -> bool
def never(mode, auto_read_only, companion):
    return False


def always(mode, auto_read_only, companion):
    return True


def with_auto_read_only(mode, auto_read_only, companion):
    return auto_read_only


def with_companion(mode, auto_read_only, companion):
    return companion


def in_auto_and_bypass(mode, auto_read_only, companion):
    return mode in ("auto", "bypassPermissions")


CASES = {
    "read-only command": ("Bash", {"command": "ls -la"}, with_auto_read_only),
    "writing command": ("Bash", {"command": "rm -rf x"}, never),
    "git": ("Bash", {"command": "git status"}, never),
    "command without text": ("Bash", {}, never),
    "monitor, even reading": ("Monitor", {"command": "ls -la"}, never),
    "edit": ("Edit", {"file_path": "/tmp/a.txt"}, never),
    "plan approval": ("ExitPlanMode", {"plan": "1. x"}, never),
    "active_context": (ACTIVE_CONTEXT, {}, with_auto_read_only),
    "consultar_memoria": (CONSULT_MEMORY, {"tema": "café"}, with_auto_read_only),
    "look_at_screen": (LOOK_AT_SCREEN, {}, with_companion),
    "type_text": (TYPE_TEXT, {"text": "hola"}, in_auto_and_bypass),
    "press_keys": (PRESS_KEYS, {"keys": "ctrl+s"}, in_auto_and_bypass),
    "whatsapp_send": (WHATSAPP_SEND, {"phone": "+51 999 999 999", "text": "hola"}, in_auto_and_bypass),
    "crear_skill": (CREATE_SKILL, {"nombre": "x", "descripcion": "y", "instrucciones": "z"}, always),
}


def test_the_table_covers_every_permission_mode():
    assert MODES == ["default", "plan", "acceptEdits", "auto", "bypassPermissions"]


@pytest.mark.parametrize("companion", SWITCHES)
@pytest.mark.parametrize("auto_read_only", SWITCHES)
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("case", CASES)
def test_what_runs_without_a_card(case, mode, auto_read_only, companion):
    tool_name, tool_input, runs_alone = CASES[case]
    decision = permissions.decide(tool_name, tool_input, mode=mode, auto_read_only=auto_read_only, companion=companion)
    assert decision.ask is not runs_alone(mode, auto_read_only, companion)


def ask(tool_name, tool_input):
    return permissions.decide(tool_name, tool_input, mode="default", auto_read_only=False, companion=False)


@pytest.mark.parametrize(
    ("tool_name", "tool_input", "title", "detail"),
    [
        ("Bash", {"command": "rm -rf x"}, "Estrela quiere usar Bash", "rm -rf x"),
        ("ExitPlanMode", {"plan": "1. x"}, "Plan listo: ¿lo apruebo y empiezo?", "1. x"),
        (ACTIVE_CONTEXT, {}, "Estrela quiere ver tu escritorio", "Ver qué app tienes delante"),
        (LOOK_AT_SCREEN, {}, "Estrela quiere ver tu escritorio", "Mirar tu pantalla (ventana activa)"),
    ],
)
def test_the_card_has_a_title_and_says_what_it_will_do(tool_name, tool_input, title, detail):
    assert ask(tool_name, tool_input) == permissions.Decision(ask=True, title=title, detail=detail)


def test_the_card_of_an_action_shows_the_whole_text():
    text = "a" * 2000
    decision = ask(TYPE_TEXT, {"text": text})
    assert decision.title == "Estrela quiere actuar en tus apps"
    assert text in decision.detail


def test_it_needs_neither_the_sdk_nor_widgets():
    # QtCore and QtDBus do come in, through core/tools.py -> system/desktop_actions.py
    code = (
        "import sys; import claude_panel.core.permissions; "
        "print([m for m in sys.modules if m in ('claude_agent_sdk', 'PySide6.QtWidgets', 'PySide6.QtGui')])"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"

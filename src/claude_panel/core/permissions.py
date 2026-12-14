"""Which tool calls run without a card: one decision for every engine (the rules are in CLAUDE.md, «Permisos»).

Pure logic: no SDK and no Qt. Each engine calls `decide` from its permission callback with the tool named as here
(the CLI's names), shows the card when `ask` is True and answers its SDK with its own result type. What depends on the
SDK stays in the engine: showing the card and waiting for the user, leaving plan mode when `ExitPlanMode` is allowed
(`decide` only says it asks) and the allow / deny objects (in Claude's case, `core/bridge.py`).
"""

from dataclasses import dataclass

from claude_panel.config import BYPASS_MODE
from claude_panel.core.readonly import is_read_only
from claude_panel.core.tools import (
    ACTION_TOOLS,
    ACTIVE_CONTEXT,
    LOOK_AT_SCREEN,
    MEMORY_TOOLS,
    SKILL_TOOLS,
    describe_tool,
    permission_title,
)
from claude_panel.system.bundle import APP_NAME


@dataclass(frozen=True)
class Decision:
    """`ask` False: the call runs without a card. True: show one with this `title` and `detail`."""

    ask: bool
    title: str = ""
    detail: str = ""


ALLOW = Decision(ask=False)


def decide(tool_name: str, tool_input: dict, *, mode: str, auto_read_only: bool, companion: bool) -> Decision:
    """`mode` is one of config.PERMISSION_MODES, `auto_read_only` the setting for calls that only read and
    `companion` the eye (companion mode)."""
    if auto_read_only and (
        tool_name == ACTIVE_CONTEXT
        or tool_name in MEMORY_TOOLS
        or (tool_name == "Bash" and is_read_only(tool_input.get("command", "")))
    ):
        return ALLOW  # only reads information (see core/readonly.py)
    if companion and tool_name == LOOK_AT_SCREEN:
        return ALLOW  # the user turned the companion mode on
    if tool_name in ACTION_TOOLS and mode in ("auto", BYPASS_MODE):
        return ALLOW  # the user chose not to be asked; the eye does not count
    if tool_name in SKILL_TOOLS:
        return ALLOW  # its handler asks (confirm), in every mode: no second card here
    # The title is ours: the CLI's own sentence (ctx.title) is in English
    return Decision(ask=True, title=permission_title(tool_name, APP_NAME), detail=describe_tool(tool_name, tool_input))

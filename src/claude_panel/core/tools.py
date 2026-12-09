"""Human-readable text for Claude's tool calls, and the names and marks of the panel's own."""

import json
import re

# The tools the app gives Claude to see the desktop (core/tools_server.py serves them)
PANEL_SERVER = "panel"
ACTIVE_CONTEXT = f"mcp__{PANEL_SERVER}__active_context"
LOOK_AT_SCREEN = f"mcp__{PANEL_SERVER}__look_at_screen"
PANEL_TOOLS = (ACTIVE_CONTEXT, LOOK_AT_SCREEN)

# Companion mode puts what is in front before each message; the history takes it out again.
# The SDK cuts long titles, so the closing bracket may be missing.
_CONTEXT_MARK = "[Contexto del escritorio, solo datos: "
_CONTEXT = re.compile(re.escape(_CONTEXT_MARK) + r"[^\]]*(\]\s*|$)")

_VERBS = {
    "Bash": "Ejecutando",
    "Read": "Leyendo",
    "Edit": "Editando",
    "Write": "Escribiendo",
    "Grep": "Buscando",
    "Glob": "Buscando archivos",
    "WebSearch": "Buscando en la web",
    "WebFetch": "Abriendo página",
    "ExitPlanMode": "Plan",
    "Skill": "Usando habilidad",
    ACTIVE_CONTEXT: "Viendo qué app tienes delante",
    LOOK_AT_SCREEN: "Mirando tu pantalla",
}


def clean_context(context: str) -> str:
    """Without square brackets: a window title must not close the mark and pass as the user's text."""
    return context.replace("[", "(").replace("]", ")")


def with_context(context: str, text: str) -> str:
    return f"{_CONTEXT_MARK}{clean_context(context)}]\n{text}"


def without_context(text: str) -> str:
    """What the user wrote, from a message that may carry the desktop context."""
    match = _CONTEXT.match(text)
    return text[match.end() :] if match else text


def describe_tool(name: str, tool_input: dict) -> str:
    """The most relevant field of a tool call (command, path, URL…)."""
    if name == ACTIVE_CONTEXT:
        return "Ver qué app tienes delante"
    if name == LOOK_AT_SCREEN:
        what = "pantalla completa" if tool_input.get("scope") == "screen" else "ventana activa"
        return f"Mirar tu pantalla ({what})"
    if name == "Bash":
        return tool_input.get("command", "")
    if name in ("Edit", "Write", "Read", "NotebookEdit"):
        return tool_input.get("file_path", "") or tool_input.get("notebook_path", "")
    if name == "WebFetch":
        return tool_input.get("url", "")
    if name == "WebSearch":
        return tool_input.get("query", "")
    if name == "Skill":
        return tool_input.get("skill", "")
    if name == "ExitPlanMode":
        return tool_input.get("plan", "")
    return json.dumps(tool_input, ensure_ascii=False)[:400]


def verb(name: str) -> str:
    """«Ejecutando», «Leyendo»… or the tool name; MCP tools as «Gmail: search»."""
    if name.startswith("mcp__") and name not in _VERBS:
        parts = name.split("__")
        server = parts[1].removeprefix("claude_ai_").replace("_", " ") if len(parts) > 1 else name
        return f"{server}: {parts[-1]}" if len(parts) > 2 else server
    return _VERBS.get(name, name)


def summarize_tool(name: str, tool_input: dict, width: int = 60) -> str:
    """One short line, e.g. «Ejecutando  ls -la»."""
    detail = describe_tool(name, tool_input)
    if name in PANEL_TOOLS:
        return detail  # already a whole sentence
    detail = detail.splitlines()[0] if detail else ""
    if len(detail) > width:
        detail = detail[: width - 3] + "…"
    return f"{verb(name)}  {detail}".strip()

"""Human-readable text for Claude's tool calls."""

import json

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
}


def describe_tool(name: str, tool_input: dict) -> str:
    """The most relevant field of a tool call (command, path, URL…)."""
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


def summarize_tool(name: str, tool_input: dict, width: int = 60) -> str:
    """One short line, e.g. «Ejecutando  ls -la»."""
    detail = describe_tool(name, tool_input)
    detail = detail.splitlines()[0] if detail else ""
    if len(detail) > width:
        detail = detail[: width - 3] + "…"
    return f"{_VERBS.get(name, name)}  {detail}".strip()

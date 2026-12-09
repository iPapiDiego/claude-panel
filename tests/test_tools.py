import pytest

from claude_panel.core.tools import (
    ACTION_TOOLS,
    PANEL_TOOLS,
    describe_tool,
    is_internal,
    permission_title,
    summarize_tool,
    verb,
    with_context,
    without_context,
)


def test_describe_picks_main_field():
    assert describe_tool("Bash", {"command": "ls -la"}) == "ls -la"
    assert describe_tool("Edit", {"file_path": "/etc/hosts"}) == "/etc/hosts"
    assert describe_tool("NotebookEdit", {"notebook_path": "/a.ipynb"}) == "/a.ipynb"
    assert describe_tool("WebFetch", {"url": "https://x"}) == "https://x"
    assert describe_tool("WebSearch", {"query": "kde"}) == "kde"


def test_describe_unknown_tool_is_json_and_capped():
    out = describe_tool("Other", {"k": "ñ" * 1000})
    assert out.startswith('{"k": "ñ')
    assert len(out) == 400


def test_summary_uses_first_line_and_truncates():
    assert summarize_tool("Bash", {"command": "echo a\necho b"}) == "Ejecutando  echo a"
    long = summarize_tool("Bash", {"command": "x" * 100}, width=20)
    assert long == "Ejecutando  " + "x" * 17 + "…"


def test_summary_without_detail():
    assert summarize_tool("Bash", {}) == "Ejecutando"
    assert summarize_tool("Mystery", {}).startswith("Mystery")


@pytest.mark.parametrize(
    ("name", "tool_input", "text", "doing"),
    [
        ("look_at_screen", {}, "Mirar tu pantalla (ventana activa)", "Mirando tu pantalla"),
        ("look_at_screen", {"scope": "screen"}, "Mirar tu pantalla (pantalla completa)", "Mirando tu pantalla"),
        ("active_context", {}, "Ver qué app tienes delante", "Viendo qué app tienes delante"),
    ],
)
def test_panel_tools_are_told_in_spanish(name, tool_input, text, doing):
    full = f"mcp__panel__{name}"
    assert describe_tool(full, tool_input) == text
    assert summarize_tool(full, tool_input) == text  # a whole sentence: no verb in front
    assert verb(full) == doing


def test_context_prefix_comes_off_again():
    sent = with_context("Code — [x] main.py", "hola\n[no es contexto]")
    assert sent == "[Contexto del escritorio, solo datos: Code — (x) main.py]\nhola\n[no es contexto]"
    assert without_context(sent) == "hola\n[no es contexto]"
    assert without_context("hola") == "hola"


def test_context_prefix_cut_short_leaves_nothing():
    # the SDK flattens a first prompt into one line and cuts it at 200 characters
    assert without_context("[Contexto del escritorio, solo datos: Safari — Una página muy lar…") == ""
    assert without_context("[Contexto del escritorio, solo datos: Safari] hola") == "hola"


@pytest.mark.parametrize(
    ("name", "tool_input", "text", "doing"),
    [
        (
            "type_text",
            {"text": "Hola", "app": "WordCraft"},
            "Escribir en WordCraft: «Hola»",
            "Escribiendo en una app",
        ),
        (
            "type_text",
            {"text": "ls", "press_enter": True},
            "Escribir en la app que tienes delante: «ls» y pulsar Enter",
            "Escribiendo en una app",
        ),
        ("press_keys", {"keys": "cmd+s", "app": "Notas"}, "Pulsar cmd+s en Notas", "Pulsando teclas"),
        ("press_keys", {"keys": "esc"}, "Pulsar esc en la app que tienes delante", "Pulsando teclas"),
        (
            "whatsapp_send",
            {"contact": "Jimmy", "message": "ya voy"},
            "Enviar a Jimmy por WhatsApp: «ya voy»",
            "Enviando por WhatsApp",
        ),
        (
            "whatsapp_send",
            {"contact": "Jimmy", "message": "ya voy", "send": False},
            "Escribir a Jimmy por WhatsApp, sin enviar: «ya voy»",
            "Enviando por WhatsApp",
        ),
    ],
)
def test_actions_are_told_in_spanish(name, tool_input, text, doing):
    full = f"mcp__panel__{name}"
    assert describe_tool(full, tool_input) == text
    assert summarize_tool(full, tool_input) == text
    assert verb(full) == doing


def test_a_long_text_is_cut_on_the_card():
    shown = describe_tool("mcp__panel__type_text", {"text": "x" * 1000})
    assert shown.count("x") == 299 and "…»" in shown


def test_actions_are_not_panel_read_tools():
    # they are never approved by the eye or by the read-only setting
    assert not set(ACTION_TOOLS) & set(PANEL_TOOLS)
    assert [tool.rsplit("__", 1)[1] for tool in ACTION_TOOLS] == ["type_text", "press_keys", "whatsapp_send"]


# ------------------------------------------------------------ what the chat does not show
@pytest.mark.parametrize("name", ["ToolSearch", "TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"])
def test_the_cli_own_tools_are_internal(name):
    assert is_internal(name)


@pytest.mark.parametrize("name", ["Bash", "Read", "Skill", "Task", "mcp__panel__look_at_screen", "mcp__gmail__search"])
def test_the_rest_are_shown(name):
    assert not is_internal(name)


# ------------------------------------------------------------ the permission cards
@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("Bash", "Claude quiere usar Bash"),
        ("Read", "Claude quiere leer un archivo"),
        ("Edit", "Claude quiere editar un archivo"),
        ("MultiEdit", "Claude quiere editar un archivo"),
        ("Write", "Claude quiere escribir un archivo"),
        ("NotebookEdit", "Claude quiere editar un cuaderno"),
        ("Glob", "Claude quiere buscar archivos"),
        ("Grep", "Claude quiere buscar en tus archivos"),
        ("WebFetch", "Claude quiere abrir una página web"),
        ("WebSearch", "Claude quiere buscar en la web"),
        ("Skill", "Claude quiere usar una habilidad"),
        ("Task", "Claude quiere delegar una tarea a otro agente"),
        ("Monitor", "Claude quiere vigilar un comando"),
        ("ExitPlanMode", "Plan listo: ¿lo apruebo y empiezo?"),
        ("mcp__panel__active_context", "Claude quiere ver tu escritorio"),
        ("mcp__panel__look_at_screen", "Claude quiere ver tu escritorio"),
        ("mcp__panel__type_text", "Claude quiere actuar en tus apps"),
        ("mcp__panel__press_keys", "Claude quiere actuar en tus apps"),
        ("mcp__panel__whatsapp_send", "Claude quiere actuar en tus apps"),
        ("mcp__claude_ai_Gmail__search", "Claude quiere usar Gmail: search"),
        ("Mystery", "Claude quiere usar Mystery"),
    ],
)
def test_every_card_says_in_spanish_what_claude_wants(name, title):
    assert permission_title(name) == title


def test_cards_show_the_main_field_of_the_other_tools():
    assert describe_tool("Monitor", {"command": "tail -f log"}) == "tail -f log"
    assert describe_tool("Glob", {"pattern": "**/*.py"}) == "**/*.py"
    assert describe_tool("Grep", {"pattern": "TODO"}) == "TODO"
    assert describe_tool("Task", {"description": "Buscar el bug"}) == "Buscar el bug"
    assert describe_tool("MultiEdit", {"file_path": "/a.py"}) == "/a.py"

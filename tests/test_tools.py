import pytest

from claude_panel.core.tools import describe_tool, summarize_tool, verb, with_context, without_context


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

from claude_panel.core.tools import describe_tool, summarize_tool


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

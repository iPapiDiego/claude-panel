from claude_panel.core.markdown import code_blocks


def test_extracts_all_blocks():
    md = "Hola\n```bash\nls\n```\ntexto\n```\necho hi\n```\n"
    assert code_blocks(md) == "ls\n\necho hi"


def test_no_blocks():
    assert code_blocks("sin código `inline`") == ""
    assert code_blocks("") == ""

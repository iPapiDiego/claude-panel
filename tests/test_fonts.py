from PySide6.QtGui import QFont

from claude_panel.theme import fonts


def test_scale_follows_system_size():
    assert fonts.scale_for(10) == 1.0
    assert fonts.scale_for(12) == 1.2
    assert fonts.scale_for(0) == 1.0  # unknown size
    assert fonts.scale_for(40) == 2.0  # clamped
    assert fonts.scale_for(4) == 0.7


def test_load_uses_system_family(qapp, monkeypatch):
    fonts.load()
    assert fonts.ui_family()
    monkeypatch.setattr(fonts, "_scale", 1.5)
    monkeypatch.setattr(fonts, "_ui", "Noto Sans")
    f = fonts.ui(10, QFont.Weight.DemiBold)
    assert f.family() == "Noto Sans"
    assert f.pointSizeF() == 15
    assert fonts.pt(9) == 13.5


def test_code_uses_system_mono(qapp, monkeypatch):
    from claude_panel.theme.palette import CODE_TEXT
    from claude_panel.ui.helpers import markdown_to_html

    monkeypatch.setattr(fonts, "_mono", "Hack")
    html = markdown_to_html("texto `x`\n\n```\nls\n```")
    assert html.count("font-family:'Hack'") == 2
    assert CODE_TEXT in html

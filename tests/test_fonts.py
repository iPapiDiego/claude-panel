from pathlib import Path

import pytest
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel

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


@pytest.mark.parametrize(
    ("families", "chosen"),
    [
        (["Arial", "Georgia", "Noto Serif"], "Noto Serif"),
        (["Noto Serif [GOOG]", "Georgia"], "Noto Serif"),  # Qt adds the foundry when a name repeats
        (["Noto Serif Myanmar", "Times New Roman", "Georgia", "New York"], "New York"),
        (["Times New Roman", "Georgia"], "Georgia"),
        (["Times New Roman"], "Times New Roman"),
        (["Arial", "Noto Serif Myanmar"], "serif"),
        ([], "serif"),
    ],
)
def test_serif_falls_back_to_one_that_exists(families, chosen):
    assert fonts.pick_serif(families) == chosen


def test_load_picks_the_serif_everywhere(qapp, monkeypatch):
    from claude_panel.theme.style import stylesheet
    from claude_panel.ui.views.welcome import Welcome

    monkeypatch.setattr(fonts, "_serif", "Noto Serif")
    monkeypatch.setattr(fonts.QFontDatabase, "families", staticmethod(lambda: ["Georgia"]))
    fonts.load()
    assert fonts.serif().family() == "Georgia"
    css = stylesheet(Path("x.svg"))
    assert "'Georgia'" in css and "Noto Serif" not in css
    welcome = Welcome()  # keep it alive while its labels are read
    assert any("'Georgia'" in label.styleSheet() for label in welcome.findChildren(QLabel))
    monkeypatch.setattr(fonts.QFontDatabase, "families", staticmethod(lambda: []))
    fonts.load()
    assert fonts.serif().styleHint() == QFont.StyleHint.Serif

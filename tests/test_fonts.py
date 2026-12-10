from pathlib import Path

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


def test_no_serif_is_left_in_the_code():
    for name in ("SERIF_CHOICES", "pick_serif", "serif_family", "serif"):
        assert not hasattr(fonts, name), name


def test_a_private_system_family_of_macos_is_not_used_by_name(qapp, monkeypatch):
    """macOS gives `.AppleSystemUIFont` as the system font: Qt paints it, but a QSS family with that name is not
    in the list of installed families and can fall back to another one. The generic family is what goes in QSS."""

    def private(kind):
        return QFont(".AppleSystemUIFont")

    monkeypatch.setattr(fonts.QFontDatabase, "systemFont", staticmethod(private))
    fonts.load()
    try:
        assert fonts.ui_family() == "sans-serif" and fonts.mono_family() == "monospace"
        assert fonts.ui().family() != ".AppleSystemUIFont"
        from pathlib import Path

        from claude_panel.theme.style import stylesheet

        css = stylesheet(Path("x.svg"))
        assert ".AppleSystemUIFont" not in css and "font-family: 'sans-serif'" in css
    finally:
        monkeypatch.undo()
        fonts.load()


def test_usable_family_keeps_a_real_family_and_replaces_the_private_ones():
    assert fonts.usable_family("Cantarell", "sans-serif") == "Cantarell"
    assert fonts.usable_family("Menlo", "monospace") == "Menlo"
    assert fonts.usable_family(".SF NS Text", "sans-serif") == "sans-serif"
    assert fonts.usable_family("", "monospace") == "monospace"
    assert fonts.usable_family("  Noto Sans  ", "sans-serif") == "Noto Sans"


def test_every_title_and_the_replies_use_the_system_font(qapp, monkeypatch):
    from claude_panel.theme.style import stylesheet
    from claude_panel.ui.components.about_dialog import AboutDialog
    from claude_panel.ui.components.messages import ClaudeText
    from claude_panel.ui.views.history_view import HistoryView
    from claude_panel.ui.views.settings_view import SettingsView
    from claude_panel.ui.views.welcome import Welcome

    monkeypatch.setattr(
        fonts.QFontDatabase,
        "systemFont",
        staticmethod(
            lambda kind: QFont("Cantarell") if kind == fonts.QFontDatabase.SystemFont.GeneralFont else QFont()
        ),
    )
    fonts.load()
    try:
        assert fonts.ui_family() == QFont("Cantarell").family()
        system = fonts.ui_family()
        css = stylesheet(Path("x.svg"))
        assert "serif'" not in css and "Serif" not in css and "Georgia" not in css
        for rule in ("QLabel#title", "QLabel#sectionTitle"):
            line = next(line for line in css.splitlines() if line.startswith(rule))
            assert "font-family" not in line and "font-weight: 600" in line  # the system one, set once for all
        assert f"* {{ font-family: '{system}'; }}" in css
        widgets = [Welcome(), SettingsView(), HistoryView(), AboutDialog("1.0.0")]
        styles = [w.styleSheet() for parent in widgets for w in (parent, *parent.findChildren(QLabel))]
        assert not any("serif" in style.lower() or "Noto Serif" in style for style in styles)
        assert any(f"font-family:'{system}'" in style and "font-weight:600" in style for style in styles)
        assert ClaudeText("hola").font().family() == system
    finally:
        monkeypatch.undo()
        fonts.load()

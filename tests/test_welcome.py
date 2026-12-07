from claude_panel.theme.palette import GREEN, RED, YELLOW, level_color
from claude_panel.ui.views.welcome import greeting


def test_greeting_by_hour():
    assert greeting(8) == "Buenos días"
    assert greeting(15) == "Buenas tardes"
    assert greeting(22) == "Buenas noches"


def test_level_color():
    assert (level_color(10), level_color(60), level_color(95)) == (GREEN, YELLOW, RED)


def test_elapsed_text():
    from claude_panel.ui.window import elapsed_text

    assert elapsed_text(42.7) == "42 s"
    assert elapsed_text(82) == "1 min 22 s"

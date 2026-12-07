from claude_panel.theme.palette import GREEN, RED, YELLOW, level_color
from claude_panel.ui.views.welcome import greeting


def test_greeting_by_hour():
    assert greeting(8) == "Buenos días"
    assert greeting(15) == "Buenas tardes"
    assert greeting(22) == "Buenas noches"


def test_level_color():
    assert (level_color(10), level_color(60), level_color(95)) == (GREEN, YELLOW, RED)

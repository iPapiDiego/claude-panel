from claude_panel.core import window_size as ws


def test_auto_starts_compact():
    assert ws.target_height("auto", chrome=200, content=150, available=1400) == ws.MIN_HEIGHT


def test_auto_grows_with_content():
    assert ws.target_height("auto", chrome=200, content=700, available=1400) == 900


def test_auto_never_exceeds_screen():
    assert ws.target_height("auto", chrome=200, content=5000, available=1400) == 1400 - ws.SCREEN_GAP


def test_full_uses_whole_height():
    assert ws.target_height("full", chrome=200, content=10, available=1400) == 1400 - ws.SCREEN_GAP


def test_small_screen_keeps_minimum():
    assert ws.target_height("auto", chrome=200, content=5000, available=500) == ws.MIN_HEIGHT


def test_unknown_width_falls_back():
    assert ws.card_width("nope") == ws.card_width(ws.DEFAULT_WIDTH)

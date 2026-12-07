from claude_panel.core import window_size as ws


def test_default_is_fixed():
    assert ws.DEFAULT_HEIGHT == "fixed"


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


def test_fixed_keeps_size_whatever_the_content():
    assert ws.target_height("fixed", chrome=200, content=5000, available=1400) == ws.MIN_HEIGHT


def test_fixed_uses_saved_height_within_screen():
    assert ws.target_height("fixed", chrome=200, content=10, available=1400, saved=900) == 900
    assert ws.target_height("fixed", chrome=200, content=10, available=1400, saved=5000) == 1400 - ws.SCREEN_GAP


def test_unknown_mode_is_fixed():
    assert ws.target_height("nope", chrome=200, content=5000, available=1400) == ws.MIN_HEIGHT


def test_custom_width_wins_over_preset():
    assert ws.card_width("compact", custom=900) == 900


def test_custom_width_never_below_minimum():
    assert ws.card_width("wide", custom=10) == ws.MIN_WIDTH


def test_no_custom_width_uses_preset():
    assert ws.card_width("wide", custom=None) == 640


def test_minimum_width_is_the_compact_preset():
    assert ws.card_width("compact") == ws.MIN_WIDTH


def test_position_from_kwin():
    assert ws.parse_position("120,48") == (120, 48)
    assert ws.parse_position("-1920.0, 30.5") == (-1920, 30)  # left monitor, fractional scaling


def test_bad_position_is_ignored():
    for text in ("", "12", "a,b", "1,2,3", None):
        assert ws.parse_position(text) is None

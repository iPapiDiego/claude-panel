import pytest
from PySide6.QtCore import Qt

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


# Usable area of each screen (x, y, width, height): the menu bar is already left out.
MAIN = (0, 30, 1440, 870)
RIGHT = (1440, 0, 1920, 1080)
LEFT = (-1920, 0, 1920, 1080)
SIZE = (444, 624)
TOP_RIGHT = (1440 - 444, 30 + ws.EDGE_GAP)


def test_opens_at_the_top_right_under_the_menu_bar():
    assert ws.place(None, SIZE, [MAIN], 0) == TOP_RIGHT
    assert ws.place(None, SIZE, [MAIN, RIGHT], 1) == (3360 - 444, ws.EDGE_GAP)  # the screen with the pointer
    assert ws.place(None, SIZE, [MAIN, LEFT], 1) == (-444, ws.EDGE_GAP)


def test_goes_back_where_the_user_left_it():
    assert ws.place((100, 200), SIZE, [MAIN, RIGHT], 1) == (100, 200)
    assert ws.place((-1900, 50), SIZE, [MAIN, LEFT], 0) == (-1900, 50)


def test_a_saved_position_is_kept_inside_its_screen():
    assert ws.place((1200, 500), SIZE, [MAIN], 0) == (1440 - 444, 900 - 624)
    assert ws.place((-100, 31), SIZE, [MAIN], 0) == (0, 31)


@pytest.mark.parametrize("saved", [(2000, 100), (100, 2000), (100, -500), (1400, 100)])
def test_a_saved_position_off_every_screen_goes_to_the_top_right(saved):
    assert ws.place(saved, SIZE, [MAIN], 0) == TOP_RIGHT


def test_a_window_taller_than_the_screen_starts_at_its_top():
    assert ws.place((10, 40), (444, 2000), [MAIN], 0) == (10, 30)
    assert ws.place(None, (2000, 600), [MAIN], 0) == (0, 30 + ws.EDGE_GAP)


# ------------------------------------------------------------ stretching by hand (macOS)
START, SMALLEST = (100, 100, 500, 700), (444, 460)


@pytest.mark.parametrize(
    ("edges", "delta", "expected"),
    [
        (Qt.RightEdge, (40, 99), (100, 100, 540, 700)),
        (Qt.LeftEdge, (-40, 99), (60, 100, 540, 700)),
        (Qt.BottomEdge, (99, 50), (100, 100, 500, 750)),
        (Qt.TopEdge, (99, -50), (100, 50, 500, 750)),
        (Qt.LeftEdge | Qt.TopEdge, (10, 20), (110, 120, 490, 680)),
        (Qt.RightEdge | Qt.BottomEdge, (-10, -20), (100, 100, 490, 680)),
        # the minimum size: the opposite edge does not move
        (Qt.RightEdge, (-900, 0), (100, 100, 444, 700)),
        (Qt.LeftEdge, (900, 0), (156, 100, 444, 700)),
        (Qt.TopEdge, (0, 900), (100, 340, 500, 460)),
        (Qt.BottomEdge, (0, -900), (100, 100, 500, 460)),
        # never above the menu bar: the header, which moves the window, would be unreachable
        (Qt.TopEdge, (0, -900), (100, 30, 500, 770)),
    ],
)
def test_drag_resize(edges, delta, expected):
    assert ws.drag_resize(START, delta, edges, SMALLEST, top=30) == expected

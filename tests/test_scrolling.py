from claude_panel.core import scrolling as sc


def test_one_notch_down():
    assert sc.wheel_target(500, -120, 0, 2000) == 500 + sc.STEP_PX


def test_notches_accumulate_from_target():
    first = sc.wheel_target(0, -120, 0, 2000)
    assert sc.wheel_target(first, -120, 0, 2000) == 2 * sc.STEP_PX


def test_clamped_to_range():
    assert sc.wheel_target(10, 120 * 5, 0, 2000) == 0
    assert sc.wheel_target(1990, -120 * 5, 0, 2000) == 2000


def test_high_resolution_wheel_scrolls_a_fraction():
    assert sc.wheel_target(500, -60, 0, 2000) == 500 + sc.STEP_PX // 2


def test_at_bottom():
    assert sc.at_bottom(1980, 2000)
    assert not sc.at_bottom(1500, 2000)

"""Smooth scrolling math (pure logic, no widgets)."""

NOTCH = 120  # angleDelta of one mouse-wheel notch
STEP_PX = 110  # pixels scrolled per notch
DURATION_MS = 260
STICK_MARGIN_PX = 40  # this close to the bottom counts as "at the bottom"


def wheel_target(base: int, angle_delta: int, low: int, high: int, step: int = STEP_PX) -> int:
    """Where a wheel turn should end up. `base` is the current target if an animation is running,
    so fast consecutive notches add up instead of restarting from the current position."""
    target = base - round(angle_delta / NOTCH * step)
    return max(low, min(high, target))


def at_bottom(value: int, maximum: int, margin: int = STICK_MARGIN_PX) -> bool:
    return value >= maximum - margin

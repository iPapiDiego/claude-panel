"""Animation math (pure logic, no widgets): typing reveal and the shimmer of the activity text."""

import math

TYPE_TICK_MS = 30  # one typing step: the chars shown are those of the steps the time owes (see ClaudeReply.advance)
CATCH_UP_TICKS = 6  # reveal what has arrived in ~6 frames (~180 ms): smooth but never far behind
MIN_CHARS_PER_TICK = 2
CARET_BLINK_TICKS = 17  # ~500 ms at TYPE_TICK_MS

SHIMMER_TICK_S = 0.06  # seconds the glow takes to move one character
SHIMMER_WIDTH = 6  # characters lit by the moving glow


def reveal_step(pending: int) -> int:
    """How many characters to show in this typing frame."""
    if pending <= 0:
        return 0
    return min(pending, max(MIN_CHARS_PER_TICK, math.ceil(pending / CATCH_UP_TICKS)))


def shimmer_weights(length: int, frame: int, width: int = SHIMMER_WIDTH) -> list[float]:
    """Glow per character (0..1) for a band sweeping left to right, then a short pause."""
    if length <= 0:
        return []
    cycle = length + width * 3  # the band leaves the text and waits a moment off-screen
    center = frame % cycle - width
    return [max(0.0, 1 - abs(i - center) / width) for i in range(length)]

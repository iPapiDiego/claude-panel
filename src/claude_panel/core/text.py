"""Display helpers for long unbroken text (paths, commands) in narrow word-wrapped labels."""

import re

ZWSP = "​"  # zero-width space: an invisible point where the line may break
_BREAK_AFTER = re.compile(r"([/,;=.|_\-:&])")


def soft_breaks(text: str) -> str:
    """Let a label wrap long paths and commands instead of growing wider than the chat."""
    return _BREAK_AFTER.sub(r"\1" + ZWSP, text)


def strip_soft_breaks(text: str) -> str:
    """Undo `soft_breaks`, for the clipboard."""
    return text.replace(ZWSP, "")

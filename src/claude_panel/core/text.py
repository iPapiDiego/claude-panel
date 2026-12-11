"""Display helpers for long unbroken text (paths, commands) in narrow word-wrapped labels."""

import re

ZWSP = "​"  # zero-width space: an invisible point where the line may break
_BREAK_AFTER = re.compile(r"([/,;=.|_\-:&])")
RUN = 40  # a run of this many characters with no space or break point is cut anyway (base64, a long word)
_LONG_RUN = re.compile(rf"[^\s{ZWSP}]{{{RUN}}}(?=[^\s{ZWSP}])")


def soft_breaks(text: str) -> str:
    """Let a label wrap long paths and commands instead of growing wider than the chat.

    A QLabel breaks only at spaces: one unbroken run would stretch the label (and a scroll area around it).
    """
    return _LONG_RUN.sub(lambda m: m.group() + ZWSP, _BREAK_AFTER.sub(r"\1" + ZWSP, text))


def strip_soft_breaks(text: str) -> str:
    """Undo `soft_breaks`, for the clipboard."""
    return text.replace(ZWSP, "")

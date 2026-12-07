"""Plain-text helpers for Markdown answers."""

import re

_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.S)


def code_blocks(md: str) -> str:
    """All fenced code blocks joined by a blank line ("" if none)."""
    return "\n\n".join(block.strip("\n") for block in _FENCE.findall(md or ""))

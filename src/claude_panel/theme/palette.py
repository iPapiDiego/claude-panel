"""Colors and sizes (dark theme in the style of the Claude app)."""

BG = "#262624"  # window card
FIELD = "#30302e"  # composer box, menus
BORDER = "#41403c"
USER_BUBBLE = "#141413"
TEXT = "#f5f4ee"
MUTED = "#a3a199"
ACCENT = "#d97757"  # Claude orange
GREEN = "#30d158"
YELLOW = "#ffd60a"
RED = "#ff453a"
BLUE = "#7aa2f7"
ERROR_TEXT = "#ff9f8f"
CODE_BG = "#1a1a18"
CODE_TEXT = "#e8c9b0"

SHADOW = 12  # transparent margin around the card (shadow + resize grip)
RADIUS = 14


def level_color(percent: float) -> str:
    """Green < 50 %, yellow < 80 %, red otherwise."""
    return GREEN if percent < 50 else (YELLOW if percent < 80 else RED)


MODE_COLORS = {"plan": BLUE, "acceptEdits": YELLOW, "auto": YELLOW, "bypassPermissions": RED}


def mode_color(mode: str) -> str:
    """Color of a permission mode; the safe default ("ask") is muted."""
    return MODE_COLORS.get(mode, MUTED)

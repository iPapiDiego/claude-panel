"""Colors and sizes (dark theme in the style of the Claude app).

The accent is not a constant: each provider has its own (`Provider.accent`, the only place) and the window switches it
with `set_provider_theme`. Read it with `accent()` WHEN YOU USE IT, never at import time, so a switch reaches it.
"""

from claude_panel.core import providers

BG = "#262624"  # window card
FIELD = "#30302e"  # composer box, menus
BORDER = "#41403c"
USER_BUBBLE = "#141413"
TEXT = "#f5f4ee"
MUTED = "#a3a199"
GREEN = "#30d158"
YELLOW = "#ffd60a"
RED = "#ff453a"
BLUE = "#7aa2f7"
ERROR_TEXT = "#ff9f8f"
CODE_BG = "#1a1a18"
CODE_TEXT = "#e8c9b0"
SEPARATOR = "#33322f"  # the hairline between the header and the pages
USAGE_TRACK = "#3d3c38"  # the empty part of a usage bar
ATTACHMENT = "#55544e"  # the button that takes an image out of the draft
ATTACHMENT_DANGER = "#b3402e"  # and its hover: that click deletes something

SHADOW = 12  # transparent margin around the card (shadow + resize grip)
RADIUS = 14


_accent = providers.CLAUDE.accent
DARK_ON_ACCENT = "#1d0f09"  # text over the accent when white would not read
LIGHT_ON_ACCENT = "#ffffff"
DISABLED = "#66655f"  # what is turned off (text, icons): clearly dimmer than MUTED


def set_provider_theme(provider_id: str | None) -> None:
    """Use the accent of this provider (the default provider's if the id is unknown)."""
    global _accent
    _accent = providers.get(provider_id).accent


def accent() -> str:
    return _accent


def _luminance(color: str) -> float:
    channels = [int(color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    """WCAG contrast ratio of two #rrggbb colors (1 to 21)."""
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def mix(color: str, other: str, amount: float) -> str:
    """`color` moved `amount` (0 to 1) towards `other`."""
    a, b = color.lstrip("#"), other.lstrip("#")
    parts = [round(int(a[i : i + 2], 16) * (1 - amount) + int(b[i : i + 2], 16) * amount) for i in (0, 2, 4)]
    return "#" + "".join(f"{part:02x}" for part in parts)


def _best_on(color: str) -> str:
    return max((DARK_ON_ACCENT, LIGHT_ON_ACCENT), key=lambda over: contrast(over, color))


def accent_fill() -> str:
    """The accent as the background of a button: the accent itself, or a touch darker if nothing (dark or white) reads
    on it at 4.5:1. Icons and marks use `accent()` as it is."""
    fill = _accent
    for _ in range(20):
        if contrast(_best_on(fill), fill) >= 4.5:
            break
        fill = mix(fill, "#000000", 0.03)
    return fill


def on_accent() -> str:
    """What to draw over `accent_fill()` (button text, the arrow of «enviar»): dark or white, whichever reads better."""
    return _best_on(accent_fill())


def accent_hover() -> str:
    """A slightly different fill for hover that keeps the text readable: lighter with dark text, darker with white."""
    toward = LIGHT_ON_ACCENT if on_accent() == DARK_ON_ACCENT else "#000000"
    return mix(accent_fill(), toward, 0.14)


def accent_off() -> str:
    """The accent of a button that cannot be pressed: mostly the card's own colour."""
    return mix(_accent, BG, 0.72)


def level_color(percent: float) -> str:
    """Green < 50 %, yellow < 80 %, red otherwise."""
    return GREEN if percent < 50 else (YELLOW if percent < 80 else RED)


MODE_COLORS = {"plan": BLUE, "acceptEdits": YELLOW, "auto": YELLOW, "bypassPermissions": RED}


def mode_color(mode: str) -> str:
    """Color of a permission mode; the safe default ("ask") is muted."""
    return MODE_COLORS.get(mode, MUTED)

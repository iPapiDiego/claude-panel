"""Window size: width presets and the height that fits the conversation (pure logic)."""

# Card width in logical pixels (the transparent shadow margin is added on top).
WIDTHS = {
    "compact": ("Compacto", 420),
    "medium": ("Mediano", 520),
    "wide": ("Amplio", 640),
}
HEIGHTS = {
    "fixed": "Fijo (hace scroll; si la estiras, recuerda el tamaño)",
    "auto": "Automático (crece con la conversación)",
    "full": "Todo el alto de la pantalla",
}
DEFAULT_WIDTH = "compact"
DEFAULT_HEIGHT = "fixed"
MIN_WIDTH = WIDTHS["compact"][1]  # narrower than this the composer and the cards break
MIN_HEIGHT = 600  # compact card height when the chat is short
SCREEN_GAP = 50  # room left for the top panel and the margin below


def card_width(key: str, custom: int | None = None) -> int:
    """Card width: the one the user stretched it to by hand, else the preset."""
    if custom:
        return max(MIN_WIDTH, int(custom))
    return WIDTHS.get(key, WIDTHS[DEFAULT_WIDTH])[1]


def target_height(mode: str, chrome: int, content: int, available: int, saved: int = MIN_HEIGHT) -> int:
    """Card height for `mode`.

    chrome: height of everything that is not the page (header, meters, composer…).
    content: height the current page would like (messages, settings…).
    available: usable screen height.
    saved: height the user left the window at by hand (used by "fixed").
    """
    tallest = max(MIN_HEIGHT, available - SCREEN_GAP)
    if mode == "full":
        return tallest
    if mode == "auto":
        return max(MIN_HEIGHT, min(chrome + content, tallest))
    return max(MIN_HEIGHT, min(saved, tallest))


def parse_position(text: str | None) -> tuple[int, int] | None:
    """ "x,y" from the KWin script (where the user left the window) -> (x, y), or None."""
    parts = (text or "").split(",")
    if len(parts) != 2:
        return None
    try:
        return int(float(parts[0])), int(float(parts[1]))
    except ValueError:
        return None

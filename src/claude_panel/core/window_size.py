"""Window size: width presets and the height that fits the conversation (pure logic)."""

# Card width in logical pixels (the transparent shadow margin is added on top).
WIDTHS = {
    "compact": ("Compacto", 420),
    "medium": ("Mediano", 520),
    "wide": ("Amplio", 640),
}
HEIGHTS = {
    "auto": "Automático (crece con la conversación)",
    "full": "Todo el alto de la pantalla",
}
DEFAULT_WIDTH = "compact"
DEFAULT_HEIGHT = "auto"
MIN_HEIGHT = 600  # compact card height when the chat is short
SCREEN_GAP = 50  # room left for the top panel and the margin below


def card_width(key: str) -> int:
    return WIDTHS.get(key, WIDTHS[DEFAULT_WIDTH])[1]


def target_height(mode: str, chrome: int, content: int, available: int) -> int:
    """Card height for `mode`.

    chrome: height of everything that is not the page (header, meters, composer…).
    content: height the current page would like (messages, settings…).
    available: usable screen height.
    """
    tallest = max(MIN_HEIGHT, available - SCREEN_GAP)
    if mode == "full":
        return tallest
    return max(MIN_HEIGHT, min(chrome + content, tallest))

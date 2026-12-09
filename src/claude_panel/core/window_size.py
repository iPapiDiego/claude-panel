"""Window size: width presets and the height that fits the conversation (pure logic)."""

from PySide6.QtCore import Qt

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
SMALLEST_HEIGHT = 436  # the shortest the user can stretch the card by hand (fixed mode)
SCREEN_GAP = 50  # room left for the top panel and the margin below
EDGE_GAP = 4  # below the menu bar (the card also has its transparent shadow around)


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
    return max(SMALLEST_HEIGHT, min(saved, tallest))


def place(
    saved: tuple[int, int] | None, size: tuple[int, int], screens: list[tuple[int, int, int, int]], current: int
) -> tuple[int, int]:
    """Where to open the window on macOS (on Linux KWin does it, see scripts/toggle.sh).

    screens: usable area (x, y, width, height) of each one; current: the screen with the pointer.
    The saved spot wins while its header is still on a screen; else the top-right of `current`.
    """
    width, height = size
    if saved:
        for sx, sy, sw, sh in screens:
            if sx <= saved[0] + width // 2 < sx + sw and sy <= saved[1] + 10 < sy + sh:
                return max(sx, min(saved[0], sx + sw - width)), max(sy, min(saved[1], sy + sh - height))
    sx, sy, sw, _ = screens[current]
    return max(sx, sx + sw - width), sy + EDGE_GAP


def drag_resize(
    start: tuple[int, int, int, int],
    delta: tuple[int, int],
    edges: Qt.Edge,
    smallest: tuple[int, int],
    top: int,
) -> tuple[int, int, int, int]:
    """(x, y, width, height) while the user drags `edges` by `delta` (macOS: Qt cannot ask the system).

    The opposite edge stays put, and the top never goes above `top` (the menu bar would hide the header).
    """
    x, y, width, height = start
    dx, dy = delta
    if edges & Qt.RightEdge:
        width = max(smallest[0], width + dx)
    elif edges & Qt.LeftEdge:
        new_width = max(smallest[0], width - dx)
        x, width = x + width - new_width, new_width
    if edges & Qt.BottomEdge:
        height = max(smallest[1], height + dy)
    elif edges & Qt.TopEdge:
        new_height = max(smallest[1], min(height - dy, y + height - top))
        y, height = y + height - new_height, new_height
    return x, y, width, height


def parse_position(text: str | None) -> tuple[int, int] | None:
    """ "x,y" (what the KWin script sends, or the saved preference) -> (x, y), or None."""
    parts = (text or "").split(",")
    if len(parts) != 2:
        return None
    try:
        return int(float(parts[0])), int(float(parts[1]))
    except ValueError:
        return None

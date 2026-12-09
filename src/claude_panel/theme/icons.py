"""Lucide-style line icons drawn from inline SVG (24x24 viewBox)."""

from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from claude_panel.theme.palette import MUTED, TEXT

# {c} = color, for shapes that are filled.
PATHS = {
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    "settings": '<path d="M20 7h-9"/><path d="M14 17H5"/><circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "window": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
    "back": '<path d="m15 18-6-6 6-6"/>',
    "history": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "close": '<path d="M18 6 6 18M6 6l12 12"/>',
    "camera": '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z"/>'
    '<circle cx="12" cy="13" r="3"/>',
    "copy": '<rect x="9" y="9" width="13" height="13" rx="2"/>'
    '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "code": '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "send": '<path d="m5 12 7-7 7 7M12 19V5"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="{c}"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "book": '<path d="M12 7v14"/>'
    '<path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13'
    'a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
    "sparkles": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/>'
    '<path d="M19 3v4M17 5h4"/><path d="M5 17v4M3 19h4"/>',
    "memory": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/>'
    '<path d="M3 12a9 3 0 0 0 18 0"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/>'
    '<path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
    "tool": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 '
    '6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9z"/>',
    "eye": '<path d="M2 12.3a1 1 0 0 1 0-.6 10.7 10.7 0 0 1 20 0 1 1 0 0 1 0 .6 10.7 10.7 0 0 1-20 0z"/>'
    '<circle cx="12" cy="12" r="3"/>',
    "warning": '<path d="M12 9v4M12 17h.01"/>'
    '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
}


def svg_markup(name: str, color: str, stroke: float = 2) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">'
        f"{PATHS[name].format(c=color)}</svg>"
    )


def icon(name: str, color: str = MUTED, size: int = 18, stroke: float = 2) -> QIcon:
    renderer = QSvgRenderer(QByteArray(svg_markup(name, color, stroke).encode()))
    ratio = 2  # always render at 2x: crisp on HiDPI
    px = QPixmap(size * ratio, size * ratio)
    px.fill(Qt.transparent)
    painter = QPainter(px)
    renderer.render(painter)
    painter.end()
    px.setDevicePixelRatio(ratio)
    return QIcon(px)


def hover_icon(name: str, normal: str = MUTED, hover: str = TEXT, size: int = 18) -> QIcon:
    """Icon that lights up on hover (QIcon.Active mode)."""
    out = QIcon()
    for mode, color in ((QIcon.Normal, normal), (QIcon.Active, hover), (QIcon.Disabled, "#555")):
        out.addPixmap(icon(name, color, size).pixmap(QSize(size, size), 2.0), mode)
    return out


def template_icon(svg: Path, size: int = 18) -> QIcon:
    """The shape of an SVG in black, marked as a template: macOS tints it to match the menu bar."""
    ratio = 2
    px = QPixmap(size * ratio, size * ratio)
    px.fill(Qt.transparent)
    painter = QPainter(px)
    QSvgRenderer(str(svg)).render(painter)
    painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
    painter.fillRect(px.rect(), Qt.black)
    painter.end()
    px.setDevicePixelRatio(ratio)
    out = QIcon(px)
    out.setIsMask(True)
    return out


def write_file_assets(directory: Path) -> dict[str, Path]:
    """Icons the stylesheet needs as files (QSS `image: url(...)`)."""
    directory.mkdir(parents=True, exist_ok=True)
    chevron = directory / "chevron.svg"
    chevron.write_text(svg_markup("chevron", MUTED, 2.2))
    return {"chevron": chevron}

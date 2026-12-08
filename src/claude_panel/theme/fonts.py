"""Fonts that follow the system (Plasma) settings.

Family and base size come from System Settings > Fonts. Sizes in the code are
written for a 10 pt base and scale proportionally, so a user who picks 12 pt in
Plasma gets everything 20 % larger. Call `load()` once after QApplication exists.
"""

from PySide6.QtGui import QFont, QFontDatabase

# Claude-style headings and replies (design choice, not system): the first one installed.
SERIF_CHOICES = ("Noto Serif", "New York", "Georgia", "Times New Roman")
BASE_PT = 10.0

_ui = "sans-serif"
_mono = "monospace"
_serif = SERIF_CHOICES[0]
_scale = 1.0


def load() -> None:
    """Read the system general and fixed-width fonts and pick the serif."""
    global _ui, _mono, _serif, _scale
    general = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
    fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    _ui = general.family() or _ui
    _mono = fixed.family() or _mono
    _serif = pick_serif(QFontDatabase.families())
    _scale = scale_for(general.pointSizeF())


def pick_serif(families: list[str]) -> str:
    """The first of SERIF_CHOICES that is installed, else the generic "serif"."""
    installed = {name.split(" [")[0] for name in families}  # "Noto Serif [GOOG]"
    return next((name for name in SERIF_CHOICES if name in installed), "serif")


def scale_for(system_pt: float) -> float:
    """Scale factor for a system base size; unknown sizes keep 1.0, extremes are clamped."""
    if system_pt <= 0:
        return 1.0
    return min(max(system_pt / BASE_PT, 0.7), 2.0)


def pt(size: float) -> float:
    """A size written for the 10 pt base, scaled to the system base."""
    return round(size * _scale, 1)


def ui_family() -> str:
    return _ui


def mono_family() -> str:
    return _mono


def serif_family() -> str:
    return _serif


def _font(family: str, size: float, weight: QFont.Weight) -> QFont:
    font = QFont(family)
    font.setPointSizeF(pt(size))
    font.setWeight(weight)
    return font


def ui(size: float = BASE_PT, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    return _font(_ui, size, weight)


def mono(size: float = 9) -> QFont:
    return _font(_mono, size, QFont.Weight.Normal)


def serif(size: float = BASE_PT) -> QFont:
    font = _font(_serif, size, QFont.Weight.Normal)
    font.setStyleHint(QFont.StyleHint.Serif)  # for the generic "serif"
    return font

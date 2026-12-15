"""Application-wide Qt stylesheet. Widgets pick rules by objectName."""

from pathlib import Path

from claude_panel.theme import palette
from claude_panel.theme.fonts import pt, ui_family
from claude_panel.theme.palette import BG, BORDER, DISABLED, FIELD, MUTED, RADIUS, TEXT


def stylesheet(chevron: Path) -> str:
    accent, hover, off, on = palette.accent_fill(), palette.accent_hover(), palette.accent_off(), palette.on_accent()
    selected = "#45443f"  # the highlighted item of an open combo
    return f"""
* {{ font-family: '{ui_family()}'; }}
QFrame#card {{ background: {BG}; border: 1px solid #3b3a36; border-radius: {RADIUS}px; }}
QDialog#about, QDialog#bypass, QDialog#memoryEdit, QDialog#limits {{ background: {BG}; }}
QDialog#bypass QCheckBox {{ color: {TEXT}; }}
QDialog#memoryEdit QLineEdit {{ background: {FIELD}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 6px 8px; selection-background-color: #5a4636; }}
QFrame#section QLineEdit {{ background: {FIELD}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 6px 8px; selection-background-color: #5a4636; }}
QFrame#header {{ background: transparent; border: none; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: #4a4944; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    height: 0; background: none; }}
QLabel {{ color: {TEXT}; background: transparent; }}
QLabel#title {{ font-size: {pt(12)}pt; font-weight: 600; }}
QLabel#status {{ color: #a3a199; font-size: {pt(9)}pt; }}
QToolButton#icon {{ background: transparent; border: none; border-radius: 8px; padding: 5px; }}
QToolButton#icon:hover, QToolButton#icon:checked {{ background: #393935; }}
QToolButton#close {{ background: transparent; border: none; border-radius: 8px; padding: 5px; }}
QToolButton#close:hover {{ background: #b3402e; }}
QComboBox {{ background: transparent; color: #a3a199; border: none; border-radius: 8px;
    padding: 4px 22px 4px 8px; font-size: {pt(9)}pt; min-height: 18px; }}
QComboBox:hover {{ background: #3a3a37; color: {TEXT}; }}
QComboBox:disabled {{ color: #66655f; }}
QComboBox::drop-down {{ border: none; width: 18px; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url({chevron.as_posix()}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{ background: {FIELD}; color: {TEXT}; border: 1px solid {BORDER};
    selection-background-color: {selected}; outline: none; padding: 4px; }}
/* Where the combo opens as a menu (macOS, Fusion) its delegate ignores the view's selection-background-color */
QComboBox::item:selected {{ background: {selected}; }}
QComboBox#setting {{ border: 1px solid {BORDER}; color: {TEXT}; }}
QFrame#composer {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: 18px; }}
QTextEdit#input {{ background: transparent; border: none; color: {TEXT}; font-size: {pt(10.5)}pt;
    selection-background-color: #5a4636; }}
QToolButton#send {{ background: {accent}; border: none; border-radius: 9px; }}
QToolButton#send:hover {{ background: {hover}; }}
QToolButton#send[stop="true"] {{ background: #5b5a55; }}
QToolButton#send:disabled {{ background: {off}; }}
QToolButton#attach {{ background: transparent; border: 1px solid {BORDER}; border-radius: 9px; padding: 4px; }}
QToolButton#attach:hover {{ background: #3a3a37; }}
QToolButton#attach::menu-indicator {{ image: none; width: 0; }}
QToolButton#mini {{ background: transparent; border: none; border-radius: 6px; padding: 3px; }}
QToolButton#mini:hover {{ background: #393935; }}
QToolButton#minitool {{ background: transparent; border: none; border-radius: 5px; padding: 1px; }}
QToolButton#minitool:hover {{ background: #393935; }}
QFrame#permission {{ background: #2e2a26; border: 1px solid #5c4436; border-radius: 14px; }}
QPushButton#allow {{ background: {accent}; color: {on}; border: none; border-radius: 9px;
    padding: 6px 16px; font-weight: 700; }}
QPushButton#allow:hover {{ background: {hover}; }}
QPushButton#deny {{ background: #3a3a37; color: {TEXT}; border: none; border-radius: 9px;
    padding: 6px 16px; font-weight: 600; }}
QPushButton#deny:hover {{ background: #47463f; }}
QFrame#section {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#section QRadioButton {{ color: {TEXT}; }}
QFrame#section QRadioButton:disabled {{ color: {MUTED}; }}
QLabel#sectionTitle {{ font-size: {pt(12)}pt; font-weight: 600; }}
QLabel#muted {{ color: #a3a199; font-size: {pt(9)}pt; }}
QPushButton#secondary {{ background: #3a3a37; color: {TEXT}; border: none; border-radius: 9px;
    padding: 6px 14px; font-weight: 600; }}
QPushButton#secondary:hover {{ background: #47463f; }}
QPushButton#danger {{ background: transparent; color: #ff9f8f; border: 1px solid #5c4436; border-radius: 9px;
    padding: 6px 14px; font-weight: 600; }}
QPushButton#danger:hover {{ background: #3b2a26; }}
QPushButton:disabled {{ color: #66655f; }}
QDialog#bypass QPushButton#danger:disabled {{ color: #66655f; border-color: {BORDER}; }}
QListWidget {{ background: transparent; border: none; color: {TEXT}; outline: none; padding: 6px 10px; }}
QListWidget::item {{ padding: 10px 12px; border-radius: 10px; margin: 1px 0; }}
QListWidget::item:hover {{ background: {FIELD}; }}
QListWidget::item:selected {{ background: #3a3a37; color: {TEXT}; }}
QMenu {{ background: {FIELD}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 10px; padding: 5px; }}
QMenu::item {{ padding: 6px 14px 6px 8px; border-radius: 6px; }}
QMenu::item:selected {{ background: #3f3e3a; }}
QMenu::item:disabled {{ color: {DISABLED}; }}
QMenu::icon {{ padding-left: 6px; }}
QToolTip {{ background: {FIELD}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px 6px; }}
"""


def install(app, chevron: Path) -> None:
    """Set the stylesheet of the app."""
    app.setStyleSheet(stylesheet(chevron))

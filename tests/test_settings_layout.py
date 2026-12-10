"""Ajustes at 420 px (the narrowest card) with the system font at 10 and 12 pt: nothing cut, nothing outside."""

from pathlib import Path

import pytest
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QWidget

from claude_panel import config
from claude_panel.core import window_size
from claude_panel.theme import fonts, style
from claude_panel.ui.components.elided_combo import ElidedCombo
from test_memory_window import make_window  # noqa: F401 - the fixture

INTER = Path.home() / ".local" / "share" / "fonts" / "Inter"


def settle():
    for _ in range(6):
        QApplication.processEvents()


@pytest.fixture(params=[1.0, 1.2], ids=["10pt", "12pt"])
def scaled(request, qapp, monkeypatch):
    """The app with Inter (if installed) at 10 or 12 pt, the stylesheet applied again as the app does."""
    family = fonts.ui_family()
    if INTER.is_dir():
        for path in INTER.glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(path))
        family = "Inter Variable"
    monkeypatch.setattr(fonts, "_ui", family)
    monkeypatch.setattr(fonts, "_scale", request.param)
    font = QFont(family)
    font.setPointSizeF(10 * request.param)
    old_font, old_sheet = qapp.font(), qapp.styleSheet()
    qapp.setFont(font)
    qapp.setStyleSheet(style.stylesheet(Path("x.svg")))
    yield request.param
    qapp.setFont(old_font)
    qapp.setStyleSheet(old_sheet)


@pytest.fixture(params=["linux", "macos"])
def win(request, make_window, scaled, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "PLATFORM", request.param)  # the rows of «Ver y actuar» differ
    win = make_window()
    win.resize(window_size.MIN_WIDTH, 700)
    win.show()
    win.header.settings.setChecked(True)
    settle()
    return win


@pytest.fixture
def settings(win):
    return win.settings


def shown(settings, kind):
    body = settings._scroll.widget()
    return [w for w in body.findChildren(kind) if w.isVisibleTo(body)]


def test_the_page_fits_the_card_without_a_horizontal_cut(settings):
    scroll = settings._scroll
    body = scroll.widget()
    assert body.minimumSizeHint().width() <= scroll.viewport().width(), "something is wider than the card"
    for widget in body.findChildren(QWidget):
        if widget.isVisibleTo(body):
            right = widget.mapTo(body, widget.rect().topRight()).x()
            assert right <= scroll.viewport().width(), (widget.__class__.__name__, widget.objectName())


def test_the_size_combos_fill_the_row_and_show_their_text_whole_or_elided_with_the_full_text_as_tooltip(settings):
    for combo in (settings.width_combo, settings.height_combo):
        assert isinstance(combo, ElidedCombo)
        row = combo.parentWidget().width()
        label_room = row - 2 * 14 - combo.mapTo(combo.parentWidget(), combo.rect().topLeft()).x()
        assert combo.width() >= 0.95 * label_room  # as wide as the room it has: no longer the small size hint
        for index in range(combo.count()):
            combo.setCurrentIndex(index)
            settle()
            text = combo.currentText()
            if combo.is_elided():
                assert combo.toolTip() == text  # cut text keeps its full text
            else:
                assert combo.toolTip() == "" and combo.fontMetrics().horizontalAdvance(text) <= combo._text_room()
    settings.width_combo.setCurrentIndex(0)
    settle()
    assert settings.width_combo.currentText() == "Compacto (420 px)" and not settings.width_combo.is_elided()


def test_every_item_of_the_open_list_is_whole(settings):
    combo = settings.height_combo
    combo.showPopup()
    settle()
    try:
        view = combo.view()
        widest = max(combo.fontMetrics().horizontalAdvance(combo.itemText(i)) for i in range(combo.count()))
        assert view.width() >= widest  # the list is as wide as its longest text, even if the combo is narrower
    finally:
        combo.hidePopup()


def test_no_label_or_checkbox_is_cut(settings):
    for widget in shown(settings, QCheckBox):
        assert widget.minimumSizeHint().width() <= settings._scroll.viewport().width() - 2 * 14 - 10, widget.text()
    for label in shown(settings, QLabel):
        if label.wordWrap() or not label.text():
            continue
        assert label.width() >= label.fontMetrics().horizontalAdvance(label.text()) - 2, label.text()


def test_the_composer_and_the_provider_list_are_not_cut_or_overlapped(win):
    composer = win.composer
    win.header.settings.setChecked(False)
    settle()
    room = composer.width()
    assert composer.minimumSizeHint().width() <= room, "the composer is wider than the card"
    combos = [composer.model, composer.effort]
    for combo in combos:
        assert combo.width() >= combo.fontMetrics().horizontalAdvance(combo.currentText()), combo.currentText()
    # the model, the effort and the mode do not overlap each other
    placed = sorted((c.mapTo(composer, c.rect().topLeft()).x(), c.width()) for c in combos)
    for (x, width), (next_x, _w) in zip(placed, placed[1:], strict=False):
        assert x + width <= next_x


def test_the_claude_access_combo_of_the_provider_list_shows_its_items_whole(win):
    win.header.settings.setChecked(True)
    settle()
    access = win.provider_section.access
    assert isinstance(access, ElidedCombo)
    for index in range(access.count()):
        access.setCurrentIndex(index)
        settle()
        assert not access.is_elided(), access.currentText()  # «Suscripción» and «API key», whole, also at 12 pt


def test_the_model_and_the_effort_show_whole_in_the_composer(win):
    win.header.settings.setChecked(False)
    settle()
    for combo in (win.composer.model, win.composer.effort):
        assert not combo.is_elided(), combo.currentText()  # the row has room for both at 420 px, also at 12 pt

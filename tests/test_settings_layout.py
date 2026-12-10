"""Ajustes at 420 px (the narrowest card) with the system font at 10 and 12 pt: nothing cut, nothing outside."""

from pathlib import Path

import pytest
from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QWidget

from claude_panel import config
from claude_panel.core import window_size
from claude_panel.theme import fonts, style
from claude_panel.ui.components.elided_combo import ElidedCombo
from conftest import wait_for
from test_memory_window import make_window  # noqa: F401 - the fixture

INTER = Path.home() / ".local" / "share" / "fonts" / "Inter"


def settle():
    for _ in range(6):
        QApplication.processEvents()


WIDE = ("DejaVu Sans", "Verdana", "Droid Sans", "Noto Sans", "Open Sans", "Inter Variable", "Cantarell")
SAMPLE = "Esfuerzo medio · Suscripción · Aprobar solos los comandos"


def widest_family() -> str:
    """The widest of the usual families that this machine has: Ubuntu's CI has DejaVu Sans (wide), Fedora has others.

    The test must not depend on which one is installed: with whatever is the widest here, plus a scale that stands
    for a wider one (`WIDEST`), the page has to fit.
    """
    for path in INTER.glob("*.ttf") if INTER.is_dir() else ():
        QFontDatabase.addApplicationFont(str(path))
    installed = set(QFontDatabase.families())
    found = [name for name in WIDE if name in installed] or [fonts.ui_family()]

    def width(name: str) -> int:
        font = QFont(name)
        font.setPointSizeF(10)
        return QFontMetrics(font).horizontalAdvance(SAMPLE)

    return max(found, key=width)


@pytest.fixture(params=[1.0, 1.2, 1.45], ids=["10pt", "12pt", "12pt-on-a-wider-font"])
def scaled(request, qapp, monkeypatch):
    """The app with the widest usual font here at 10 pt, at 12 pt, and at 12 pt on a font ~20 % wider than that
    (DejaVu Sans is ~10 % wider than Inter: 1.2 x 1.2 = 1.45 covers it with room), the stylesheet applied again."""
    family = widest_family()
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


def test_the_model_always_shows_whole_and_the_effort_gives_way_first(win, scaled):
    win.header.settings.setChecked(False)
    settle()
    composer = win.composer
    assert not composer.model.is_elided(), (
        composer.model.currentText()
    )  # «Opus 5.5»: at 420 px, at 12 pt, on a wide font
    if composer.effort.is_elided():  # only the effort is cut, and its full text is one hover away
        assert scaled > 1.0 and composer.effort.currentText() in composer.effort.toolTip()
    else:
        assert composer.effort.currentText() not in composer.effort.toolTip()
    assert composer.minimumSizeHint().width() <= composer.width()


def test_a_provider_with_its_key_saved_shows_its_three_buttons_inside_the_card(win, scaled, keychain):  # noqa: F811
    keychain.put("deepseek", "sk-test-0123456789")  # a key saved: the keychain answers it asked in a thread
    win.header.settings.setChecked(True)
    section = win.provider_section
    section.radios["deepseek"].click()
    section.key_field.setText(
        "sk-test-0123456789"
    )  # and one typed: «Borrar key», «Usar este proveedor», «Guardar y probar»
    assert wait_for(lambda: section.delete.isVisibleTo(section) and section.use.isVisibleTo(section))
    settle()
    buttons = [section.delete, section.use, section.save]
    assert all(button.isVisibleTo(section) for button in buttons)
    rects = [button.geometry() for button in buttons]
    row = section.buttons_row.rect()
    for rect in rects:
        assert row.contains(rect), "a button leaves its row"  # none is cut at the card's edge
    for i, first in enumerate(rects):
        for second in rects[i + 1 :]:
            assert not first.adjusted(-4, -4, 4, 4).intersects(second), (first, second)
    scroll = win.settings._scroll
    assert scroll.widget().minimumSizeHint().width() <= scroll.viewport().width()


def test_the_claude_selector_is_under_its_radio_and_does_not_move_when_another_is_picked(win):
    win.header.settings.setChecked(True)
    section = win.provider_section
    settle()
    radio, access = section.radios["claude"], section.access
    assert access.mapTo(section, access.rect().topLeft()).y() > radio.mapTo(section, radio.rect().bottomLeft()).y() - 2
    assert access.x() >= radio.x() + 16  # indented to the level of the text of the radio
    before = access.mapTo(section, access.rect().topLeft())
    section.radios["deepseek"].click()
    settle()
    assert access.mapTo(section, access.rect().topLeft()) == before  # nothing above it changed size

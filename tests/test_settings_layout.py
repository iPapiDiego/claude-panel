"""Ajustes and the composer at 420 px with DejaVu Sans at 10 pt, at 12 pt and at 12 pt × 1.45 (a wider font).

DejaVu Sans comes from tests/fonts (the one Ubuntu's CI had; the widest usual family), so every machine measures
the same: the old test picked whichever font was installed and passed on Fedora and failed on Ubuntu. When
something does not fit, the assertion lists the widgets that do not, with their text and their section.
"""

from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QAbstractButton, QApplication, QCheckBox, QLabel, QWidget

from claude_panel import config
from claude_panel.core import providers, window_size
from claude_panel.core.account import AccountStatus
from claude_panel.core.memory import Fact
from claude_panel.core.skills import Skill
from claude_panel.theme import fonts, style
from claude_panel.ui.components.elided_combo import ElidedCombo
from claude_panel.ui.components.limitations_dialog import LimitationsDialog
from claude_panel.ui.components.permission_card import PermissionCard
from claude_panel.ui.views.chat_view import ChatView
from conftest import wait_for
from test_memory_window import make_window  # noqa: F401 - the fixture

FAKE_KEY = "sk-test-0123456789"  # a fake: the keychain of the tests is in memory, no real key is ever printed
LONG_COMMAND = (
    "git -C /home/ana/proyectos/cliente-entrega-final-2026/informes-del-trimestre "
    "log --since=2026-10-01 --until=2026-12-31 --author='Ana Pérez' --pretty=format:'%h %ad %s' --stat"
)
# Claude by subscription, Claude by API key, each third party without its key, and DeepSeek with one saved.
PROVIDER_CASES = [
    (providers.CLAUDE.id, None),
    (providers.CLAUDE_API.id, False),
    (providers.DEEPSEEK.id, False),
    (providers.KIMI.id, False),
    (providers.GLM.id, False),
    (providers.MINIMAX.id, False),
    (providers.DEEPSEEK.id, True),
]


def settle():
    for _ in range(6):
        QApplication.processEvents()


@pytest.fixture(params=[1.0, 1.2, 1.45], ids=["10pt", "12pt", "12pt-x1.45"])
def scaled(request, qapp, dejavu, monkeypatch):
    """The app with DejaVu Sans (from tests/fonts) at 10 pt, at 12 pt and at 12 pt on a font 20 % wider than
    Inter (1.45), the stylesheet applied again as the app does."""
    monkeypatch.setattr(fonts, "_ui", dejavu)
    monkeypatch.setattr(fonts, "_scale", request.param)
    font = QFont(dejavu)
    font.setPointSizeF(fonts.BASE_PT * request.param)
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


def switch_to(win, provider_id: str, has_key: bool | None = None) -> None:
    """Make `provider_id` the active one as the user does, and wait for the (fake) keychain to answer."""
    win._switch_provider(provider_id)
    settle()
    if has_key is not None:
        section = win.provider_section
        assert wait_for(lambda: section.has_key.get(provider_id) is has_key), (provider_id, has_key, section.has_key)
        settle()


def _label_text(widget) -> str:
    text = " ".join(widget.text().split()) if isinstance(widget, (QLabel, QAbstractButton)) else ""
    return text if len(text) <= 80 else text[:77] + "…"


def _section_name(widget, body) -> str:
    """The title of the section the widget is in («Cuenta de Claude», «Proveedor»…), to say where to look."""
    parent = widget
    while parent is not None and parent is not body:
        if parent.objectName() == "section":
            title = parent.findChild(QLabel, "sectionTitle")
            return title.text() if title is not None else "?"
        parent = parent.parentWidget()
    return ""


def _needed(widget, body) -> int:
    """How much width the widget asks for the page: its minimum plus the margins of its layouts up to the body."""
    needed = widget.minimumSizeHint().width()
    parent = widget.parentWidget()
    while parent is not None:
        layout = parent.layout()
        if layout is not None:
            margins = layout.contentsMargins()
            needed += margins.left() + margins.right()
        if parent is body:
            break
        parent = parent.parentWidget()
    return needed


def _culprits(body, limit: int) -> list[str]:
    """The visible widgets that do not fit: type, objectName, sizes, clipped text and the section they are in."""
    found = []
    for widget in body.findChildren(QWidget):
        if not widget.isVisibleTo(body):
            continue
        hint, width = widget.minimumSizeHint().width(), widget.width()
        right = widget.mapTo(body, widget.rect().topRight()).x()
        clipped = isinstance(widget, (QLabel, QAbstractButton)) and width < hint
        needed = _needed(widget, body)
        if needed > limit or right > limit or clipped:
            found.append(
                (
                    needed,
                    f"  {type(widget).__name__}({widget.objectName()!r}) needs {hint}px, has {width}px, "
                    f"right {right}px of {limit}px: {_label_text(widget)!r} in «{_section_name(widget, body)}»",
                )
            )
    found.sort(key=lambda entry: entry[0], reverse=True)  # the widest first: that is the culprit
    lines = [line for _needed, line in found[:12]]
    if len(found) > 12:
        lines.append(f"  … and {len(found) - 12} more")
    return lines


def assert_page_fits(page, case: str = "") -> None:
    """The page fits its viewport, and the message names whatever does not (the next CI failure has no guessing)."""
    scroll = page._scroll
    body = scroll.widget()
    limit = scroll.viewport().width()
    culprits = _culprits(body, limit)
    assert body.minimumSizeHint().width() <= limit and not culprits, (
        f"{case}: Ajustes does not fit {limit} px\n"
        f"  the page needs {body.minimumSizeHint().width()}px\n" + "\n".join(culprits)
    )


def test_the_page_fits_the_card_without_a_horizontal_cut(settings):
    assert_page_fits(settings, "the page")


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


def test_the_pause_setting_sits_under_the_animation_one_and_fits_the_row_with_its_items_whole(settings):
    body = settings._scroll.widget()
    combo, check = settings.pause_combo, settings.animate_idle
    assert isinstance(combo, ElidedCombo) and combo.isVisibleTo(body)
    assert combo.mapTo(body, combo.rect().topLeft()).y() > check.mapTo(body, check.rect().topLeft()).y()  # under it
    row = combo.parentWidget().width()
    assert combo.width() >= 0.95 * (row - 2 * 14)  # as wide as the card lets it: nothing is cut at 420 px
    for index in range(combo.count()):
        combo.setCurrentIndex(index)
        settle()
        assert not combo.is_elided(), combo.currentText()
    assert settings.pause_label.fontMetrics().horizontalAdvance(settings.pause_label.text()) <= row - 2 * 14
    assert_page_fits(settings, "the pause setting")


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


def test_the_composer_is_not_cut_and_its_selectors_do_not_overlap(win):
    composer = win.composer
    win.header.settings.setChecked(False)
    settle()
    room = composer.width()
    assert composer.minimumSizeHint().width() <= room, "the composer is wider than the card"
    assert not composer.model.is_elided(), composer.model.currentText()  # the model is what must be read
    if composer.effort.is_elided():  # only the effort gives way, and its full text is one hover away
        assert composer.effort.currentText() in composer.effort.toolTip()
    combos = [composer.model, composer.effort]
    # the model and the effort, side by side, do not overlap each other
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
    keychain.put("deepseek", FAKE_KEY)  # a key saved: the keychain answers it asked in a thread
    win.header.settings.setChecked(True)
    section = win.provider_section
    section.radios["deepseek"].click()
    section.key_field.setText(FAKE_KEY)  # and one typed: «Borrar key», «Usar este proveedor», «Guardar y probar»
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
    assert_page_fits(win.settings, "a key typed with another one saved")


def test_the_claude_selector_is_next_to_its_radio_or_under_its_text_and_does_not_move_when_another_is_picked(win):
    win.header.settings.setChecked(True)
    section = win.provider_section
    settle()
    radio, access = section.radios["claude"], section.access
    top, bottom = access.mapTo(section, access.rect().topLeft()), radio.mapTo(section, radio.rect().bottomRight())
    if top.y() > bottom.y() - 2:  # it did not fit on the line: under the radio, at the level of its text
        assert top.x() >= radio.mapTo(section, radio.rect().topLeft()).x() + 16
    else:  # on the line of the radio, to its right
        assert top.x() >= bottom.x()
    before = access.mapTo(section, access.rect().topLeft())
    section.radios["deepseek"].click()
    settle()
    assert access.mapTo(section, access.rect().topLeft()) == before  # nothing above it changed size


# ------------------------------------------------------------ every provider, every state (the whole page)
def test_the_whole_page_fits_with_every_provider_active(win, scaled, keychain):
    for provider_id, has_key in PROVIDER_CASES:
        if has_key:
            keychain.put(provider_id, FAKE_KEY)  # a key saved in the (in-memory) keychain of the tests
        switch_to(win, provider_id, has_key)
        section = win.provider_section
        if has_key:
            assert section.stored.text() == "Key guardada en el llavero."
        elif provider_id != providers.CLAUDE.id:
            assert section.stored.text() == "Sin key guardada."
        assert win.settings._account_section.isVisibleTo(win.settings) == (provider_id == providers.CLAUDE.id), (
            provider_id
        )  # the lesson «Cuenta de Claude» only makes sense with the subscription
        assert_page_fits(win.settings, f"{provider_id} (key saved: {has_key}) at scale {scaled}")


def test_the_whole_page_fits_with_the_states_that_change_its_texts(win, scaled, monkeypatch):
    page = win.settings
    page.show_status(
        AccountStatus(
            True,
            email="ana@example.com",
            organization="Casa",
            plan="Max",
            error=(
                "No pude comprobar la sesión de Claude: la terminal tardó demasiado en responder. Inténtalo otra vez."
            ),
        )
    )
    settle()
    assert page._status.isVisibleTo(page)
    assert_page_fits(page, f"an error in the account at scale {scaled}")

    monkeypatch.setattr(win.auth, "logout", lambda: None)  # no CLI: the clicks only change the texts
    page._logout_clicked()
    page._logout_clicked()
    settle()
    assert page._status.text() == "Cerrando sesión…"
    assert_page_fits(page, f"«Cerrando sesión…» at scale {scaled}")

    if config.PLATFORM == "linux":
        page.show_typing(False)
        settle()
        assert page.typing_status.text() == "sin activar"
        assert_page_fits(page, f"ydotool missing at scale {scaled}")
        page.show_typing(True)
        settle()
        assert page.typing_status.text() == "listo"
        assert_page_fits(page, f"ydotool ready at scale {scaled}")

    win.memory_section.set_facts(
        [
            Fact(
                "trabajo",
                "trabajo",
                "Es diseñadora gráfica y trabaja por su cuenta en un estudio pequeño",
                2,
                "2026-01-02",
                "2026-02-03",
            ),
            Fact(
                "figma",
                "programas",
                "Usa Figma, Inkscape y Krita todos los días para preparar las entregas",
                2,
                "2026-01-02",
                "2026-02-03",
            ),
            Fact(
                "ana",
                "personas",
                "Ana es su socia y lleva la parte de clientes y presupuestos",
                1,
                "2026-01-02",
                "2026-02-03",
            ),
        ]
    )
    settle()
    assert win.memory_section.fact_rows
    assert_page_fits(page, f"memory with facts at scale {scaled}")

    built_in = Skill("escribir-notas", "Toma notas de lo hablado", ("linux", "macos"), Path("/tmp/x"), True, False)
    own = Skill(
        "ordenar-fotos-por-fecha",
        "Ordena las fotos de una carpeta por fecha y las renombra sin perder ninguna",
        ("linux", "macos"),
        Path("/tmp/y"),
        False,
        False,
    )
    win.skills_section.set_skills([built_in, own], set())
    settle()
    assert "ordenar-fotos-por-fecha" in win.skills_section.own_rows
    assert_page_fits(page, f"the user's own skills at scale {scaled}")


# ------------------------------------------------------------ composer, header and usage strip
def test_every_provider_shows_its_longest_model_whole_and_only_the_effort_gives_way(win, scaled):
    composer = win.composer
    for provider in providers.PROVIDERS:
        switch_to(win, provider.id, None if not provider.uses_key else False)
        longest = max(provider.models, key=lambda item: composer.model.fontMetrics().horizontalAdvance(item[0]))
        composer.model.select_data(longest[1])
        composer.effort.select_data(provider.default_effort)
        settle()
        assert composer.model.currentText() == longest[0], provider.id
        assert not composer.model.is_elided(), (
            provider.id,
            longest[0],
            composer.model.fontMetrics().horizontalAdvance(longest[0]),
            composer.model._text_room(),
        )
        if composer.effort.is_elided():  # the effort is the one that gives way, with its text in the tooltip
            assert composer.effort.currentText() in composer.effort.toolTip(), provider.id
        else:
            assert composer.effort.currentText() not in composer.effort.toolTip(), provider.id
        assert composer.minimumSizeHint().width() <= composer.width(), (provider.id, composer.minimumSizeHint().width())
        assert win._card.rect().contains(composer.geometry()), (provider.id, composer.geometry(), win._card.rect())
        controls = [composer.input, composer.model, composer.effort, composer.mode, composer.send]
        for control in controls:
            right = control.mapTo(composer, control.rect().topRight()).x()
            assert 0 <= right <= composer.width(), (provider.id, type(control).__name__, right, composer.width())
        rects = [control.geometry() for control in (composer.model, composer.effort, composer.mode, composer.send)]
        for i, first in enumerate(rects):
            for second in rects[i + 1 :]:
                assert not first.adjusted(-2, -2, 2, 2).intersects(second), (provider.id, first, second)


def test_the_header_and_the_usage_strip_do_not_overlap_for_any_provider(win, scaled):
    for provider in providers.PROVIDERS:
        switch_to(win, provider.id, None if not provider.uses_key else False)
        header = win.header
        parts = [
            header.orb,
            header._title,
            header._dot,
            header._status,
            header.companion,
            header.history,
            header.settings,
            header.close_button,
        ]
        for part in parts:
            assert part.isVisibleTo(header), (provider.id, type(part).__name__)
            left = part.mapTo(header, part.rect().topLeft()).x()
            right = part.mapTo(header, part.rect().topRight()).x()
            assert left >= 0 and right <= header.width(), (
                provider.id,
                type(part).__name__,
                left,
                right,
                header.width(),
            )
        title, dot, status = header._title, header._dot, header._status
        assert title.mapTo(header, title.rect().topRight()).x() <= dot.mapTo(header, dot.rect().topLeft()).x()
        assert dot.mapTo(header, dot.rect().topRight()).x() <= status.mapTo(header, status.rect().topLeft()).x()
        buttons = [header.companion, header.history, header.settings, header.close_button]
        first_button = min(button.mapTo(header, button.rect().topLeft()).x() for button in buttons)
        assert status.mapTo(header, status.rect().topRight()).x() <= first_button, provider.id

        usage = win.usage
        bars = [usage.context, *usage.bars.values()]
        if provider.auth == providers.SUBSCRIPTION:  # 5 h and Semana; the tokens are for the other providers
            expected, hidden = bars, [usage.tokens]
        else:  # Tokens and Contexto
            expected, hidden = [usage.context, usage.tokens], list(usage.bars.values())
        for widget in expected:
            assert widget.isVisibleTo(usage), (provider.id, type(widget).__name__)
        for widget in hidden:
            assert not widget.isVisibleTo(usage), (provider.id, type(widget).__name__)
        assert usage.minimumSizeHint().width() <= usage.width(), (provider.id, usage.minimumSizeHint().width())
        placed = sorted((widget.mapTo(usage, widget.rect().topLeft()).x(), widget.width()) for widget in expected)
        for (x, width), (next_x, _width) in zip(placed, placed[1:], strict=False):
            assert x + width <= next_x, (provider.id, x, width, next_x)
        for widget in expected:
            assert widget.mapTo(usage, widget.rect().topRight()).x() <= usage.width(), (
                provider.id,
                type(widget).__name__,
            )


# ------------------------------------------------------------ dialogs and cards
@pytest.mark.parametrize("provider", providers.PROVIDERS, ids=[p.id for p in providers.PROVIDERS])
def test_each_limitations_dialog_fits_the_screen_with_its_text_wrapped(qapp, scaled, provider):
    dialog = LimitationsDialog(provider)
    dialog.show()
    settle()
    try:
        screen = dialog.screen() or QApplication.primaryScreen()
        assert screen.availableGeometry().contains(dialog.frameGeometry()), (
            provider.id,
            dialog.frameGeometry(),
            screen.availableGeometry(),
        )
        for label in dialog.findChildren(QLabel):
            if label.wordWrap() and label.text():
                assert label.height() >= label.heightForWidth(label.width()), (provider.id, label.text()[:40])
        for button in (dialog.cancel, dialog.use):
            assert dialog.rect().contains(button.geometry()), (provider.id, button.text())
    finally:
        dialog.close()
        dialog.deleteLater()


def test_the_permission_card_wraps_a_long_command_inside_the_card_and_the_screen(qapp, scaled):
    chat = ChatView()
    chat.resize(window_size.MIN_WIDTH, 600)
    chat.show()
    card = PermissionCard("Ejecutar comando", LONG_COMMAND, lambda allowed: None)
    chat.add(card, animate=False)
    settle()
    try:
        assert card.width() <= chat.viewport().width()
        assert card.mapTo(chat.widget(), card.rect().topRight()).x() <= chat.viewport().width()
        detail = max(card.findChildren(QLabel), key=lambda label: len(label.text()))
        assert detail.wordWrap() and detail.height() >= detail.heightForWidth(detail.width())
        for button in (card.deny, card.allow):
            assert card.rect().contains(button.geometry()), button.text()
        screen = chat.screen() or QApplication.primaryScreen()
        on_screen = QRect(card.mapToGlobal(card.rect().topLeft()), card.size())
        assert screen.availableGeometry().contains(on_screen), (on_screen, screen.availableGeometry())
    finally:
        chat.close()
        chat.deleteLater()


# ------------------------------------------------------------ the composer: one row if it fits, two if it does not
def _rows_of_the_composer(win) -> tuple[int, dict[str, int]]:
    """(how many rows the five controls are in, the vertical centre of each), measured on screen."""
    win.header.settings.setChecked(False)
    settle()
    composer = win.composer
    controls = {"attach": composer.controls._by_name["attach"].widget(), "model": composer.model}
    controls.update(effort=composer.effort, mode=composer.mode, send=composer.send)
    centres = {name: widget.mapTo(composer, widget.rect().center()).y() for name, widget in controls.items()}
    rows = {round(y / 8) for y in centres.values()}  # a row is taller than 8 px: controls of one row are within it
    return len(rows), centres


def test_the_composer_is_one_row_with_the_usual_font_and_two_rows_only_when_it_does_not_fit(win, scaled):
    rows, centres = _rows_of_the_composer(win)
    composer = win.composer
    assert composer.controls.two_rows(composer.controls.geometry().width()) is (
        rows == 2
    )  # the layout and the screen agree
    if scaled == 1.0:  # DejaVu Sans at 10 pt in 420 px: what the user knows, everything in one line
        assert rows == 1, centres
    elif scaled == 1.45:  # 12 pt on a wider font: the model could not be read whole beside the rest
        assert rows == 2, centres
        assert centres["model"] == centres["effort"] < centres["attach"] == centres["mode"] == centres["send"]
    assert not composer.model.is_elided(), composer.model.currentText()  # in both cases


def test_the_rows_of_the_composer_follow_its_width_without_looping(win, scaled):
    win.header.settings.setChecked(False)
    settle()
    composer, controls = win.composer, win.composer.controls
    heights = []
    for width in (360, 380, 400, 420, 520, 640, 420, 380):  # up and down: the same width, the same answer
        win.resize(width + 2 * 12 + 2, win.height())
        settle()
        heights.append((controls.geometry().width(), composer.height(), controls.two_rows(controls.geometry().width())))
        assert composer.minimumSizeHint().width() <= composer.width() or width < 400
    by_width = {}
    for room, height, two in heights:
        assert by_width.setdefault(room, (height, two)) == (height, two), (room, heights)  # no hysteresis, no loop
    wide = [two for room, _h, two in heights if room >= 500]
    assert not any(wide)  # a wide card always has room for one row

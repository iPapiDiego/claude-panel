"""The permission card shows all of the text it asks about, scrolling inside the card when it is long."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea

from claude_panel.core.text import ZWSP, soft_breaks, strip_soft_breaks
from claude_panel.ui.components.permission_card import DETAIL_MAX_HEIGHT, PermissionCard
from claude_panel.ui.views.chat_view import ChatView

LONG = ("echo hola; " * 20 + "\n") * 90 + "A" * 5000 + "; rm -rf ~"  # more than 20 000 characters, one long run


def settle():
    for _ in range(20):
        QApplication.processEvents()


@pytest.fixture
def chat(qapp):
    view = ChatView()
    view.resize(480, 700)
    view.show()
    yield view
    view.close()
    view.deleteLater()


def test_a_long_text_scrolls_inside_the_card_and_keeps_the_buttons_in_view(chat):
    card = PermissionCard("Claude quiere actuar en tus apps", LONG, lambda allowed: None)
    chat.add(card, animate=False)
    settle()
    area = card.findChild(QScrollArea)
    assert area.height() <= DETAIL_MAX_HEIGHT and area.verticalScrollBar().maximum() > 0
    assert card.height() < DETAIL_MAX_HEIGHT + 150  # the card does not grow with the text
    assert card.rect().contains(card.allow.geometry()) and card.rect().contains(card.deny.geometry())
    label = card.detail_label
    assert label.width() <= area.viewport().width()  # one long run cannot stretch the card
    assert strip_soft_breaks(label.text()) == LONG  # all of it, nothing cut: the end is there
    assert strip_soft_breaks(label.text()).endswith("; rm -rf ~")


def test_the_long_text_stays_plain_selectable_and_copyable(chat):
    card = PermissionCard("t", LONG, lambda allowed: None)
    chat.add(card, animate=False)
    settle()
    label = card.detail_label
    assert label.textFormat() == Qt.PlainText
    assert label.textInteractionFlags() & Qt.TextSelectableByMouse
    assert label.contextMenuPolicy() == Qt.CustomContextMenu


def test_a_short_text_takes_only_its_own_height(chat):
    card = PermissionCard("t", "ls -la", lambda allowed: None)
    chat.add(card, animate=False)
    settle()
    area = card.findChild(QScrollArea)
    assert area.height() == card.detail_label.heightForWidth(area.viewport().width()) < 60
    assert not area.verticalScrollBar().isVisible()


def test_a_card_without_detail_has_no_scroll_area(qapp):
    card = PermissionCard("Plan", "", lambda allowed: None)
    assert card.findChild(QScrollArea) is None and card.detail_label is None


def test_the_answer_still_works_once(qapp):
    answers = []
    card = PermissionCard("t", LONG, answers.append)
    card.allow.click()
    card.deny.click()
    assert answers == [True]
    assert [label.text() for label in card.findChildren(QLabel) if "Permitido" in label.text()]


def test_a_long_run_is_cut_so_a_label_can_wrap_it():
    run = "A" * 100
    assert soft_breaks(run).count(ZWSP) == 2 and strip_soft_breaks(soft_breaks(run)) == run
    assert soft_breaks("A" * 40) == "A" * 40  # nothing to cut
    assert soft_breaks("hola mundo") == "hola mundo"


def test_copying_a_selection_leaves_out_the_invisible_break_points(chat):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QGuiApplication, QKeyEvent

    card = PermissionCard("t", "ruta/" + "a" * 100 + "/fin", lambda allowed: None)
    chat.add(card, animate=False)
    settle()
    label = card.detail_label
    assert ZWSP in label.text()
    label.setSelection(0, len(label.text()))
    QGuiApplication.clipboard().setText("")
    label.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_C, Qt.ControlModifier))
    assert QGuiApplication.clipboard().text() == "ruta/" + "a" * 100 + "/fin"

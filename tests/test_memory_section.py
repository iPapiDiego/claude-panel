"""Ajustes > «Lo que el panel sabe de ti»: interruptor, olvidar, corregir y borrar todo."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel

from claude_panel.core.memory import MemoryStore
from claude_panel.theme import icons, style
from claude_panel.ui.components import memory_section
from claude_panel.ui.components.about_section import AboutSection
from claude_panel.ui.components.memory_dialog import MemoryEditDialog
from claude_panel.ui.components.skills_section import SkillsSection
from test_memory_window import make_window  # noqa: F401 - the fixture


def learn(win, *ops):
    win.memory.apply([{"explicit": True, **op} for op in ops])
    win.toggle_settings(True)  # opening Ajustes reads the memory again


JOB = {"key": "trabajo", "category": "trabajo", "text": "Es diseñador gráfico"}
APPS = {"key": "figma", "category": "programas", "text": "Usa Figma"}
ANA = {"key": "ana", "category": "personas", "text": "Ana es su socia"}


def texts(section):
    """The category titles, the facts and the message of the list, in order."""
    found = []
    for index in range(section.rows.count()):
        widget = section.rows.itemAt(index).widget()
        found.append(widget.label.text() if isinstance(widget, memory_section._FactRow) else widget.text())
    return found


def test_the_section_is_before_the_skills_and_about(make_window):  # noqa: F811
    win = make_window()
    sections = win.settings._sections
    kinds = [type(sections.itemAt(i).widget()) for i in range(sections.count()) if sections.itemAt(i).widget()]
    assert kinds.index(memory_section.MemorySection) < kinds.index(SkillsSection) < kinds.index(AboutSection)


def test_the_switch_is_on_from_the_factory_and_shows_the_pref(make_window):  # noqa: F811
    assert make_window().memory_section.enabled.isChecked() is True
    assert make_window({"memory_enabled": False}).memory_section.enabled.isChecked() is False
    assert make_window({"memory_enabled": True}).memory_section.enabled.isChecked() is True


def test_the_switch_saves_memory_enabled_and_tells_the_bridge(make_window):  # noqa: F811
    win = make_window()
    win._ensure_bridge()
    win.memory_section.enabled.setChecked(False)
    assert win.prefs["memory_enabled"] is False and make_window.disk["memory_enabled"] is False
    assert win.bridge.memory_enabled is False
    win.memory_section.enabled.setChecked(True)
    assert win.prefs["memory_enabled"] is True and win.bridge.memory_enabled is True


def test_it_says_so_when_it_knows_nothing_yet(make_window):  # noqa: F811
    section = make_window().memory_section
    assert section.empty.text() == memory_section.EMPTY and section.empty.isVisibleTo(section)
    assert texts(section) == [] and not section.clear_button.isEnabled()


def test_the_empty_text_is_in_the_layout_and_only_seen_without_facts(make_window):  # noqa: F811
    win = make_window()
    section = win.memory_section
    assert section.col.indexOf(section.empty) >= 0 and section.empty.parent() is section
    learn(win, JOB)
    assert not section.empty.isVisibleTo(section)  # it no longer floats over the rows
    win.memory.clear()
    win.toggle_settings(True)
    assert section.empty.isVisibleTo(section)
    learn(win, JOB)
    assert not section.empty.isVisibleTo(section)


def test_the_rows_that_go_are_not_left_drawn(make_window):  # noqa: F811
    win = make_window()
    learn(win, JOB, APPS)
    old = list(win.memory_section.fact_rows.values())
    learn(win, ANA)
    assert all(row.parent() is None and row.isHidden() for row in old)  # before the event loop gets to delete them


def test_a_fact_seen_once_says_it_is_under_observation(make_window):  # noqa: F811
    win = make_window()
    win.memory.apply([{**APPS, "category": "programas"}])  # seen once, not asked for: not in the profile yet
    win.memory.apply([{**JOB, "explicit": True}])  # asked for: in the profile
    win.memory.apply([{**ANA}])  # a note: it never goes up, so it is not "under observation"
    win.toggle_settings(True)
    rows = win.memory_section.fact_rows
    assert rows["figma"].observing and not rows["trabajo"].observing and not rows["ana"].observing
    tags = lambda row: [w.text() for w in row.findChildren(QLabel) if w.text() == memory_section.OBSERVING]  # noqa: E731
    assert tags(rows["figma"]) == ["en observación"] and tags(rows["trabajo"]) == [] and tags(rows["ana"]) == []
    win.memory.apply([{**APPS}])  # seen again: it goes up
    win.toggle_settings(True)
    assert not win.memory_section.fact_rows["figma"].observing


def test_the_tag_goes_under_the_text_and_not_beside_it(make_window):  # noqa: F811
    win = make_window()
    win.memory.apply([{"key": "correo", "category": "rutina", "text": "Revisa el correo a las 9 antes de empezar"}])
    win.toggle_settings(True)
    row = win.memory_section.fact_rows["correo"]
    [tag] = [w for w in row.findChildren(QLabel) if w.text() == memory_section.OBSERVING]
    assert tag.objectName() == "muted"
    line = row.layout()
    assert line.indexOf(tag) == -1  # not a direct child of the line with the buttons: it is in the column of the text
    column = line.itemAt(0).layout()
    assert [column.itemAt(i).widget() for i in range(column.count())] == [row.label, tag]
    assert [line.itemAt(i).widget() for i in (1, 2)] == [row.correct, row.forget]


def test_correcting_a_fact_takes_the_tag_off(make_window, dialog):  # noqa: F811
    win = make_window()
    win.memory.apply([APPS])
    win.toggle_settings(True)
    assert win.memory_section.fact_rows["figma"].observing
    dialog["typed"] = "Usa Figma y Sketch"
    win.memory_section.fact_rows["figma"].correct.click()
    assert not win.memory_section.fact_rows["figma"].observing


def test_the_facts_are_listed_by_category_in_order(make_window):  # noqa: F811
    win = make_window()
    learn(win, ANA, APPS, JOB)
    assert texts(win.memory_section) == [
        "Trabajo",
        "Es diseñador gráfico",
        "Programas",
        "Usa Figma",
        "Personas",
        "Ana es su socia",
    ]
    assert set(win.memory_section.fact_rows) == {"trabajo", "figma", "ana"}


def test_forget_removes_the_fact_from_the_memory_and_the_list(make_window):  # noqa: F811
    win = make_window()
    learn(win, JOB, APPS)
    win.memory_section.fact_rows["figma"].forget.click()
    assert [f.key for f in win.memory.facts] == ["trabajo"]
    assert set(win.memory_section.fact_rows) == {"trabajo"}
    assert [f.key for f in MemoryStore(win.memory.path).facts] == ["trabajo"]  # on disk too


@pytest.fixture
def dialog(monkeypatch):
    """What the user types in «Corregir» (None: cancels)."""
    state = {"typed": None, "seen": []}

    def fake_exec(box):
        state["seen"].append((box.field.text(), box.windowFlags(), box.objectName()))
        if state["typed"] is None:
            box.cancel.click()
        else:
            box.field.setText(state["typed"])
            box.save.click()
        return box.result()

    monkeypatch.setattr(MemoryEditDialog, "exec", fake_exec)
    return state


def test_correct_changes_the_text_and_keeps_it(make_window, dialog):  # noqa: F811
    win = make_window()
    learn(win, JOB)
    dialog["typed"] = "  Es ilustrador   y diseñador "
    win.memory_section.fact_rows["trabajo"].correct.click()
    text, flags, name = dialog["seen"][0]
    assert text == "Es diseñador gráfico" and name == "memoryEdit" and flags & Qt.WindowStaysOnTopHint
    [fact] = win.memory.facts
    assert fact.text == "Es ilustrador y diseñador" and fact.pinned
    assert texts(win.memory_section)[1] == "Es ilustrador y diseñador"


def test_cancelling_the_correction_changes_nothing(make_window, dialog):  # noqa: F811
    win = make_window()
    learn(win, JOB)
    dialog["typed"] = None
    win.memory_section.fact_rows["trabajo"].correct.click()
    assert win.memory.facts[0].text == "Es diseñador gráfico"


def test_a_correction_with_a_secret_is_not_kept(make_window, dialog):  # noqa: F811
    win = make_window()
    learn(win, JOB)
    dialog["typed"] = "Su contraseña es 1234"
    win.memory_section.fact_rows["trabajo"].correct.click()
    assert win.memory.facts[0].text == "Es diseñador gráfico"


def test_the_dialog_limits_the_text_and_needs_one(qapp):
    box = MemoryEditDialog("Algo")
    assert box.field.maxLength() == 120 and box.save.isEnabled()
    box.field.setText("   ")
    assert not box.save.isEnabled()
    box.field.setText("a  b")
    assert box.text() == "a b" and box.save.isEnabled()


def test_the_dialog_has_its_own_style_in_the_stylesheet(qapp, tmp_path):
    sheet = style.stylesheet(tmp_path / "chevron.svg")
    assert "QDialog#memoryEdit" in sheet and "QDialog#memoryEdit QLineEdit" in sheet


def test_clear_all_needs_two_clicks(make_window):  # noqa: F811
    win = make_window()
    learn(win, JOB, ANA)
    button = win.memory_section.clear_button
    button.click()
    assert len(win.memory.facts) == 2 and button.text() == "¿Seguro? Confirmar"
    win.memory_section._cancel_confirm()  # the time ran out
    assert button.text() == "Borrar todo"
    button.click()
    button.click()
    assert win.memory.facts == [] and texts(win.memory_section) == []
    assert win.memory_section.empty.isVisibleTo(win.memory_section)
    assert MemoryStore(win.memory.path).facts == [] and button.text() == "Borrar todo" and not button.isEnabled()


def test_the_list_follows_what_the_panel_learns(make_window):  # noqa: F811
    win = make_window()
    win._ensure_bridge()
    win.memory.apply([{"explicit": True, **JOB}])
    win._on_learned("Es diseñador gráfico")  # the note arrives: the list is up to date
    assert "Es diseñador gráfico" in texts(win.memory_section)


def test_the_section_has_its_own_icon():
    assert "memory" in icons.PATHS and icons.PATHS["memory"] != icons.PATHS["tool"]
    assert icons.svg_markup("memory", "#fff").startswith("<svg")


def test_the_dialog_is_a_dialog(qapp):
    assert isinstance(MemoryEditDialog("x"), QDialog)

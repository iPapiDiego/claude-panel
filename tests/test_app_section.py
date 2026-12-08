"""Ajustes > Aplicación (packaged macOS app): start at login and updates."""

import pytest
import shiboken6
from PySide6.QtCore import QObject, Signal

from claude_panel import config
from claude_panel.core import updates
from claude_panel.ui import app_updates, window
from claude_panel.ui.components.app_section import AppSection
from claude_panel.ui.components.header import Header
from conftest import wait_for

RELEASE = updates.Release("0.5.0", "Cosas <b>nuevas</b>", "https://github.com/x", "dmg", "sha")


class FakeUpdater(QObject):
    checked = Signal(object, str)
    staged = Signal(str)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.checks, self.installs, self.applied = 0, [], []

    def check(self):
        self.checks += 1

    def install(self, release):
        self.installs.append(release)

    def apply(self, new):
        self.applied.append(new)


class Flow:
    def __init__(self, saved=None, writable=True):
        self.section, self.header, self.updater = AppSection("0.4.0"), Header(), FakeUpdater()
        self.prefs = dict(saved or {})
        self.busy, self.writable, self.quits, self.pages = False, writable, 0, []
        self.flow = app_updates.UpdateFlow(
            self.updater,
            self.section,
            self.header,
            current="0.4.0",
            prefs=self.prefs,
            save_pref=self.prefs.__setitem__,
            is_busy=lambda: self.busy,
            quit_app=self.quit,
            is_writable=lambda: self.writable,
            open_url=self.pages.append,
        )

    def quit(self):
        self.quits += 1


def test_section(qapp):
    section = AppSection("0.4.0")
    assert "Versión 0.4.0" in section.version.text()
    assert section.start_at_login.text() == "Abrir al iniciar sesión"
    got = []
    section.login_toggled.connect(got.append)
    section.set_start_at_login(True)
    assert got == []  # showing the saved value is not a change
    section.start_at_login.setChecked(False)
    assert got == [False]
    assert section.check.text() == "Buscar actualizaciones" and section.update_button.isHidden()


def test_a_new_version_is_announced(qapp):
    flow = Flow()
    flow.section.check.click()
    assert flow.updater.checks == 1 and not flow.section.check.isEnabled()
    flow.updater.checked.emit(RELEASE, "")
    assert flow.section.status.text() == "Versión 0.5.0 disponible"
    assert flow.section.notes.text() == "Cosas <b>nuevas</b>"  # shown as text, never as HTML
    assert flow.section.notes.textFormat().name == "PlainText"
    assert not flow.section.update_button.isHidden() and flow.section.update_button.text() == "Actualizar"
    assert not flow.header.update_dot.isHidden()
    assert flow.prefs["update_available"] == "0.5.0" and flow.prefs["update_checked_at"] > 0


def test_nothing_new(qapp):
    flow = Flow({"update_available": "0.4.0"})
    flow.section.check.click()
    flow.updater.checked.emit(None, "")
    assert flow.section.status.text() == "Tienes la última versión." and flow.section.update_button.isHidden()
    assert flow.header.update_dot.isHidden() and flow.prefs["update_available"] is None


def test_an_automatic_check_that_fails_says_nothing(qapp):
    flow = Flow()
    flow.flow.check_if_due()
    assert flow.updater.checks == 1
    flow.updater.checked.emit(None, "No pude buscar actualizaciones.")
    assert flow.section.status.text() == ""
    flow.section.check.click()
    flow.updater.checked.emit(None, "No pude buscar actualizaciones.")
    assert flow.section.status.text() == "No pude buscar actualizaciones."


def test_a_failed_check_is_tried_again_at_the_next_look(qapp):
    flow = Flow()
    flow.flow.check_if_due()
    flow.updater.checked.emit(None, "No pude buscar actualizaciones.")  # at login, the network may not be up yet
    flow.flow.check_if_due()
    assert flow.updater.checks == 2
    flow.updater.checked.emit(None, "")
    flow.flow.check_if_due()
    assert flow.updater.checks == 2  # answered: not again until tomorrow


@pytest.mark.parametrize(
    ("saved", "checks"),
    [
        ({}, 1),
        ({"update_checked_at": "now"}, 0),
        ({"update_checked_at": "now", "update_available": "0.5.0"}, 1),  # to show the notice again
        ({"update_checked_at": "now", "update_available": "0.4.0"}, 0),
    ],
)
def test_once_a_day(qapp, saved, checks):
    import time

    if saved.get("update_checked_at") == "now":
        saved = {**saved, "update_checked_at": time.time()}
    flow = Flow(saved)
    flow.flow.check_if_due()
    assert flow.updater.checks == checks


def test_update_downloads_then_restarts(qapp):
    flow = Flow()
    flow.updater.checked.emit(RELEASE, "")
    flow.section.update_button.click()
    assert flow.updater.installs == [RELEASE] and not flow.section.update_button.isEnabled()
    assert "Descargando" in flow.section.status.text()
    flow.updater.staged.emit("/tmp/new.app")
    assert flow.updater.applied == ["/tmp/new.app"] and flow.quits == 1


def test_no_automatic_check_while_downloading(qapp):
    flow = Flow()
    flow.updater.checked.emit(RELEASE, "")
    flow.section.update_button.click()
    flow.prefs.pop("update_checked_at", None)
    flow.flow.check_if_due()  # the hourly look: it must not undo «Descargando…»
    assert flow.updater.checks == 0
    flow.updater.failed.emit("Sin red.")
    flow.flow.check_if_due()
    assert flow.updater.checks == 1


def test_update_waits_while_claude_works(qapp):
    flow = Flow()
    flow.updater.checked.emit(RELEASE, "")
    flow.section.update_button.click()
    flow.busy = True
    flow.updater.staged.emit("/tmp/new.app")
    assert flow.updater.applied == [] and flow.quits == 0 and "Claude" in flow.section.status.text()
    flow.section.update_button.click()
    assert flow.quits == 0
    flow.busy = False
    flow.section.update_button.click()
    assert flow.updater.applied == ["/tmp/new.app"] and flow.quits == 1 and len(flow.updater.installs) == 1


def test_a_failed_update_can_be_tried_again(qapp):
    flow = Flow()
    flow.updater.checked.emit(RELEASE, "")
    flow.section.update_button.click()
    flow.updater.failed.emit("La descarga no coincide.")
    assert flow.section.status.text() == "La descarga no coincide." and flow.section.update_button.isEnabled()
    assert flow.quits == 0


def test_a_folder_that_cannot_be_written_opens_the_page(qapp):
    flow = Flow(writable=False)
    flow.updater.checked.emit(RELEASE, "")
    flow.section.update_button.click()
    assert flow.pages == ["https://github.com/x"] and flow.updater.installs == []


# ------------------------------------------------------------ in the window
@pytest.fixture
def make_window(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(window.prefs, "load", dict)
    monkeypatch.setattr(window.prefs, "save", lambda *_: None)
    monkeypatch.setattr(window.ClaudeAuth, "check", lambda _: None)  # no CLI
    monkeypatch.setattr(window.MainWindow, "_restore_last_chat", lambda _: None)
    made = []

    def make(frozen, misplaced=False):
        app = tmp_path / ("AppTranslocation" if misplaced else "Apps") / "Claude Panel.app"
        app.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(config, "PLATFORM", "macos")
        monkeypatch.setattr(config, "APP_BUNDLE", app if frozen else None)
        monkeypatch.setattr(window.Tray, "available", staticmethod(lambda: False))
        monkeypatch.setattr(window.macos, "own_the_edges", lambda _: None)
        monkeypatch.setattr(app_updates.UpdateFlow, "check_if_due", lambda self: None)
        made.append(window.MainWindow())
        return made[-1]

    yield make
    for main in made:
        shiboken6.delete(main)


def test_from_the_repository_there_is_no_app_section(make_window):
    main = make_window(frozen=False)
    assert main.settings.findChildren(AppSection) == []


def test_the_packaged_app_has_it(make_window, monkeypatch, tmp_path):
    changes = []
    monkeypatch.setattr(window.login_item, "set_enabled", lambda enabled, app: changes.append((enabled, app)))
    main = make_window(frozen=True)
    (section,) = main.settings.findChildren(AppSection)
    assert section.start_at_login.isChecked()
    section.start_at_login.setChecked(False)
    assert changes == [(False, config.APP_BUNDLE)] and main.prefs["start_at_login"] is False


def test_a_misplaced_app_asks_to_be_moved(make_window):
    main = make_window(frozen=True, misplaced=True)
    (section,) = main.settings.findChildren(AppSection)
    assert "Mueve Claude Panel a Aplicaciones" in section.status.text()
    assert not section.check.isEnabled() and not section.start_at_login.isEnabled()
    main.show_move_notice()
    assert wait_for(lambda: main.move_notice is not None and main.move_notice.isVisible())
    assert "Mueve Claude Panel a Aplicaciones" in main.move_notice.text()
    main.move_notice.close()

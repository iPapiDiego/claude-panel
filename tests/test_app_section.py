"""Ajustes > Aplicación (packaged macOS app): start at login and updates."""

import pytest
import shiboken6
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLabel

from claude_panel import config
from claude_panel.core import updates
from claude_panel.ui import app_updates, window
from claude_panel.ui.components.app_section import AppSection
from claude_panel.ui.components.header import Header
from conftest import settle, wait_for

RELEASE = updates.Release("0.5.0", "Cosas <b>nuevas</b>", "https://github.com/x", "dmg", "sha")


class FakeUpdater(QObject):
    checked = Signal(object, str)
    staged = Signal(str)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.checks, self.installs, self.applied, self.reopens, self.broken = 0, [], [], [], False

    def check(self):
        self.checks += 1

    def install(self, release):
        self.installs.append(release)

    def apply(self, new, reopen="show"):
        if self.broken:
            raise OSError("sin permiso")
        self.applied.append(new)
        self.reopens.append(reopen)


FLOWS: list = []


@pytest.fixture(autouse=True)
def _stop_the_timers_of_every_flow():
    """The timers of an UpdateFlow outlive its test (an idle look every 30 s). One that fires in a later test, over
    widgets the first test already dropped, crashed the whole run in the Qt event loop of the next one."""
    yield
    while FLOWS:
        flow = FLOWS.pop()
        for timer in (flow.flow._idle_timer, flow.flow._check_timer):
            if shiboken6.isValid(timer):
                timer.stop()
        flow.flow.deleteLater()


class Flow:
    def __init__(self, saved=None, writable=True):
        FLOWS.append(self)
        self.section, self.header, self.updater = AppSection("0.4.0"), Header(), FakeUpdater()
        self.prefs = dict(saved or {})
        self.busy, self.writable, self.quits, self.pages, self.hidden = False, writable, 0, [], False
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
            can_restart_hidden=lambda: self.hidden,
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
    assert flow.updater.applied == [] and flow.quits == 0 and "termine la respuesta" in flow.section.status.text()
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


# ------------------------------------------------------------ automatic updates
def staged_in_the_background(**saved):
    flow = Flow({"auto_update": True, **saved})
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")
    flow.updater.staged.emit("/tmp/new.app")
    return flow


def test_the_box_is_off_by_default(qapp):
    flow = Flow()
    assert flow.section.auto_update.text() == "Instalar actualizaciones automáticamente"
    assert not flow.section.auto_update.isChecked()
    note = "Se descarga sola y se instala al salir o cuando no está respondiendo"
    assert note in [label.text() for label in flow.section.findChildren(QLabel)]
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")
    flow.flow.install_on_quit()
    flow.hidden = True
    flow.flow.look_for_idle()
    assert flow.updater.installs == [] and flow.updater.applied == []  # as before: a notice and one click


def test_it_downloads_in_silence_and_waits(qapp):
    flow = Flow({"auto_update": True})
    assert flow.section.auto_update.isChecked()
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")
    assert flow.updater.installs == [RELEASE] and flow.section.status.text() == "Versión 0.5.0 disponible"
    assert flow.section.update_button.isEnabled()
    flow.updater.staged.emit("/tmp/new.app")
    assert flow.updater.applied == [] and flow.quits == 0  # the window is in sight: no interruption
    assert flow.section.status.text() == "Lista para instalar: versión 0.5.0"
    assert not flow.section.update_button.isHidden() and not flow.header.update_dot.isHidden()
    flow.section.update_button.click()
    assert flow.updater.reopens == ["show"] and flow.quits == 1 and len(flow.updater.installs) == 1


def test_a_silent_download_that_fails_says_nothing(qapp):
    flow = Flow({"auto_update": True})
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")
    flow.updater.failed.emit("Sin red.")
    assert flow.section.status.text() == "Versión 0.5.0 disponible"
    flow.section.update_button.click()  # by hand it does say
    flow.updater.failed.emit("Sin red.")
    assert flow.section.status.text() == "Sin red."


def test_update_pressed_during_the_silent_download(qapp):
    flow = Flow({"auto_update": True})
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")
    flow.section.update_button.click()
    assert len(flow.updater.installs) == 1 and "Descargando" in flow.section.status.text()
    assert not flow.section.update_button.isEnabled()
    flow.updater.staged.emit("/tmp/new.app")
    assert flow.updater.reopens == ["show"] and flow.quits == 1


def test_not_where_it_cannot_write(qapp):
    flow = Flow({"auto_update": True}, writable=False)
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")
    assert flow.updater.installs == [] and flow.pages == []


def test_turning_it_on_starts_the_download(qapp):
    flow = Flow()
    flow.updater.checked.emit(RELEASE, "")
    flow.section.auto_update.setChecked(True)
    assert flow.prefs["auto_update"] is True and flow.updater.installs == [RELEASE]
    flow.section.auto_update.setChecked(False)
    flow.updater.staged.emit("/tmp/new.app")
    assert flow.updater.applied == []  # turned off meanwhile: it waits for the click
    flow.flow.install_on_quit()
    assert flow.updater.applied == []


def test_quitting_installs_without_opening_it_again(qapp):
    flow = staged_in_the_background()
    flow.flow.install_on_quit()
    flow.flow.install_on_quit()
    assert flow.updater.applied == ["/tmp/new.app"] and flow.updater.reopens == ["none"]
    assert flow.prefs["updated_from"] == "0.4.0" and flow.quits == 0  # it is quitting already


def test_a_failed_install_does_not_keep_the_app_from_quitting(qapp):
    flow = staged_in_the_background()
    flow.updater.broken = True
    flow.flow.install_on_quit()  # no exception
    assert "updated_from" not in flow.prefs


def test_idle_and_out_of_sight_it_installs_and_reopens_hidden(qapp, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(app_updates.time, "monotonic", lambda: now[0])
    flow = staged_in_the_background()
    assert flow.flow._idle_timer.isActive()  # a silent update waits: look at it every 30 s

    def look(later, hidden=True):
        now[0] += later
        flow.hidden = hidden
        flow.flow.look_for_idle()

    look(0)
    look(app_updates.IDLE_INSTALL_S - 1)
    look(10, hidden=False)  # opened (or Claude working): the count starts over
    look(10)
    look(app_updates.IDLE_INSTALL_S - 1)
    assert flow.updater.applied == []
    look(2)
    assert flow.updater.reopens == ["hidden"] and flow.quits == 1
    assert not flow.flow._idle_timer.isActive()
    flow.flow.install_on_quit()  # quitting calls it again
    look(app_updates.IDLE_INSTALL_S)
    assert len(flow.updater.applied) == 1


def test_the_idle_look_only_ticks_while_a_silent_update_waits(qapp):
    flow = Flow({"auto_update": True})
    assert not flow.flow._idle_timer.isActive()  # nothing staged: no 30 s wakeups
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")  # the silent download starts
    assert not flow.flow._idle_timer.isActive()  # still nothing to look at
    flow.updater.staged.emit("/tmp/new.app")
    assert flow.flow._idle_timer.isActive()
    flow.section.auto_update.setChecked(False)  # the user turns it off: it waits for the click
    assert not flow.flow._idle_timer.isActive()
    flow.flow.look_for_idle()  # and the look would not turn it on again
    assert not flow.flow._idle_timer.isActive()


def test_checking_again_keeps_what_is_ready(qapp):
    flow = staged_in_the_background()
    flow.flow.check_now()
    flow.updater.checked.emit(RELEASE, "")
    assert flow.section.status.text() == "Lista para instalar: versión 0.5.0" and len(flow.updater.installs) == 1


def test_asking_to_check_does_not_undo_a_download(qapp):
    flow = Flow()
    flow.updater.checked.emit(RELEASE, "")
    flow.section.update_button.click()
    flow.flow.check_now()  # from the menu bar
    assert flow.updater.checks == 0 and "Descargando" in flow.section.status.text()


# ------------------------------------------------------------ in the window
@pytest.fixture
def make_window(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(window.prefs, "load", dict)
    monkeypatch.setattr(window.prefs, "save", lambda *_: None)
    monkeypatch.setattr(window.ClaudeAuth, "check", lambda _: None)  # no CLI
    monkeypatch.setattr(window.MainWindow, "_restore_last_chat", lambda _: None)
    monkeypatch.setattr(window.active_window, "screen_access", lambda: True)  # Linux has no CoreGraphics
    monkeypatch.setattr(window.desktop_actions, "accessibility_access", lambda: True)
    monkeypatch.setattr(window.desktop_actions, "typing_ready", lambda: True)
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
    state = {"on": True}  # first_run turned it on; the box shows what is on disk
    monkeypatch.setattr(
        window.login_item,
        "set_enabled",
        lambda enabled, app: (changes.append((enabled, app)), state.update(on=enabled)),
    )
    monkeypatch.setattr(window.login_item, "is_enabled", lambda *_: state["on"])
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


def test_quitting_the_app_installs_what_is_ready(make_window, monkeypatch):
    calls = []
    monkeypatch.setattr(window.QApplication, "quit", staticmethod(lambda: calls.append("quit")))
    main = make_window(frozen=True)
    monkeypatch.setattr(main.update_flow, "install_on_quit", lambda: calls.append("install"))
    main.quit_app()
    assert calls == ["install", "quit"]


def test_when_a_restart_would_go_unnoticed(make_window):
    main = make_window(frozen=True)
    assert main._can_restart_hidden()
    main.composer.input.setPlainText("a medias")
    assert not main._can_restart_hidden()  # it would be lost
    main.composer.input.clear()
    main.composer.set_busy(True)
    assert not main._can_restart_hidden()
    main.composer.set_busy(False)
    main.show()
    assert not main._can_restart_hidden()


@pytest.mark.parametrize(("before", "said"), [("0.0.1", True), (config.VERSION, False), (None, False)])
def test_it_says_it_was_updated(make_window, monkeypatch, before, said):
    monkeypatch.setattr(window.prefs, "load", lambda: {"updated_from": before} if before else {})
    notices = []
    monkeypatch.setattr(window, "NOTICE_DELAY_MS", 0)
    monkeypatch.setattr(window.MainWindow, "_post_notification", lambda _, title, body: notices.append(body))
    main = make_window(frozen=True)
    if said:
        assert wait_for(lambda: notices)
    else:
        settle()
    assert notices == ([f"Claude Panel se actualizó a {config.VERSION}"] if said else [])
    assert main.prefs.get("updated_from") is None


def test_the_idle_timer_keeps_running_while_the_user_is_around(qapp):
    """The window in sight at a tick only restarts the count: hiding it later still installs the update."""
    flow = staged_in_the_background()
    flow.hidden = False  # in sight (or Claude is working)
    for _ in range(3):
        flow.flow.look_for_idle()
    assert flow.flow._idle_timer.isActive() and flow.flow._idle_since is None
    flow.hidden = True
    flow.flow.look_for_idle()
    assert flow.flow._idle_timer.isActive() and flow.flow._idle_since is not None  # the count starts now


def test_the_idle_timer_stops_when_nothing_is_waiting(qapp):
    flow = staged_in_the_background()
    flow.flow._new = None  # e.g. a newer version replaced it
    flow.flow.look_for_idle()
    assert not flow.flow._idle_timer.isActive()


def test_a_download_that_ends_after_a_check_found_nothing_does_not_break(qapp):
    flow = Flow({"auto_update": True})
    flow.flow.check_if_due()
    flow.updater.checked.emit(RELEASE, "")  # the silent download starts
    flow.flow.check_now()
    flow.updater.checked.emit(None, "")  # meanwhile a manual check says there is nothing (release -> None)
    flow.updater.staged.emit("/tmp/new.app")  # used to raise AttributeError on `self._release.version`
    assert flow.flow._new is None and not flow.flow._idle_timer.isActive()
    assert flow.section.status.text() != "Lista para instalar: versión 0.5.0"

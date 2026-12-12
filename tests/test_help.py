"""Ajustes > Acerca de, the About dialog, Ayuda, and what the menu bar options do in the window."""

import pytest
import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from claude_panel import config
from claude_panel.core import about
from claude_panel.ui import app_updates, help_actions, window
from claude_panel.ui.components.about_dialog import AboutDialog
from claude_panel.ui.components.about_section import AboutSection
from claude_panel.ui.components.app_section import AppSection

INFO = about.Info("0.6.0", "macOS 27.2", "2.1.339", "0.2.190", "3.12.15", "6.12.1")


def texts(widget):
    return "\n".join(label.text() for label in widget.findChildren(QLabel))


def button(widget, text):
    return next(b for b in widget.findChildren(QPushButton) if b.text() == text)


# ------------------------------------------------------------ the section
def test_the_section(qapp):
    section = AboutSection("0.6.0", packaged=True)
    assert "Estrela 0.6.0" in texts(section) and "Diego AP (iPapiDiego)" in texts(section)
    assert "git pull" not in texts(section)
    got = []
    for name in ("about", "release_notes", "report", "logs"):
        getattr(section, f"{name}_requested").connect(lambda name=name: got.append(name))
    for text in ("Acerca de…", "Notas de la versión", "Reportar un problema", "Abrir registros"):
        button(section, text).click()
    assert got == ["about", "release_notes", "report", "logs"]


def test_without_auto_update_the_section_says_how_to_update(qapp):
    assert "git pull && scripts/install.sh" in texts(AboutSection("0.6.0", packaged=False))


# ------------------------------------------------------------ the dialog
def test_the_dialog_shows_the_icon_of_the_app(qapp):
    from PySide6.QtGui import QIcon

    assert config.APP_ICON.name == "estrela-icon.svg"  # the same one the window and the notifications use
    dialog = AboutDialog("0.6.0")
    logo = next(
        label for label in dialog.findChildren(QLabel) if label.pixmap() is not None and not label.pixmap().isNull()
    )
    expected = QIcon(str(config.APP_ICON)).pixmap(64, 64).toImage()
    assert logo.pixmap().toImage() == expected


def test_the_dialog(qapp):
    dialog = AboutDialog("0.6.0")
    assert not button(dialog, "Copiar información").isEnabled()  # until it knows the versions
    dialog.set_info(INFO)
    shown = texts(dialog)
    for expected in ("Estrela", "Versión 0.6.0", "Creado por", "Diego AP (iPapiDiego)", "Licencia MIT"):
        assert expected in shown
    assert about.MEANING in shown
    for url in (about.PROFILE_URL, about.LICENSE_URL, about.REPOSITORY_URL):
        assert f'href="{url}"' in shown
    for expected in ("macOS 27.2", "2.1.339", "0.2.190", "3.12.15", "6.12.1"):
        assert expected in shown
    links = [label for label in dialog.findChildren(QLabel) if "href" in label.text()]
    assert links and all(label.openExternalLinks() for label in links)
    button(dialog, "Copiar información").click()
    assert QGuiApplication.clipboard().text() == about.as_text(INFO)


# ------------------------------------------------------------ Ayuda
class FakeAuth:
    def version(self, on_done):
        on_done("2.1.339 (Claude Code)")


@pytest.fixture
def helper(qapp, monkeypatch, tmp_path):
    parent, opened, notices = QWidget(), [], []
    monkeypatch.setattr(config, "LOG_FILE", tmp_path / "claude-panel.log")
    monkeypatch.setattr(help_actions.QMessageBox, "open", lambda box: notices.append(box.informativeText()))
    actions = help_actions.Help(parent, FakeAuth(), lambda url: opened.append(url) or True, lambda: None)
    actions.opened, actions.notices = opened, notices
    yield actions
    shiboken6.delete(parent)


def test_report_a_problem(helper):
    helper.report()
    (url,) = helper.opened
    assert url.toString(url.ComponentFormattingOption.FullyEncoded).startswith(f"{about.REPOSITORY_URL}/issues/new?")
    body = url.query(url.ComponentFormattingOption.FullyDecoded)
    assert "Claude Code: 2.1.339" in body and "Qué esperabas" in body


def test_the_release_notes_of_this_version(helper, monkeypatch):
    monkeypatch.setattr(config, "APP_BUNDLE", config.ROOT)
    helper.release_notes()
    assert helper.opened[0].toString().endswith(f"/releases/tag/v{config.VERSION}")


def test_open_the_log(helper):
    helper.open_logs()
    assert helper.opened == [] and str(config.LOG_FILE) in helper.notices[0]  # says why not
    config.LOG_FILE.write_text("algo")
    helper.open_logs()
    assert helper.opened[0].toLocalFile() == str(config.LOG_FILE)


def test_a_notice_does_not_take_the_title_of_the_window(helper, monkeypatch):
    # the KWin rule of install/linux.sh finds the window by that title: a notice with it would get the rule too
    titles = []

    class Box(help_actions.QMessageBox):
        def __init__(self, icon, title, *args):
            titles.append(title)  # macOS shows no title on a message box, so windowTitle() is empty there
            super().__init__(icon, title, *args)

    monkeypatch.setattr(help_actions, "QMessageBox", Box)
    monkeypatch.setattr(Box, "open", lambda _box: None)
    helper.open_logs()
    assert titles == [f"Aviso de {about.APP_NAME}"]


def test_about_shows_one_dialog_with_the_versions(helper):
    helper.show_about()
    first = helper.dialog
    helper.show_about()
    assert helper.dialog is first and first.isVisible() and "2.1.339" in texts(first)
    first.close()


# ------------------------------------------------------------ in the window
@pytest.fixture
def make_window(qapp, monkeypatch, tmp_path):
    saved, logins, checks, made = {}, [], [], []
    state = {"on": True}  # what is on disk (the packaged app turns it on the first time)
    monkeypatch.setattr(window.prefs, "load", dict)
    monkeypatch.setattr(window.prefs, "save", lambda data: saved.update(data))
    monkeypatch.setattr(window.ClaudeAuth, "check", lambda _: None)  # no CLI
    monkeypatch.setattr(window.MainWindow, "_restore_last_chat", lambda _: None)
    monkeypatch.setattr(
        window.login_item, "set_enabled", lambda enabled, _app: (logins.append(enabled), state.update(on=enabled))
    )
    monkeypatch.setattr(window.login_item, "is_enabled", lambda *_: state["on"])
    monkeypatch.setattr(window.Tray, "available", staticmethod(lambda: True))
    for name in ("own_the_edges", "hide_app", "activate_app"):
        monkeypatch.setattr(window.macos, name, lambda *_: None)
    monkeypatch.setattr(app_updates.UpdateFlow, "check_if_due", lambda self: None)
    monkeypatch.setattr(app_updates.UpdateFlow, "check_now", lambda self: checks.append(1))
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda _url: True)
    monkeypatch.setattr(window.active_window, "screen_access", lambda: True)  # Linux has no CoreGraphics
    monkeypatch.setattr(window.desktop_actions, "accessibility_access", lambda: True)
    monkeypatch.setattr(window.desktop_actions, "typing_ready", lambda: True)

    def make(packaged=True, platform="macos"):
        app = tmp_path / "Apps" / "Estrela.app"
        app.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(config, "PLATFORM", platform)
        monkeypatch.setattr(config, "APP_BUNDLE", app if packaged else None)
        made.append(window.MainWindow())
        return made[-1]

    make.logins, make.checks = logins, checks
    yield make
    for main in made:
        main.hide()
        shiboken6.delete(main)


@pytest.mark.parametrize(("platform", "packaged"), [("linux", False), ("macos", False), ("macos", True)])
def test_both_systems_have_the_section_at_the_end(make_window, platform, packaged):
    main = make_window(packaged, platform)
    (section,) = main.settings.findChildren(AboutSection)
    layout = section.parentWidget().layout()
    assert layout.indexOf(section) == layout.count() - 2  # before the stretch
    assert ("git pull" in texts(section)) is not packaged


def test_settings_from_the_menu(make_window):
    main = make_window()
    main.set_busy(True)  # also while Claude works
    main.tray.settings_requested.emit()
    assert main.isVisible() and main.header.settings.isChecked()
    assert main.pages.currentWidget() is main.settings
    main.set_busy(True)
    assert main.header.settings.isEnabled()  # the way back to the chat
    main.header.settings.click()
    assert main.pages.currentWidget() is main.chat


def test_check_for_updates_from_the_menu(make_window):
    main = make_window()
    main.tray.check_updates_requested.emit()
    assert main.isVisible() and main.pages.currentWidget() is main.settings and make_window.checks == [1]


def test_start_at_login_from_the_menu_and_from_settings(make_window):
    main = make_window()
    (section,) = main.settings.findChildren(AppSection)
    login = next(a for a in main.tray.menu.actions() if a.text() == "Abrir al iniciar sesión")
    assert login.isChecked()  # the default
    login.trigger()
    assert make_window.logins == [False] and not section.start_at_login.isChecked()
    assert main.prefs["start_at_login"] is False
    section.start_at_login.setChecked(True)
    assert make_window.logins == [False, True] and login.isChecked()


def test_the_menu_and_the_section_open_the_same_help(make_window):
    main = make_window()
    calls = []
    for name in ("show_about", "release_notes", "report", "open_logs"):
        setattr(main.help, name, lambda name=name: calls.append(name))
    (section,) = main.settings.findChildren(AboutSection)
    for signal in ("about", "release_notes", "report", "logs"):
        getattr(main.tray, f"{signal}_requested").emit()
        getattr(section, f"{signal}_requested").emit()
    assert calls == ["show_about"] * 2 + ["release_notes"] * 2 + ["report"] * 2 + ["open_logs"] * 2


def test_the_buttons_of_the_section_do_not_touch(qapp):
    section = AboutSection("1.2.3", packaged=True)
    section.resize(400, section.sizeHint().height())
    section.show()
    buttons = {b.text(): b for b in section.findChildren(QPushButton)}
    section.close()
    rects = [b.geometry() for b in buttons.values()]
    for i, first in enumerate(rects):  # no two buttons touch (a gap of at least 6 px, in a row or between rows)
        for second in rects[i + 1 :]:
            assert not first.adjusted(-6, -6, 6, 6).intersects(second), (first, second)
    # on a real Mac the style shrinks what the layout sees and the two rows overlap (not offscreen)
    assert all(b.testAttribute(Qt.WA_LayoutUsesWidgetRect) for b in buttons.values())

"""Bypass: the warning that has to be accepted, and when it is remembered after a restart."""

from datetime import date

import pytest
import shiboken6
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QDialog, QLabel

from claude_panel import config
from claude_panel.core import bridge as bridge_mod
from claude_panel.core.text import strip_soft_breaks
from claude_panel.ui import window
from claude_panel.ui.components.bypass_dialog import BypassDialog
from conftest import wait_for
from test_companion import FakeBridge

BYPASS = config.BYPASS_MODE
NOTE = "Permisos: Bypass (recordado) — Estrela actúa sin preguntar"
REMEMBERED = {"permission_mode": BYPASS, "bypass_accepted": "2026-12-08"}


def labels(widget):
    return [strip_soft_breaks(label.text()) for label in widget.findChildren(QLabel)]


# ------------------------------------------------------------ the dialog
def test_activate_needs_the_risks_box(qapp):
    dialog = BypassDialog()
    assert dialog.windowTitle() == "Permiso global (Bypass)"
    assert not dialog.accept_risks.isChecked() and not dialog.activate.isEnabled()
    assert dialog.remember.isChecked()
    dialog.activate.click()  # disabled: nothing happens
    assert dialog.result() != QDialog.Accepted
    dialog.accept_risks.setChecked(True)
    assert dialog.activate.isEnabled()
    dialog.accept_risks.setChecked(False)
    assert not dialog.activate.isEnabled()
    dialog.accept_risks.setChecked(True)
    dialog.activate.click()
    assert dialog.result() == QDialog.Accepted


def test_cancel_is_what_enter_does(qapp):
    dialog = BypassDialog()
    assert dialog.cancel.isDefault() and not dialog.activate.autoDefault()
    dialog.accept_risks.setChecked(True)
    dialog.cancel.click()
    assert dialog.result() == QDialog.Rejected


def test_the_warning_says_what_can_happen(qapp, monkeypatch):
    monkeypatch.setattr(config, "ROOT_PROMPT", "ventana de macOS")
    text = " ".join(labels(BypassDialog()))
    for words in (
        "SIN preguntar",
        "borrar archivos",
        "Ejecutar comandos",
        "enviar mensajes",
        "WhatsApp",
        "Word",
        "Mirar tu pantalla",
        "instrucciones maliciosas",
        "aceptas esas consecuencias",
        "root (ventana de macOS) seguirán pidiendo tu contraseña",
        "«Preguntar»",
        "candado",
    ):
        assert words in text, words
    assert "pkexec" not in text


# ------------------------------------------------------------ the window
@pytest.fixture
def make_window(qapp, monkeypatch):
    made, disk, answers, asked = [], {}, [], []
    chat = {"id": None, "items": []}

    class FakeDBus(QObject):
        position_changed = Signal(str)
        command_requested = Signal(str)

    class ModeBridge(FakeBridge):
        def __init__(self, model, effort, mode, session_id=None, **_provider):
            super().__init__()
            self.permission_mode = self.started_in = mode
            self.changes = []

        def set_permission_mode(self, mode):
            self.permission_mode = mode
            self.changes.append(mode)

    def fake_exec(dialog):
        """Answer as the next entry of `answers` says: None cancels, a bool is «Recordarlo»."""
        asked.append(dialog)
        remember = answers.pop(0)
        if remember is None:
            dialog.cancel.click()
        else:
            dialog.accept_risks.setChecked(True)
            dialog.remember.setChecked(remember)
            dialog.activate.click()
        return dialog.result()

    def save(data):
        disk.clear()
        disk.update(data)

    monkeypatch.setattr(BypassDialog, "exec", fake_exec)
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(config, "APP_BUNDLE", None)
    monkeypatch.setattr(window, "FIRST_PAINT_MS", 0)
    monkeypatch.setattr(window, "WindowDBus", FakeDBus)
    monkeypatch.setattr(window.prefs, "load", lambda: dict(disk))
    monkeypatch.setattr(window.prefs, "save", save)
    monkeypatch.setattr(window.ClaudeAuth, "check", lambda _: None)  # no CLI
    monkeypatch.setattr(window.Tray, "available", staticmethod(lambda: False))
    monkeypatch.setattr(window.macos, "own_the_edges", lambda _: None)
    monkeypatch.setattr(window.active_window, "screen_access", lambda: True)
    monkeypatch.setattr(window.desktop_actions, "accessibility_access", lambda: True)
    monkeypatch.setattr(window.desktop_actions, "typing_ready", lambda: True)
    monkeypatch.setattr(window.last_session, "load", lambda: chat["id"])
    monkeypatch.setattr(window.last_session, "saved_at", lambda: 1.0)  # an old chat: from before the providers existed

    monkeypatch.setattr(window.last_session, "save", lambda _: None)
    monkeypatch.setattr(window.history, "load_transcript", lambda *_: chat["items"])
    monkeypatch.setattr(bridge_mod, "ClaudeBridge", ModeBridge)

    def make(prefs=None):
        if prefs is not None:
            save(prefs)
        made.append(window.MainWindow())
        return made[-1]

    make.disk, make.answers, make.asked, make.chat = disk, answers, asked, chat
    yield make
    for main in made:
        main.hide()
        shiboken6.delete(main)


def show(main):
    main.show()
    assert wait_for(lambda: main._bridge is not None)


def pick(main, mode):
    """Choose a mode in the lock menu, as the user does."""
    next(a for a in main.composer._mode_actions.actions() if a.data() == mode).trigger()


def test_cancel_changes_nothing(make_window):
    main = make_window({"permission_mode": "acceptEdits"})
    show(main)
    make_window.answers.append(None)
    pick(main, BYPASS)
    assert len(make_window.asked) == 1
    assert main.composer.permission_mode == "acceptEdits" and main.bridge.changes == []
    assert make_window.disk == {"permission_mode": "acceptEdits"}


def test_remembered_bypass_survives_a_restart(make_window):
    main = make_window({})
    show(main)
    make_window.answers.append(True)
    pick(main, BYPASS)
    assert main.bridge.changes == [BYPASS]
    assert make_window.disk == {"permission_mode": BYPASS, "bypass_accepted": date.today().isoformat()}
    again = make_window()
    assert again.composer.permission_mode == BYPASS
    show(again)
    assert again.bridge.started_in == BYPASS and again.bridge.changes == []  # no reconnection
    assert len(make_window.asked) == 1  # accepted once


def test_without_remember_bypass_ends_with_the_app(make_window):
    main = make_window({"permission_mode": "acceptEdits"})
    show(main)
    make_window.answers.append(False)
    pick(main, BYPASS)
    assert main.bridge.changes == [BYPASS] and main.composer.permission_mode == BYPASS
    assert make_window.disk == {"permission_mode": "acceptEdits"}
    assert make_window().composer.permission_mode == "acceptEdits"


def test_leaving_bypass_is_remembered_and_entering_it_warns_again(make_window):
    main = make_window(REMEMBERED)
    show(main)
    pick(main, "default")
    assert make_window.disk["permission_mode"] == "default"
    assert make_window().composer.permission_mode == "default"
    make_window.answers.append(False)  # an old acceptance does not skip the warning, nor remember this one
    pick(main, BYPASS)
    assert len(make_window.asked) == 1
    assert make_window().composer.permission_mode == "default"


def test_accepting_again_without_remember_forgets_the_remembered_one(make_window):
    main = make_window(REMEMBERED)
    show(main)
    make_window.answers.append(False)
    main.change_mode(BYPASS)  # the lock menu does not repeat the current mode; the method must still hold
    assert main.composer.permission_mode == BYPASS  # for this run
    assert "bypass_accepted" not in make_window.disk
    assert make_window().composer.permission_mode == "default"


@pytest.mark.parametrize(
    "saved",
    [{"permission_mode": BYPASS}, {"permission_mode": "yolo", "bypass_accepted": "2026-12-08"}],
    ids=["never accepted", "unknown mode"],
)
def test_starts_asking(make_window, saved):
    main = make_window(saved)
    assert main.composer.permission_mode == "default"
    show(main)
    assert main.bridge.started_in == "default"
    assert NOTE not in labels(main.chat)


def test_a_remembered_bypass_is_shown_by_the_lock_and_writes_no_note_in_the_chat(make_window):
    main = make_window(REMEMBERED)
    assert "Bypass" in main.composer.mode.toolTip()  # the lock says it
    show(main)
    assert NOTE not in labels(main.chat)
    assert not [t for t in labels(main.chat) if t.startswith("Permisos:")]
    main.hide()
    main.show()
    assert NOTE not in labels(main.chat)


def test_changing_the_mode_writes_no_note_in_the_chat(make_window):
    main = make_window()
    show(main)
    next(a for a in main.composer._mode_actions.actions() if a.data() == "acceptEdits").trigger()
    assert main.composer.permission_mode == "acceptEdits"
    assert not [t for t in labels(main.chat) if t.startswith("Permisos:")]

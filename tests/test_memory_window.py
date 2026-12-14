"""Los disparadores de la memoria en la ventana: repasar al cambiar de chat, a los 10 min y al arrancar."""

import pytest
import shiboken6
from PySide6.QtWidgets import QLabel

from claude_panel import config
from claude_panel.core import bridge as bridge_mod
from claude_panel.core import codex_bridge
from claude_panel.core.memory import MemoryStore
from claude_panel.core.text import strip_soft_breaks
from claude_panel.ui import app_updates, window
from claude_panel.ui.components.messages import Note
from test_companion import FakeBridge


class MemoryBridge(FakeBridge):
    """The FakeBridge of the other tests plus what the window asks of the real one for the memory."""

    def __init__(self, model, effort, mode, session_id=None, **provider):
        super().__init__()
        self.session_id = session_id
        self.born_with = provider  # {provider}
        self.switches = []
        self.reviews, self.review_providers, self.resumed = [], [], []
        self.memory, self.memory_enabled = None, None
        self.skills_disabled, self.learned_from_previous = [], False

    def new_session(self):
        super().new_session()
        self.session_id = None

    def resume(self, session_id):
        super().resume(session_id)
        self.session_id = session_id
        self.resumed.append(session_id)

    def set_provider(self, provider, model, effort):
        super().set_provider(provider, model, effort)
        self.switches.append((provider, model, effort))
        self.session_id = None

    def set_model(self, model):
        self.changes = [*getattr(self, "changes", []), ("model", model)]

    def set_effort(self, effort):
        self.changes = [*getattr(self, "changes", []), ("effort", effort)]

    def review_memory(self, session_id, provider=None):
        self.reviews.append(session_id)
        self.review_providers.append(provider.id if provider else None)

    def relink_skills(self):
        pass

    def request_mcp_status(self):
        pass


@pytest.fixture
def make_window(qapp, monkeypatch, tmp_path):
    disk = {}
    monkeypatch.setattr(window.prefs, "load", lambda: dict(disk))
    monkeypatch.setattr(window.prefs, "save", lambda data: (disk.clear(), disk.update(data)))
    monkeypatch.setattr(window.ClaudeAuth, "check", lambda _: None)  # no CLI
    monkeypatch.setattr(window.MainWindow, "_restore_last_chat", lambda _: None)
    monkeypatch.setattr(window.last_session, "save", lambda _: None)
    monkeypatch.setattr(window.history, "load_transcript", lambda *_: [])
    monkeypatch.setattr(window.active_window, "screen_access", lambda: True)
    monkeypatch.setattr(window.desktop_actions, "accessibility_access", lambda: True)
    monkeypatch.setattr(window.desktop_actions, "typing_ready", lambda: True)
    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(config, "APP_BUNDLE", None)
    monkeypatch.setattr(window.Tray, "available", staticmethod(lambda: False))
    monkeypatch.setattr(window.macos, "own_the_edges", lambda _: None)
    monkeypatch.setattr(app_updates.UpdateFlow, "check_if_due", lambda self: None)
    monkeypatch.setattr(bridge_mod, "ClaudeBridge", MemoryBridge)
    monkeypatch.setattr(codex_bridge, "CodexBridge", MemoryBridge)  # never the Codex of whoever runs the tests
    made = []

    def make(prefs=None):
        disk.clear()
        disk.update(prefs or {})
        made.append(window.MainWindow())
        return made[-1]

    make.disk = disk
    yield make
    for main in made:
        shiboken6.delete(main)


def notes(win):
    found = []
    for index in range(win.chat._list.count()):
        widget = win.chat._list.itemAt(index).widget()
        if isinstance(widget, Note):
            found.append(strip_soft_breaks(widget.findChildren(QLabel)[1].text()))
    return found


def test_the_memory_is_on_from_the_factory_and_the_bridge_gets_it(make_window):
    win = make_window()
    assert win._memory_on() is True
    bridge = win._ensure_bridge()
    assert bridge.memory is win.memory and bridge.memory_enabled is True
    assert isinstance(win.memory, MemoryStore) and win.memory.path.parent == config.MEMORY_DIR


def test_the_bridge_is_told_when_the_memory_was_turned_off(make_window):
    win = make_window({"memory_enabled": False})
    assert win._ensure_bridge().memory_enabled is False


def test_a_new_chat_reviews_the_chat_that_ends(make_window):
    win = make_window()
    win._ensure_bridge().session_id = "chat-1"
    win.new_chat()
    assert win.bridge.reviews == ["chat-1"] and win.bridge.session_id is None
    win.new_chat()  # nothing was said in this one: no id, nothing to review
    assert win.bridge.reviews == ["chat-1"]


def test_opening_another_chat_reviews_the_one_that_was_open(make_window):
    win = make_window()
    win._ensure_bridge().session_id = "chat-1"
    win.open_session("chat-2")
    assert win.bridge.reviews == ["chat-1"] and win.bridge.resumed == ["chat-2"]
    win.open_session("chat-2")  # the same one again: not a chat that ends
    assert win.bridge.reviews == ["chat-1"]


def test_logging_in_starts_a_new_chat_that_reviews_the_old_one(make_window):
    from claude_panel.core.account import AccountStatus

    win = make_window()
    win._ensure_bridge().session_id = "chat-1"
    win.account = AccountStatus(False, "", "", "")
    win._on_account(AccountStatus(True, "a@b.c", "pro", "Cuenta"))
    assert win.bridge.reviews == ["chat-1"]


def test_with_the_memory_off_nothing_is_reviewed(make_window):
    win = make_window({"memory_enabled": False})
    win._ensure_bridge().session_id = "chat-1"
    win.new_chat()
    win._ensure_bridge().session_id = "chat-2"
    win.open_session("chat-3")
    win._on_memory_idle()
    win.memory.pending.append("chat-9")
    win._review_pending()
    assert win.bridge.reviews == []


def test_the_idle_timer_is_10_minutes_and_restarts_with_the_use(make_window):
    win = make_window()
    assert win._memory_idle.interval() == 10 * 60 * 1000 and win._memory_idle.isSingleShot()
    win._memory_idle.stop()
    win._dispatch("hola", [])
    assert win._memory_idle.isActive()
    win._memory_idle.stop()
    win._on_finished("")
    assert win._memory_idle.isActive()


def test_ten_minutes_without_use_reviews_the_open_chat(make_window):
    win = make_window()
    win._ensure_bridge().session_id = "chat-1"
    win._on_memory_idle()
    assert win.bridge.reviews == ["chat-1"]


def test_a_chat_in_progress_is_not_reviewed_by_the_timer(make_window):
    win = make_window()
    win._ensure_bridge().session_id = "chat-1"
    win.set_busy(True)
    win._memory_idle.stop()
    win._on_memory_idle()
    assert win.bridge.reviews == [] and win._memory_idle.isActive()  # it waits another 10 minutes


def test_closing_leaves_the_chat_pending_and_calls_nobody(make_window):
    win = make_window()
    win._ensure_bridge().session_id = "chat-1"
    win.shutdown()
    assert win.bridge.reviews == [] and win.memory.pending == ["chat-1"]
    assert MemoryStore(win.memory.path).pending == ["chat-1"]  # it is on disk for the next start


def test_closing_with_the_memory_off_leaves_nothing_pending(make_window):
    win = make_window({"memory_enabled": False})
    win._ensure_bridge().session_id = "chat-1"
    win.shutdown()
    assert win.memory.pending == []


def test_closing_without_a_chat_leaves_nothing_pending(make_window):
    win = make_window()
    win._ensure_bridge()
    win.shutdown()
    assert win.memory.pending == []


def test_the_next_start_reviews_the_pending_chats_each_with_its_own_provider(make_window):
    from claude_panel.core import chat_providers

    chat_providers.remember("11111111-aaaa", "claude")
    chat_providers.remember("22222222-bbbb", "deepseek")
    win = make_window({"provider": "claude"})
    win.memory.add_pending("11111111-aaaa")
    win.memory.add_pending("22222222-bbbb")
    win._ensure_bridge()
    win._review_pending()
    assert win.bridge.reviews == ["11111111-aaaa", "22222222-bbbb"]
    assert win.bridge.review_providers == ["claude", "deepseek"]  # never the active one for a chat of another


def test_a_chat_is_reviewed_with_the_provider_that_held_it(make_window):
    from claude_panel.core import chat_providers

    chat_providers.remember("11111111-aaaa", "claude")
    win = make_window({"provider": "deepseek"})
    win._ensure_bridge()
    win._review_memory("11111111-aaaa")
    assert win.bridge.review_providers == ["claude"]  # not the active DeepSeek


def test_a_pending_chat_nobody_can_place_is_dropped_not_sent_anywhere(make_window):
    win = make_window()
    win.memory.add_pending("33333333-cccc")  # no record of its provider
    win._ensure_bridge()
    win._review_pending()
    assert win.bridge.reviews == [] and win.memory.pending == []


def test_the_pending_review_is_scheduled_when_the_bridge_starts(make_window, monkeypatch):
    seen = []
    monkeypatch.setattr(window.QTimer, "singleShot", staticmethod(lambda ms, fn: seen.append((ms, fn))))
    win = make_window()
    win._ensure_bridge()
    assert (window.PENDING_REVIEW_MS, win._review_pending) in seen


def test_the_note_says_what_was_learned(make_window):
    win = make_window()
    win._ensure_bridge()
    win._on_learned("Es diseñador")
    assert notes(win) == ["Aprendí: Es diseñador"]


def test_the_note_of_a_review_of_the_previous_chat_says_so(make_window):
    win = make_window()
    win._ensure_bridge().learned_from_previous = True
    win._on_learned("Es diseñador")
    assert notes(win) == ["Aprendí del chat anterior: Es diseñador"]


def test_the_note_waits_for_the_answer_in_progress_to_end(make_window):
    win = make_window()
    win._ensure_bridge()
    win.set_busy(True)
    win._on_delta("Hola, te cuento")
    win._on_learned("Es diseñador")
    assert notes(win) == []  # add_note would cut the answer
    win._on_finished("")
    assert notes(win) == ["Aprendí: Es diseñador"]


def test_notes_that_waited_come_in_order_and_only_once(make_window):
    win = make_window()
    win._ensure_bridge()
    win.set_busy(True)
    win._on_learned("Uno")
    win._on_learned("Dos")
    win._on_finished("")
    win._on_finished("")
    assert notes(win) == ["Aprendí: Uno", "Aprendí: Dos"]


def test_with_the_memory_off_the_note_does_not_come(make_window):
    win = make_window({"memory_enabled": False})
    win._ensure_bridge()
    win._on_learned("Es diseñador")
    assert notes(win) == []


def test_turning_it_off_drops_the_notes_that_waited_and_tells_the_bridge(make_window):
    win = make_window()
    win._ensure_bridge()
    win.set_busy(True)
    win._on_learned("Es diseñador")
    win._set_memory_enabled(False)
    win._on_finished("")
    assert notes(win) == [] and win.bridge.memory_enabled is False and make_window.disk["memory_enabled"] is False
    win._set_memory_enabled(True)
    assert win._memory_on() and win.bridge.memory_enabled is True


def test_the_icon_of_the_note_exists():
    from claude_panel.theme import icons

    assert "sparkles" in icons.PATHS and icons.svg_markup("sparkles", "#fff").startswith("<svg")

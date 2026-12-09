"""Main window: frameless card that wires the bridge to the views.

It owns no business logic: it reacts to ClaudeBridge signals and to the
components' signals, and decides what to show.
"""

import os
import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QCursor,
    QDesktopServices,
    QGuiApplication,
    QIcon,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from claude_panel import config
from claude_panel.core import history, last_session, prefs, skills, updates, window_size
from claude_panel.core.account import AccountStatus
from claude_panel.core.memory import MemoryStore
from claude_panel.core.usage import read_cache
from claude_panel.system import active_window, bundle, desktop_actions, kwin_watch, login_item, macos
from claude_panel.system.capture import RegionCapture
from claude_panel.system.claude_auth import ClaudeAuth
from claude_panel.system.notify import notify
from claude_panel.system.window_dbus import WindowDBus
from claude_panel.theme.palette import ACCENT, ERROR_TEXT, GREEN, MUTED, RED, SHADOW, YELLOW
from claude_panel.ui import app_updates, help_actions
from claude_panel.ui.capture_cover import CaptureCover
from claude_panel.ui.components.about_section import AboutSection
from claude_panel.ui.components.activity import ActivityIndicator, QueueBar, elapsed_text
from claude_panel.ui.components.app_section import AppSection
from claude_panel.ui.components.bypass_dialog import BypassDialog
from claude_panel.ui.components.composer import Composer
from claude_panel.ui.components.header import Header
from claude_panel.ui.components.login_card import LoginCard
from claude_panel.ui.components.memory_section import MemorySection
from claude_panel.ui.components.permission_card import PermissionCard
from claude_panel.ui.components.skills_section import SkillsSection
from claude_panel.ui.components.tray import Tray
from claude_panel.ui.components.usage import UsageStrip
from claude_panel.ui.helpers import no_window_drag
from claude_panel.ui.views.chat_view import ChatView
from claude_panel.ui.views.history_view import HistoryView
from claude_panel.ui.views.settings_view import SettingsView

CHAT_PAGE, HISTORY_PAGE, SETTINGS_PAGE = 0, 1, 2
IDLE_SUSPEND_MS = 5 * 60 * 1000  # stop the claude CLI after 5 min without use
SHOW_ELAPSED_AFTER_S = 5  # long steps show "trabajando · 42 s" so the app does not look frozen
SAVE_DELAY_MS = 800  # save a drag or a stretch once it ends, not every pixel
MEMORY_IDLE_MS = 10 * 60 * 1000  # 10 min without use: the chat is over for the memory (it is reviewed)
PENDING_REVIEW_MS = 5000  # chats left pending when the app closed are reviewed once the start is over
FIRST_PAINT_MS = 150  # let the window paint before restoring the last chat
NOTICE_CHECK_MS = 2000  # macOS: by then a notification it is going to show is on screen
JUST_ACTIVATED_S = 0.4  # macOS: an activation this recent came from opening the app, not from the user's focus
CLICK_TAKES_FOCUS_S = 0.4  # macOS: a focus lost this recently was taken by the click on the menu bar icon
FIRST_CHECK_MS = 5000  # packaged app: look for a new version once the start is over
NOTICE_DELAY_MS = 1500  # packaged app: say it was updated once the menu bar icon is there
MOVE_TITLE = "Mueve Claude Panel a Aplicaciones"


_RESIZE_CURSORS = {
    Qt.LeftEdge: Qt.SizeHorCursor,
    Qt.RightEdge: Qt.SizeHorCursor,
    Qt.TopEdge: Qt.SizeVerCursor,
    Qt.BottomEdge: Qt.SizeVerCursor,
    Qt.LeftEdge | Qt.TopEdge: Qt.SizeFDiagCursor,
    Qt.RightEdge | Qt.BottomEdge: Qt.SizeFDiagCursor,
    Qt.RightEdge | Qt.TopEdge: Qt.SizeBDiagCursor,
    Qt.LeftEdge | Qt.BottomEdge: Qt.SizeBDiagCursor,
}


class MainWindow(QWidget):
    _typing_setup = None  # Linux: the pkexec process that sets ydotool up while it runs

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Claude")
        self.setWindowIcon(QIcon(str(config.APP_ICON)))
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        if config.PLATFORM == "macos":  # on Linux the KWin rule keeps it above
            self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setMouseTracking(True)
        self.setMinimumSize(window_size.MIN_WIDTH + 2 * SHADOW, window_size.SMALLEST_HEIGHT + 2 * SHADOW)
        self.prefs = prefs.load()
        # The app picks its size (Ajustes > Ventana). It is docked top-right by scripts/toggle.sh
        # (KWin) on Linux and by `_place` on macOS.
        self._width_key = self.prefs.get("window_width", window_size.DEFAULT_WIDTH)
        self._height_mode = self.prefs.get("window_height", window_size.DEFAULT_HEIGHT)
        self._fixed_height = int(self.prefs.get("window_fixed_height", window_size.MIN_HEIGHT))
        self._custom_width = self.prefs.get("window_custom_width")  # None = use the preset
        self._requested_size = (0, 0)
        self._placed: tuple[int, int] | None = None  # macOS: where the app itself put the window
        self._docked = False  # macOS: that is the default top-right, not a spot the user chose
        self._save_pos_timer = QTimer(self)
        self._save_pos_timer.setSingleShot(True)
        self._save_pos_timer.setInterval(SAVE_DELAY_MS)
        self._save_pos_timer.timeout.connect(self._remember_position)
        self.capture_cover = CaptureCover(self)  # out of the way of the captures Claude takes
        self._closed = False  # the CLI was already stopped
        self._claude_started = False  # no CLI until the window is first shown (see showEvent)
        self._resizing: tuple | None = None  # macOS: (edges, geometry, pointer) while stretching
        self._by_hand = False  # the user pressed an edge: the sizes that follow are theirs, not KWin's
        self._activated_at = float("-inf")  # when the window last got the focus
        self._lost_focus_at = float("-inf")  # and when it last lost it
        self.tray: Tray | None = None  # menu bar icon (macOS)
        self._unseen: tuple[str, str] | None = None  # notification posted, not yet known to be on screen
        self.move_notice: QMessageBox | None = None  # packaged app run from the .dmg
        self.update_flow: app_updates.UpdateFlow | None = None  # packaged app, well placed
        self._app_section: AppSection | None = None
        model = self.prefs.get("model", self.prefs.get("modelo", config.DEFAULT_MODEL))
        effort = self.prefs.get("effort", self.prefs.get("esfuerzo", config.DEFAULT_EFFORT))
        mode = prefs.startup_mode(self.prefs)
        self._mode = mode
        self._bypass_remembered = mode == config.BYPASS_MODE  # said in the chat when it first shows
        self._last_limits_event = 0.0
        self._queue: list[tuple[str, list, list]] = []  # (text, payload, thumbnails) written while busy
        self.account: AccountStatus | None = None  # None = not checked yet
        self._login_card: LoginCard | None = None
        self._reconnect_after_check = False

        self._model, self._effort = model, effort
        self.memory = MemoryStore()  # what the panel learned about the user (core/memory.py)
        self._learned: list[str] = []  # «Aprendí…» notes waiting for the answer in progress to end
        self._bridge = None  # created right after the window shows (see _ensure_bridge)
        self._resume_id: str | None = None  # chat the bridge resumes when it is created

        self._build(model, effort)
        no_window_drag(self)  # move only from the header (header.py), resize from the edges
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(30)  # many messages at once: resize only once
        self._fit_timer.timeout.connect(self._fit_size)
        self._save_size_timer = QTimer(self)
        self._save_size_timer.setSingleShot(True)
        self._save_size_timer.setInterval(SAVE_DELAY_MS)
        self._save_size_timer.timeout.connect(self._save_manual_size)
        self.chat.verticalScrollBar().rangeChanged.connect(self._fit_timer.start)
        self.pages.currentChanged.connect(self._fit_timer.start)
        self.settings.set_window_size(self._width_key, self._height_mode)
        self.settings.window_size_changed.connect(self._set_window_size)
        self._fit_size()
        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.setInterval(IDLE_SUSPEND_MS)
        self._idle.timeout.connect(self._on_idle)
        self._memory_idle = QTimer(self)
        self._memory_idle.setSingleShot(True)
        self._memory_idle.setInterval(MEMORY_IDLE_MS)
        self._memory_idle.timeout.connect(self._on_memory_idle)
        self.capture = RegionCapture(self)
        self.capture.done.connect(self._capture_done)
        if config.PLATFORM == "linux":  # KWin tells us where the user left the window
            self.window_dbus = WindowDBus(self)
            self.window_dbus.position_changed.connect(self._save_position)
            self.window_dbus.command_requested.connect(self._run_command)
        self.auth = ClaudeAuth(self)
        self.auth.status_ready.connect(self._on_account)
        self.auth.login_finished.connect(self._after_login)
        self.auth.logout_finished.connect(self.auth.check)
        activate = macos.activate_app if config.PLATFORM == "macos" else lambda: None
        self.help = help_actions.Help(self, self.auth, QDesktopServices.openUrl, activate)
        if Tray.available():  # macOS menu bar, Plasma system tray
            self._build_menu_bar()
        if config.PLATFORM == "macos" and config.APP_BUNDLE:
            self._build_app_section()
        self._build_memory_section()
        self._build_skills_section()
        self._build_about_section()

        self._refresh_limits_from_cache()
        timer = QTimer(self)
        timer.timeout.connect(self._refresh_limits_from_cache)
        timer.start(60_000)

        self._status_text, self._status_color, self._status_since = "", MUTED, time.monotonic()
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick_status)
        self._clock.start(1000)
        self.set_status("conectando", YELLOW)
        self.chat.show_welcome()
        self.composer.focus()
        self._idle.start()

    # ------------------------------------------------------------ layout
    def _build(self, model: str, effort: str) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        card = self._card = QFrame()
        card.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(SHADOW * 2)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 150))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)
        card.installEventFilter(self)  # drop the resize cursor when the pointer enters the card
        root = QVBoxLayout(card)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)

        self.header = Header()
        # Only a real True: with the eye on, Claude looks at the screen without asking.
        self.header.companion.setChecked(self.prefs.get("companion") is True)
        self.header.companion_toggled.connect(self._set_companion)
        self.header.history_toggled.connect(self.toggle_history)
        self.header.settings_toggled.connect(self.toggle_settings)
        self.header.new_chat.connect(self.new_chat)
        self.header.close_requested.connect(self.dismiss)
        self.usage = UsageStrip()
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background:#33322f;")

        self.pages = QStackedWidget()
        self.chat = ChatView()
        self.history = HistoryView()
        self.history.session_chosen.connect(self.open_session)
        self.settings = SettingsView()
        self.settings.login_requested.connect(self.auth_login)
        self.settings.logout_requested.connect(self.auth_logout)
        self.settings.mcp_refresh_requested.connect(lambda: self.bridge.request_mcp_status())
        self.settings.auto_read_only.setChecked(self.prefs.get("auto_read_only", True))
        self.settings.auto_read_only_changed.connect(self._set_auto_read_only)
        self.settings.screen_settings_requested.connect(self._open_screen_settings)
        if config.PLATFORM == "macos":
            self.settings.accessibility_settings_requested.connect(self._open_accessibility_settings)
            self.settings.permissions_reset_requested.connect(self._reset_permissions)
        else:
            self.settings.typing_setup_requested.connect(self._enable_typing)
        self.pages.addWidget(self.chat)
        self.pages.addWidget(self.history)
        self.pages.addWidget(self.settings)

        self.activity = ActivityIndicator()
        self.queued = QueueBar()
        self.queued.cancel_requested.connect(self._cancel_queue)
        self.composer = Composer(model, effort, self._mode)
        self.composer.submitted.connect(self.send)
        self.composer.stop_requested.connect(self.stop)
        self.composer.capture_requested.connect(self.start_capture)
        self.composer.model_changed.connect(self.change_model)
        self.composer.effort_changed.connect(self.change_effort)
        self.composer.mode_changed.connect(self.change_mode)

        for w in (self.header, self.usage, line):
            root.addWidget(w)
        root.addWidget(self.pages, 1)
        root.addWidget(self.activity)
        root.addWidget(self.queued)
        root.addWidget(self.composer)

    # ------------------------------------------------------------ menu bar (macOS) or system tray (Linux)
    def _build_menu_bar(self) -> None:
        """With the icon, the app stays running when the window is closed."""
        mac = config.PLATFORM == "macos"
        click, popup = (macos.secondary_click, macos.popup_menu) if mac else (lambda: False, None)
        self.tray = Tray(config.APP_ICON, click, popup, bool(config.APP_BUNDLE), self)
        self.tray.toggle_requested.connect(self.toggle_window)
        self.tray.open_requested.connect(self.show_window)
        self.tray.new_chat_requested.connect(self._new_chat_from_menu)
        self.tray.settings_requested.connect(self.show_settings)
        self.tray.check_updates_requested.connect(self._check_updates_from_menu)
        self.tray.start_at_login_toggled.connect(self._set_start_at_login)
        self._connect_help(
            self.tray.about_requested,
            self.tray.release_notes_requested,
            self.tray.report_requested,
            self.tray.logs_requested,
        )
        self.tray.quit_requested.connect(self.quit_app)
        self.tray.message_clicked.connect(self._notification_clicked)
        if not mac:
            self.header.set_close_hint("Ocultar (sigue en la bandeja del sistema)")
            return
        self.header.set_close_hint("Ocultar (sigue en la barra de menús)")
        QShortcut(QKeySequence(QKeySequence.Close), self, self.dismiss)  # Cmd+W
        QShortcut(QKeySequence(QKeySequence.Quit), self, self.quit_app)  # Cmd+Q

    # ------------------------------------------------------------ about and help
    def _build_memory_section(self) -> None:
        """Ajustes > «Lo que el panel sabe de ti»: the switch and what was learned (core/memory.py)."""
        section = self.memory_section = MemorySection(self._memory_on())
        section.enabled_changed.connect(self._set_memory_enabled)
        section.edit_requested.connect(self._edit_memory)
        section.forget_requested.connect(self._forget_memory)
        section.clear_requested.connect(self._clear_memory)
        self.settings.add_section(section)
        self._refresh_memory()

    def _refresh_memory(self) -> None:
        self.memory_section.set_facts(list(self.memory.facts))

    def _edit_memory(self, key: str, text: str) -> None:
        self.memory.edit(key, text)
        self._refresh_memory()

    def _forget_memory(self, key: str) -> None:
        self.memory.forget(key)
        self._refresh_memory()

    def _clear_memory(self) -> None:
        self.memory.clear()
        self._refresh_memory()

    def _build_skills_section(self) -> None:
        """Ajustes > Skills: the built-in ones and the user's own (core/skills.py), before «Acerca de»."""
        section = self.skills_section = SkillsSection(config.PLATFORM)
        section.skill_toggled.connect(self._set_skill_enabled)
        section.import_requested.connect(self._import_skill)
        section.delete_requested.connect(self._delete_skill)
        self.settings.add_section(section)
        self._refresh_skills()

    def _refresh_skills(self) -> None:
        built_in = [s for s in skills.list_skills(config.PLATFORM) if s.builtin]
        self.skills_section.set_skills(built_in + skills.list_user_skills(), set(self.prefs.get("skills_disabled", [])))

    def _apply_skills_to_bridge(self) -> None:
        """The session links are rebuilt now; Claude picks the skills up from the next chat."""
        if self._bridge is not None:
            self._bridge.skills_disabled = list(self.prefs.get("skills_disabled", []))
            self._bridge.relink_skills()

    def _set_skill_enabled(self, name: str, enabled: bool) -> None:
        disabled = [n for n in self.prefs.get("skills_disabled", []) if n != name]
        if not enabled:
            disabled.append(name)
        self._save_pref("skills_disabled", disabled)
        self._apply_skills_to_bridge()

    def _import_skill(self, folder: str) -> None:
        try:
            skill = skills.import_skill(Path(folder))
        except (skills.SkillError, OSError) as error:
            self.skills_section.show_message(f"No pude agregarla: {error}")
            return
        self.skills_section.show_message(f"«{skill.name}» agregada. La verá Claude desde el próximo chat.")
        self._refresh_skills()
        self._apply_skills_to_bridge()

    def _delete_skill(self, name: str) -> None:
        skills.delete_skill(name)
        if name in self.prefs.get("skills_disabled", []):
            self._save_pref("skills_disabled", [n for n in self.prefs["skills_disabled"] if n != name])
        self.skills_section.show_message(f"«{name}» borrada.")
        self._refresh_skills()
        self._apply_skills_to_bridge()

    def _build_about_section(self) -> None:
        section = AboutSection(config.VERSION, packaged=config.APP_BUNDLE is not None)
        self.settings.add_section(section)
        self._connect_help(
            section.about_requested,
            section.release_notes_requested,
            section.report_requested,
            section.logs_requested,
        )

    def _connect_help(self, about, release_notes, report, logs) -> None:
        about.connect(lambda: self.help.show_about())
        release_notes.connect(lambda: self.help.release_notes())
        report.connect(lambda: self.help.report())
        logs.connect(lambda: self.help.open_logs())

    def show_settings(self) -> None:
        self.show_window()
        self.header.settings.setEnabled(True)  # also while Claude works: the same button leads back
        self.header.settings.setChecked(True)

    def _check_updates_from_menu(self) -> None:
        self.show_settings()
        if self.update_flow:  # not from the .dmg: the section says why
            self.update_flow.check_now()
        if self._app_section:
            self.settings.reveal(self._app_section)

    # ------------------------------------------------------------ the packaged app (macOS)
    def _build_app_section(self) -> None:
        """What the install script did by hand: start at login, and updates."""
        section = self._app_section = AppSection(config.VERSION)
        self.settings.add_section(section)
        if bundle.is_misplaced(config.APP_BUNDLE):
            section.disable(f"{MOVE_TITLE} para recibir actualizaciones.")
            if self.tray:
                self.tray.disable_app_options()
            return
        start_at_login = self.prefs.get("start_at_login", True) is not False
        section.set_start_at_login(start_at_login)
        if self.tray:
            self.tray.set_start_at_login(start_at_login)
        section.login_toggled.connect(self._set_start_at_login)
        from claude_panel.system.updater import Updater  # only the packaged app updates itself

        source = updates.source(os.environ)
        self.update_flow = app_updates.UpdateFlow(
            Updater(config.VERSION, source, config.CACHE_DIR, config.APP_BUNDLE),
            section,
            self.header,
            current=config.VERSION,
            prefs=self.prefs,
            save_pref=self._save_pref,
            is_busy=lambda: self.composer.busy,
            quit_app=self.quit_app,  # aboutToQuit runs shutdown(), which stops the CLI
            is_writable=lambda: bundle.is_writable(config.APP_BUNDLE),
            open_url=lambda url: QDesktopServices.openUrl(QUrl(url)),
            can_restart_hidden=self._can_restart_hidden,
            parent=self,
        )
        QTimer.singleShot(FIRST_CHECK_MS, self.update_flow.check_if_due)
        if self.prefs.get("updated_from"):
            QTimer.singleShot(NOTICE_DELAY_MS, self._announce_update)

    def _can_restart_hidden(self) -> bool:
        """Nobody would notice, and nothing would be lost: out of sight, Claude idle, no draft."""
        about = self.help.dialog
        shown = self.isVisible() or (about is not None and about.isVisible())
        return not (shown or self.composer.busy or self.composer.has_draft())

    def _announce_update(self) -> None:
        before = self.prefs.get("updated_from")
        self._save_pref("updated_from", None)
        if before and updates.is_newer(config.VERSION, before):  # not if it had to go back
            self._post_notification("Claude Panel", f"Claude Panel se actualizó a {config.VERSION}")

    def _set_start_at_login(self, enabled: bool) -> None:
        """From Ajustes or from the menu bar: the other one shows it too."""
        if self._app_section:
            self._app_section.set_start_at_login(enabled)
        if self.tray:
            self.tray.set_start_at_login(enabled)
        self._save_pref("start_at_login", enabled)
        try:
            login_item.set_enabled(enabled, config.APP_BUNDLE)
        except OSError as error:
            self.show_error(f"No pude cambiar el arranque al iniciar sesión: {error}")

    def show_move_notice(self) -> None:
        self.move_notice = QMessageBox(QMessageBox.Information, "Claude Panel", MOVE_TITLE, QMessageBox.Ok, self)
        self.move_notice.setInformativeText(
            "Arrástrala a la carpeta Aplicaciones y ábrela desde allí. Mientras tanto no se actualiza "
            "ni se abre al iniciar sesión."
        )
        self.move_notice.open()

    def show_window(self) -> None:
        if not self.isVisible() and config.PLATFORM == "macos":
            self._place()
        away = self.isMinimized() or not self.isVisible()
        self.showNormal()
        if config.PLATFORM == "linux" and away:  # Wayland: an app cannot unminimize nor focus itself
            kwin_watch.run_once(kwin_watch.show_script(os.getpid()))
        self._bring_to_front()
        self.composer.focus()

    def _bring_to_front(self) -> None:
        self.raise_()
        self.activateWindow()
        if config.PLATFORM == "macos":
            macos.activate_app()

    def toggle_window(self) -> None:
        """Like scripts/toggle.sh: hide it if it is in front, else bring it there."""
        in_front = self.isVisible() and not self.isMinimized()
        if config.PLATFORM == "macos":
            # Shown without the keyboard: focus it, do not hide it. But macOS 27 takes the keyboard
            # away on the click on the icon, before telling us: one lost just now still counts.
            had_it = self.isActiveWindow() and macos.app_is_active()
            in_front = in_front and (had_it or time.monotonic() - self._lost_focus_at < CLICK_TAKES_FOCUS_S)
        else:  # clicking the tray icon may take the focus too
            in_front = in_front and (
                self.isActiveWindow() or time.monotonic() - self._lost_focus_at < CLICK_TAKES_FOCUS_S
            )
        if in_front:
            self._put_away()
        else:
            self.show_window()

    def reopen(self) -> None:
        """macOS: the .app was opened again (a shortcut, Spotlight): show or hide.

        The system activates the app before telling us, so a window that was behind
        already looks focused: only one that had the focus before that is hidden.
        """
        if time.monotonic() - self._activated_at < JUST_ACTIVATED_S:
            self.show_window()
        else:
            self.toggle_window()

    def dismiss(self) -> None:
        """The ✕ and Cmd+W: with a menu bar icon the window only hides."""
        if self.tray:
            self._put_away()
        else:
            self.close()

    def _put_away(self) -> None:
        """The user hides the window: on macOS the keyboard goes back to the app they came from.

        On Linux it is minimized (the KWin rule keeps it off the taskbar): hidden, scripts/toggle.sh
        (Meta+C) would not find it.
        """
        if config.PLATFORM == "macos":
            self.hide()
            macos.hide_app()
        else:
            self.showMinimized()

    def quit_app(self) -> None:
        """«Salir» and Cmd+Q. A downloaded update goes in now, if the user chose that."""
        if self.update_flow:
            self.update_flow.install_on_quit()
        QApplication.quit()

    def _run_command(self, name: str) -> None:
        """Linux: an option of the menu of the icon in the KDE top bar (scripts/toggle.sh)."""
        if name == "new-chat":
            self._new_chat_from_menu()
        elif name == "settings":
            self.show_settings()
        elif name == "quit":
            self.quit_app()

    def _new_chat_from_menu(self) -> None:
        self.show_window()
        self.new_chat()

    def _place(self) -> None:
        screens = QGuiApplication.screens()
        areas = [screen.availableGeometry().getRect() for screen in screens]
        pointer = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        saved = self.prefs.get("window_pos")
        saved = window_size.parse_position(",".join(map(str, saved))) if isinstance(saved, list) else None
        size, current = (self.width(), self.height()), screens.index(pointer) if pointer in screens else 0
        self._placed = window_size.place(saved, size, areas, current)
        self._docked = self._placed == window_size.place(None, size, areas, current)
        self.move(*self._placed)

    def _remember_position(self) -> None:
        """macOS: keep where the user dragged the window (not where the app put it)."""
        position = (self.x(), self.y())
        if position != self._placed:
            self._placed = None
            self._save_position(f"{position[0]},{position[1]}")

    def moveEvent(self, e):
        if config.PLATFORM == "macos" and self.isVisible():
            self._save_pos_timer.start()
        super().moveEvent(e)

    @property
    def bridge(self):
        return self._ensure_bridge()

    def _ensure_bridge(self):
        """Import the SDK and start the CLI lazily: the window appears ~0.5 s sooner."""
        if self._bridge is None:
            from claude_panel.core.bridge import ClaudeBridge

            self._bridge = ClaudeBridge(self._model, self._effort, self._mode, session_id=self._resume_id)
            self._bridge.auto_read_only = self.prefs.get("auto_read_only", True)
            self._bridge.companion = self.header.companion.isChecked()
            self._bridge.skills_disabled = list(self.prefs.get("skills_disabled", []))
            self._bridge.memory = self.memory
            self._bridge.memory_enabled = self._memory_on()
            self._connect_bridge()
            QTimer.singleShot(PENDING_REVIEW_MS, self._review_pending)
        return self._bridge

    def _connect_bridge(self) -> None:
        b = self._bridge
        b.ready.connect(lambda: None if self.composer.busy else self.set_status("listo", GREEN))
        b.turn_started.connect(self.chat.finish_reply)
        b.text_delta.connect(self._on_delta)
        b.activity.connect(self._on_activity)
        b.turn_started.connect(lambda: self.activity.show_activity("Pensando") if self.composer.busy else None)
        b.tool_used.connect(self._on_tool)
        b.permission_requested.connect(self._on_permission)
        b.finished.connect(self._on_finished)
        b.context_usage.connect(self.usage.context.set_gauge)
        b.rate_limits.connect(self._on_rate_limits)
        b.warning.connect(self.show_error)
        b.model_failed.connect(self._on_model_failed)
        b.mode_changed.connect(self._on_mode_changed)
        b.mode_failed.connect(self._on_mode_failed)
        b.mcp_status.connect(self.settings.show_mcp)
        b.session_changed.connect(last_session.save)
        b.context_attached.connect(self._on_context)
        b.memory_learned.connect(self._on_learned)
        # The signals come from the asyncio thread: queued, so the window is touched from its own.
        b.capture_privacy.connect(self.capture_cover.handle, Qt.QueuedConnection)
        self.capture_cover.hidden.connect(b.panel_hidden)

    def set_status(self, text: str, color: str) -> None:
        if text != self._status_text:
            self._status_since = time.monotonic()
        self._status_text, self._status_color = text, color
        self.header.set_status(text, color)

    def _tick_status(self) -> None:
        elapsed = time.monotonic() - self._status_since
        if self.composer.busy and elapsed >= SHOW_ELAPSED_AFTER_S:
            self.header.set_status(f"{self._status_text} · {elapsed_text(elapsed)}", self._status_color)

    def _on_tool(self, summary: str) -> None:
        self.chat.add_note(summary)
        self._status_text = ""  # restart the clock for each tool
        self.set_status("trabajando", ACCENT)
        if self.composer.busy:
            self.activity.show_activity(summary)

    def set_busy(self, busy: bool) -> None:
        self.composer.set_busy(busy)
        self.header.history.setEnabled(not busy)
        self.header.settings.setEnabled(not busy or self.header.settings.isChecked())  # never trapped there

    def show_error(self, text: str) -> None:
        self.chat.add_note(text, "warning", ERROR_TEXT)

    # ------------------------------------------------------------ conversation
    def send(self, text: str, images: list) -> None:
        if self.account is not None and not self.account.logged_in:
            self.composer.input.setPlainText(text)  # keep what the user wrote
            self.show_error("Primero inicia sesión en Claude.")
            return
        thumbs = [QPixmap.fromImage(i.thumbnail) for i in images]
        payload = [i.as_payload() for i in images]
        if self.composer.busy:  # Claude is working: send it when the turn ends
            self._queue.append((text, payload, thumbs))
            self.queued.show_queue([t for t, _, _ in self._queue], sum(len(p) for _, p, _ in self._queue))
            return
        self.header.show_chat()
        self.chat.hide_welcome()
        self.chat.add_user_message(text, thumbs)
        self._dispatch(text, payload)

    def _dispatch(self, text: str, payload: list) -> None:
        self.set_busy(True)
        self._idle.start()
        self._memory_idle.start()
        self.set_status("pensando", ACCENT)
        self.activity.show_activity("Pensando")
        self.chat.finish_reply()
        self.bridge.send(text, payload)

    def _send_queued(self) -> bool:
        """Send everything queued as one message (like Claude Code does)."""
        if not self._queue:
            return False
        for text, _, thumbs in self._queue:
            self.chat.add_user_message(text, thumbs)
        texts = [t for t, _, _ in self._queue if t]
        payload = [img for _, imgs, _ in self._queue for img in imgs]
        self._cancel_queue()
        self._dispatch("\n\n".join(texts), payload)
        return True

    def _cancel_queue(self) -> None:
        self._queue.clear()
        self.queued.hide()

    def stop(self) -> None:
        if self.composer.busy:
            self.bridge.stop()
            self.set_status("deteniendo", YELLOW)

    def _on_context(self, context: str) -> None:
        if self.composer.busy:  # not after «Nuevo chat»: that message is gone from the screen
            self.chat.add_context(context)

    def _on_activity(self, text: str) -> None:
        if self.composer.busy:
            self.activity.show_activity(text)

    def _on_delta(self, text: str) -> None:
        self.activity.show_activity("Escribiendo")  # stays visible all turn: no layout jumps
        if self.chat.append_delta(text):
            self.set_status("escribiendo", ACCENT)

    def _on_permission(self, request_id: str, title: str, detail: str) -> None:
        self.set_status("esperando tu permiso", YELLOW)
        self.activity.show_activity("Esperando tu permiso")
        self.chat.finish_reply()

        def answer(allowed: bool):
            self.bridge.answer_permission(request_id, allowed)
            self.set_status("trabajando", ACCENT)
            self.activity.show_activity("Trabajando")

        self.chat.add(PermissionCard(title, detail, answer))
        self._notify("Claude necesita tu permiso", title)

    def _on_finished(self, error: str) -> None:
        last = self.chat.finish_reply()
        self.activity.stop()
        if error:
            self.show_error(error)
        self.set_busy(False)
        self._flush_learned()  # the notes that waited for the answer to end
        if self._send_queued():
            return
        self._idle.start()
        self._memory_idle.start()
        self.set_status("listo", GREEN)
        self.composer.focus()
        self._notify("Claude terminó", (last or error or "Respuesta lista").replace("\n", " ")[:120])

    def _restore_last_chat(self) -> None:
        """Reopen the last chat of this app, if it still exists in its session folder.

        Looking it up in SESSION_DIR keeps chats from other Claude CLIs (other folders) out.
        """
        session_id = last_session.load()
        items = []
        if session_id and self._bridge is None:
            try:
                items = history.load_transcript(session_id, config.SESSION_DIR)
            except Exception:  # noqa: BLE001 - a broken or missing transcript: start a new chat
                items = []
        if items:
            self.chat.clear()
            self.chat.load_transcript(items)
            self.set_status("retomando", YELLOW)
            self._resume_id = session_id
        elif session_id:
            last_session.save(None)
        if self._bypass_remembered and self._mode == config.BYPASS_MODE:  # after the chat is in place
            self.chat.add_note("Permisos: Bypass (recordado) — Claude actúa sin preguntar", "warning")
        self._ensure_bridge()

    def new_chat(self) -> None:
        previous = self._current_chat_id()
        last_session.save(None)
        self.header.show_chat()
        self.chat.clear()
        self._login_card = None
        self._cancel_queue()
        self.activity.stop()
        self.set_busy(False)
        self.set_status("conectando", YELLOW)
        self.usage.context.clear()
        self._review_memory(previous)  # the chat that ends: what the user said in it is read
        self.bridge.new_session()
        self.chat.show_welcome()

    # ------------------------------------------------------------ settings
    def change_model(self, model: str) -> None:
        self._save_pref("model", model)
        self.bridge.set_model(model)
        if not self.chat.is_empty:
            self.chat.add_note(f"Modelo: {self.composer.model.currentText()}", "check")

    def _on_model_failed(self, message: str) -> None:
        self.show_error(message)
        self.composer.model.select_data(self.bridge.model, quiet=True)

    def change_effort(self, effort: str) -> None:
        self._save_pref("effort", effort)
        self.set_status("aplicando", YELLOW)
        self.bridge.set_effort(effort)
        if not self.chat.is_empty:
            self.chat.add_note(self.composer.effort.currentText(), "check")

    def change_mode(self, mode: str) -> None:
        remember = True
        if mode == config.BYPASS_MODE:
            dialog = BypassDialog(self)
            if dialog.exec() != QDialog.Accepted:
                return
            remember = dialog.remember.isChecked()
            if remember:  # without this date a restart does not restore it (prefs.startup_mode)
                self.prefs["bypass_accepted"] = date.today().isoformat()
            else:  # also forget one remembered before
                self.prefs.pop("bypass_accepted", None)
                prefs.save(self.prefs)
        self._mode = mode
        self.composer.set_mode(mode)
        if remember:
            self._save_pref("permission_mode", mode)
        if mode == config.BYPASS_MODE or self.bridge.permission_mode == config.BYPASS_MODE:
            self.set_status("aplicando", YELLOW)
        self.bridge.set_permission_mode(mode)
        label = next(m[0] for m in config.PERMISSION_MODES if m[1] == mode)
        self.chat.add_note(f"Permisos: {label}", "warning" if mode == config.BYPASS_MODE else "check")

    def _on_mode_changed(self, mode: str) -> None:
        """The CLI changed the mode (a plan was approved)."""
        self._mode = mode
        self.composer.set_mode(mode)
        label = next((m[0] for m in config.PERMISSION_MODES if m[1] == mode), mode)
        self.chat.add_note(f"Plan aprobado · permisos: {label}", "check")

    def _on_mode_failed(self, message: str) -> None:
        self.show_error(message)
        self._mode = self.bridge.permission_mode
        self.composer.set_mode(self._mode)

    def _set_auto_read_only(self, on: bool) -> None:
        self._save_pref("auto_read_only", on)
        if self._bridge is not None:
            self._bridge.auto_read_only = on

    def _set_companion(self, on: bool) -> None:
        self._save_pref("companion", on)
        if self._bridge is not None:
            self._bridge.companion = on

    def _refresh_screen_access(self) -> None:
        """Settings > Ver y actuar: what macOS lets the app do, or whether ydotool answers on Linux."""
        if config.PLATFORM == "macos":
            self.settings.show_screen_access(active_window.screen_access())
            self.settings.show_accessibility(desktop_actions.accessibility_access())
        elif self._typing_setup is None:
            self.settings.show_typing(desktop_actions.typing_ready())

    def _open_screen_settings(self) -> None:
        active_window.request_screen_access()  # macOS only lists the apps that have asked
        active_window.open_screen_settings()

    def _open_accessibility_settings(self) -> None:
        desktop_actions.request_accessibility()  # same: first ask, so that the app is in the list
        desktop_actions.open_accessibility_settings()

    def _reset_permissions(self) -> None:
        """Forget what macOS was told about this app and ask for both permissions again."""
        desktop_actions.reset_permissions()
        active_window.request_screen_access()
        desktop_actions.request_accessibility()
        self._refresh_screen_access()

    def _enable_typing(self) -> None:
        """Linux: install what is missing and turn ydotoold on (one password window, from pkexec)."""
        if self._typing_setup is not None:
            return
        self.settings.show_typing(False, busy=True)
        self._typing_setup = desktop_actions.start_activation(self._typing_setup_done)

    def _typing_setup_done(self, ok: bool, message: str) -> None:
        self._typing_setup = None
        self.settings.show_typing(desktop_actions.typing_ready(), error=message)

    def _save_pref(self, key: str, value) -> None:
        self.prefs[key] = value
        prefs.save(self.prefs)

    # ------------------------------------------------------------ usage
    def _on_rate_limits(self, gauges: dict, event_time: float) -> None:
        self._last_limits_event = event_time
        self.usage.set_limits(gauges)

    def _refresh_limits_from_cache(self) -> None:
        self.usage.set_limits(read_cache(config.USAGE_CACHE, newer_than=self._last_limits_event))

    # ------------------------------------------------------------ history
    def toggle_history(self, show: bool) -> None:
        if show:
            self.header.settings.setChecked(False)
            try:
                entries, error = history.list_entries(config.SESSION_DIR), ""
            except Exception as e:  # noqa: BLE001 - shown in the list
                entries, error = [], str(e)
            self.history.show_entries(entries, self.bridge.session_id, error)
            self.pages.setCurrentIndex(HISTORY_PAGE)
        elif not self.header.settings.isChecked():
            self.pages.setCurrentIndex(CHAT_PAGE)

    def open_session(self, session_id: str) -> None:
        previous = self._current_chat_id()
        self.header.show_chat()
        self.chat.clear()
        self._cancel_queue()
        self.activity.stop()
        self._login_card = None
        try:
            self.chat.load_transcript(history.load_transcript(session_id, config.SESSION_DIR))
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.show_error(f"No pude abrir esa conversación: {e}")
        self.set_status("retomando", YELLOW)
        last_session.save(session_id)
        if previous != session_id:
            self._review_memory(previous)
        self.bridge.resume(session_id)

    # ------------------------------------------------------------ account
    def toggle_settings(self, show: bool) -> None:
        if show:
            self.header.history.setChecked(False)
            self.pages.setCurrentIndex(SETTINGS_PAGE)
            self._refresh_skills()  # the folder may have changed by hand
            self._refresh_memory()  # and the memory by a review
            self.auth.check()
            self.settings.request_mcp()
            self._refresh_screen_access()
        elif not self.header.history.isChecked():
            self.pages.setCurrentIndex(CHAT_PAGE)

    def auth_login(self) -> None:
        self._reconnect_after_check = True
        self.set_status("iniciando sesión", YELLOW)
        self.auth.login()

    def auth_logout(self) -> None:
        self.auth.logout()

    def _after_login(self) -> None:
        self.auth.check()

    def _on_account(self, status: AccountStatus) -> None:
        was_logged_in = self.account.logged_in if self.account else None
        self.account = status
        self.settings.show_status(status)
        if not status.logged_in:
            self._reconnect_after_check = False
            self.set_status("sin sesión", RED)
            if self._login_card is None:
                self.chat.hide_welcome()
                self._login_card = LoginCard(status.error)
                self._login_card.login_requested.connect(self.auth_login)
                self.chat.add(self._login_card)
            else:
                self._login_card.reset(status.error or "Todavía sin sesión. Inténtalo otra vez.")
            return
        # Logged in. Reconnect if the account may have changed or we just logged in.
        if self._reconnect_after_check or was_logged_in is False:
            self._reconnect_after_check = False
            self.new_chat()  # new session with the new credentials
            self.chat.add_note(f"Sesión iniciada: {status.summary}", "check")

    # ------------------------------------------------------------ screen capture
    def start_capture(self) -> None:
        if self.tray and config.PLATFORM == "macos":
            self.hide()  # without a Dock icon there is nowhere to minimize to
        else:
            self.showMinimized()
        QTimer.singleShot(350, self.capture.start)  # let the minimize animation finish

    def _capture_done(self, img: QImage) -> None:
        self.showNormal()  # where it was
        self._bring_to_front()
        if not img.isNull():
            self.composer.add_image(img)

    # ------------------------------------------------------------ notifications
    def _notify(self, title: str, body: str) -> None:
        if self.isActiveWindow() and not self.isMinimized():
            return
        self._post_notification(title, body)

    def _post_notification(self, title: str, body: str) -> None:
        if self.tray and macos.can_post_notifications():  # in the name of the app
            self.tray.show_message(title, body)
            self._unseen = (title, body)
            QTimer.singleShot(NOTICE_CHECK_MS, self._check_notification)
        else:
            notify(title, body, config.APP_ICON, on_open=config.TOGGLE_SCRIPT)

    def _check_notification(self) -> None:
        """macOS drops it in silence if the app has no permission: then say it with osascript."""
        notice, self._unseen = self._unseen, None
        if notice and not macos.notification_presented(*notice):
            notify(*notice, config.APP_ICON)

    def _notification_clicked(self) -> None:
        self._unseen = None  # clicked, so it was seen (and it is no longer in the center)
        self.show_window()

    # ------------------------------------------------------------ size
    def _set_window_size(self, width_key: str, height_mode: str) -> None:
        if width_key != self._width_key:  # a new preset replaces the width set by hand
            self._custom_width = None
            self._save_pref("window_custom_width", None)
        self._width_key, self._height_mode = width_key, height_mode
        self._save_pref("window_width", width_key)
        self._save_pref("window_height", height_mode)
        self._fit_size()

    def _fit_size(self) -> None:
        """Size the window for the chat: compact, growing as it fills up.

        History and settings keep the current size and scroll.
        """
        if self.pages.currentWidget() is not self.chat:
            return
        content = self.chat.widget().sizeHint().height()
        chrome = max(0, self._card.height() - self.pages.height()) or self._card.sizeHint().height()
        screen = self.screen() or QGuiApplication.primaryScreen()
        available = screen.availableGeometry().height()
        height = window_size.target_height(self._height_mode, chrome, content, available, self._fixed_height)
        width = window_size.card_width(self._width_key, self._custom_width)
        size = (width + 2 * SHADOW, height + 2 * SHADOW)
        if size != self._requested_size:  # ask once per change: no fight with KWin
            right, docked = self.x() + self.width(), self._docked and (self.x(), self.y()) == self._placed
            self._requested_size = size
            self.resize(*size)
            if config.PLATFORM == "macos" and self.isVisible():  # KWin does this on Linux
                self.move(right - size[0], self.y())  # keep the right edge
                if docked:
                    self._placed = (self.x(), self.y())

    def resizeEvent(self, e):
        # A size we did not ask for: the user stretched it by hand (or KWin clamped it).
        # Keep it instead of snapping back: remember the width, and a height stretched by hand as a
        # fixed one ("full" and "auto" would grow it again with the next message).
        size = (self.width(), self.height())
        if self._requested_size != (0, 0) and size != self._requested_size:
            if size[0] != self._requested_size[0]:
                self._custom_width = self.width() - 2 * SHADOW
            if size[1] != self._requested_size[1] and (self._by_hand or self._height_mode == "fixed"):
                self._fixed_height = self.height() - 2 * SHADOW
                if self._height_mode != "fixed":
                    self._height_mode = "fixed"
                    self._save_pref("window_height", "fixed")
                    self.settings.set_window_size(self._width_key, "fixed")
            self._requested_size = size
            self._save_size_timer.start()
        super().resizeEvent(e)

    def _save_position(self, text: str) -> None:
        """Saved so the window opens there again (scripts/toggle.sh on Linux, `_place` on macOS)."""
        self._by_hand = False  # KWin says when a move or resize by the user ends
        pos = window_size.parse_position(text)
        if pos is not None and pos != tuple(self.prefs.get("window_pos") or ()):
            self._save_pref("window_pos", list(pos))

    def _save_manual_size(self) -> None:
        self._save_pref("window_custom_width", self._custom_width)
        self._save_pref("window_fixed_height", self._fixed_height)

    # ------------------------------------------------------------ frameless resize
    def _edges(self, pos) -> Qt.Edges:
        edges = Qt.Edges()
        if pos.x() < SHADOW:
            edges |= Qt.LeftEdge
        elif pos.x() > self.width() - SHADOW:
            edges |= Qt.RightEdge
        if pos.y() < SHADOW:
            edges |= Qt.TopEdge
        elif pos.y() > self.height() - SHADOW:
            edges |= Qt.BottomEdge
        return edges

    def mouseMoveEvent(self, e):
        if self._resizing and e.buttons() & Qt.LeftButton:
            self._stretch(e.globalPosition().toPoint())
            return
        self._resizing = None
        edges = self._edges(e.position().toPoint())
        if edges in _RESIZE_CURSORS:
            self.setCursor(_RESIZE_CURSORS[edges])
        else:
            self.unsetCursor()
        super().mouseMoveEvent(e)

    def eventFilter(self, obj, e):
        # Children inherit the window's cursor: once inside the card, go back to the arrow.
        if obj is self._card and e.type() == QEvent.Enter:
            self.unsetCursor()
        return super().eventFilter(obj, e)

    def leaveEvent(self, e):
        self.unsetCursor()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        edges = self._edges(e.position().toPoint())
        if e.button() == Qt.LeftButton and edges and self.windowHandle():
            self._by_hand = True
            if config.PLATFORM == "macos":  # startSystemResize does nothing there
                self._resizing = (edges, self.geometry(), e.globalPosition().toPoint())
            else:
                self.windowHandle().startSystemResize(edges)
            return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._resizing = None
        if config.PLATFORM == "macos":  # on Linux KWin has the mouse until the end: see _save_position
            self._by_hand = False
        super().mouseReleaseEvent(e)

    def _stretch(self, pointer) -> None:
        edges, start, pressed = self._resizing
        screen = self.screen() or QGuiApplication.primaryScreen()
        delta = (pointer.x() - pressed.x(), pointer.y() - pressed.y())
        smallest = (self.minimumWidth(), self.minimumHeight())
        top = screen.availableGeometry().top()
        self.setGeometry(*window_size.drag_resize(start.getRect(), delta, edges, smallest, top))

    def showEvent(self, e):
        super().showEvent(e)
        if config.PLATFORM == "macos":  # here: Qt may recreate the native window
            macos.own_the_edges(int(self.winId()))
        if not self._claude_started:  # a hidden start (at login) runs no CLI until here
            self._claude_started = True
            self.auth.check()
            QTimer.singleShot(FIRST_PAINT_MS, self._restore_last_chat)

    # ------------------------------------------------------------ keys / close
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.composer.busy:
            self.stop()
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------------ idle: free the CLI's memory
    # ------------------------------------------------------------ memory (core/memory.py)
    def _memory_on(self) -> bool:
        return self.prefs.get("memory_enabled", True) is not False  # on from the factory

    def _current_chat_id(self) -> str | None:
        if self._bridge is None:
            return self._resume_id
        return getattr(self._bridge, "session_id", None)

    def _review_memory(self, chat_id: str | None) -> None:
        """Haiku reads what the user wrote in that chat (nothing if the memory is off)."""
        if chat_id and self._bridge is not None and self._memory_on():
            self._bridge.review_memory(chat_id)

    def _on_memory_idle(self) -> None:
        if self.composer.busy:
            self._memory_idle.start()
            return
        self._review_memory(self._current_chat_id())

    def _review_pending(self) -> None:
        if self._bridge is None or not self._memory_on():
            return
        for chat_id in list(self.memory.pending):
            self._bridge.review_memory(chat_id)

    def _on_learned(self, text: str) -> None:
        if not self._memory_on():
            return
        previous = getattr(self._bridge, "learned_from_previous", False)
        self._learned.append(("Aprendí del chat anterior: " if previous else "Aprendí: ") + text)
        self._refresh_memory()
        if not self.composer.busy:  # add_note closes the answer being written: it waits for it to end
            self._flush_learned()

    def _flush_learned(self) -> None:
        while self._learned:
            self.chat.add_note(self._learned.pop(0), "sparkles")

    def _set_memory_enabled(self, on: bool) -> None:
        self._save_pref("memory_enabled", on)
        if not on:
            self._learned.clear()
        if self._bridge is not None:
            self._bridge.memory_enabled = on
        self.memory_section.set_enabled(on)

    def _on_idle(self) -> None:
        if self.composer.busy or self._bridge is None:
            self._idle.start()
            return
        self._bridge.suspend()
        self.set_status("en reposo", MUTED)

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange and not self.isActiveWindow():
            self._lost_focus_at = time.monotonic()
        # Window shown or focused again: reconnect in the background while the user types.
        if e.type() == QEvent.ActivationChange and self.isActiveWindow():
            self._activated_at = time.monotonic()
            self._idle.start()
            self._memory_idle.start()
            if self.pages.currentWidget() is self.settings:  # back from System Settings
                self._refresh_screen_access()
            if self._bridge is not None and self._bridge.suspended:
                self.set_status("conectando", YELLOW)
                self._bridge.wake()
        super().changeEvent(e)

    def shutdown(self) -> None:
        """Closing for real: save a pending move and stop the CLI (once)."""
        if self._save_pos_timer.isActive():
            self._save_pos_timer.stop()
            self._remember_position()
        if self._bridge is not None and not self._closed:
            self._closed = True
            if self._memory_on() and (chat_id := self._current_chat_id()):
                self.memory.add_pending(chat_id)  # not now (Haiku takes longer than the 3 s we have): next start
            self._bridge.close()

    def closeEvent(self, e):
        self.shutdown()
        super().closeEvent(e)

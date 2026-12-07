"""Main window: frameless card that wires the bridge to the views.

It owns no business logic: it reacts to ClaudeBridge signals and to the
components' signals, and decides what to show.
"""

import time

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from claude_panel import config
from claude_panel.core import history, last_session, prefs, window_size
from claude_panel.core.account import AccountStatus
from claude_panel.core.usage import read_cache
from claude_panel.system.capture import RegionCapture
from claude_panel.system.claude_auth import ClaudeAuth
from claude_panel.system.notify import notify
from claude_panel.system.window_dbus import WindowDBus
from claude_panel.theme.palette import ACCENT, ERROR_TEXT, GREEN, MUTED, RED, SHADOW, YELLOW
from claude_panel.ui.components.activity import ActivityIndicator, QueueBar, elapsed_text
from claude_panel.ui.components.composer import Composer
from claude_panel.ui.components.header import Header
from claude_panel.ui.components.login_card import LoginCard
from claude_panel.ui.components.permission_card import PermissionCard
from claude_panel.ui.components.usage import UsageStrip
from claude_panel.ui.helpers import no_window_drag
from claude_panel.ui.views.chat_view import ChatView
from claude_panel.ui.views.history_view import HistoryView
from claude_panel.ui.views.settings_view import SettingsView

CHAT_PAGE, HISTORY_PAGE, SETTINGS_PAGE = 0, 1, 2
IDLE_SUSPEND_MS = 5 * 60 * 1000  # stop the claude CLI after 5 min without use
SHOW_ELAPSED_AFTER_S = 5  # long steps show "trabajando · 42 s" so the app does not look frozen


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
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Claude")
        self.setWindowIcon(QIcon(str(config.APP_ICON)))
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setMinimumSize(window_size.MIN_WIDTH + 2 * SHADOW, 460)
        self.prefs = prefs.load()
        # The app picks its size (Ajustes > Ventana); scripts/toggle.sh (KWin) docks it top-right.
        self._width_key = self.prefs.get("window_width", window_size.DEFAULT_WIDTH)
        self._height_mode = self.prefs.get("window_height", window_size.DEFAULT_HEIGHT)
        self._fixed_height = int(self.prefs.get("window_fixed_height", window_size.MIN_HEIGHT))
        self._custom_width = self.prefs.get("window_custom_width")  # None = use the preset
        self._requested_size = (0, 0)
        model = self.prefs.get("model", self.prefs.get("modelo", config.DEFAULT_MODEL))
        effort = self.prefs.get("effort", self.prefs.get("esfuerzo", config.DEFAULT_EFFORT))
        mode = self.prefs.get("permission_mode", config.DEFAULT_PERMISSION_MODE)
        if mode == config.BYPASS_MODE or mode not in {m[1] for m in config.PERMISSION_MODES}:
            mode = config.DEFAULT_PERMISSION_MODE  # bypass never survives a restart
        self._mode = mode
        self._last_limits_event = 0.0
        self._queue: list[tuple[str, list, list]] = []  # (text, payload, thumbnails) written while busy
        self.account: AccountStatus | None = None  # None = not checked yet
        self._login_card: LoginCard | None = None
        self._reconnect_after_check = False

        self._model, self._effort = model, effort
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
        self._save_size_timer.setInterval(800)  # save once the drag ends, not every pixel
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
        self.capture = RegionCapture(self)
        self.capture.done.connect(self._capture_done)
        self.window_dbus = WindowDBus(self)  # KWin tells us where the user left the window
        self.window_dbus.position_changed.connect(self._save_position)
        self.auth = ClaudeAuth(self)
        self.auth.status_ready.connect(self._on_account)
        self.auth.login_finished.connect(self._after_login)
        self.auth.logout_finished.connect(self.auth.check)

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
        self.auth.check()
        QTimer.singleShot(150, self._restore_last_chat)  # let the window paint first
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
        self.header.history_toggled.connect(self.toggle_history)
        self.header.settings_toggled.connect(self.toggle_settings)
        self.header.new_chat.connect(self.new_chat)
        self.header.close_requested.connect(self.close)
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

    @property
    def bridge(self):
        return self._ensure_bridge()

    def _ensure_bridge(self):
        """Import the SDK and start the CLI lazily: the window appears ~0.5 s sooner."""
        if self._bridge is None:
            from claude_panel.core.bridge import ClaudeBridge

            self._bridge = ClaudeBridge(self._model, self._effort, self._mode, session_id=self._resume_id)
            self._bridge.auto_read_only = self.prefs.get("auto_read_only", True)
            self._connect_bridge()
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
        self.header.settings.setEnabled(not busy)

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
        if self._send_queued():
            return
        self._idle.start()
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
        self._ensure_bridge()

    def new_chat(self) -> None:
        last_session.save(None)
        self.header.show_chat()
        self.chat.clear()
        self._login_card = None
        self._cancel_queue()
        self.activity.stop()
        self.set_busy(False)
        self.set_status("conectando", YELLOW)
        self.usage.context.clear()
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
        if mode == config.BYPASS_MODE and not self._confirm_bypass():
            return
        self._mode = mode
        self.composer.set_mode(mode)
        if mode != config.BYPASS_MODE:  # bypass is never remembered
            self._save_pref("permission_mode", mode)
        if mode == config.BYPASS_MODE or self.bridge.permission_mode == config.BYPASS_MODE:
            self.set_status("aplicando", YELLOW)
        self.bridge.set_permission_mode(mode)
        label = next(m[0] for m in config.PERMISSION_MODES if m[1] == mode)
        self.chat.add_note(f"Permisos: {label}", "warning" if mode == config.BYPASS_MODE else "check")

    def _confirm_bypass(self) -> bool:
        answer = QMessageBox.warning(
            self,
            "Modo bypass",
            "Claude ejecutará comandos y editará archivos SIN preguntarte.\n\n"
            "Si lee una página o archivo con instrucciones maliciosas, podría seguirlas. "
            "Los comandos de root (pkexec) seguirán pidiendo tu contraseña.\n\n"
            "Se desactiva al cerrar la app. ¿Activarlo?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        return answer == QMessageBox.Yes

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
        self.bridge.resume(session_id)

    # ------------------------------------------------------------ account
    def toggle_settings(self, show: bool) -> None:
        if show:
            self.header.history.setChecked(False)
            self.pages.setCurrentIndex(SETTINGS_PAGE)
            self.auth.check()
            self.settings.request_mcp()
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
        self.showMinimized()
        QTimer.singleShot(350, self.capture.start)  # let the minimize animation finish

    def _capture_done(self, img: QImage) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if not img.isNull():
            self.composer.add_image(img)

    # ------------------------------------------------------------ notifications
    def _notify(self, title: str, body: str) -> None:
        if self.isActiveWindow() and not self.isMinimized():
            return
        notify(title, body, config.APP_ICON, on_open=config.TOGGLE_SCRIPT)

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
            self._requested_size = size
            self.resize(*size)

    def resizeEvent(self, e):
        # A size we did not ask for: the user stretched it by hand (or KWin clamped it).
        # Keep it instead of snapping back: remember the width, and the height in "fixed" mode.
        size = (self.width(), self.height())
        if self._requested_size != (0, 0) and size != self._requested_size:
            if size[0] != self._requested_size[0]:
                self._custom_width = self.width() - 2 * SHADOW
            if self._height_mode == "fixed":
                self._fixed_height = self.height() - 2 * SHADOW
            self._requested_size = size
            self._save_size_timer.start()
        super().resizeEvent(e)

    def _save_position(self, text: str) -> None:
        """Saved for scripts/toggle.sh, which places the window there when it opens again."""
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
            self.windowHandle().startSystemResize(edges)
            return
        super().mousePressEvent(e)

    # ------------------------------------------------------------ keys / close
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.composer.busy:
            self.stop()
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------------ idle: free the CLI's memory
    def _on_idle(self) -> None:
        if self.composer.busy or self._bridge is None:
            self._idle.start()
            return
        self._bridge.suspend()
        self.set_status("en reposo", MUTED)

    def changeEvent(self, e):
        # Window shown or focused again: reconnect in the background while the user types.
        if e.type() == QEvent.ActivationChange and self.isActiveWindow():
            self._idle.start()
            if self._bridge is not None and self._bridge.suspended:
                self.set_status("conectando", YELLOW)
                self._bridge.wake()
        super().changeEvent(e)

    def closeEvent(self, e):
        if self._bridge is not None:
            self._bridge.close()
        super().closeEvent(e)

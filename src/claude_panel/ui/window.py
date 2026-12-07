"""Main window: frameless card that wires the bridge to the views.

It owns no business logic: it reacts to ClaudeBridge signals and to the
components' signals, and decides what to show.
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPixmap
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QStackedWidget, QVBoxLayout, QWidget

from claude_panel import config
from claude_panel.core import history, prefs
from claude_panel.core.bridge import ClaudeBridge
from claude_panel.core.usage import read_cache
from claude_panel.system.capture import RegionCapture
from claude_panel.system.notify import notify
from claude_panel.theme.palette import ACCENT, ERROR_TEXT, GREEN, SHADOW, YELLOW
from claude_panel.ui.components.composer import Composer
from claude_panel.ui.components.header import Header
from claude_panel.ui.components.permission_card import PermissionCard
from claude_panel.ui.components.usage import UsageStrip
from claude_panel.ui.views.chat_view import ChatView
from claude_panel.ui.views.history_view import HistoryView

CHAT_PAGE, HISTORY_PAGE = 0, 1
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
        self.setMinimumSize(380, 460)
        # Initial size from the screen; scripts/toggle.sh (KWin) then docks it top-right.
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(480, max(600, area.height() - 50))

        self.prefs = prefs.load()
        model = self.prefs.get("model", self.prefs.get("modelo", config.DEFAULT_MODEL))
        effort = self.prefs.get("effort", self.prefs.get("esfuerzo", config.DEFAULT_EFFORT))
        self._last_limits_event = 0.0

        self._build(model, effort)
        self.bridge = ClaudeBridge(model, effort)
        self._connect_bridge()
        self.capture = RegionCapture(self)
        self.capture.done.connect(self._capture_done)

        self._refresh_limits_from_cache()
        timer = QTimer(self)
        timer.timeout.connect(self._refresh_limits_from_cache)
        timer.start(60_000)

        self.set_status("conectando", YELLOW)
        self.chat.show_welcome()
        self.composer.focus()

    # ------------------------------------------------------------ layout
    def _build(self, model: str, effort: str) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        card = QFrame()
        card.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(SHADOW * 2)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 150))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)
        root = QVBoxLayout(card)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)

        self.header = Header()
        self.header.history_toggled.connect(self.toggle_history)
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
        self.pages.addWidget(self.chat)
        self.pages.addWidget(self.history)

        self.composer = Composer(model, effort)
        self.composer.submitted.connect(self.send)
        self.composer.stop_requested.connect(self.stop)
        self.composer.capture_requested.connect(self.start_capture)
        self.composer.model_changed.connect(self.change_model)
        self.composer.effort_changed.connect(self.change_effort)

        for w in (self.header, self.usage, line):
            root.addWidget(w)
        root.addWidget(self.pages, 1)
        root.addWidget(self.composer)

    def _connect_bridge(self) -> None:
        b = self.bridge
        b.ready.connect(lambda: None if self.composer.busy else self.set_status("listo", GREEN))
        b.turn_started.connect(self.chat.finish_reply)
        b.text_delta.connect(self._on_delta)
        b.tool_used.connect(self.chat.add_note)
        b.permission_requested.connect(self._on_permission)
        b.finished.connect(self._on_finished)
        b.context_usage.connect(self.usage.context.set_gauge)
        b.rate_limits.connect(self._on_rate_limits)
        b.warning.connect(self.show_error)
        b.model_failed.connect(self._on_model_failed)

    def set_status(self, text: str, color: str) -> None:
        self.header.set_status(text, color)

    def set_busy(self, busy: bool) -> None:
        self.composer.set_busy(busy)
        self.header.history.setEnabled(not busy)

    def show_error(self, text: str) -> None:
        self.chat.add_note(text, "warning", ERROR_TEXT)

    # ------------------------------------------------------------ conversation
    def send(self, text: str, images: list) -> None:
        self.header.history.setChecked(False)
        self.chat.hide_welcome()
        self.chat.add_user_message(text, [QPixmap.fromImage(i.thumbnail) for i in images])
        self.set_busy(True)
        self.set_status("pensando", ACCENT)
        self.chat.finish_reply()
        self.bridge.send(text, [i.as_payload() for i in images])

    def stop(self) -> None:
        if self.composer.busy:
            self.bridge.stop()
            self.set_status("deteniendo", YELLOW)

    def _on_delta(self, text: str) -> None:
        if self.chat.append_delta(text):
            self.set_status("escribiendo", ACCENT)

    def _on_permission(self, request_id: str, title: str, detail: str) -> None:
        self.set_status("esperando tu permiso", YELLOW)
        self.chat.finish_reply()

        def answer(allowed: bool):
            self.bridge.answer_permission(request_id, allowed)
            self.set_status("trabajando", ACCENT)

        self.chat.add(PermissionCard(title, detail, answer))
        self._notify("Claude necesita tu permiso", title)

    def _on_finished(self, error: str) -> None:
        last = self.chat.finish_reply()
        if error:
            self.show_error(error)
        self.set_busy(False)
        self.set_status("listo", GREEN)
        self.composer.focus()
        self._notify("Claude terminó", (last or error or "Respuesta lista").replace("\n", " ")[:120])

    def new_chat(self) -> None:
        self.header.history.setChecked(False)
        self.chat.clear()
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

    def _save_pref(self, key: str, value: str) -> None:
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
            try:
                entries, error = history.list_entries(config.SESSION_DIR), ""
            except Exception as e:  # noqa: BLE001 - shown in the list
                entries, error = [], str(e)
            self.history.show_entries(entries, self.bridge.session_id, error)
        self.pages.setCurrentIndex(HISTORY_PAGE if show else CHAT_PAGE)

    def open_session(self, session_id: str) -> None:
        self.header.history.setChecked(False)
        self.chat.clear()
        try:
            self.chat.load_transcript(history.load_transcript(session_id, config.SESSION_DIR))
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.show_error(f"No pude abrir esa conversación: {e}")
        self.set_status("retomando", YELLOW)
        self.bridge.resume(session_id)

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

    def closeEvent(self, e):
        self.bridge.close()
        super().closeEvent(e)

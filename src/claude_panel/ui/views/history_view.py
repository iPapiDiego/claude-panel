"""List of past conversations."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from claude_panel.core import chat_providers
from claude_panel.core.history import SessionEntry
from claude_panel.core.providers import Provider
from claude_panel.theme.fonts import pt, ui_family
from claude_panel.theme.icons import icon, provider_icon
from claude_panel.theme.palette import MUTED
from claude_panel.ui.components.smooth_scroll import SmoothScroll


class HistoryView(QWidget):
    session_chosen = Signal(str)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        title = QLabel("Conversaciones")
        title.setStyleSheet(f"font-family:'{ui_family()}'; font-size:{pt(12)}pt; font-weight:600; padding: 4px 22px;")
        self._list = QListWidget()
        self._list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self._smooth = SmoothScroll(self._list)
        self._list.setWordWrap(True)
        self._list.setIconSize(QSize(16, 16))
        self._list.itemClicked.connect(self._clicked)
        lay.addWidget(title)
        lay.addWidget(self._list, 1)

    def show_entries(
        self,
        entries: list[SessionEntry],
        current_id: str | None,
        error: str = "",
        owners: dict[str, Provider | None] | None = None,  # chat id -> its provider (None: nobody can tell)
    ) -> None:
        self._list.clear()
        if error:
            self._list.addItem(f"No pude leer el historial: {error}")
        elif not entries:
            self._list.addItem("Todavía no hay conversaciones guardadas.")
        for e in entries:
            mark = " · actual" if e.session_id == current_id else ""
            known = owners is not None and e.session_id in owners
            owner = owners[e.session_id] if known else None
            who = f" · {chat_providers.label(owner)}" if known else ""
            item = QListWidgetItem(f"{e.title}\n{e.modified:%d/%m %H:%M}{who}{mark}")
            if known:  # each chat with the icon of its provider; an unknown one gets a neutral mark
                item.setIcon(provider_icon(owner.id, 16) if owner is not None else icon("info", MUTED, 16))
            item.setData(Qt.UserRole, e.session_id)
            self._list.addItem(item)

    def _clicked(self, item: QListWidgetItem) -> None:
        session_id = item.data(Qt.UserRole)
        if session_id:
            self.session_chosen.emit(session_id)

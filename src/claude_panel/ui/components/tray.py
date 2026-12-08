"""Menu bar icon (macOS): click to show or hide the window, right click for the menu."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from claude_panel.theme.icons import template_icon

MESSAGE_MS = 15_000  # as long as the Linux notification


class Tray(QObject):
    toggle_requested = Signal()
    open_requested = Signal()
    new_chat_requested = Signal()
    quit_requested = Signal()
    message_clicked = Signal()

    def __init__(
        self,
        logo: Path,
        secondary_click: Callable[[], bool],
        activate: Callable[[], None],
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._secondary_click, self._activate = secondary_click, activate
        self._logo = QIcon(str(logo))
        # The menu is opened by hand: set as context menu, macOS would open it on every click.
        self.menu = QMenu()
        self.menu.addAction("Abrir").triggered.connect(self.open_requested)
        self.menu.addAction("Nuevo chat").triggered.connect(self.new_chat_requested)
        self.menu.addSeparator()
        self.menu.addAction("Salir").triggered.connect(self.quit_requested)
        self.icon = QSystemTrayIcon(template_icon(logo), self)
        self.icon.setToolTip("Claude")
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(self.message_clicked)
        self.icon.show()

    @staticmethod
    def available() -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show_message(self, title: str, body: str) -> None:
        self.icon.showMessage(title, body, self._logo, MESSAGE_MS)

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            return  # the first click already did it
        if reason == QSystemTrayIcon.Context or self._secondary_click():
            self._activate()  # so that a click elsewhere closes the menu
            below = self.icon.geometry().bottomLeft()
            self.menu.popup(below if not below.isNull() else QCursor.pos())
        else:
            self.toggle_requested.emit()

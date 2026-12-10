"""Menu bar icon (macOS) or system tray icon (Linux): click to show or hide the window, right click for the menu."""

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from claude_panel import config
from claude_panel.core import providers
from claude_panel.system.macos import MenuEntry
from claude_panel.theme.icons import provider_icon, template_icon

MESSAGE_MS = 15_000  # as long as the Linux notification


class Tray(QObject):
    toggle_requested = Signal()
    open_requested = Signal()
    new_chat_requested = Signal()
    settings_requested = Signal()
    check_updates_requested = Signal()
    start_at_login_toggled = Signal(bool)
    about_requested = Signal()
    report_requested = Signal()
    release_notes_requested = Signal()
    logs_requested = Signal()
    quit_requested = Signal()
    message_clicked = Signal()

    def __init__(
        self,
        logo: Path,
        secondary_click: Callable[[], bool],
        popup: Callable[[Sequence[MenuEntry]], int | None] | None,
        packaged: bool = False,
        parent: QObject | None = None,
        login: bool = False,
    ):
        super().__init__(parent)
        self._secondary_click, self._popup = secondary_click, popup
        self._logo = QIcon(str(logo))
        self._updates = self._login = None  # updates: only the packaged app; start at login: it, or `login=True`
        # What the menu has. With `popup` (macOS) it is shown as a native menu; without it, Qt shows it.
        self.menu = QMenu()
        self._add(self.menu, "Abrir", self.open_requested)
        self._add(self.menu, "Nuevo chat", self.new_chat_requested)
        self.menu.addSeparator()
        self._add(self.menu, "Ajustes…", self.settings_requested)
        if packaged:
            self._updates = self._add(self.menu, "Buscar actualizaciones…", self.check_updates_requested)
        if packaged or login:
            self._login = self._add(self.menu, "Abrir al iniciar sesión", self.start_at_login_toggled)
            self._login.setCheckable(True)
        self.menu.addSeparator()
        self._add(self.menu, "Acerca de Claude Panel", self.about_requested)
        help_menu = self.menu.addMenu("Ayuda")
        self._add(help_menu, "Reportar un problema", self.report_requested)
        self._add(help_menu, "Notas de la versión", self.release_notes_requested)
        self._add(help_menu, "Abrir registros", self.logs_requested)
        self.menu.addSeparator()
        self._add(self.menu, "Salir", self.quit_requested)
        self.icon = QSystemTrayIcon(template_icon(logo) if popup else self._logo, self)
        if popup is None:
            self.icon.setContextMenu(self.menu)
        self.icon.setToolTip("Claude")
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(self.message_clicked)
        self.icon.show()

    def set_provider(self, provider: providers.Provider) -> None:
        """Linux: the tray icon is the original logo of the provider (Claude keeps the app icon).

        macOS keeps the template icon: the menu bar tints it itself and a coloured one would not match it.
        """
        self.icon.setToolTip(provider.name)
        if self._popup is not None or config.PLATFORM == "macos":
            return
        if provider.native_models:
            self.icon.setIcon(self._logo)
            return
        system_text = QGuiApplication.palette().windowText().color().name()  # the panel may be light
        self.icon.setIcon(provider_icon(provider.id, 24, system_text))

    @staticmethod
    def available() -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show_message(self, title: str, body: str) -> None:
        self.icon.showMessage(title, body, self._logo, MESSAGE_MS)

    def set_start_at_login(self, enabled: bool) -> None:
        if self._login:
            self._login.setChecked(enabled)  # emits `toggled`, not the `triggered` we listen to

    def disable_login(self, reason: str) -> None:
        """Start at login cannot work from here: the item stays, off, with the reason."""
        if self._login:
            self._login.setEnabled(False)
            self._login.setToolTip(reason)

    def disable_app_options(self) -> None:
        """Run from the .dmg: neither updates nor starting at login would work."""
        for action in (self._updates, self._login):
            if action:
                action.setEnabled(False)

    def _add(self, menu: QMenu, text: str, signal: Signal) -> QAction:
        action = menu.addAction(text)
        action.triggered.connect(signal)
        return action

    def _entries(self, menu: QMenu, actions: list[QAction]) -> tuple[MenuEntry, ...]:
        """The Qt menu as entries of a native one; `actions[entry.key]` is what each one does."""
        entries = []
        for action in menu.actions():
            if action.isSeparator():
                entries.append(MenuEntry())
            elif action.menu():
                entries.append(MenuEntry(action.text(), children=self._entries(action.menu(), actions)))
            else:
                entries.append(MenuEntry(action.text(), len(actions), action.isChecked(), action.isEnabled()))
                actions.append(action)
        return tuple(entries)

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            return  # the first click already did it
        if reason == QSystemTrayIcon.Context and self._popup is None:
            return  # Qt already showed the menu
        if reason == QSystemTrayIcon.Context or self._secondary_click():
            actions: list[QAction] = []
            key = self._popup(self._entries(self.menu, actions))
            if key is not None:
                actions[key].trigger()
        else:
            self.toggle_requested.emit()

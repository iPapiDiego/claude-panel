"""Connects the updater with Ajustes > Aplicación and the header: when to check and when to restart."""

import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer

from claude_panel.core import updates

LOOK_EVERY_MS = 60 * 60 * 1000  # the check itself happens once a day (core/updates.py)


class UpdateFlow(QObject):
    def __init__(
        self,
        updater,
        section,
        header,
        *,
        current: str,
        prefs: dict,
        save_pref: Callable[[str, object], None],
        is_busy: Callable[[], bool],
        quit_app: Callable[[], None],
        is_writable: Callable[[], bool],
        open_url: Callable[[str], object],
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._updater, self._section, self._header = updater, section, header
        self._current, self._prefs, self._save_pref = current, prefs, save_pref
        self._is_busy, self._quit, self._is_writable, self._open_url = is_busy, quit_app, is_writable, open_url
        self._release: updates.Release | None = None
        self._new: str | None = None  # downloaded and unpacked, waiting for the restart
        self._asked = False  # the user pressed «Buscar actualizaciones»
        self._installing = False  # downloading or unpacking
        updater.setParent(self)
        updater.checked.connect(self._on_checked)
        updater.staged.connect(self._on_staged)
        updater.failed.connect(self._on_failed)
        section.check_requested.connect(self.check_now)
        section.install_requested.connect(self.install)
        timer = QTimer(self)
        timer.timeout.connect(self.check_if_due)
        timer.start(LOOK_EVERY_MS)

    def check_now(self) -> None:
        self._asked = True
        self._section.set_checking(True)
        self._check()

    def check_if_due(self) -> None:
        if self._installing:
            return
        # a version seen before is looked up again after a restart, to show it
        pending = self._release is None and updates.is_newer(self._prefs.get("update_available") or "", self._current)
        if pending or updates.is_due(self._prefs.get("update_checked_at"), time.time()):
            self._check()

    def _check(self) -> None:
        self._updater.check()

    def _on_checked(self, release: updates.Release | None, error: str) -> None:
        asked, self._asked = self._asked, False
        self._section.set_checking(False)
        if error:
            if asked:  # an automatic check stays quiet: there is another tomorrow
                self._section.show_status(error)
            return
        self._save_pref("update_checked_at", time.time())  # only when answered
        if release != self._release:
            self._new = None
        self._release = release
        self._save_pref("update_available", release.version if release else None)
        self._header.set_update_badge(release is not None)
        if release:
            self._section.show_available(release.version, release.notes)
        else:
            self._section.show_up_to_date()

    def install(self) -> None:
        if self._release is None:
            return
        if self._new:
            self._restart()
            return
        if not self._is_writable():
            self._section.show_status("No puedo reemplazar la app donde está: descárgala desde la página.")
            self._open_url(self._release.page_url)
            return
        self._installing = True
        self._section.set_installing(True)
        self._section.show_status(f"Descargando la versión {self._release.version}…")
        self._updater.install(self._release)

    def _on_staged(self, new: str) -> None:
        self._installing, self._new = False, new
        self._restart()

    def _restart(self) -> None:
        if self._is_busy():
            self._section.set_installing(False)
            self._section.show_status("Lista para instalar: pulsa Actualizar cuando Claude termine.")
            return
        self._section.show_status("Reiniciando…")
        try:
            self._updater.apply(self._new)
        except OSError as error:
            self._on_failed(f"No pude instalarla: {error}")
            return
        self._quit()

    def _on_failed(self, message: str) -> None:
        self._installing, self._new = False, None
        self._section.set_installing(False)
        self._section.show_status(message)

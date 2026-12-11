"""Connects the updater with Ajustes > Aplicación and the header: when to check and when to restart.

With «Instalar actualizaciones automáticamente» (pref `auto_update`, off by default) a new version is
downloaded in silence and installed on «Salir», or after a while with the window out of sight.
"""

import sys
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer

from claude_panel.core import updates

LOOK_EVERY_MS = 60 * 60 * 1000  # the check itself happens once a day (core/updates.py)
IDLE_LOOK_MS = 30 * 1000
IDLE_INSTALL_S = 3 * 60  # this long hidden and idle before restarting on our own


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
        can_restart_hidden: Callable[[], bool] = lambda: False,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._updater, self._section, self._header = updater, section, header
        self._current, self._prefs, self._save_pref = current, prefs, save_pref
        self._is_busy, self._quit, self._is_writable, self._open_url = is_busy, quit_app, is_writable, open_url
        self._can_restart_hidden = can_restart_hidden
        self._release: updates.Release | None = None
        self._new: str | None = None  # downloaded and unpacked, waiting for the restart
        self._asked = False  # the user pressed «Buscar actualizaciones»
        self._installing = False  # downloading or unpacking
        self._silent = False  # that download was started by us, not with «Actualizar»
        self._applied = False  # the swap script is waiting for the app to quit
        self._idle_since: float | None = None
        updater.setParent(self)
        updater.checked.connect(self._on_checked)
        updater.staged.connect(self._on_staged)
        updater.failed.connect(self._on_failed)
        section.set_auto_update(self._automatic)
        section.check_requested.connect(self.check_now)
        section.install_requested.connect(self.install)
        section.auto_update_toggled.connect(self.set_automatic)
        self._check_timer = QTimer(self)  # the daily check (core/updates decides whether it is due)
        self._check_timer.timeout.connect(self.check_if_due)
        self._check_timer.start(LOOK_EVERY_MS)
        # Only while a silent update waits out of sight: with nothing staged there is nothing to look at.
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(IDLE_LOOK_MS)
        self._idle_timer.timeout.connect(self.look_for_idle)

    def _watch_idle(self, watch: bool) -> None:
        if watch and self._automatic and self._new and not self._applied:
            self._idle_timer.start()
        else:
            self._idle_timer.stop()

    @property
    def _automatic(self) -> bool:
        return self._prefs.get("auto_update") is True

    def set_automatic(self, enabled: bool) -> None:
        self._save_pref("auto_update", enabled)
        if enabled:
            self._download_quietly()
        else:
            self._watch_idle(False)

    def check_now(self) -> None:
        if self._installing and not self._silent:
            return  # the section says it is downloading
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
            self._watch_idle(False)
        self._release = release
        self._save_pref("update_available", release.version if release else None)
        self._header.set_update_badge(release is not None)
        if not release:
            self._section.show_up_to_date()
            return
        self._section.show_available(release.version, release.notes)
        if self._new:
            self._section.show_ready(release.version)
        elif self._automatic:
            self._download_quietly()

    def _download_quietly(self) -> None:
        if self._release and not self._new and not self._installing and self._is_writable():
            self._installing = self._silent = True
            self._updater.install(self._release)

    def install(self) -> None:
        """«Actualizar»: download if needed, then restart."""
        self._watch_idle(False)  # the user is waiting: no silent install from here on
        if self._release is None:
            return
        if self._new:
            self._restart()
            return
        if not self._installing:
            if not self._is_writable():
                self._section.show_status("No puedo reemplazar la app donde está: descárgala desde la página.")
                self._open_url(self._release.page_url)
                return
            self._installing = True
            self._updater.install(self._release)
        self._silent = False  # also one already on its way: now the user is waiting for it
        self._section.set_installing(True)
        self._section.show_status(f"Descargando la versión {self._release.version}…")

    def _on_staged(self, new: str) -> None:
        silent, self._silent = self._silent, False
        self._installing, self._new, self._idle_since = False, new, None
        if self._release is None:  # a manual check found nothing while it downloaded: there is no version to offer
            self._new = None
            return
        if silent:
            self._section.show_ready(self._release.version)
            self._watch_idle(True)  # out of sight and idle for a while: install it and reopen hidden
        else:
            self._restart()

    def _restart(self) -> None:
        self._watch_idle(False)
        if self._is_busy():
            self._section.set_installing(False)
            self._section.show_status("Lista para instalar: pulsa Actualizar cuando termine la respuesta.")
            return
        self._section.show_status("Reiniciando…")
        if self._apply("show"):
            self._quit()

    def install_on_quit(self) -> None:
        """«Salir»: leave the new version in place, without opening it."""
        self._watch_idle(False)
        if self._automatic and self._new and not self._applied:
            self._apply("none")

    def look_for_idle(self) -> None:
        """Restart on our own once nobody would notice for a while."""
        if not (self._automatic and self._new and not self._applied):
            self._idle_since = None
            self._watch_idle(False)  # nothing waiting (or no longer automatic): stop waking every 30 s
            return
        if not self._can_restart_hidden():
            self._idle_since = None  # the user is here (window in sight, Claude working): the count starts over, and
            return  # the timer stays on: when they hide the window later it must still install
        now = time.monotonic()
        if self._idle_since is None:
            self._idle_since = now
        elif now - self._idle_since >= IDLE_INSTALL_S and self._apply("hidden"):
            self._quit()

    def _apply(self, reopen: str) -> bool:
        try:
            self._updater.apply(self._new, reopen)
        except OSError as error:
            self._on_failed(f"No pude instalarla: {error}")
            return False
        self._applied = True
        self._watch_idle(False)  # already going in: no more idle looks
        self._save_pref("updated_from", self._current)  # to say so at the next start
        return True

    def _on_failed(self, message: str) -> None:
        silent, self._silent = self._silent, False
        self._installing, self._new = False, None
        self._watch_idle(False)
        self._section.set_installing(False)
        if silent:  # nobody asked: only in the log, and tomorrow there is another check
            print(f"claude-panel: {message}", file=sys.stderr)
        else:
            self._section.show_status(message)

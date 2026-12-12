"""What «Acerca de» and «Ayuda» do, from the menu bar and from Ajustes."""

from collections.abc import Callable

from PySide6.QtCore import QObject, QUrl, qVersion
from PySide6.QtWidgets import QMessageBox, QWidget

from claude_panel import config
from claude_panel.core import about
from claude_panel.system import host
from claude_panel.ui.components.about_dialog import AboutDialog

# Never the title of the main window: the KWin rule of scripts/install/linux.sh finds that window by its title.
NOTICE_TITLE = f"Aviso de {about.APP_NAME}"


class Help(QObject):
    def __init__(self, parent: QWidget, auth, open_url: Callable[[QUrl], bool], activate: Callable[[], None]):
        super().__init__(parent)
        self._window, self._auth, self._open_url, self._activate = parent, auth, open_url, activate
        self.dialog: AboutDialog | None = None
        self.notice: QMessageBox | None = None

    def show_about(self) -> None:
        if self.dialog is None:
            self.dialog = AboutDialog(config.VERSION, self._window)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
        self._activate()  # macOS: without a Dock icon, showing it does not give it the keyboard
        self._with_info(self.dialog.set_info)

    def report(self) -> None:
        self._with_info(lambda info: self._open_url(QUrl.fromEncoded(about.issue_url(info).encode())))

    def release_notes(self) -> None:
        self._open_url(QUrl(about.release_notes_url(config.VERSION, config.APP_BUNDLE is not None)))

    def open_logs(self) -> None:
        if not config.LOG_FILE.is_file():
            self._tell(
                "Todavía no hay registros",
                f"La app escribe en {config.LOG_FILE} cuando se abre desde su icono. "
                "Si la abriste desde una terminal, los mensajes salen en esa terminal.",
            )
        elif not self._open_url(QUrl.fromLocalFile(str(config.LOG_FILE))):
            self._tell("No pude abrir los registros", f"Ábrelos a mano: {config.LOG_FILE}")

    def _with_info(self, then: Callable[[about.Info], object]) -> None:
        def answered(claude: str) -> None:
            packaged = config.APP_BUNDLE is not None
            then(about.info(config.VERSION, packaged, host.system_name(), claude, qVersion()))

        self._auth.version(answered)

    def _tell(self, title: str, text: str) -> None:
        self.notice = QMessageBox(QMessageBox.Information, NOTICE_TITLE, title, QMessageBox.Ok, self._window)
        self.notice.setInformativeText(text)
        self.notice.open()
        self._activate()

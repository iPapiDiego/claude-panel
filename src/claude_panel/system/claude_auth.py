"""Talk to the Claude Code CLI about the login: status, login (in Konsole), logout.

The app never sees credentials: the CLI keeps them in ~/.claude/.
"""

import shiboken6
from PySide6.QtCore import QObject, QProcess, Signal

from claude_panel.config import CLAUDE_BIN
from claude_panel.core.account import AccountStatus, parse_status


class ClaudeAuth(QObject):
    status_ready = Signal(object)  # AccountStatus
    login_finished = Signal()
    logout_finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._procs: set[QProcess] = set()

    def check(self) -> None:
        self._run(str(CLAUDE_BIN), ["auth", "status"], self._status_done)

    def login(self) -> None:
        """Opens Konsole with `claude auth login` (browser sign-in). --separate: wait for it to close."""
        self._run(
            "konsole", ["--separate", "-e", str(CLAUDE_BIN), "auth", "login"], lambda _p: self.login_finished.emit()
        )

    def logout(self) -> None:
        self._run(str(CLAUDE_BIN), ["auth", "logout"], lambda _p: self.logout_finished.emit())

    def _run(self, program: str, args: list[str], on_done) -> None:
        proc = QProcess(self)
        self._procs.add(proc)

        def finished(*_):
            self._procs.discard(proc)
            if not shiboken6.isValid(proc):  # finished while being destroyed (the app is quitting)
                return
            on_done(proc)
            proc.deleteLater()

        def failed(error):
            if error == QProcess.FailedToStart:
                finished()

        proc.finished.connect(finished)
        proc.errorOccurred.connect(failed)
        proc.start(program, args)

    def _status_done(self, proc: QProcess) -> None:
        if proc.error() == QProcess.FailedToStart:
            self.status_ready.emit(AccountStatus(False, error=f"No encuentro Claude Code en {CLAUDE_BIN}."))
            return
        self.status_ready.emit(parse_status(bytes(proc.readAllStandardOutput()).decode(errors="replace")))

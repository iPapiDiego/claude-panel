"""One app per user (macOS): a second launch asks the running one to show or hide, and exits.

On Linux scripts/toggle.sh does this with the pid file and KWin.
"""

import os

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

SERVER_NAME = f"claude-panel-{os.getuid()}"
_TOGGLE = b"toggle\n"
_TIMEOUT_MS = 1000


def is_running(name: str) -> bool:
    """Whether an instance is listening, without asking it anything (hidden start at login)."""
    sock = QLocalSocket()
    sock.connectToServer(name)
    running = sock.waitForConnected(_TIMEOUT_MS)
    sock.abort()
    return running


def send_toggle(name: str) -> bool:
    """True if an instance was listening and got the request.

    Needs no QApplication, on purpose: the second launch must not take the focus, or the
    running window would never look active and could not be hidden.
    """
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(_TIMEOUT_MS):
        return False
    sock.write(_TOGGLE)
    sock.waitForBytesWritten(_TIMEOUT_MS)
    sock.disconnectFromServer()
    return True


class InstanceServer(QObject):
    toggle_requested = Signal()

    def __init__(self, name: str, parent: QObject | None = None):
        super().__init__(parent)
        QLocalServer.removeServer(name)  # a socket left behind by a crash
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.UserAccessOption)  # only this user may connect
        self._server.newConnection.connect(self._accept)
        self.listening = self._server.listen(name)
        self.full_name = self._server.fullServerName()

    def _accept(self) -> None:
        while connection := self._server.nextPendingConnection():
            connection.readyRead.connect(self._on_ready)
            connection.disconnected.connect(connection.deleteLater)
            self._read(connection)  # it may have arrived already

    def _on_ready(self) -> None:
        self._read(self.sender())

    def _read(self, connection: QLocalSocket) -> None:
        if bytes(connection.readAll()) == _TOGGLE:
            self.toggle_requested.emit()

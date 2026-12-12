"""Linux: the edge of the screen of the Plasma panel that has the system tray, where the window flies when it closes.

Qt cannot say (the geometry of a tray icon is empty on Wayland), so plasmashell is asked, with a script of its own,
over D-Bus. Always asynchronous: the UI never waits for it. The last answer is kept and it is asked again when the
window shows; no polling. No Plasma, locked widgets, an error or an odd answer mean the top.
"""

from PySide6.QtCore import QObject
from PySide6.QtDBus import QDBusConnection, QDBusMessage, QDBusPendingCallWatcher

SERVICE = "org.kde.plasmashell"
PATH = "/PlasmaShell"
INTERFACE = "org.kde.PlasmaShell"
TIMEOUT_MS = 2000
EDGES = ("top", "bottom", "left", "right")
SCRIPT = """
var all = panels();
for (var i = 0; i < all.length; i++) {
    if (all[i].widgets("org.kde.plasma.systemtray").length > 0) {
        print(all[i].location);
        break;
    }
}
"""


def _bus() -> QDBusConnection:
    return QDBusConnection.sessionBus()


class PanelEdge(QObject):
    """`edge` is the last known one; `refresh()` asks again."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.edge = "top"
        self._watcher: QDBusPendingCallWatcher | None = None

    @property
    def asking(self) -> bool:
        return self._watcher is not None

    def refresh(self) -> None:
        if self._watcher is not None:
            return
        bus = _bus()
        if not bus.isConnected():
            self.edge = "top"
            return
        message = QDBusMessage.createMethodCall(SERVICE, PATH, INTERFACE, "evaluateScript")
        message.setArguments([SCRIPT])
        message.setAutoStartService(False)
        self._watcher = QDBusPendingCallWatcher(bus.asyncCall(message, TIMEOUT_MS), self)
        self._watcher.finished.connect(self._answered)

    def _answered(self, watcher: QDBusPendingCallWatcher) -> None:
        arguments = [] if watcher.isError() else watcher.reply().arguments()
        answer = str(arguments[0]).strip() if arguments else ""
        self.edge = answer if answer in EDGES else "top"
        self._watcher = None
        watcher.deleteLater()

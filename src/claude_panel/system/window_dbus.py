"""D-Bus endpoint the KWin script calls when the user moves or stretches the window.

On Wayland the app cannot read its own position: only KWin knows it. scripts/toggle.sh
installs a KWin script that calls SavePosition("x,y") when a move/resize ends, and
places the window there the next time it opens.
"""

from PySide6.QtCore import ClassInfo, QObject, Signal, Slot
from PySide6.QtDBus import QDBusConnection

SERVICE = "io.github.claudepanel"
PATH = "/Window"
INTERFACE = "io.github.claudepanel.Window"


@ClassInfo({"D-Bus Interface": INTERFACE})
class WindowDBus(QObject):
    position_changed = Signal(str)  # "x,y" as KWin sent it

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        bus = QDBusConnection.sessionBus()
        self.registered = (
            bus.isConnected()
            and bus.registerService(SERVICE)
            and bus.registerObject(PATH, self, QDBusConnection.ExportAllSlots)
        )

    @Slot(str)
    def SavePosition(self, position: str) -> None:  # noqa: N802 (D-Bus method name)
        self.position_changed.emit(position)

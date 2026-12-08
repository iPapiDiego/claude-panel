"""Entry point: `python -m claude_panel` (`--hidden`, macOS: start with only the menu bar icon)."""

import os
import sys

from PySide6.QtWidgets import QApplication

from claude_panel import config
from claude_panel.theme import fonts
from claude_panel.theme.icons import write_file_assets
from claude_panel.theme.style import stylesheet


def main() -> None:
    mac = config.PLATFORM == "macos"
    if mac:
        from claude_panel.system import single_instance

        hidden = "--hidden" in sys.argv[1:]  # how the LaunchAgent starts it at login
        running = single_instance.is_running if hidden else single_instance.send_toggle
        if running(single_instance.SERVER_NAME):
            return  # already running: it shows or hides its window (a hidden start leaves it be)
        # Do not become a Dock app on start; the policy is set below, once we know there is an icon.
        os.environ["QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM"] = "1"

    app = QApplication(sys.argv)
    app.setDesktopFileName(config.APP_ID)  # Wayland app_id, matched by the KWin rule
    app.setApplicationName("Claude")
    fonts.load()  # family and size from Plasma settings
    app.setFont(fonts.ui())
    assets = write_file_assets(config.CACHE_DIR)
    app.setStyleSheet(stylesheet(assets["chevron"]))

    from claude_panel.ui.window import MainWindow  # after QApplication exists

    if mac:
        server = single_instance.InstanceServer(single_instance.SERVER_NAME, app)
    window = MainWindow()
    if mac:
        from claude_panel.system import macos

        macos.set_dock_icon(window.tray is None)
        app.setQuitOnLastWindowClosed(window.tray is None)  # hidden is not closed
        app.aboutToQuit.connect(window.shutdown)  # a hidden window gets no close event
        server.toggle_requested.connect(window.toggle_window)
        macos.on_reopen(window.reopen)  # opening the .app again
        if not (hidden and window.tray):  # without an icon, a hidden window could never be reached
            window.show_window()
    else:
        window.show()
    sys.exit(app.exec())

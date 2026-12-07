"""Entry point: `python -m claude_panel`."""

import sys

from PySide6.QtWidgets import QApplication

from claude_panel import config
from claude_panel.theme import fonts
from claude_panel.theme.icons import write_file_assets
from claude_panel.theme.style import stylesheet


def main() -> None:
    app = QApplication(sys.argv)
    app.setDesktopFileName(config.APP_ID)  # Wayland app_id, matched by the KWin rule
    app.setApplicationName("Claude")
    fonts.load()  # family and size from Plasma settings
    app.setFont(fonts.ui())
    assets = write_file_assets(config.CACHE_DIR)
    app.setStyleSheet(stylesheet(assets["chevron"]))

    from claude_panel.ui.window import MainWindow  # after QApplication exists

    window = MainWindow()
    window.show()
    sys.exit(app.exec())

#!/usr/bin/env python3
"""The pictures of the README (docs/img/*.png), taken from the real app with made-up content. macOS, Retina screen.

    venv/bin/python scripts/make-screenshots.py

Nothing of yours is read or written and no open app is touched: HOME and the XDG folders are temporary, the keychain
is one in memory, there is no CLI (no turn is spent), no menu bar icon, no notification, and the window is never put
on screen (`window.grab()` draws only the window). The user of the pictures is «Ana».
"""

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "img"
USER = "Ana"
MAX_BYTES = 400_000

QUESTION = "¿Por qué va lento mi equipo?"
ANSWER = """Suele ser por una de estas cosas:

- **Muchas apps abiertas**, sobre todo pestañas del navegador.
- **Poco espacio libre** en el disco.
- **Programas que se abren solos** al encender.
- **Actualizaciones** descargándose por detrás.

¿Quieres que mire cuál es tu caso? Primero solo miro, sin cambiar nada."""


def pump(app, seconds: float) -> None:
    """Qt's events for a while: layouts, the fade of new messages and the thread of the keychain."""
    from PySide6.QtCore import QEvent

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)  # without `exec()` what was removed would stay painted
        time.sleep(0.01)


def take(home: Path) -> int:
    # Before importing the app: its folders are computed at import time.
    os.environ.update(
        HOME=str(home),
        XDG_STATE_HOME=str(home / "state"),
        XDG_CONFIG_HOME=str(home / "config"),
        XDG_CACHE_HOME=str(home / "cache"),
        QT_QPA_PLATFORM="cocoa",
        QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM="1",  # no Dock icon, no stolen focus
    )
    sys.path.insert(0, str(ROOT / "src"))

    import keyring
    from keyring.backend import KeyringBackend

    class NoKeys(KeyringBackend):
        priority = 1

        def get_password(self, service, username):
            return None

        def set_password(self, service, username, password):
            raise RuntimeError("the screenshots store no key")

        def delete_password(self, service, username):
            raise RuntimeError("the screenshots delete no key")

    keyring.set_keyring(NoKeys())

    from claude_panel import config

    config.USER_NAME = USER  # before the welcome screen imports it
    config.LEGACY_PREFS_FILE = home / "no-legacy-prefs.json"  # never the prefs.json of the repository
    config.PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.PREFS_FILE.write_text('{"provider": "claude", "permission_mode": "default"}')

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from claude_panel.theme import fonts, style
    from claude_panel.theme.icons import write_file_assets

    app = QApplication([sys.argv[0]])
    ratio = app.primaryScreen().devicePixelRatio()
    if ratio != 2:
        print(f"Hace falta 2x y la pantalla principal va a {ratio}x: repite con QT_SCALE_FACTOR={2 / ratio}")
        return 1
    fonts.load()
    app.setFont(fonts.ui())
    style.install(app, write_file_assets(config.CACHE_DIR)["chevron"])

    from claude_panel.core.about import APP_NAME
    from claude_panel.core.tools import describe_tool, permission_title, summarize_tool
    from claude_panel.system.claude_auth import ClaudeAuth
    from claude_panel.theme import palette
    from claude_panel.ui import window as window_module
    from claude_panel.ui.components.messages import ClaudeReply
    from claude_panel.ui.components.tray import Tray
    from claude_panel.ui.views import welcome

    def no_cli(*_args):
        raise RuntimeError("the screenshots never start the CLI")

    greeting = welcome.greeting
    welcome.greeting = lambda _hour: greeting(10)  # the same picture at any time of the day
    Tray.available = staticmethod(lambda: False)  # no icon in the real menu bar
    ClaudeAuth.check = lambda _self: None  # no `claude auth status`
    window_module.MainWindow._ensure_bridge = no_cli
    window_module.MainWindow._notify = lambda *_args: None

    def open_window():
        window = window_module.MainWindow()
        window._claude_started = True  # showing it asks for no account and reopens no chat
        window.setAttribute(Qt.WA_DontShowOnScreen)  # laid out and painted, never seen
        window.show()
        window.set_status("listo", palette.GREEN)
        pump(app, 0.3)
        return window

    def ask(window, text: str) -> None:
        window.chat.hide_welcome()
        window.chat.add_user_message(text, animate=False)

    def welcome_screen(window):
        pass  # what a new window shows

    def chat(window):
        ask(window, QUESTION)
        window.chat.add(ClaudeReply(ANSWER), animate=False)
        window.chat.show_signature()

    def working(window):
        ask(window, QUESTION)
        window.chat.add(ClaudeReply("Voy a ver qué apps están usando más el equipo. No cambio nada."), animate=False)
        window.set_busy(True)
        window.set_status("trabajando", palette.ACCENT)
        window.activity.show_activity(summarize_tool("Bash", {"command": "top -l 1 -o cpu -n 8"}))

    def permission(window):
        ask(window, QUESTION)
        reply = "Para verlo juntos puedo abrir el Monitor de Actividad, la app de macOS que muestra qué gasta más."
        window.chat.add(ClaudeReply(reply), animate=False)
        window.set_busy(True)
        tool = {"command": 'open -a "Activity Monitor"'}
        window._on_permission("example", permission_title("Bash", APP_NAME), describe_tool("Bash", tool))

    def settings(window):
        window.header.settings.blockSignals(True)  # its handler would ask the CLI for the connectors
        window.header.settings.setChecked(True)
        window.header.settings.blockSignals(False)
        window.pages.setCurrentWidget(window.settings)
        pump(app, 0.3)
        # Only the sections that fit whole: a picture does not scroll and a half section reads as cut text.
        view = window.settings
        layout = view._sections
        bottom = view.height()
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if widget is not None and widget is not window.provider_section and widget.geometry().bottom() > bottom:
                widget.hide()

    OUT.mkdir(parents=True, exist_ok=True)
    scenes = {
        "bienvenida": welcome_screen,
        "chat": chat,
        "trabajando": working,
        "permiso": permission,
        "proveedores": settings,
    }
    failed = 0
    for name, scene in scenes.items():
        window = open_window()
        scene(window)
        pump(app, 1.2)
        picture = window.grab()
        path = OUT / f"{name}.png"
        saved = picture.save(str(path), "PNG", 0)  # 0: the smallest PNG Qt writes
        size = path.stat().st_size if saved else 0
        ok = saved and size < MAX_BYTES
        failed += not ok
        logical = picture.deviceIndependentSize()
        print(
            f"{'✓' if ok else '✗'} {path.relative_to(ROOT)}: {picture.width()}x{picture.height()} px "
            f"({logical.width():.0f}x{logical.height():.0f} a {picture.devicePixelRatio():.0f}x), {size / 1000:.0f} KB"
        )
        window.shutdown()
        window.close()
        window.deleteLater()
        pump(app, 0.2)

    import shiboken6

    for widget in app.topLevelWidgets():
        widget.close()
    pump(app, 0.3)
    shiboken6.delete(app)  # before the interpreter tears Qt down in any order (it can crash)
    return 1 if failed else 0


def main() -> int:
    if sys.platform != "darwin":
        print("Las capturas del README se hacen en macOS.")
        return 1
    with tempfile.TemporaryDirectory(prefix="estrela-shots-") as folder:
        return take(Path(folder))


if __name__ == "__main__":
    sys.exit(main())

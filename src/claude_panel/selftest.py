"""`claude-panel --self-test`: the app has everything it needs. It writes none of the user's data.

The build and the release workflow run it on the packaged app, where a module or a file can be
left out without anything failing until someone uses it.
"""

import importlib
import os
import pkgutil
import tempfile
from pathlib import Path

import claude_panel


def check() -> list[str]:
    """What is wrong, in words; empty if nothing."""
    problems = []
    for module in pkgutil.walk_packages(claude_panel.__path__, "claude_panel."):
        if module.name.endswith("__main__"):
            continue  # importing it starts the app
        try:
            importlib.import_module(module.name)
        except Exception as error:  # noqa: BLE001 - whatever it is, report it
            problems.append(f"no se importa {module.name}: {error!r}")

    import claude_agent_sdk
    from PySide6.QtNetwork import QSslSocket
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtWidgets import QApplication

    from claude_panel import config
    from claude_panel.core.version import UNKNOWN
    from claude_panel.core.workspace import skill_folders
    from claude_panel.theme import fonts
    from claude_panel.theme.icons import write_file_assets
    from claude_panel.theme.style import stylesheet

    app = QApplication.instance() or QApplication([])
    if config.VERSION == UNKNOWN:
        problems.append("no se sabe qué versión es")
    if not QSvgRenderer(str(config.APP_ICON)).isValid():
        problems.append(f"falta el icono ({config.APP_ICON})")
    if not (config.ROOT / "templates" / f"session-CLAUDE.{config.PLATFORM}.md").is_file():
        problems.append("falta la plantilla de las notas de sesión")
    if not skill_folders(config.SKILLS_DIR, config.PLATFORM):
        problems.append(f"faltan las skills ({config.SKILLS_DIR})")
    if not QSslSocket.supportsSsl():
        problems.append("sin TLS: no se podrían buscar actualizaciones")
    if config.FROZEN and (Path(claude_agent_sdk.__file__).parent / "_bundled").exists():
        problems.append("sobra la copia del CLI que trae el SDK")
    try:
        fonts.load()
        with tempfile.TemporaryDirectory() as folder:
            app.setStyleSheet(stylesheet(write_file_assets(Path(folder))["chevron"]))
            from claude_panel.ui.window import MainWindow

            MainWindow().deleteLater()  # built, never shown: no CLI
    except Exception as error:  # noqa: BLE001
        problems.append(f"no se puede crear la ventana: {error!r}")
    return problems


def run() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    problems = check()
    for problem in problems:
        print(f"✗ {problem}")
    if problems:
        return 1
    from claude_panel import config

    print(f"self-test OK {config.VERSION}")
    return 0

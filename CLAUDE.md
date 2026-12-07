# claude-panel

Ventana de chat con Claude para la barra superior de KDE Plasma 6 (Fedora, Wayland).
Python 3.12+, PySide6 (Qt 6) y Claude Agent SDK. Documentación en `docs/`. Mejoras pendientes en `ROADMAP.md`.

## Comandos

```bash
venv/bin/ruff check src tests          # lint
venv/bin/ruff format src tests         # formato
venv/bin/pytest -q                     # pruebas (sin interfaz, offscreen)
scripts/toggle.sh                      # abrir / ocultar la app instalada
pkill -f '[c]laude_panel' && scripts/toggle.sh     # reiniciar tras un cambio
cat "$XDG_RUNTIME_DIR/claude-panel.log"            # salida y errores de la app
```

Venv: `uv venv --system-site-packages venv`, luego `uv pip install -e . ruff pytest`.
PySide6 viene de Fedora (`python3-pyside6`), no del venv.

## Arquitectura (resumen)

- `src/claude_panel/core/`: lógica. **Nunca importa QtWidgets.** `bridge.py` es el único
  módulo que habla con el SDK.
- `src/claude_panel/ui/`: widgets. Habla con Claude solo a través de las señales de `ClaudeBridge`.
  `components/` son piezas reutilizables y `views/` son pantallas. `window.py` solo conecta.
- `src/claude_panel/theme/`: colores, iconos SVG y QSS. No escribas colores sueltos en los widgets.
- `src/claude_panel/system/`: notify-send y Spectacle.
- `scripts/`: `toggle.sh` (KWin JS: abrir/ocultar y colocar la ventana) e `install.sh`.

## Reglas

- **Permisos:** el modo lo elige el usuario en el botón del candado (`config.PERMISSION_MODES`).
  La app arranca siempre en `default` (pregunta todo) y Bypass nunca se guarda en preferencias.
  En `default`, toda herramienta pasa por `ClaudeBridge._ask_permission`: nunca respondas
  permisos solo ni metas herramientas en `allowed_tools`. Bypass pide confirmación.
  Excepción: comandos de solo lectura (`core/readonly.py`, desactivable en Ajustes). Ante la
  duda, `is_read_only` debe devolver False: añade un caso a `tests/test_readonly.py`.
  `tests/test_bridge_permissions.py` protege esto: debe seguir pasando.
- **Root:** solo con `pkexec` (ventana de contraseña de KDE). Nunca `sudo`, nunca guardar ni
  pedir contraseñas en la app.
- **Skills del asistente:** en `templates/skills/<nombre>/SKILL.md`. La sesión los enlaza
  (`core/workspace.py:link_skills`), así que `git pull` los actualiza.
- Identificadores en inglés. Textos que ve el usuario y documentación, en español.
- Las señales de `ClaudeBridge` se emiten desde el hilo de asyncio: en la UI conéctalas
  normal (Qt las encola). No toques widgets desde corrutinas.
- Cosas que dependen del sistema van en `system/` o `scripts/`, no en `ui/`.
- Datos del usuario fuera del repo: sesión en `~/.local/state/claude-panel/session`,
  preferencias en `~/.config/claude-panel/prefs.json` y caché en `~/.cache/claude-panel`.
- La sesión vive fuera del repo a propósito: así el asistente no carga este CLAUDE.md.
- Git: siempre en `main`, sin ramas. Un commit por cambio lógico (Conventional Commits) y push.
- Antes de commitear: `ruff check`, `ruff format` y `pytest`.

## Verificar cambios de UI

No hay pruebas de widgets. Reinicia la app y toma una captura:
`spectacle -b -n -f -o /tmp/x.png`. También puedes instanciar `MainWindow` con
`QT_QPA_PLATFORM=offscreen` y guardar `window.grab()`.

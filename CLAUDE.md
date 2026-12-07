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

- **Permisos:** toda herramienta pasa por `ClaudeBridge._ask_permission`. Nunca uses
  `permission_mode="bypassPermissions"` ni `acceptEdits`, ni respondas permisos solo.
  `tests/test_bridge_permissions.py` protege esto: debe seguir pasando.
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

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

## Grafo de código (codebase-memory) — obligatorio

Este repo está indexado con **codebase-memory-mcp**. Úsalo primero para todo lo estructural;
grep y leer archivos enteros quedan como respaldo.

- **Al empezar** (o tras compactar): `list_projects` y elige el proyecto cuyo `root_path` es
  este repo; luego `index_status`. Si no está indexado o está desactualizado, reindexa.
- **Buscar:** `search_graph(name_pattern=...)` para clases, funciones y métodos;
  `search_code` para texto. Lee solo lo necesario con `get_code_snippet`, no el archivo entero.
- **Antes de modificar algo:** `trace_path(direction="both")` sobre lo que vas a tocar para ver
  quién lo llama y qué llama. Si cambias una firma, una señal o un método público, revisa todos
  los que llegan a él.
- **Arquitectura y calidad:** `get_architecture` para la vista general; código muerto con
  `search_graph(max_degree=0, exclude_entry_points=true)`.
- **Antes de commitear:** `detect_changes()` para ver qué símbolos afecta el diff y comprobar
  que las pruebas cubren esa zona.
- **Cobertura:** cuando tengas los archivos candidatos, llama una vez a `check_index_coverage`.
  Si reporta huecos (parcial, excluido, desactualizado), lee esas zonas con Read o Grep antes
  de fiarte del grafo. No afirmes "no se usa en ningún lado" solo con el grafo.
- **Reindexar siempre tras cambios:** `.claude/settings.json` tiene un hook que reindexa tras
  cada Edit/Write (~1 s). Si cambias archivos de otra forma (Bash, `git pull`, mover o borrar
  archivos), reindexa a mano:
  `codebase-memory-mcp cli --quiet index_repository --repo-path "$PWD" </dev/null`
- Si las herramientas MCP no están conectadas en la sesión, usa el mismo comando `cli` con
  la herramienta que necesites (`codebase-memory-mcp cli <tool> --help`).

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
- Git: **prohibido hacer commit o push salvo que el usuario lo pida explícitamente.** Deja los
  cambios sin commitear y avisa de qué quedó listo. Cuando lo pida: siempre en `main`, sin
  ramas, un commit por cambio lógico (Conventional Commits).
- Antes de dar un cambio por terminado (y antes de commitear, si lo pide): `ruff check`,
  `ruff format` y `pytest`.

## Verificar cambios de UI

No hay pruebas de widgets. Reinicia la app y toma una captura:
`spectacle -b -n -f -o /tmp/x.png`. También puedes instanciar `MainWindow` con
`QT_QPA_PLATFORM=offscreen` y guardar `window.grab()`.

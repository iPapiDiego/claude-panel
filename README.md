# claude-panel

Ventanita de chat con Claude para la barra superior de KDE Plasma 6 (Fedora).
Burbujas estilo app de Claude, selector de modelo y esfuerzo, medidores de uso
(contexto, 5 h, semana), imágenes / captura de zona, historial y modos de permiso
(Preguntar, Plan, Aceptar ediciones, Auto, Bypass).

El asistente puede trabajar en toda tu carpeta personal y tus bibliotecas de Steam, pedir
root con `pkexec` (KDE te pide la contraseña en una ventana) y trae habilidades para KDE,
paquetes de Fedora, juegos, ProtonDB, diagnóstico y organizar documentos
([`templates/skills/`](templates/skills/)). Usa también tus conectores de claude.ai y los
MCP que agregues con `claude mcp add --scope user`.

Usa la suscripción de Claude Code con la que hayas iniciado sesión en esa PC.

## Instalar

```bash
# requisitos (una vez)
sudo dnf install python3-pyside6 qt6-qttools spectacle uv
curl -fsSL https://claude.ai/install.sh | bash   # Claude Code
claude    # dentro: /login  con tu cuenta, luego /exit

# la app (repo privado: antes, gh auth login)
gh repo clone iPapiDiego/claude-panel ~/.local/share/claude-panel
cd ~/.local/share/claude-panel
scripts/install.sh
```

Se abre con el icono de la barra o con **Meta+C**.

## Actualizar

```bash
cd ~/.local/share/claude-panel && git pull && scripts/install.sh
pkill -f '[c]laude_panel'     # se vuelve a abrir con Meta+C
```

## Estructura

```
src/claude_panel/
  core/        lógica: puente con el SDK, uso, imágenes, historial (sin widgets)
  ui/          components/ (piezas), views/ (pantallas), window.py (las une)
  theme/       colores, iconos y estilo
  system/      notificaciones y captura
scripts/       toggle.sh (abrir/ocultar con KWin), install.sh
docs/          arquitectura, componentes, cómo agregar funciones y decisiones
tests/         pruebas (pytest)
```

Más detalle en [`docs/`](docs/). Para programar con Claude, mira [`CLAUDE.md`](CLAUDE.md). Mejoras planeadas: [`ROADMAP.md`](ROADMAP.md).

## Desarrollo

```bash
~/.local/bin/uv pip install --python venv/bin/python -e . ruff pytest
venv/bin/ruff check src tests && venv/bin/pytest -q
```

## Opcional: medidores 5 h / semana al abrir

La ventana los recibe de Claude al conversar. Para verlos desde que se abre,
agrega esto en tu `~/.claude/statusline-command.sh` (donde ya tengas `$input`):

```bash
printf '%s' "$input" | jq -c '.rate_limits' > "$HOME/.cache/claude-uso.json" 2>/dev/null
```

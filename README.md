# claude-panel

Ventanita de chat con Claude para la barra superior de KDE Plasma 6 (Fedora) y la barra de menús de macOS.
Burbujas estilo app de Claude, selector de modelo y esfuerzo, medidores de uso
(contexto, 5 h, semana), imágenes / captura de zona, historial y modos de permiso
(Preguntar, Plan, Aceptar ediciones, Auto, Bypass).

El asistente puede trabajar en toda tu carpeta personal y tus bibliotecas de Steam, pedir
root con `pkexec` (KDE te pide la contraseña en una ventana) y trae habilidades para KDE,
paquetes de Fedora, juegos, ProtonDB, diagnóstico y organizar documentos
([`templates/skills/`](templates/skills/): `common/`, `linux/` y `macos/`; la sesión ve las
comunes y las de su sistema). En macOS pide root con la ventana de contraseña del sistema y trae
habilidades para los ajustes de macOS, Homebrew, diagnóstico y organizar documentos.
Usa también tus conectores de claude.ai y los MCP que agregues con `claude mcp add --scope user`.

Usa la suscripción de Claude Code con la que hayas iniciado sesión en esa PC.

## Instalar en Fedora (KDE)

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

## Instalar en macOS

Necesitas [Claude Code](https://claude.ai/code) con la sesión iniciada y [uv](https://docs.astral.sh/uv/).
No usa `sudo` ni Homebrew.

```bash
# requisitos (una vez)
curl -fsSL https://claude.ai/install.sh | bash     # Claude Code
claude                                             # dentro: /login, luego /exit
curl -LsSf https://astral.sh/uv/install.sh | sh    # uv (o: brew install uv)
uv python install 3.12                             # el Python que usará la app

# la app (repo privado: antes, gh auth login)
gh repo clone iPapiDiego/claude-panel ~/.local/share/claude-panel
cd ~/.local/share/claude-panel
scripts/install-mac.sh
```

El instalador crea el `venv`, la app `~/Applications/Claude Panel.app` y un arranque al iniciar sesión
(oculta: solo el icono en la barra de menús). Para no arrancarla sola: `scripts/install-mac.sh --no-autostart`.
Clónalo fuera de Documentos, Escritorio y Descargas; si no, macOS pedirá permiso para leer esa carpeta.

- **Abrir:** clic en el icono de la barra de menús, o «Claude Panel» en Spotlight. Clic derecho: Abrir, Nuevo chat, Salir.
  Al ocultarla vuelves a la app en la que estabas.
- **Atajo de teclado:** en Atajos, un atajo con la acción «Abrir app» → Claude Panel y una tecla; en Raycast,
  un *Hotkey* para «Claude Panel». Volver a abrirla muestra u oculta la ventana.
- **Permisos de macOS:** pulsa «Permitir» cuando pregunte por las notificaciones (hasta entonces los avisos
  salen a nombre de «Editor de Scripts»). La captura necesita «Grabación de pantalla».
- **Registro:** `~/Library/Logs/claude-panel.log` (cuando arranca al iniciar sesión).
- **Desinstalar:** `scripts/uninstall-mac.sh` conserva tus notas y preferencias; con `--purge-data` también las borra.

## Actualizar

En Fedora:

```bash
cd ~/.local/share/claude-panel && git pull && scripts/install.sh
pkill -f '[c]laude_panel'     # se vuelve a abrir con Meta+C
```

En macOS, el instalador se vuelve a correr (respeta tus notas y tu elección de arranque):

```bash
cd ~/.local/share/claude-panel && git pull && scripts/install-mac.sh
```

Si la habías abierto a mano, ciérrala con «Salir» y ábrela otra vez.

## Estructura

```
src/claude_panel/
  core/        lógica: puente con el SDK, uso, imágenes, historial (sin widgets)
  ui/          components/ (piezas), views/ (pantallas), window.py (las une)
  theme/       colores, iconos y estilo
  system/      notificaciones y captura
scripts/       toggle.sh (abrir/ocultar con KWin), install.sh; macOS: install-mac.sh, uninstall-mac.sh
docs/          arquitectura, componentes, cómo agregar funciones y decisiones
tests/         pruebas (pytest)
```

Más detalle en [`docs/`](docs/). Para programar con Claude, mira [`CLAUDE.md`](CLAUDE.md). Mejoras planeadas: [`ROADMAP.md`](ROADMAP.md).

## Desarrollo

```bash
uv pip install --python venv/bin/python -e . ruff pytest
venv/bin/ruff check src tests scripts && venv/bin/pytest -q    # rápidas
venv/bin/pytest -q -m ""                                       # todas, como en CI (Linux y macOS)
```

## Opcional: medidores 5 h / semana al abrir

La ventana los recibe de Claude al conversar. Para verlos desde que se abre,
agrega esto en tu `~/.claude/statusline-command.sh` (donde ya tengas `$input`):

```bash
printf '%s' "$input" | jq -c '.rate_limits' > "$HOME/.cache/claude-uso.json" 2>/dev/null
```

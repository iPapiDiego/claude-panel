# claude-panel

Ventanita de chat con Claude para la barra superior de KDE Plasma 6 (Fedora).
Burbujas estilo app de Claude, selector de modelo y esfuerzo, medidores de uso
(contexto, 5 h, semana), imágenes / captura de zona, historial, permisos con clic.

Usa la suscripción de Claude Code con la que hayas iniciado sesión en esa PC.

## Instalar

```bash
# requisitos (una vez)
sudo dnf install python3-pyside6 qt6-qttools spectacle uv
curl -fsSL https://claude.ai/install.sh | bash   # Claude Code
claude    # dentro: /login  con tu cuenta, luego /exit

# la app
git clone https://github.com/iPapiDiego/claude-panel ~/.local/share/claude-panel
cd ~/.local/share/claude-panel
./instalar.sh
```

Se abre con el icono de la barra o con **Meta+C**.

## Archivos

| Archivo | Qué es |
|---|---|
| `chat.py` | La ventana (Python + PySide6/Qt 6 + Claude Agent SDK) |
| `alternar.sh` | Abre/oculta la ventana; KWin la pega arriba a la derecha, a todo lo alto |
| `instalar.sh` | Crea el venv, lanzador, atajo, regla de KWin e icono de la barra |
| `sesion/CLAUDE.md.plantilla` | Notas para Claude; el instalador genera `sesion/CLAUDE.md` |
| `extras/claude-chat.svg` | Icono |

No se suben: `venv/` (se crea al instalar), `prefs.json`, historial de chats.

## Opcional: medidores 5 h / semana al abrir

La ventana los recibe de Claude al conversar. Para verlos desde que se abre,
agrega esto en tu `~/.claude/statusline-command.sh` (donde ya tengas `$input`):

```bash
printf '%s' "$input" | jq -c '.rate_limits' > "$HOME/.cache/claude-uso.json" 2>/dev/null
```

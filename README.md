# claude-panel

Ventanita de chat con Claude para la barra superior de KDE Plasma 6 (Fedora) y la barra de menús de macOS.
Burbujas estilo app de Claude, selector de modelo y esfuerzo, medidores de uso
(contexto, 5 h, semana), imágenes / captura de zona, historial y modos de permiso
(Preguntar, Plan, Aceptar ediciones, Auto, Bypass). Además, [Claude ve tu pantalla](#claude-ve-tu-pantalla)
cuando se lo pides o con el modo acompañar.

El asistente puede trabajar en toda tu carpeta personal y tus bibliotecas de Steam, pedir
root con `pkexec` (KDE te pide la contraseña en una ventana) y trae habilidades para KDE,
paquetes de Fedora, juegos, ProtonDB, diagnóstico y organizar documentos
([`templates/skills/`](templates/skills/): `common/`, `linux/` y `macos/`; la sesión ve las
comunes y las de su sistema). En macOS pide root con la ventana de contraseña del sistema y trae
habilidades para los ajustes de macOS, Homebrew, diagnóstico y organizar documentos.
Usa también tus conectores de claude.ai y los MCP que agregues con `claude mcp add --scope user`.

Usa la suscripción de Claude Code con la que hayas iniciado sesión en esa PC.

## Claude ve tu pantalla

Para trabajar juntos en un documento, un código o un ajuste sin pegar capturas a mano. Funciona en macOS y en
Fedora KDE (Wayland). No graba ni captura de forma continua: solo se captura cuando
Claude lo necesita para responderte.

- **Qué app tienes delante:** Claude puede preguntar la app y el título de la ventana (en macOS, también la carpeta
  de Finder o la dirección de la pestaña en Safari, Chrome, Brave, Edge y Arc). Es solo texto y no pide permiso,
  salvo que desactives en Ajustes > Permisos los comandos de solo lectura.
- **Mirar la pantalla:** pídele «mira mi pantalla» o «¿qué ves aquí?». Captura la ventana que tienes delante (o la
  pantalla completa si se lo pides; en macOS, la principal) y antes **te muestra la tarjeta de permiso**. En Fedora
  la ventana se recorta de la pantalla: lo que la tape, también el panel, sale en la imagen.
- **Modo acompañar (el ojo de la cabecera):** encendido, cada mensaje lleva en una línea la app, el título y, en
  macOS, la carpeta o dirección que tienes delante (la verás bajo tu mensaje, junto a 👁) y Claude puede mirar la
  pantalla **sin preguntar**.
  La app recuerda el ojo al reiniciarse: apágalo si vas a tener delante algo que no quieres que vea.

La imagen y el texto viajan a Claude como parte de la conversación, igual que una captura que adjuntes tú, y quedan
en su historial. El modo de permisos del candado sigue mandando: en Bypass nada pregunta, tampoco esto.

**El permiso de macOS.** Hace falta «Grabación de pantalla»: sin él, Claude no ve los títulos de las ventanas ni
puede capturar. En *Ajustes* (de Claude Panel) > *Ver la pantalla* está el estado y el botón **Abrir Ajustes**;
activa Claude Panel en *Privacidad y seguridad > Grabación de pantalla y audio del sistema* y vuelve a abrir la
app. Como no tiene firma de Apple, macOS puede volver a pedirlo después de actualizar. La primera vez que consulte
la carpeta de Finder o la dirección del navegador, macOS pregunta aparte si Claude Panel puede controlar esa app.

## Instalar en macOS

Lo normal en macOS es la app en un `.dmg`: no hace falta Python, `uv` ni clonar nada.
Es para **Mac con Apple silicon** (arm64); no hay versión para Intel.

1. Instala [Claude Code](https://claude.ai/code) e inicia sesión (una vez):

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   claude    # dentro: /login, luego /exit
   ```

2. Descarga `claude-panel-X.Y.Z-arm64.dmg` de [Releases](https://github.com/iPapiDiego/claude-panel/releases/latest),
   ábrelo y **arrastra Claude Panel a Aplicaciones**. Ábrela desde ahí, no desde el `.dmg`.
3. **El primer arranque:** la app no tiene firma de desarrollador de Apple (ni notarización), así que macOS la
   bloquea la primera vez. Abre *Ajustes del Sistema > Privacidad y seguridad*, baja hasta el aviso de
   «Claude Panel» y pulsa **Abrir igualmente**. O, desde la terminal, antes de abrirla:
   `xattr -dr com.apple.quarantine "/Applications/Claude Panel.app"`.
   Es solo esa vez: las actualizaciones que ella misma instala no vuelven a pedirlo.
4. Aparece el icono en la barra de menús. En el primer arranque la app prepara sus notas y skills, y se pone
   para **abrirse al iniciar sesión** (oculta: solo el icono). Se quita en *Ajustes > Aplicación* o en el menú
   del icono.

El uso (abrir, atajo de teclado, permisos de macOS, registro) es el de [«En macOS»](#en-macos), más abajo.

### Actualizar la app del `.dmg`

En *Ajustes > Aplicación* la app avisa de una versión nueva (un punto en el icono de Ajustes, y «Versión X
disponible» con sus notas) y la instala con **Actualizar**: la descarga, comprueba su SHA-256, reemplaza la app y
se vuelve a abrir. Busca una vez al día; **Buscar actualizaciones** lo hace al momento. Solo se baja de los
Releases de este repositorio. Si la app está en una carpeta donde no puede reemplazarse, abre la página del
Release para que la bajes tú. Si Claude está respondiendo, espera a que termine.

**Instalar actualizaciones automáticamente** (en *Ajustes > Aplicación*, desactivada por defecto): la versión
nueva se descarga sola y se instala cuando eliges «Salir» (sin volver a abrirse) o cuando la ventana lleva unos
minutos oculta, Claude no está trabajando y no dejaste nada escrito sin enviar (entonces se reabre oculta). Con
la ventana a la vista no interrumpe: dice «Lista para instalar» y espera a **Actualizar**. La primera vez que
arranca la versión nueva te avisa.

Si la abres desde el `.dmg` montado (o macOS la ejecuta aislada tras descargarla), avisa «Mueve Claude Panel a
Aplicaciones» y no se actualiza ni se abre al iniciar sesión hasta entonces.

### Desinstalar la app del `.dmg`

Desactiva «Abrir al iniciar sesión» en Ajustes, elige «Salir» en su menú y arrastra Claude Panel a la
papelera. Tus notas, preferencias y caché quedan en `~/.local/state/claude-panel`, `~/.config/claude-panel` y
`~/.cache/claude-panel`; bórralos a mano si no los quieres. El historial lo guarda Claude Code en `~/.claude`.
Si antes la instalaste con el script, corre primero `scripts/uninstall.sh`: así no quedan dos apps iguales.

## Instalar con el script (Fedora; en macOS, para desarrollar)

Un solo comando para Fedora (KDE Plasma 6) y macOS: `scripts/install.sh` detecta el sistema.
Primero, los requisitos de tu sistema (una vez).

En Fedora:

```bash
sudo dnf install python3-pyside6 qt6-qttools spectacle uv
curl -fsSL https://claude.ai/install.sh | bash   # Claude Code
claude    # dentro: /login  con tu cuenta, luego /exit
```

En macOS necesitas [Claude Code](https://claude.ai/code) con la sesión iniciada y [uv](https://docs.astral.sh/uv/).
No usa `sudo` ni Homebrew.

```bash
curl -fsSL https://claude.ai/install.sh | bash     # Claude Code
claude                                             # dentro: /login, luego /exit
curl -LsSf https://astral.sh/uv/install.sh | sh    # uv (o: brew install uv)
uv python install 3.12                             # el Python que usará la app
```

Luego, la app (igual en los dos):

```bash
gh repo clone iPapiDiego/claude-panel ~/.local/share/claude-panel
cd ~/.local/share/claude-panel
scripts/install.sh
```

En otro Linux, o sin KDE Plasma, el instalador no toca nada (`--force` lo intenta igualmente).
`scripts/install.sh --help` muestra todas las opciones.

### En Fedora

Se abre con el icono de la barra o con **Meta+C**.

### En macOS

El script es para **desarrollar** en el repositorio (la app del `.dmg` ya trae todo). El instalador crea el `venv`, la app `~/Applications/Claude Panel.app` y un arranque al iniciar sesión
(oculta: solo el icono en la barra de menús). Para no arrancarla sola: `scripts/install.sh --no-autostart`
(`--autostart` la vuelve a activar). Clónalo fuera de Documentos, Escritorio y Descargas; si no, macOS
pedirá permiso para leer esa carpeta.

- **Abrir:** clic en el icono de la barra de menús, o «Claude Panel» en Spotlight. Al ocultarla vuelves a la app
  en la que estabas.
- **Menú del icono** (clic derecho o Ctrl+clic): Abrir, Nuevo chat, Ajustes…, Acerca de, Ayuda y Salir. La app del
  `.dmg` añade «Buscar actualizaciones…» y «Abrir al iniciar sesión».
- **Atajo de teclado:** en Atajos, un atajo con la acción «Abrir app» → Claude Panel y una tecla; en Raycast,
  un *Hotkey* para «Claude Panel». Volver a abrirla muestra u oculta la ventana.
- **Permisos de macOS:** pulsa «Permitir» cuando pregunte por las notificaciones (hasta entonces los avisos
  salen a nombre de «Editor de Scripts»). Las capturas y los títulos de las ventanas necesitan «Grabación de
  pantalla» (ver [«Claude ve tu pantalla»](#claude-ve-tu-pantalla)).
- **Registros:** *Ayuda > Abrir registros* (ver [«Acerca de y ayuda»](#acerca-de-y-ayuda)).

## Actualizar

La app del `.dmg` se actualiza sola (arriba). Con el script, en los dos sistemas, el instalador se vuelve a correr (respeta tus notas y, en macOS, tu elección de arranque):

```bash
cd ~/.local/share/claude-panel && git pull && scripts/install.sh
```

Luego reinicia la app: en Fedora, `pkill -f '[c]laude_panel'` y ábrela con Meta+C; en macOS, si la habías
abierto a mano, ciérrala con «Salir» y ábrela otra vez.

## Desinstalar (script)

```bash
cd ~/.local/share/claude-panel && scripts/uninstall.sh
```

Conserva tus notas, preferencias y caché; con `--purge-data` también las borra. El historial de chats lo guarda
Claude Code en `~/.claude` y no se toca. En Fedora, el icono de la barra se quita a mano (clic derecho en el
panel → «Entrar en modo de edición» → «Quitar» sobre el icono de Claude).

## Acerca de y ayuda

En *Ajustes > Acerca de* (Fedora y macOS), y en macOS también desde el menú del icono:

- **Acerca de:** versión, autor (Diego AP, iPapiDiego), licencia MIT, el código en GitHub y las versiones de
  Claude Code, del SDK, de Python y de Qt. **Copiar información** las copia para pegarlas donde haga falta.
- **Reportar un problema:** abre un *issue* en GitHub ya relleno con esas versiones. No lleva tu nombre, tu correo
  ni rutas de tu equipo; revísalo y envíalo tú.
- **Notas de la versión:** la página del Release.
- **Abrir registros:** lo que la app escribe cuando algo falla. En macOS, `~/Library/Logs/claude-panel.log` (la
  app del `.dmg` siempre; con el script, cuando arranca al iniciar sesión); en Fedora,
  `$XDG_RUNTIME_DIR/claude-panel.log`. Si la lanzas desde una terminal, los mensajes salen en la terminal.

## Estructura

```
src/claude_panel/
  core/        lógica: puente con el SDK, uso, imágenes, historial (sin widgets)
  ui/          components/ (piezas), views/ (pantallas), window.py (las une)
  theme/       colores, iconos y estilo
  system/      notificaciones, captura y ventana activa
scripts/       install.sh y uninstall.sh (detectan el sistema; lo de cada uno en install/ y uninstall/),
               toggle.sh (abrir/ocultar con KWin), build-dmg.sh y claude-panel.spec (el .dmg de macOS)
docs/          arquitectura, componentes, cómo agregar funciones y decisiones
tests/         pruebas (pytest)
```

Más detalle en [`docs/`](docs/); cómo sacar una versión: [`docs/publicar-version.md`](docs/publicar-version.md). Para programar con Claude, mira [`CLAUDE.md`](CLAUDE.md). Mejoras planeadas: [`ROADMAP.md`](ROADMAP.md).

## Desarrollo

```bash
uv pip install --python venv/bin/python -e . ruff pytest
venv/bin/ruff check src tests scripts && venv/bin/pytest -q    # rápidas
venv/bin/pytest -q -m ""                                       # todas, como en CI (Linux y macOS)
scripts/build-dmg.sh                                           # solo macOS: dist/claude-panel-X.Y.Z-arm64.dmg
```

## Licencia

[MIT](LICENSE) © 2026 Diego AP ([iPapiDiego](https://github.com/iPapiDiego)).

## Opcional: medidores 5 h / semana al abrir

La ventana los recibe de Claude al conversar. Para verlos desde que se abre,
agrega esto en tu `~/.claude/statusline-command.sh` (donde ya tengas `$input`):

```bash
printf '%s' "$input" | jq -c '.rate_limits' > "$HOME/.cache/claude-uso.json" 2>/dev/null
```

---
name: macos-ajustes
description: Leer y cambiar ajustes de macOS (Dock, Finder, modo oscuro, fondo, capturas de pantalla, permiso de Grabación de pantalla, energía y suspensión, atajos de teclado). Úsalo cuando el usuario pida personalizar o arreglar algo del escritorio o del sistema.
---

# Ajustes de macOS

## Antes de tocar nada
- Lee el valor actual: `defaults read <dominio> <clave>` (y su tipo: `defaults read-type <dominio> <clave>`). Si dice que no existe, está el de fábrica.
- Respalda siempre el dominio antes de escribir:
  `mkdir -p ~/.local/state/claude-panel && defaults export <dominio> ~/.local/state/claude-panel/<dominio>-$(date +%Y%m%d-%H%M%S).plist`
- Di qué vas a cambiar y cómo deshacerlo: volver a escribir el valor anterior, `defaults delete <dominio> <clave>` si no existía, o `defaults import <dominio> <respaldo>`.

## Herramientas
| Tarea | Comando |
|---|---|
| Dock: ocultarse solo | `defaults write com.apple.dock autohide -bool true` |
| Dock: tamaño y posición | `defaults write com.apple.dock tilesize -int 48`, `defaults write com.apple.dock orientation -string left` (`left`, `bottom`, `right`) |
| Dock: apps recientes | `defaults write com.apple.dock show-recents -bool false` |
| Finder: archivos ocultos | `defaults write com.apple.finder AppleShowAllFiles -bool true` |
| Finder: extensiones | `defaults write -g AppleShowAllExtensions -bool true` |
| Finder: barra de ruta y de estado | `defaults write com.apple.finder ShowPathbar -bool true`, `… ShowStatusBar -bool true` |
| Apariencia (leer) | `defaults read -g AppleInterfaceStyle` (`Dark`; si da error, está en claro) |
| Modo oscuro (cambiar) | `osascript -e 'tell application "System Events" to tell appearance preferences to set dark mode to true'` (`false` para claro) |
| Fondo de pantalla | `osascript -e 'tell application "System Events" to tell every desktop to set picture to "/ruta/imagen.jpg"'` |
| Capturas: carpeta | crea la carpeta y `defaults write com.apple.screencapture location -string "$HOME/Pictures/Capturas"` |
| Capturas: formato y sombra | `defaults write com.apple.screencapture type -string jpg`, `… disable-shadow -bool true` |
| Abrir Ajustes del Sistema | `open "x-apple.systempreferences:"` |

## Para que se note el cambio
- Dock: `killall Dock` (avisa antes: desaparece un momento).
- Finder: `killall Finder` (avisa antes: puede cerrar sus ventanas).
- Capturas y barra de menús: `killall SystemUIServer`.

## Permiso de Grabación de pantalla (para ver la pantalla)
Sin él, `active_context` no trae los títulos de las ventanas y `look_at_screen` y la captura de zona no funcionan.
Solo el usuario puede concederlo: no lo intentes con comandos, `tccutil` ni editando la base de datos de permisos.

1. Abre el apartado: `open "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"`
   (o que pulse **Abrir Ajustes** en los Ajustes de Claude Panel > «Ver la pantalla», que además dice si ya está concedido).
2. En *Privacidad y seguridad > Grabación de pantalla y audio del sistema*, que active **Claude Panel**.
   Si no sale en la lista, con «+» se añade la app (`/Applications` o `~/Applications`).
3. Que cierre Claude Panel con «Salir» y la vuelva a abrir: el permiso se aplica al arrancar.

Tras actualizar la app (no tiene firma de Apple), macOS puede volver a pedirlo: si aparece activada pero no funciona,
que la quite de la lista con «−» y la añada otra vez.

## Energía (`pmset`)
- Leer: `pmset -g` (en uso), `pmset -g custom` (batería y cargador), `pmset -g assertions` (qué impide dormir).
- Cambiar necesita root:
  `osascript -e 'do shell script "pmset -b displaysleep 10" with administrator privileges'`
  (`-b` batería, `-c` cargador, `-a` ambos; `displaysleep`, `sleep` en minutos, `0` = nunca). Anota el valor anterior para deshacer.

## Atajos de teclado
- Atajos de menú de una app: `defaults write <dominio> NSUserKeyEquivalents -dict-add 'Nombre exacto del menú' '@$k'`
  (`@` ⌘, `$` ⇧, `~` ⌥, `^` ⌃; con `-g` en lugar del dominio, para todas las apps). Usa comillas simples y reinicia la app.
- Atajos del sistema (Spotlight, capturas, Mission Control): que el usuario los cambie en
  `open "x-apple.systempreferences:com.apple.Keyboard-Settings.extension"`. No edites `com.apple.symbolichotkeys` a mano.

## Reglas
- Ajustes del usuario: sin root. Root solo para lo de todo el equipo (`pmset`, `/Library`), con la ventana nativa de macOS
  (`osascript -e 'do shell script "<comando>" with administrator privileges'`). Nunca `sudo`, nunca pidas la contraseña en el chat.
- La primera vez macOS puede pedir permiso para controlar «System Events» o Finder: avisa. Si se denegó, se activa en Ajustes del Sistema > Privacidad y seguridad > Automatización.
- Safari, Mail y otras apps protegidas pueden rechazar `defaults`: cambia el ajuste desde la app.
- No desactives protecciones del sistema (SIP, Gatekeeper, FileVault, cortafuegos).

---
name: homebrew
description: Instalar, quitar, buscar y actualizar programas en macOS con Homebrew (herramientas de terminal y apps con casks). Úsalo cuando el usuario pida instalar una app, actualizar sus programas o le falte un comando.
---

# Programas con Homebrew

Homebrew trabaja sin root: nunca `sudo brew` ni `brew` dentro de `with administrator privileges`. Nunca pidas la contraseña en el chat.

## Antes
- `command -v brew`; si no aparece, prueba `/opt/homebrew/bin/brew` (Apple Silicon) o `/usr/local/bin/brew` (Intel).
- Si no está instalado, no lo instales tú (su instalador pide la contraseña en la terminal): pásale al usuario https://brew.sh para hacerlo en Terminal.

## Buscar antes de instalar
- `brew search <palabra>`, `brew info <nombre>`, `brew info --cask <app>`.
- Herramientas de terminal: fórmula. Apps con ventana: cask.
- Si la app ya está en `/Applications` sin Homebrew, dilo antes de instalar encima.

## Comandos
| Tarea | Comando |
|---|---|
| Instalar herramienta | `brew install <fórmula>` |
| Instalar app | `brew install --cask <app>` |
| Quitar (confirma antes) | `brew uninstall <fórmula>`, `brew uninstall --cask <app>` |
| Instalados | `brew list --formula`, `brew list --cask`, `brew leaves` (los que pediste tú) |
| Qué está desactualizado | `brew update` y luego `brew outdated` |
| Actualizar | `brew upgrade` (todo) o `brew upgrade <nombre>` |
| Liberar espacio | `brew cleanup -n` (solo muestra) y, con confirmación, `brew cleanup` |
| Dependencias que ya no se usan | `brew autoremove --dry-run` y, con confirmación, `brew autoremove` |
| Servicios | `brew services list`, `brew services start <nombre>`, `brew services stop <nombre>` |

## Reglas
- Antes de `uninstall`, `cleanup`, `autoremove` o de actualizarlo todo, muestra qué va a cambiar y espera el OK.
- `brew uninstall --zap` borra además ajustes y datos de la app en `~/Library`: solo si el usuario lo pide.
- Algunos casks piden la contraseña de administrador en la terminal y aquí fallarán: no lo fuerces, dale el comando al usuario para que lo corra en Terminal.
- No agregues taps de origen dudoso ni quites la cuarentena de macOS para saltarte Gatekeeper.

---
name: diagnostico
description: Diagnosticar la Mac - lentitud, RAM, CPU, temperaturas, disco lleno, errores, apps que se cierran, arranque lento, batería. Úsalo cuando el usuario diga que algo va lento, falla o quiera saber el estado de su Mac.
---

# Diagnóstico del sistema

Empieza leyendo, sin cambiar nada. No recorras carpetas de nube ni volúmenes de red (`~/Library/CloudStorage`, iCloud Drive, `/Volumes`): son lentos. Resume en pocas líneas qué encontraste y qué recomiendas.

Para que se ejecuten sin pedir permiso, escribe cada comando en una línea y sin variables, `$(…)`, bucles ni comentarios; encadena con `|`, `;` o `&&`.

| Qué | Comando |
|---|---|
| RAM y presión de memoria | `memory_pressure` (la última línea da el % libre), `vm_stat`, `sysctl vm.swapusage` |
| RAM por aplicación | `python3 memoria-por-app.py` (en la carpeta de esta habilidad) |
| Procesos que más ocupan | `top -l 1 -o mem -n 15` |
| CPU | `uptime`, `ps aux -r | head -12` |
| Temperatura y frenado | `pmset -g therm`; con root: `osascript -e 'do shell script "powermetrics --samplers thermal -n 1" with administrator privileges'` |
| Disco | `df -h` (mira `/System/Volumes/Data`), `diskutil list`, `du -shx ~/Library/Caches/* ~/Downloads 2>/dev/null | sort -h | tail` |
| Salud del disco | `diskutil info disk0 | grep SMART` |
| Errores recientes | `log show --last 1h --style compact --predicate 'messageType == error' | tail -40` (es enorme: recorta siempre) |
| Apps que se cierran | `ls -t ~/Library/Logs/DiagnosticReports | head` |
| Arranque lento | `osascript -e 'tell application "System Events" to get the name of every login item'`, `ls ~/Library/LaunchAgents /Library/LaunchAgents /Library/LaunchDaemons`, `launchctl list | grep -v com.apple` |
| Hardware y versión | `system_profiler SPHardwareDataType`, `sw_vers` |
| Batería | `pmset -g batt`; ciclos y estado: `system_profiler SPPowerDataType` |
| Qué impide dormir | `pmset -g assertions` |

`memory_pressure` siempre sin opciones: con `-l`, `-p` o `-S` **provoca** presión de memoria.

## RAM por aplicación: cifras exactas
- Usa siempre `memoria-por-app.py` (está junto a este archivo). Llámalo con la **ruta absoluta**
  de la carpeta de esta habilidad: `cd /ruta/absoluta/diagnostico && python3 memoria-por-app.py`.
  Así se ejecuta sin pedir permiso; con una ruta relativa la app le pregunta al usuario.
  Da la **RAM real** de cada app sumando todos sus procesos: la «Memoria» de Monitor de Actividad.
- **No sumes la columna RSS de `ps`** ni digas "aproximado" o "inflado": RSS cuenta varias veces
  las bibliotecas compartidas y no ve la memoria comprimida.
- Da las cifras tal cual salen (p. ej. "Google Chrome: 1.40 GB"). Incluyen memoria comprimida y en
  intercambio, así que el total puede no cuadrar con la RAM usada: si pasa, dilo.
- Solo salen los procesos del usuario. Los del sistema (WindowServer, por ejemplo) se ven con `top`.
- El panel de Claude (esta ventana) y Claude Code en la terminal salen por separado.

## Limpieza segura (pide confirmación)
- Homebrew: `brew cleanup -n` para ver y `brew cleanup` para liberar.
- Cachés de una app: muestra cuánto ocupan, ciérrala y manda la carpeta a la papelera con `trash`.
- La papelera la vacía el usuario desde Finder.
- Nunca borres en `~` sin mostrar antes qué y cuánto.
- Root solo con la ventana nativa (`osascript … with administrator privileges`). Nunca `sudo`, nunca pidas la contraseña en el chat.

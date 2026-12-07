# Arquitectura

## Capas

```mermaid
flowchart TB
    subgraph scripts["scripts/ (bash + KWin JS)"]
        toggle[toggle.sh] -->|lanza| app
        toggle -->|coloca / minimiza| kwin[(KWin)]
    end
    subgraph pkg["src/claude_panel"]
        app[app.py] --> window[ui/window.py]
        window --> views[ui/views]
        window --> comps[ui/components]
        views --> comps
        window --> bridge[core/bridge.py]
        window --> system[system/]
        comps --> core[core/*]
        comps --> theme[theme/]
        bridge --> core
    end
    bridge <-->|stdin/stdout| cli[claude CLI]
    cli <--> api[(API de Anthropic)]
```

| Capa | Puede importar | No puede importar |
|---|---|---|
| `config.py` | stdlib | Qt, nada del paquete |
| `core/` | `config`, QtCore/QtGui, SDK | QtWidgets, `ui/` |
| `theme/` | `config`, QtGui/QtSvg | `ui/`, `core/` |
| `system/` | QtCore/QtGui, stdlib | `ui/` |
| `ui/components/` | `core`, `theme`, `config` | SDK directo, `ui/window` |
| `ui/views/` | lo anterior + `components` | SDK directo |
| `ui/window.py` | todo | — |

## Hilos

Qt corre en el hilo principal. El SDK es asyncio. `ClaudeBridge` arranca un bucle
asyncio en un hilo *daemon* y le envía corrutinas con `run_coroutine_threadsafe`.
Las respuestas vuelven a la UI por **señales Qt**, que se encolan solas entre hilos.

```mermaid
sequenceDiagram
    participant U as Usuario
    participant W as MainWindow (hilo Qt)
    participant B as ClaudeBridge (hilo asyncio)
    participant C as claude CLI
    U->>W: escribe y Enter
    W->>B: send(text, images)
    B->>C: query()
    C-->>B: StreamEvent text_delta
    B-->>W: text_delta(str)
    W->>W: ChatView.append_delta
    C-->>B: can_use_tool(Bash)
    B-->>W: permission_requested(id, título, detalle)
    W->>U: PermissionCard
    U->>W: Permitir / Denegar
    W->>B: answer_permission(id, ok)
    B->>C: PermissionResultAllow / Deny
    C-->>B: ResultMessage
    B-->>W: context_usage, finished("")
```

## Memoria: reposo y carga diferida

- **Carga diferida:** el SDK de Claude cuesta ~75 MB y ~0,5 s al importarse. `ui/` no lo
  importa al arrancar: `MainWindow._ensure_bridge()` lo carga 150 ms después de mostrar la
  ventana, y `core/history.py` lo importa dentro de sus funciones.
- **Reposo:** tras `IDLE_SUSPEND_MS` (5 min) sin enviar ni activar la ventana,
  `ClaudeBridge.suspend()` cierra el proceso `claude` (~150 MB) y guarda el `session_id`.
  Al activarse la ventana, `wake()` reconecta en segundo plano con `resume`. Si se envía
  algo antes, `send()` reconecta solo. El estado muestra «en reposo».
- La parte de Python (Qt + SDK, ~130 MB) sigue viva mientras la ventana existe. Con ✕ se
  libera todo.

## Permisos

El usuario elige el modo con el candado del compositor (`config.PERMISSION_MODES`):

| Modo | Qué pasa |
|---|---|
| Preguntar (`default`) | Todo lo no trivial muestra la tarjeta de permiso. Modo con el que arranca la app. |
| Plan (`plan`) | Solo lee. Al terminar llama a `ExitPlanMode`; la tarjeta muestra el plan. Al aprobarlo, `_ask_permission` devuelve `setMode` al modo anterior y emite `mode_changed`. |
| Aceptar ediciones (`acceptEdits`) | Edita archivos sin preguntar; los comandos sí preguntan. |
| Auto (`auto`) | Un clasificador del CLI aprueba lo seguro y pregunta lo riesgoso. |
| Bypass (`bypassPermissions`) | Nada pregunta (el CLI ni llama a `can_use_tool`). El CLI solo lo acepta al arrancar: entrar reconecta con `resume`. Pide confirmación y no se guarda. |

Comandos de solo lectura: `_ask_permission` aprueba sin tarjeta los `Bash` que
`core/readonly.py:is_read_only` considera informativos (free, df, ps, journalctl, dnf list…).
Es conservador: programas desconocidos, redirecciones a archivo, `$(…)`, `&` o flags como
`-delete`, `-exec` o `sed -i` siempre preguntan. Se apaga en Ajustes > Permisos.

Lo que también pregunta, porque la shell puede convertirlo en otra cosa: `$'…'`, `${x:-…}`, llaves que
generan opciones (`{-delete,}`), `xargs` con programas que dependen de sus opciones, y variables o `$(…)`
usados como argumento de esos programas (`find`, `git`, `sed`, `rpm`…). Los comentarios se leen como
bash (`#` al inicio de una palabra). `ping`, `dig` y `host` solo pasan solos hacia direcciones locales,
resolvers públicos conocidos, una lista corta de dominios (`_KNOWN_HOSTS`) o la puerta de enlace sacada
de `ip`/`nmcli` en el mismo comando: un nombre inventado podría sacar datos por DNS.

Los demás cambios usan `client.set_permission_mode()` en vivo. Root siempre va por
`pkexec`: aunque esté en Bypass, KDE pide la contraseña.

En modo Preguntar: `ClaudeAgentOptions(permission_mode="default", can_use_tool=...)`. Cada herramienta
que Claude Code no considera segura (todo menos lecturas como `ls` o `echo`) llama a
`_ask_permission`. Esa función crea un `Future`, emite `permission_requested` y
**espera**. Solo `answer_permission` lo resuelve. `_restart()` (nuevo chat, cambio de
esfuerzo o retomar una conversación) deniega lo que quedara pendiente.

## Acceso, skills y conectores

- `add_dirs`: la carpeta personal y las bibliotecas de Steam fuera de ella
  (`core/workspace.py:extra_dirs`, lee `libraryfolders.vdf`).
- Montajes de nube o red (Google Drive con rclone, sshfs, NFS, SMB) se detectan en
  `/proc/self/mounts` (`read_remote_mounts`). El prompt le dice a Claude que los ignore
  salvo que el usuario los pida: no se bloquean, solo son lentos.
- Skills: `setting_sources=["project"]` carga `SESSION/.claude/skills`, un enlace a `templates/skills/` del repo. No se usa `skills="all"`: el SDK metería `Skill` en `allowed_tools` y se aprobaría sin preguntar.
- MCP: la sesión ve los conectores de la cuenta de claude.ai y los añadidos con
  `claude mcp add --scope user`. Ajustes los lista con `get_mcp_status()`.

## Datos

| Qué | Dónde |
|---|---|
| Código | repo (`~/.local/share/claude-panel`) |
| Directorio de la sesión y su `CLAUDE.md` | `~/.local/state/claude-panel/session/` |
| Historial (lo guarda Claude Code) | `~/.claude/projects/-home-<usuario>--local-state-claude-panel-session/` |
| Preferencias | `~/.config/claude-panel/prefs.json` |
| SVG para QSS | `~/.cache/claude-panel/` |
| Uso 5 h / semana (opcional) | `~/.cache/claude-uso.json`, lo escribe la statusline |
| Log | `$XDG_RUNTIME_DIR/claude-panel.log` |

## Ventana

- Sin marco (`FramelessWindowHint`) y fondo translúcido. La "tarjeta" lleva un margen
  de `SHADOW` px que sirve para la sombra y para redimensionar
  (`startSystemResize`). La cabecera mueve la ventana (`startSystemMove`).
- En Wayland una app no puede colocarse sola. `toggle.sh` carga un script KWin
  residente (`claude-panel-dock`) que, al aparecer la ventana, la pone donde la dejó el
  usuario (`window_pos` en preferencias) o, si no hay posición o ya no cae en ninguna
  pantalla, arriba a la derecha. Al terminar de moverla o estirarla, el script llama por
  D-Bus a `io.github.claudepanel` `/Window` `SavePosition("x,y")` (`system/window_dbus.py`)
  y la app la guarda. El ancho mínimo es el preset Compacto (420 px lógicos).
- Regla KWin (`~/.config/kwinrulesrc`, wmclass `claude-panel`): siempre encima y fuera de
  la barra de tareas y del paginador.

## Mientras Claude trabaja

- `ClaudeBridge.activity` avisa en cuanto empieza un bloque de razonamiento («Pensando») o una
  herramienta (`content_block_start`), antes de que llegue texto. La ventana lo muestra en
  `ActivityIndicator` junto con `tool_used` y las tarjetas de permiso.
- El compositor no se bloquea: se puede escribir, pegar y adjuntar. Lo que se envía mientras
  Claude responde queda en `MainWindow._queue` (se ve en `QueueBar`) y, al terminar el turno
  (o al detenerlo), se manda todo junto como un solo mensaje, como hace Claude Code.
- Con la caja vacía, el botón de enviar es ⏹ (detener). Modelo, esfuerzo y permisos sí se
  bloquean, porque cambiarlos reinicia o reconfigura la sesión.


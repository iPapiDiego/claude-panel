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

`ClaudeAgentOptions(permission_mode="default", can_use_tool=...)`. Cada herramienta
que Claude Code no considera segura (todo menos lecturas como `ls` o `echo`) llama a
`_ask_permission`. Esa función crea un `Future`, emite `permission_requested` y
**espera**. Solo `answer_permission` lo resuelve. `_restart()` (nuevo chat, cambio de
esfuerzo o retomar una conversación) deniega lo que quedara pendiente.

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
  residente (`claude-panel-dock`) que, al aparecer la ventana, la pega arriba a la
  derecha de su pantalla, a todo lo alto. El ancho va de 480 a 640 px lógicos, así que
  funciona con cualquier resolución y escala.
- Regla KWin (`~/.config/kwinrulesrc`, wmclass `claude-panel`): siempre encima y fuera de
  la barra de tareas y del paginador.

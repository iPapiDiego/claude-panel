# Estrela (claude-panel)

**Estrela** es el nombre visible de la app (Linux y macOS); los identificadores internos siguen siendo `claude-panel` (paquete `claude_panel`, `BUNDLE_ID`
`io.github.claudepanel`, `EXECUTABLE`, `config.APP_ID`, carpetas de datos, pid, log, llavero, `claude-panel.desktop`, `resourceClass` y
los assets del `.dmg`). El repo de GitHub es `iPapiDiego/estrela` (antes `iPapiDiego/claude-panel`, que redirige: no crees otro con ese nombre). «Claude Panel» solo queda como `LEGACY_APP_NAME` (`system/bundle.py`) para la transición, el nombre del certificado de firma
y las notas de versiones (las ya publicadas y las que cuentan el cambio de nombre). Si «Claude» nombra la IA o el proveedor, se queda.

Ventana de chat con Claude para la barra superior de KDE Plasma 6 (Fedora, Wayland) y la barra de
menús de macOS.
Python 3.12+, PySide6 (Qt 6) y Claude Agent SDK. Documentación en `docs/`. Mejoras pendientes en `ROADMAP.md`.

> **ANTES DE CUALQUIER OTRA COSA: usa el grafo de código (codebase-memory-mcp).**
> Tu primera acción en cada sesión (y tras compactar) es `list_projects` + `index_status`.
> Para entender o buscar código: `search_graph`, `search_code`, `get_code_snippet`, no grep, sed ni cat.
> Antes de editar un símbolo: `trace_path(direction="both")`. Antes de commitear: `detect_changes()`.
> No es opcional: los hooks de `.claude/hooks/` lo recuerdan al iniciar y **bloquean `git commit`**
> hasta que llames a `detect_changes()`. Detalle en «Grafo de código», más abajo.

## Comandos

```bash
venv/bin/ruff check src tests scripts  # lint
venv/bin/ruff format src tests scripts # formato
venv/bin/pytest -q                     # pruebas rápidas (sin interfaz, offscreen)
venv/bin/pytest -q -m ""               # todas, también las lentas (instaladores, hooks, self-test); es lo que corre CI
venv/bin/pytest -q -m "" -n auto       # lo mismo repartido entre los núcleos (pytest-xdist), mucho más rápido
CLAUDE_PANEL_SLOW_TESTS=1 venv/bin/pytest -q -m ui -n auto   # las de interfaz como en una máquina lenta (el CI de macOS)
scripts/ci-local.sh                    # como CI aquí: venv temporal (Python 3.13 + PySide6 de PyPI), pytest -m "" -n auto con el DejaVu de tests/fonts y las de interfaz otra vez en modo lento; se corre antes de pedir un commit que toque la UI
scripts/build-dmg.sh                   # solo macOS (arm64): dist/claude-panel-X.Y.Z-arm64.dmg y .sha256
scripts/make-signing-cert.sh           # solo macOS, una vez: certificado de firma para que los permisos sobrevivan a las actualizaciones

# Linux
scripts/install.sh                     # instalar o actualizar (detecta el sistema)
scripts/toggle.sh                      # abrir / ocultar la app instalada
kill "$(cat "$XDG_RUNTIME_DIR/claude-panel.pid")"; scripts/toggle.sh   # reiniciar tras un cambio
cat "$XDG_RUNTIME_DIR/claude-panel.log"            # salida y errores de la app
```

Venv: `uv venv --system-site-packages venv`, luego `uv pip install -e . ruff pytest pytest-timeout pytest-xdist`.
PySide6 viene de Fedora (`python3-pyside6`), no del venv.

**Pruebas y tiempo:** ninguna prueba puede depender de lo rápida que sea la máquina. Si comprueba que un temporizador corto
**aún no** ha disparado, que controle ella cuándo corre (`timer.setInterval(60_000)` y `timer.start(0)`); para esperar, `wait_for`
o `settle` de `tests/conftest.py` (dan al menos `MIN_PASSES` pasadas de eventos aunque el plazo haya vencido).
`CLAUDE_PANEL_SLOW_TESTS=1` mete una pausa en cada pasada de eventos y enseña aquí lo que fallaría en el CI.

En macOS:

```bash
scripts/install.sh                     # crea el venv (PySide6 de pip) y el .app; repetirlo actualiza
uv pip install --python venv/bin/python ruff pytest pytest-timeout pytest-xdist
pkill -f 'Estrela.app/Contents/MacOS/python'; sleep 1; open ~/Applications/"Estrela.app"   # reiniciar
cat ~/Library/Logs/claude-panel.log    # solo si la abrió el arranque automático; si no, ciérrala
venv/bin/python -m claude_panel        # y lánzala desde la terminal para ver los errores
"build/dist/Estrela.app/Contents/MacOS/claude-panel" --self-test   # probar la app empaquetada (tras build-dmg.sh)
```

La app de macOS también se reparte como `.dmg` sin firma de Apple y se actualiza sola: sacar una versión
(`git tag vX.Y.Z`) está en `docs/publicar-version.md`; cómo funciona, en `docs/arquitectura.md` («App empaquetada»).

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
- **Reindexar siempre tras cambios:** los hooks de `.claude/settings.json` reindexan al iniciar la
  sesión, tras cada Edit/Write y tras cada Bash que cambie archivos (`.claude/hooks/reindex-if-changed.sh`).
  Si los hooks no están activos (p. ej. `disableAllHooks`), reindexa a mano tras cada cambio:
  `codebase-memory-mcp cli --quiet index_repository --repo-path "$PWD" </dev/null`
- **Commit bloqueado sin `detect_changes()`:** `.claude/hooks/guard-commit.sh` deniega `git commit`
  si no has llamado a `detect_changes()` después del último cambio en el árbol de trabajo.
- Si las herramientas MCP no están conectadas en la sesión, usa el mismo comando `cli` con
  la herramienta que necesites (`codebase-memory-mcp cli <tool> --help`).

## Arquitectura (resumen)

- `src/claude_panel/core/`: lógica. **Nunca importa QtWidgets.** Con el SDK solo hablan
  `bridge.py` (la sesión), `tools_server.py` (el servidor MCP «panel», dentro de la app: las
  herramientas `mcp__panel__*` con las que Claude ve el escritorio), `history.py` (lee las transcripciones) y
  `memory_review.py` (el repaso con Haiku de lo que el usuario escribió; es el único módulo de memoria con el SDK:
  `memory.py` guarda los datos sin SDK).
- Proveedores (`core/providers.py`, sin Qt ni SDK): Claude (suscripción o API key), DeepSeek, Kimi, GLM y MiniMax. Todos hablan el
  protocolo de Anthropic, así que sirven el mismo SDK y la misma CLI; solo cambian el entorno de la CLI (`provider_env`, que va
  en `ClaudeAgentOptions.env` y, repetido, en el `env` de `ClaudeAgentOptions.settings` —así gana al `env` de un
  `.claude/settings.json` de la sesión, que Claude puede escribir—, nunca en `os.environ` y **nunca con la key**) y el ajuste
  `apiKeyHelper` (`helper_settings`, en `ClaudeAgentOptions.settings`). `keyhelper.py` es ese helper: la CLI lo ejecuta, él lee la key
  del llavero y la imprime. `providers.capabilities(provider, model)` dice qué puede hacer cada modelo (imágenes, pantalla, búsqueda web, Auto).
  `core/key_check.py` prueba una key con una petición de un token (solo `urllib`) y traduce errores a mensajes claros (también los del
  chat); `system/secrets.py` guarda las keys en el llavero del sistema (`keyring`); `core/chat_providers.py`
  anota con qué proveedor es cada chat; `ui/provider_flow.py` lleva el flujo de la key (probar, guardar, límites, usar, borrar; todo
  el llavero en hilos), `ui/components/limitations_dialog.py` es el aviso previo a usar un proveedor y
  `ui/components/provider_section.py` es la sección «Proveedor» de Ajustes. Los límites «5 h» y «Semana» son solo de la suscripción de
  Claude (`UsageStrip.set_subscription`; no se consulta nada de claude.ai con otro proveedor): con el resto se ven los tokens del chat
  (`core/usage.Tokens`) y el contexto (calculado con `Provider.compact_window` si no es Claude), nunca dinero. Las señales
  `token_usage` y `context_usage` llevan la generación del chat (`ClaudeBridge.usage_generation`); la ventana descarta las que
  llegan tarde de un chat o un proveedor que ya se dejó.
- `src/claude_panel/ui/`: widgets. Habla con Claude solo a través de las señales de `ClaudeBridge`.
  `components/` son piezas reutilizables y `views/` son pantallas. `window.py` solo conecta.
- `src/claude_panel/theme/`: colores, iconos SVG y QSS. No escribas colores sueltos en los widgets. **El acento depende del
  proveedor: es el violeto de Estrela (`palette.ACCENT`, `#8B5CF6`), el mismo con todos; el orbe añade magenta, cian y azul
  (`palette.ORB_*`). Es una constante: no hay `refresh_theme` ni cambio de tema al cambiar de proveedor. Los rellenos de botón usan
  `accent_fill()` y el texto encima `on_accent()` (contraste ≥ 4.5). **El orbe** (`theme/orb.py`, solo QtGui: `paint_orb`, `render`,
  `tray_rest`, `orb_layers`, `paint_layers`; widget `ui/components/orb.py:Orb`) está en la cabecera, la bienvenida, el indicador de actividad y la bandeja (macOS y
  Linux, a color, nunca plantilla). Los orbes **de la ventana** (cabecera, bienvenida, indicador de actividad y firma) se mueven siempre,
  despacio en reposo y más rápido mientras la IA trabaja (`MainWindow.set_busy`), salvo que el usuario apague «Animar el icono en
  reposo» (Ajustes › Ventana, `animate_idle` en `prefs.json`) o macOS tenga «Reducir movimiento» (`macos.reduce_motion`, que se relee
  al mostrar la ventana): entonces solo se mueven trabajando. **El icono de la barra de menús o de la bandeja es un solo fotograma,
  siempre quieto** (cada cambio del icono cuesta ~6 ms de CPU a AppKit: medido). **Toda animación de `ui/` va por el reloj común**
  (`ui/components/animation_clock.py`): un solo `QTimer` preciso, **con tope por suscriptor** (`max_hz`; Diego lo aprobó el 2026-12-11 y
  sustituye a su regla anterior de «los Hz del monitor, sin tope», porque cada fotograma entregado cuesta también en WindowServer):
  60 por defecto (orbes trabajando, escritura, brillo del texto de actividad), 30 el orbe en reposo y hasta 120 el scroll suave y
  `fade_in`, que duran un instante, y estirar la ventana en macOS, mientras dura el arrastre. El ritmo real es la frecuencia del monitor donde está la ventana (`QScreen.refreshRate()`; se
  reajusta en `screenChanged` y `refreshRateChanged`) dividida por el menor entero que no pase del tope (120→60, 144→48, 165→55,
  240→60; en reposo 120→30), salvo un monitor de hasta 75 Hz, que va a sus Hz; mínimo `MIN_HZ` (`animation_hz`). El reloj corre al
  ritmo más alto que pida alguien en ese momento y los de ritmo menor se saltan los ticks que no les tocan (un solo flush por tick);
  al acabar un scroll baja. El `QTimer` solo entiende ms enteros, así que el siguiente tick se calcula desde una hora límite que avanza
  un periodo exacto (la cadencia media es la pedida, ±1 %) y no se crea ningún objeto por tick. Solo corre mientras algo animado es
  visible (con la ventana oculta, 0 timers). Lo animado toma su estado del **tiempo** del tick (`advance(now)`), nunca
  del número de ticks; los orbes devuelven cuántos píxeles van atrasados y el reloj los repinta (solo su rectángulo, `update(rect)`)
  cuando se vería distinto, todos a la vez. Lo demás (escritura de la respuesta, brillo del texto de actividad, entrada de los
  mensajes con `fade_in`, scroll suave con `SmoothScroll`, el vuelo de la ventana hacia su icono al cerrar, `ui/components/fly_away.py`,
  **solo en macOS**, que no se hace al capturar, al salir ni con «Reducir movimiento» (en Linux no hay animación propia: minimiza al
  instante y anima KDE), y el estirado por los bordes en macOS, `ui/components/edge_stretch.py`:
  el ratón solo deja el último punto y hay como mucho un `setGeometry` por fotograma; al soltar se aplica el último y sale del reloj)
  usa `Tween` o se suscribe al reloj: **no pongas `QTimer`,
  `QPropertyAnimation` ni `QVariantAnimation` para animar** (`tests/test_animation_clock.py` lo vigila). Los orbes se componen con
  capas pre-renderizadas una vez por tamaño y ratio (`theme/orb.orb_layers`, `paint_layers`: solo rotaciones, escala y opacidad por
  fotograma); el orbe grande (`detail` < 1) se compone en un búfer menor y se escala una vez. La variable `CLAUDE_PANEL_FORCE_HZ` simula los Hz del monitor
  (para medir con una frecuencia que no tiene); los topes se aplican encima. **Pausa por inactividad**
  (`ui/components/idle_pause.py:IdlePause`, la crea la ventana): tras `animation_pause_min` minutos (Ajustes › Ventana › «Pausar
  animaciones sin uso tras»: 1, 5, 15, 60; 0 = Nunca; 5 por defecto y con cualquier valor guardado que no sea válido) sin interacción
  con la ventana y sin turno en curso, los orbes en reposo frenan en ~0,6 s y quedan quietos en su fase (`Orb.set_paused`: salen del
  reloj, que se queda sin timer: 0 fps); reanudan al instante, acelerando desde esa fase, con cualquier interacción, algo del agente,
  un turno nuevo o al mostrar la ventana. **Con el agente trabajando (`composer.busy`, también esperando un permiso) nunca hay
  pausa**; la cuenta empieza al terminar el turno. Es **un solo `QTimer` de disparo único**, que el ratón nunca reinicia: la
  interacción solo guarda la hora (`note()`) y, al vencer, se rearma lo que falte. La detección es un filtro de eventos en Python sobre
  `QApplication`, puesto solo con la ventana visible (+0,25 µs por evento: medido); un ratón quieto, o los movimientos que Qt se
  inventa bajo él, no cuentan. Si el reposo ya no se mueve (el ajuste apagado, «Reducir movimiento») no hay timer ni filtro: la pausa no
  cambia nada (`MainWindow._apply_motion` se lo dice). Si cambias qué cuenta como uso, corre `tests/test_idle_pause.py`. **Mientras el usuario
  estira la ventana la app no la redimensiona sola** (`MainWindow._fit_size` lo deja pendiente y `_hand_done` lo hace al soltar, con el
  aviso de KWin o tras un rato sin tamaños nuevos, por si el aviso no llega). La sombra de la ventana es una imagen pequeña (esquinas y un
  tramo de cada borde) dibujada una vez por ratio y compuesta en 9 trozos para cualquier tamaño (`ui/components/card_shadow.py:paint`,
  idéntica píxel a píxel al dibujo entero: `tests/test_card_shadow.py`); **no pongas un `QGraphicsEffect` sobre la tarjeta**: re-renderiza y desenfoca toda la ventana en
  cada repintado de cualquier hijo. Los logos de
  los proveedores solo se ven en Ajustes › Proveedor (y el historial); la app no pinta uno en su cabecera ni en su bandeja.
- `src/claude_panel/system/`: la capa de plataforma. `config.PLATFORM` (`linux` o `macos`) decide en
  cada módulo (notificaciones, captura, login). Solo Linux: `window_dbus.py`; solo macOS: `macos.py`
  (Objective-C con `ctypes`) y `single_instance.py`. `desktop_actions.py` es lo que ejecuta las acciones en otras apps
  (un `osascript` por acción en macOS; `ydotool`, `wl-copy` y KWin en Linux). **En Wayland la app no sabe si está minimizada**
  (`isMinimized()` es `False` justo tras `showMinimized()`, no hay aviso cuando KWin minimiza o restaura, y solo KWin puede restaurar):
  `MainWindow` recuerda que la ocultó ella (`_hidden_by_us`) y `show_window` pide siempre a KWin que la traiga
  (`tests/test_linux_close.py`). `login_item.py` es «Abrir al iniciar sesión» en las dos
  (LaunchAgent en macOS; en Linux `~/.config/autostart/claude-panel.desktop` con `toggle.sh hidden`): la casilla lee `is_enabled()`, nunca
  las preferencias, y nada lo activa salvo el usuario (en Linux) o `first_run` (macOS empaquetada); `config` lo importa, así que
  `login_item` importa `config` solo dentro de las funciones.
- Empaquetada (`config.FROZEN`): `config.ROOT` es la carpeta de recursos dentro del `.app`; nunca asumas que `ROOT` es el repo
  ni que hay `.git`. `config.APP_BUNDLE` y `config.VERSION` (de `pyproject.toml`, única fuente). Lo que solo existe en la app
  empaquetada (primer arranque, actualizaciones) cuelga de `if config.APP_BUNDLE`.
- `scripts/`: `build-dmg.sh` y `claude-panel.spec` construyen el `.dmg` (con el certificado de `make-signing-cert.sh` la firma es estable; sin él, ad hoc). `install.sh` y `uninstall.sh` solo detectan el sistema (con `dispatch.sh`, en bash 3.2) y
  ejecutan `install/{linux,macos}.sh` o `uninstall/{linux,macos}.sh`. `install/mac_setup.py` escribe las
  notas, el `.app` y el LaunchAgent. `toggle.sh` (solo Linux, KWin JS) abre, oculta y coloca la ventana.

## Reglas

- **Linux y macOS, siempre los dos:** todo cambio tiene que funcionar en Linux (Fedora, KDE Plasma, Wayland) y en macOS, y
  probarse en los dos sistemas con la app real. Las pruebas y el CI no bastan: simulan la plataforma y no ven ni el aspecto ni lo
  que hace KWin o AppKit. Si desde aquí no se puede probar en uno, dilo claramente, explica qué hay que mirar allí y no des el
  cambio por terminado hasta que esté probado.
- **El rendimiento es prioridad:** ningún cambio puede empeorar la RAM, la CPU ni la GPU, en reposo, trabajando u oculta.
  Antes de elegir una solución, piensa en su coste; si toca pintado, animación, maquetado, timers, hilos, procesos o algo que
  crezca con el chat, mide antes y después (también con un chat largo) y da los números. Si algo cuesta más, dilo antes de
  aplicarlo y decide Diego.
- **Permisos:** el modo lo elige el usuario en el botón del candado (`config.PERMISSION_MODES`).
  La app arranca en `default` (pregunta todo), salvo que haya un Bypass recordado: Bypass solo se
  recuerda si el usuario lo acepta en la advertencia (`ui/components/bypass_dialog.py`) con «Recordarlo
  al abrir la app», y solo se restaura si las preferencias tienen `permission_mode` y `bypass_accepted`
  (`core/prefs.py:startup_mode`). El resto de modos se recuerdan sin más.
  En `default`, toda herramienta pasa por `ClaudeBridge._ask_permission`: nunca respondas
  permisos solo ni metas herramientas en `allowed_tools`.
  El CLI aprueba solo algunos comandos sin llamar a `can_use_tool`: el hook `PreToolUse`
  `ClaudeBridge._send_to_app` manda **todos** los comandos (`Bash` y `Monitor`) a `_ask_permission`,
  salvo en Auto y Bypass. No lo quites. `git` pregunta siempre.
  Excepción: comandos de solo lectura (`core/readonly.py`, desactivable en Ajustes). Ante la
  duda, `is_read_only` debe devolver False: añade un caso a `tests/test_readonly.py`.
  Las herramientas propias (`mcp__panel__*`) también pasan por `_ask_permission`: `active_context`
  (solo texto) cuenta como solo lectura y sigue ese mismo ajuste; `consultar_memoria` (lo que el panel recuerda del
  usuario, `core/tools.py:MEMORY_TOOLS`) también: solo lectura, sin tarjeta con `auto_read_only`, y con memoria apagada
  responde «memoria apagada»; `look_at_screen` (captura) solo se
  aprueba sin tarjeta con el modo acompañar encendido (el ojo, `ClaudeBridge.companion`).
  Las **acciones** (`type_text`, `press_keys` y `whatsapp_send`, `core/tools.py:ACTION_TOOLS`, que actúan en otras apps con
  `system/desktop_actions.py`) siempre muestran su tarjeta en Preguntar, con la frase de lo que van a hacer (`describe_tool`).
  Pasan solas solo en Auto y Bypass (lo decide `_ask_permission`); ni el ojo ni `auto_read_only` las aprueban. No las metas
  en `allowed_tools` ni les busques otro camino que salte `_ask_permission`.
  `crear_skill` (`core/tools.py:SKILL_TOOLS`: escribe un `SKILL.md` propio del usuario, nunca scripts) **siempre pregunta**,
  también en Auto y Bypass. No está en `ACTION_TOOLS`: su handler pide la tarjeta con `ClaudeBridge.confirm` (en Bypass la
  CLI no llama a `can_use_tool`) y `_ask_permission` la deja pasar para no duplicarla. No la metas en `allowed_tools`
  ni en `ACTION_TOOLS`.
  **Ajustes de la sesión:** la CLI carga `SESSION_DIR/.claude/` (ajustes con hooks, agentes, comandos) y `SESSION_DIR/.mcp.json`
  (servidores MCP) y ejecutan comandos propios sin pasar por `_ask_permission`. El hook `PreToolUse`
  `ClaudeBridge._protect_session` (matcher `Write|Edit|MultiEdit|NotebookEdit`, segundo de `_options`) **deniega** en todos los modos
  cualquier escritura ahí (salvo `.claude/skills/`, donde un archivo con enlaces duros cuenta como protegido; una ruta ilegible, como un NUL, se deniega; sigue enlaces, ignora mayúsculas y cuenta las rutas relativas desde la sesión y
  desde el `cwd` de la CLI: `core/workspace.py:is_protected_session_path`). Deniega y no pregunta porque en Bypass la CLI no
  consulta `can_use_tool` (lo dice el SDK) y en Auto y «Aceptar ediciones» aprueba las ediciones sola. No lo quites ni lo cambies por «ask».
  **Las tarjetas muestran todo:** `describe_tool` (la tarjeta y `crear_skill`) enseña el texto completo de `type_text`, `press_keys`,
  `whatsapp_send` (con el teléfono normalizado) y de la skill, dentro de un `QScrollArea` con altura máxima; solo `summarize_tool` (la
  línea del chat) recorta. No vuelvas a recortar lo que el usuario aprueba.
  **Conexiones:** `_connect_alone`, `_reconnect` y `_suspend` corren de uno en uno (`ClaudeBridge._connections`); un cliente que
  termina de conectar para un chat o proveedor que ya se dejó se desconecta. **Detener** no abandona el flujo: `_turn` (`_read_turn`) lee y descarta
  lo que queda hasta el `ResultMessage` y emite `finished("")` una vez, también si Detener llegó mientras se enviaba el mensaje. Esa
  espera tiene límite (`STOP_DRAIN_S`, 10 s; de inmediato si `interrupt()` falla): al vencer desconecta la CLI, deja `_client = None` (el
  siguiente turno reconecta) y termina el turno.
  **Memoria:** el repaso (`core/memory_review.py`) no lee lo que el usuario no escribió (el resumen de compactación ni los mensajes
  pegados de más de `MAX_MESSAGE_CHARS`); un hecho solo es `explicit` (fijado en el perfil) si el usuario pidió recordarlo
  («recuerda que…»), y `MemoryStore.apply` descarta lo que parece una orden o nombra herramientas, permisos o comandos
  (`core/memory.py:looks_like_instruction`). El perfil va en el prompt de sistema de todos los chats: no lo ablandes.
  `tests/test_bridge_permissions.py` protege esto: debe seguir pasando. `tests/test_docs.py` comprueba que esta sección
  nombra cada herramienta `mcp__panel__*` (las de ver y las de actuar) y que la arquitectura nombra cada módulo que usa el SDK:
  si añades una herramienta o un módulo con el SDK, actualiza este archivo.
- **Proveedores y keys:** un solo proveedor activo a la vez. Cambiar de proveedor (`ClaudeBridge.set_provider`) para la CLI del
  anterior y abre un chat **nuevo**; el historial de un chat solo se retoma con su proveedor. **Nunca** llama a `claude auth logout`
  (`system/claude_auth.py`) ni borra una key al cambiar. Las keys viven **solo en el llavero del sistema** (`system/secrets.py`):
  nunca en `prefs.json`, en un log, en `os.environ` ni en un mensaje de error; sin llavero no se guardan y se dice.
  **La key NUNCA va en el entorno de la CLI** (ni `ANTHROPIC_AUTH_TOKEN` ni `ANTHROPIC_API_KEY`): el `Bash` de Claude hereda ese
  entorno, `printenv` la mostraría, iría al modelo y quedaría en la transcripción. Llega por el `apiKeyHelper` de la CLI
  (`ClaudeAgentOptions.settings = {"apiKeyHelper": "<python> -P -E -m claude_panel.keyhelper <id>"}`; en la app empaquetada,
  `<app> --key-helper <id>`): un comando nuestro que lee la key del llavero y la imprime, con solo el id del proveedor como
  argumento. La CLI manda lo que imprime como `X-Api-Key` y como `Authorization: Bearer`, también con una URL base de un tercero, y
  el helper gana al login de Claude (comprobado con la CLI 2.1.341 contra un servidor local). El helper no hace logs, no importa Qt y
  se ejecuta con `-P -E` (la carpeta de la sesión, donde Claude puede escribir, no entra en `sys.path`, ni el `PYTHONPATH` del shell). El proceso de la app **no
  la persiste**: la leen un instante el puente al comprobar que está (`_require_key`), el repaso al comprobar la del chat
  (`_key_state`) y el flujo al probarla o guardarla (`ui/provider_flow.py`); el helper la lee al arrancar la CLI. Nunca va a un archivo,
  a `os.environ`, a una preferencia ni a una opción de la CLI. Todo acceso al llavero va **fuera del hilo de la UI** (un KWallet bloqueado no congela la app).
  `providers.scrub` quita de lo que muestra el puente cualquier cosa con forma de key. El SDK mezcla `{**os.environ, **options.env}`
  y la CLI lee una variable vacía como ausente, así que `provider_env` pone todas las variables del proveedor a `""` aunque el shell
  del usuario las exporte; con Claude por suscripción tampoco hay helper y la CLI sigue con el login. Un proveedor con key y sin key
  no arranca (`ClaudeBridge._require_key`, `ProviderError`): sin credencial la CLI usaría el login de Claude y lo mandaría a ese
  servidor. El repaso de memoria usa el proveedor **del chat** y su helper; si su key ya no está, se descarta. `_ask_permission` y el
  hook `_send_to_app` no distinguen proveedor: Preguntar, Bypass y `crear_skill` se comportan igual con todos
  (`tests/test_bridge_permissions.py` corre con cada uno). Auto solo existe donde `Provider.auto_mode` es True (por ahora Claude;
  el puente lo rechaza en `set_permission_mode`). Un modelo sin imágenes (`capabilities(...).images`) apaga adjuntar, pegar,
  capturar y el ojo, y `look_at_screen` responde «Este modelo no ve imágenes» sin capturar (su permiso no cambia).
- **Root:** solo con la ventana de contraseña del sistema: `pkexec` en Linux y
  `osascript … with administrator privileges` en macOS. Nunca `sudo`, nunca guardar ni pedir
  contraseñas en la app. Lo que deja instalado como root (el servicio `claude-panel-ydotoold` del botón «Activar»
  en Linux) el desinstalador no lo quita: explica el comando con `pkexec`.
- **Skills del asistente:** en `templates/skills/{common,linux,macos}/<nombre>/SKILL.md`. La sesión
  enlaza una por una las comunes y las de `config.PLATFORM` (`core/workspace.py:link_skills`), así que
  `git pull` las actualiza. Con el mismo nombre, gana la de la plataforma.
- Identificadores en inglés. Textos que ve el usuario y documentación, en español.
- Las señales de `ClaudeBridge` se emiten desde el hilo de asyncio: en la UI conéctalas
  normal (Qt las encola). No toques widgets desde corrutinas.
- Cosas que dependen del sistema van en `system/` o `scripts/`, no en `ui/`.
- Datos del usuario fuera del repo: sesión en `~/.local/state/claude-panel/session` (y el último
  chat de la app en `…/last_session`, y con qué proveedor es cada chat en `…/chat_providers.json`),
  preferencias en `~/.config/claude-panel/prefs.json` (`provider`, `provider_model:<id>`, `provider_effort:<id>`; nunca una key), las skills propias en `~/.config/claude-panel/skills/`, lo que el panel
  aprende del usuario en `~/.config/claude-panel/memory/memoria.json` y caché en `~/.cache/claude-panel`.
- La sesión vive fuera del repo a propósito: así el asistente no carga este CLAUDE.md.
- Git: **prohibido hacer commit o push salvo que el usuario lo pida explícitamente.** Deja los
  cambios sin commitear y avisa de qué quedó listo. Cuando lo pida: siempre en `main`, sin
  ramas, un commit por cambio lógico (Conventional Commits).
- Antes de dar un cambio por terminado (y antes de commitear, si lo pide): `ruff check`,
  `ruff format` y `pytest` (`pytest -m ""` antes de commitear o si tocaste `scripts/` o `.claude/hooks/`).
  Si el cambio toca la UI, antes de pedir el commit: `scripts/ci-local.sh` (es la corrida que ve la letra
  ancha del CI de Ubuntu).

## Verificar cambios de UI

Las pruebas de widgets cubren el comportamiento, no el aspecto. Reinicia la app y toma una captura
(Linux: `spectacle -b -n -f -o /tmp/x.png`; macOS: `screencapture -x /tmp/x.png`). También puedes instanciar `MainWindow` con
`QT_QPA_PLATFORM=offscreen` y guardar `window.grab()`.

# Componentes

## `core/`

| Módulo | Qué hace |
|---|---|
| `bridge.py` · `ClaudeBridge` | Conexión con el SDK. Señales: `ready`, `turn_started`, `text_delta`, `tool_used`, `permission_requested`, `finished`, `context_usage`, `rate_limits`, `warning`, `model_failed`, `activity` (pensando / herramienta que empieza), `mode_changed`, `mode_failed`, `mcp_status`, `context_attached` (modo acompañar: el contexto que acaba de acompañar a un mensaje). `companion` activa ese modo y aprueba `look_at_screen` sin tarjeta. Si se llama a `new_session` o `resume` antes de que un mensaje llegue a salir, ese mensaje se descarta. Métodos: `send`, `answer_permission`, `stop`, `set_model`, `set_effort`, `set_permission_mode`, `request_mcp_status`, `new_session`, `resume`, `suspend` / `wake` (apaga y reanuda el CLI en reposo), `close`. Un hook `PreToolUse` (`_send_to_app`) hace que todo comando pase por `_ask_permission` (ver arquitectura). |
| `usage.py` | `Gauge(percent, detail)`. `context_gauge`, `rate_limit_gauges` (de `RateLimitEvent`), `read_cache` (de la statusline), `reset_text`. |
| `tools.py` | `describe_tool` (comando, ruta o URL de una herramienta) y `summarize_tool` («Ejecutando  ls»). Nombres de las herramientas propias (`mcp__panel__*`) y la marca del contexto del escritorio (`with_context` / `without_context`, que `history.py` quita al listar y reabrir chats). |
| `tools_server.py` | Servidor MCP dentro de la app con `active_context` (app, título y carpeta o URL, en texto) y `look_at_screen(scope)` (captura de la ventana o la pantalla, en JPEG de 1568 px como máximo). `desktop_context()` es la línea que usa el modo acompañar. Corren en el hilo de asyncio del bridge; si pasan sin tarjeta lo decide `ClaudeBridge._ask_permission` ([arquitectura](arquitectura.md#herramientas-propias-mcp__panel__)). |
| `images.py` | `prepare_image(QImage) -> PreparedImage` (escala a 1568 px, PNG/JPEG en base64, miniatura) e `image_message` (mensaje para el SDK). |
| `history.py` | `list_entries`, `load_transcript`, `messages_to_items` (transcripción a `TranscriptItem`). |
| `last_session.py` | `load()` / `save(id)`: el último chat de esta app (`~/.local/state/claude-panel/last_session`). Al arrancar, `MainWindow._restore_last_chat` lo reabre solo si su transcripción está en `SESSION_DIR`, así nunca toma chats de otros CLI de Claude. «Nuevo chat» lo borra; `ClaudeBridge.session_changed` lo actualiza. |
| `markdown.py` | `code_blocks`: extrae los bloques ``` para «Copiar código». |
| `account.py` | `AccountStatus` y `parse_status` (JSON de `claude auth status`). |
| `readonly.py` | `is_read_only(command)`: ¿el comando solo lee información? Primero la forma: solo comandos simples de una gramática pequeña (`_parse`; sin variables, `$(…)`, bucles ni escapes). Luego cada programa, en dos grupos: `SAFE` (programas que solo leen, con la lista corta `_RISKY_FLAGS`) y `_CHECKS` (programas que leen y también cambian cosas, como `sed`, `nmcli`, `ip`, `rpm`; `git` no está: pregunta siempre, cada uno con un validador que acepta solo sus formas de lectura; un flag desconocido pregunta). Rechaza programas con ruta fuera de `/usr/bin`, `/bin`… y globs en los programas que dependen de sus argumentos. Reconoce los scripts de solo lectura de los skills (`_SKILL_SCRIPTS`), solo por ruta absoluta o tras un `cd` absoluto al principio del mismo comando: Claude Code conserva el directorio entre llamadas. Detalle en [arquitectura](arquitectura.md#permisos). |
| `workspace.py` | `extra_dirs(home)` (home + bibliotecas de Steam), `steam_library_dirs`, `remote_mounts` / `mac_remote_mounts` / `read_remote_mounts` (nube y red), `link_skills` (enlaza en la sesión las skills comunes y las del sistema). |
| `window_size.py` | `place(saved, size, screens, current)`: dónde abrir la ventana en macOS (posición guardada o arriba a la derecha). `drag_resize(start, delta, edges, smallest, top)`: la geometría mientras se estira en macOS. Tamaño de la ventana: `WIDTHS` (Compacto / Mediano / Amplio), `HEIGHTS` (`fixed` por defecto: mantiene el tamaño y recuerda el alto si la estiras; `auto` crece con la conversación; `full` todo el alto) y `target_height(mode, chrome, content, available)`. `card_width(key, custom)`: si estiras la ventana a lo ancho, ese ancho manda (se guarda en `window_custom_width`) hasta que eliges otro ancho en Ajustes. |
| `animation.py` | Cálculo de animaciones: `reveal_step` (cuántas letras mostrar por cuadro al escribir la respuesta) y `shimmer_weights` (brillo que recorre el texto de actividad). |
| `scrolling.py` | Cálculo del scroll suave: `wheel_target` (destino de un giro de rueda, acumula giros rápidos) y `at_bottom`. |
| `prefs.py` | `load` / `save` del JSON de preferencias (lee también el archivo de la v0.3). |
| `about.py` | `APP_NAME`, `AUTHOR`, `AUTHOR_HANDLE` y las URLs; `info(version, packaged, system, claude_code, qt)` → `Info`; `as_text(info)`, `issue_url(info)`, `release_notes_url(version, packaged)`. Sin datos personales. |
| `version.py` | `read_version(root, app)`: la versión, del `Info.plist` de la app empaquetada o de `pyproject.toml`; `0.0.0` si no puede. |
| `updates.py` | Qué Release instalar, sin red: `source(env)` (GitHub, o localhost con `CLAUDE_PANEL_UPDATE_URL`), `newer_release(json, actual, source)` → `Release` o `None` (ignora borradores, prereleases y sin `.dmg` + `.sha256`; solo URLs del repositorio), `is_newer`, `allowed_redirect`, `parse_sha256`, `is_due` (una vez al día). |

## `ui/components/`

| Widget | Qué es | Señales / API |
|---|---|---|
| `Header` | Logo, título, estado y botones ojo (modo acompañar, naranja mientras está encendido; no se bloquea cuando Claude trabaja) / historial / ajustes / nuevo / cerrar. Arrastrarla mueve la ventana. | `companion_toggled(bool)` (la ventana lo guarda en la preferencia `companion`; solo un `true` lo enciende), `history_toggled(bool)`, `settings_toggled(bool)`, `new_chat`, `close_requested`, `set_status(text, color)`, `set_close_hint(text)`, `set_update_badge(bool)` (punto de «hay versión nueva» en el icono de Ajustes), `show_chat()` |
| `AppSection` (solo la app empaquetada) | Ajustes > Aplicación: «Abrir al iniciar sesión», «Instalar actualizaciones automáticamente», versión, «Buscar actualizaciones», aviso «Versión X disponible» con sus notas (texto plano) y «Actualizar». | `login_toggled(bool)`, `auto_update_toggled(bool)`, `check_requested`, `install_requested`, `set_start_at_login(bool)` y `set_auto_update(bool)` (no emiten), `show_available`, `show_ready`, `show_up_to_date`, `show_status`, `disable(reason)` |
| `AboutSection` (las dos plataformas) | Ajustes > Acerca de, al final: versión, autor y botones «Acerca de…», «Notas de la versión», «Reportar un problema» y «Abrir registros». Sin app empaquetada dice cómo actualizar (`git pull && scripts/install.sh`). | `about_requested`, `release_notes_requested`, `report_requested`, `logs_requested` |
| `AboutDialog` | «Acerca de Claude Panel»: icono, versión, autor, licencia y repositorio (enlaces), versiones y «Copiar información». | `set_info(Info)` |
| `Tray` (solo macOS) | Icono de la barra de menús y qué hay en su menú; muestra notificaciones. Recibe de fuera cómo saber si el clic fue derecho y cómo mostrar el menú (nativo). | `toggle_requested`, `open_requested`, `new_chat_requested`, `settings_requested`, `check_updates_requested`, `start_at_login_toggled(bool)`, `about_requested`, `report_requested`, `release_notes_requested`, `logs_requested`, `quit_requested`, `message_clicked`, `set_start_at_login`, `disable_app_options`, `show_message`, `available()` |
| `UsageStrip` / `UsageBar` | Medidores Contexto, 5 h y Semana. | `context.set_gauge(g)`, `set_limits({key: g})` |
| `Composer` | Caja de escritura: adjuntos, texto, menú +, modelo, esfuerzo, candado de permisos (con aviso de color si no es «Preguntar») y enviar/detener. | `submitted(text, [PreparedImage])`, `stop_requested`, `capture_requested`, `model_changed`, `effort_changed`, `mode_changed`, `set_mode`, `set_busy`, `add_image` |
| `MessageInput` | `QTextEdit`: Enter envía, Shift+Enter hace salto de línea. Ctrl+V y arrastrar imágenes. | `submit`, `image_added(QImage)` |
| `AttachmentStrip` | Miniaturas pendientes con ✕. | `add`, `take`, `len()` |
| `CompactCombo` | Combo del ancho del texto elegido. | `select_data(value, quiet)` |
| `ClaudeReply` / `ClaudeText` | Respuesta en serif con Markdown. Botones copiar al pasar el ratón. Menú contextual. | `append(delta)`, `finish()`, `raw` |
| `UserMessage` | Burbuja oscura a la derecha con miniaturas. En modo acompañar, debajo, «👁 app — título» con el contexto que se envió (texto plano; no aparece al reabrir un chat). | `set_max_width`, `set_context(text)` |
| `Note` | Línea gris con icono (herramienta, aviso, ajuste). | — |
| `LoginCard` | Aviso en el chat cuando la PC no tiene sesión de Claude Code. Botón «Iniciar sesión». | `login_requested`, `reset(msg)` |
| `ActivityIndicator` | Fila con estrella animada sobre el compositor: «Pensando…», «Ejecutando ls…», «Esperando tu permiso…» y los segundos. Se oculta cuando llega texto. | `show_activity(text)`, `stop()` |
| `QueueBar` | «En cola (n): texto…» con ✕ para cancelar. | `show_queue(texts, images)`, `cancel_requested` |
| `PermissionCard` | Candado, detalle en mono, Denegar / Permitir. Llama al callback una sola vez. | `on_answer(bool)` |

Animaciones: `ui/components/animations.py` · `fade_in(widget)` (aparece y sube unos px; lo usa `ChatView.add`, salvo al cargar el historial). `ClaudeReply` escribe la respuesta letra a letra con un cursor ▍ que parpadea; `raw` siempre tiene el texto completo. `ActivityIndicator` tiene un brillo que recorre el texto.

Scroll suave: `ui/components/smooth_scroll.py` · `SmoothScroll(area)` anima la rueda del mouse (OutCubic, 260 ms) en chat, historial y ajustes; el touchpad usa su scroll nativo. El chat solo sigue el texto nuevo si estás abajo.

## `ui/views/`

| Vista | Qué es |
|---|---|
| `ChatView` | Scroll de la conversación. `add_user_message`, `append_delta` (devuelve `True` si empieza una respuesta), `finish_reply`, `add_note`, `add_context` (bajo tu último mensaje), `load_transcript`, `show_welcome` / `hide_welcome`, `clear`. |
| `HistoryView` | Lista de sesiones. `show_entries(entries, current_id, error)` y la señal `session_chosen(id)`. |
| `SettingsView` | Ajustes. Sección «Cuenta de Claude»: email, organización, plan, caducidad; botones iniciar o cambiar de cuenta y cerrar sesión (con doble clic de confirmación). Sección «Ventana» (ancho y alto). Sección «Ver la pantalla» (solo macOS): estado del permiso de «Grabación de pantalla», que se vuelve a mirar al abrir Ajustes o volver a la ventana, y botón «Abrir Ajustes» (antes pide el permiso, para que macOS ponga la app en la lista). Sección «Conectores (MCP)» con su estado. `add_section(widget)` añade al final una sección (la app empaquetada pone `AppSection`; después va `AboutSection`); `reveal(widget)` hace scroll hasta ella. | `show_status(status)`, `show_mcp(servers)`, `set_window_size`, `window_size_changed(width, height)`, `show_screen_access(bool)`, `screen_settings_requested`, `login_requested`, `logout_requested`, `mcp_refresh_requested` |
| `Welcome` | Logo, «Buenas tardes, Nombre» y una pista de qué pedir (menciona el ojo). |

## `ui/app_updates.py` · `UpdateFlow`

Une el `Updater` con `AppSection` y el punto del encabezado: cuándo buscar (`check_if_due`, cada hora se mira si toca; la búsqueda es diaria), qué mostrar, la descarga y el reinicio. Si Claude está respondiendo, deja la app lista y espera al siguiente clic en «Actualizar». Con `auto_update` descarga en silencio e instala en `install_on_quit` o en `look_for_idle` (ver arquitectura). Recibe todo (preferencias, `is_busy`, `quit_app`…) por el constructor para poder probarse sin red.

## `ui/help_actions.py` · `Help`

Lo que hacen «Acerca de» y «Ayuda», desde el menú del icono y desde Ajustes: `show_about`, `report`, `release_notes` y `open_logs` (si no hay registro, dice por qué).

## `ui/window.py` · `MainWindow`

Monta todo y conecta señales. Crea el `ClaudeBridge` de forma diferida (150 ms después de mostrarse por primera vez; arrancada
oculta, ni siquiera consulta la sesión) y a los 5 min sin uso lo suspende (`IDLE_SUSPEND_MS`); al volver a activarse la ventana lo despierta. Gestiona el estado (ocupado, texto de estado), las
preferencias, las notificaciones, la captura (minimiza o, en macOS, oculta; restaura) y el
redimensionado sin marco. `_fit_size` elige el tamaño según Ajustes > Ventana: en modo fijo (por defecto) usa 600 px o
el alto al que la dejaste estirándola (`resizeEvent` lo guarda); en modo automático empieza en
600 px y crece con la conversación hasta el alto de la pantalla. Historial y Ajustes mantienen el tamaño
y hacen scroll.
En Linux, `scripts/toggle.sh` (KWin) la coloca donde la dejaste la última vez (o arriba a la derecha), avisa a
la app por D-Bus cuando la mueves o la estiras, y mantiene el borde derecho fijo cuando la app cambia
su ancho. La ventana solo se mueve desde el encabezado: `no_window_drag`
(`ui/helpers.py`) marca todos los widgets con `_kde_no_window_grab` para que Kvantum/Breeze no la
arrastren desde cualquier hueco; los bordes sirven para estirarla.
En macOS, `MainWindow` crea el `Tray`, se coloca sola (`show_window`, `toggle_window`, `_place`), guarda
`window_pos` al moverla y, con icono, la ✕ y `Cmd+W` solo ocultan (`dismiss`). Ocultarla devuelve el
foco a la app anterior (`_put_away`). `shutdown` apaga el CLI una
sola vez al salir. `reopen` atiende volver a abrir el `.app` y, para estirarla, `mousePressEvent` y
`mouseMoveEvent` redimensionan a mano.

## `theme/`

- `palette.py`: colores, `SHADOW`, `RADIUS` y `level_color`.
- `fonts.py`: fuentes del sistema. `load()` lee la fuente general y la monoespaciada de Plasma
  (Preferencias del sistema > Fuentes). Los tamaños del código están pensados para una base de 10 pt
  y se escalan con `pt()`, `ui()`, `mono()` y `serif()`. Los títulos y respuestas usan `serif_family()` por diseño: Noto Serif o, si no está, New York, Georgia o Times New Roman (`pick_serif`).
- `icons.py`: iconos de línea estilo Lucide en `PATHS`. `icon()`, `hover_icon()` y `write_file_assets()`. `template_icon(svg)`: la silueta del logo en negro, para la barra de menús.
- `style.py`: `stylesheet()`. Las reglas usan `objectName` (`#composer`, `#send`, `#permission`…).

## `system/`

- `notify.py`: `notify(title, body, icon, on_open)` usa `notify-send` con la acción «Abrir»; en macOS, `osascript` (sin botón).
- `claude_auth.py`: `ClaudeAuth` ejecuta `claude auth status` (señal `status_ready`), `version(callback)` (`claude --version`); `login()` abre `konsole --separate -e claude auth login` (en macOS, Terminal.app, y vigila hasta que haya sesión) y `logout()`. La app nunca ve las credenciales.
- `single_instance.py` (solo macOS): `send_toggle(name)` avisa a la app abierta; `is_running(name)` solo pregunta (arranque `--hidden`); `InstanceServer` emite `toggle_requested`.
- `macos.py` (solo macOS, `ctypes` sobre Objective-C): `set_dock_icon`, `activate_app`, `hide_app`, `app_is_active`, `can_post_notifications`, `notification_presented`, `secondary_click`, `on_reopen`, `own_the_edges`, y el menú nativo: `MenuEntry`, `native_menu(entries)`, `popup_menu(entries)`.
- `host.py`: `system_name()` para «Acerca de».
- `logs.py`: `redirect_output(log)` y `trim(log)` (app empaquetada).
- `window_dbus.py` (solo Linux): `WindowDBus` publica `io.github.claudepanel` `/Window` con `SavePosition("x,y")`, que llama el script de KWin al soltar la ventana. Emite `position_changed(str)`; la ventana lo guarda en `window_pos` (`window_size.parse_position`). `SetActiveWindow(json)` guarda en `active_window` la ventana que el usuario tiene delante.
- `active_window.py`: la ventana que hay delante, sin contar el panel. `frontmost_window()` devuelve un `WindowInfo` o `None` (macOS: CoreGraphics con `ctypes`; Linux: lo último que dijo KWin, con candado porque se lee desde el hilo de asyncio). `describe(info)` la resume en una línea; `await location(info)` da la carpeta de Finder o la URL del navegador (solo macOS, `osascript`, 1,5 s como máximo). `screen_access()` y `request_screen_access()`: el permiso de «Grabación de pantalla», sin el cual macOS no da los títulos; `open_screen_settings()` abre ese apartado de Ajustes del Sistema.
- `kwin_watch.py` (solo Linux): `start(app, endpoint)` carga el script residente de KWin `claude-panel-watch`, que avisa de la ventana activa y de sus cambios de título y posición; lo descarga al salir.
- `bundle.py`: `BUNDLE_ID`, `APP_NAME`, `EXECUTABLE`; `info(app)` (su `Info.plist`), `is_misplaced(app)` (desde el `.dmg` o con App Translocation) e `is_writable(app)`.
- `session_notes.py` (macOS): `write_session_notes` (crea `SESSION/CLAUDE.md` solo si falta) y `system_summary`; los usan el script de instalación y `first_run`.
- `login_item.py` (macOS): `launch_agent(app, log)` y `set_enabled(enabled, app)`, que escribe o quita el LaunchAgent con `--hidden`.
- `first_run.py` (macOS, app empaquetada): `setup(app, misplaced)` en cada arranque, antes de la ventana: notas si faltan y LaunchAgent la primera vez.
- `updater.py` (macOS, app empaquetada): `Updater` (`check`, `install`, `apply`; señales `checked`, `staged`, `failed`), `stage(dmg, app, version)`, `write_swap_script`. Ver [arquitectura](arquitectura.md#actualizaciones-solo-la-app-empaquetada).
- `capture.py`: `RegionCapture` usa `spectacle -b -n -r`; en macOS, `screencapture -i -x`. La señal `done(QImage)` lleva una imagen nula si se cancela. `await grab(scope)` captura sin preguntar la ventana de delante (`"window"`) o la pantalla (`"screen"`): en macOS, `screencapture -l` o `-m`; en Linux, `spectacle -f` y recorte con `crop_rect`. Devuelve `None` si falla; nunca cambia una ventana por la pantalla entera.

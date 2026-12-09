# Componentes

## `core/`

| Módulo | Qué hace |
|---|---|
| `bridge.py` · `ClaudeBridge` | Conexión con el SDK. Señales: `ready`, `turn_started`, `text_delta`, `tool_used`, `permission_requested`, `finished`, `context_usage`, `rate_limits`, `warning`, `model_failed`, `activity` (pensando / herramienta que empieza), `mode_changed`, `mode_failed`, `mcp_status`, `context_attached` (modo acompañar: el contexto que acaba de acompañar a un mensaje), `capture_privacy(bool, region)` (una captura va a empezar o terminó: la ventana se aparta; contesta con `panel_hidden(bool)`), `memory_learned(str)` (lo que acaba de aprender el repaso de memoria; la ventana lo muestra como nota «Aprendí: …»). `memory` / `memory_enabled` y `review_memory(session_id)` / `recall(tema)` conectan la memoria ([arquitectura](arquitectura.md#memoria-automática-del-usuario)). `companion` activa ese modo y aprueba `look_at_screen` sin tarjeta. Si se llama a `new_session` o `resume` antes de que un mensaje llegue a salir, ese mensaje se descarta; si se pulsa `stop` (cuenta `_stops`), también, y entonces emite `finished("")` para que la ventana deje de esperarlo. Las herramientas internas del CLI (`core/tools.py:INTERNAL_TOOLS`: ToolSearch, TodoWrite…) no salen en el chat. El perfil de la memoria va en el prompt del sistema (`_memory_prompt`). Los títulos de las tarjetas (`permission_title`) están en español; el del CLI (`ctx.title`) viene en inglés y no se usa. `hide(region)` / `show()` son el `PanelCover` de `tools_server`: piden a la ventana que se aparte de una captura (máximo `HIDE_TIMEOUT_S` = 2 s). Métodos: `send`, `answer_permission`, `stop`, `set_model`, `set_effort`, `set_permission_mode`, `request_mcp_status`, `new_session`, `resume`, `suspend` / `wake` (apaga y reanuda el CLI en reposo), `close`. Un hook `PreToolUse` (`_send_to_app`) hace que todo comando pase por `_ask_permission` (ver arquitectura). |
| `usage.py` | `Gauge(percent, detail)`. `context_gauge`, `rate_limit_gauges` (de `RateLimitEvent`), `read_cache` (de la statusline), `reset_text`. |
| `tools.py` | `describe_tool` (comando, ruta o URL de una herramienta) y `summarize_tool` («Ejecutando  ls»). Nombres de las herramientas propias (`mcp__panel__*`) y la marca del contexto del escritorio (`with_context` / `without_context`, que `history.py` quita al listar y reabrir chats). |
| `tools_server.py` | Servidor MCP dentro de la app con `consultar_memoria(tema)` (lo que el panel recuerda del usuario; «Memoria apagada» si está apagada), `crear_skill` (escribe un `SKILL.md` propio tras una tarjeta que siempre sale) y `active_context` (app, título y carpeta o URL, en texto) y `look_at_screen(scope)` (captura de la ventana o la pantalla, en JPEG de 1568 px como máximo). `desktop_context()` es la línea que usa el modo acompañar. `type_text(text, press_enter, app)`, `press_keys(keys, app)` y `whatsapp_send(contact, message, send, phone)` actúan en otras apps (`desktop_actions`); la última devuelve la captura de la ventana y «Enviado a …» o «Escrito sin enviar a …». Corren en el hilo de asyncio del bridge; si pasan sin tarjeta lo decide `ClaudeBridge._ask_permission` ([arquitectura](arquitectura.md#herramientas-propias-mcp__panel__)). |
| `skills.py` | Skills propias del usuario, sin Qt: `Skill`, `list_skills(platform)` (de serie y propias), `list_user_skills()` (todas las propias, de cualquier sistema), `validate` (nombre, sistemas, descripción, sin scripts, máximo 15) y `similar_to` (avisa de skills parecidas), `create_skill` (la usa `crear_skill`), `import_skill(carpeta)`, `delete_skill`. `SkillError` lleva el motivo en español. |
| `memory.py` | Lo que el panel aprende del usuario, sin SDK: `MemoryStore` (`apply(ops)`, `profile_text()`, `notes_text(tema)`, `edit`, `forget`, `clear`, `reviewed_count` / `mark_reviewed`, `add_pending` / `drop_pending`), `Fact` (`in_profile`), `looks_secret` (claves, correos y teléfonos nunca se guardan). Guarda en `~/.config/claude-panel/memory/memoria.json` con escritura atómica. |
| `memory_review.py` | El único módulo de memoria con el SDK: `review(session_id, store)` lee con Haiku los mensajes del usuario aún no leídos de un chat y devuelve lo aprendido (`[]` y chat pendiente si falla). `SYSTEM_PROMPT`, `review_options()`, `parse_ops`. |
| `images.py` | `prepare_image(QImage) -> PreparedImage` (escala a 1568 px, PNG/JPEG en base64, miniatura) e `image_message` (mensaje para el SDK). |
| `history.py` | `list_entries`, `load_transcript`, `messages_to_items` (transcripción a `TranscriptItem`). |
| `last_session.py` | `load()` / `save(id)`: el último chat de esta app (`~/.local/state/claude-panel/last_session`). Al arrancar, `MainWindow._restore_last_chat` lo reabre solo si su transcripción está en `SESSION_DIR`, así nunca toma chats de otros CLI de Claude. «Nuevo chat» lo borra; `ClaudeBridge.session_changed` lo actualiza. |
| `markdown.py` | `code_blocks`: extrae los bloques ``` para «Copiar código». |
| `account.py` | `AccountStatus` y `parse_status` (JSON de `claude auth status`). |
| `readonly.py` | `is_read_only(command)`: ¿el comando solo lee información? Primero la forma: solo comandos simples de una gramática pequeña (`_parse`; sin variables, `$(…)`, bucles ni escapes). Luego cada programa, en dos grupos: `SAFE` (programas que solo leen, con la lista corta `_RISKY_FLAGS`) y `_CHECKS` (programas que leen y también cambian cosas, como `sed`, `nmcli`, `ip`, `rpm`; `git` no está: pregunta siempre, cada uno con un validador que acepta solo sus formas de lectura; un flag desconocido pregunta). Rechaza programas con ruta fuera de `/usr/bin`, `/bin`… y globs en los programas que dependen de sus argumentos. Reconoce los scripts de solo lectura de los skills (`_SKILL_SCRIPTS`), solo por ruta absoluta o tras un `cd` absoluto al principio del mismo comando: Claude Code conserva el directorio entre llamadas. Detalle en [arquitectura](arquitectura.md#permisos). |
| `workspace.py` | `extra_dirs(home)` (home + bibliotecas de Steam), `steam_library_dirs`, `remote_mounts` / `mac_remote_mounts` / `read_remote_mounts` (nube y red), `link_skills` (enlaza en la sesión las skills comunes y las del sistema y, con `user_root`, las propias del usuario que no estén apagadas; la común `apps-y-documentos` enseña a modificar el archivo del usuario y no una copia, con copia de seguridad en `~/.cache/claude-panel/backups`, y a usar `type_text`, `press_keys` y `whatsapp_send` en vez de `osascript` o `ydotool` a mano). |
| `window_size.py` | `place(saved, size, screens, current)`: dónde abrir la ventana en macOS (posición guardada o arriba a la derecha). `drag_resize(start, delta, edges, smallest, top)`: la geometría mientras se estira en macOS. Tamaño de la ventana: `WIDTHS` (Compacto / Mediano / Amplio), `HEIGHTS` (`fixed` por defecto: mantiene el tamaño y recuerda el alto si la estiras; `auto` crece con la conversación; `full` todo el alto) y `target_height(mode, chrome, content, available)`. `card_width(key, custom)`: si estiras la ventana a lo ancho, ese ancho manda (se guarda en `window_custom_width`) hasta que eliges otro ancho en Ajustes. |
| `animation.py` | Cálculo de animaciones: `reveal_step` (cuántas letras mostrar por cuadro al escribir la respuesta) y `shimmer_weights` (brillo que recorre el texto de actividad). |
| `scrolling.py` | Cálculo del scroll suave: `wheel_target` (destino de un giro de rueda, acumula giros rápidos) y `at_bottom`. |
| `prefs.py` | `load` / `save` del JSON de preferencias (lee también el archivo de la v0.3). `startup_mode(prefs)`: el modo de permisos con el que abre la app; Bypass solo con `bypass_accepted` ([arquitectura](arquitectura.md#permisos)). |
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
| `Tray` | Icono de la barra de menús (macOS) o de la bandeja del sistema (Linux) y qué hay en su menú; muestra notificaciones. Recibe de fuera cómo saber si el clic fue derecho y cómo mostrar el menú (nativo en macOS; sin `popup`, el de Qt). | `toggle_requested`, `open_requested`, `new_chat_requested`, `settings_requested`, `check_updates_requested`, `start_at_login_toggled(bool)`, `about_requested`, `report_requested`, `release_notes_requested`, `logs_requested`, `quit_requested`, `message_clicked`, `set_start_at_login`, `disable_app_options`, `show_message`, `available()` |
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
| `SkillsSection` | Ajustes > Skills: las de serie en una línea (candado y nombre; la descripción, de tooltip) y las propias con interruptor, descripción, «Borrar» con dos clics y, si son de otro sistema, «Solo Linux: aquí no se usa» (sin interruptor). «Agregar…» elige una carpeta y avisa antes (`confirm`, por encima del panel). | `skill_toggled(name, bool)`, `import_requested(folder)`, `delete_requested(name)`, `set_skills(listed, disabled)`, `show_message(text)` |
| `MemorySection` | Ajustes > «Lo que el panel sabe de ti»: «Memoria automática», los datos por categoría (los del perfil aún repetidos una vez llevan «en observación») con «Corregir» y «Olvidar», y «Borrar todo» con dos clics. Si no hay datos, un texto que lo dice. | `enabled_changed(bool)`, `edit_requested(key, text)`, `forget_requested(key)`, `clear_requested`, `set_facts(facts)`, `set_enabled(bool)` (no emite) |
| `MemoryEditDialog` (`memory_dialog.py`) | «Corregir lo que recuerdo»: un `QLineEdit` de hasta 120 caracteres; por encima del panel como `BypassDialog`. Lo corregido se fija: no caduca. | `exec()`, `text()` |
| `BypassDialog` | «Permiso global (Bypass)»: qué podrá hacer Claude sin preguntar. «Activar» espera a la casilla de los riesgos; Enter cancela. | `exec()`, `accept_risks`, `remember` (marcada por defecto) |

Animaciones: `ui/components/animations.py` · `fade_in(widget)` (aparece y sube unos px; lo usa `ChatView.add`, salvo al cargar el historial). `ClaudeReply` escribe la respuesta letra a letra con un cursor ▍ que parpadea; `raw` siempre tiene el texto completo. `ActivityIndicator` tiene un brillo que recorre el texto.

Scroll suave: `ui/components/smooth_scroll.py` · `SmoothScroll(area)` anima la rueda del mouse (OutCubic, 260 ms) en chat, historial y ajustes; el touchpad usa su scroll nativo. El chat solo sigue el texto nuevo si estás abajo.

## `ui/views/`

| Vista | Qué es |
|---|---|
| `ChatView` | Scroll de la conversación. `add_user_message`, `append_delta` (devuelve `True` si empieza una respuesta), `finish_reply`, `add_note`, `add_context` (bajo tu último mensaje), `load_transcript`, `show_welcome` / `hide_welcome`, `clear`. |
| `HistoryView` | Lista de sesiones. `show_entries(entries, current_id, error)` y la señal `session_chosen(id)`. |
| `SettingsView` | Ajustes. Sección «Cuenta de Claude»: email, organización, plan, caducidad; botones iniciar o cambiar de cuenta y cerrar sesión (con doble clic de confirmación). Sección «Ventana» (ancho y alto). Sección «Ver y actuar»: en macOS el estado de «Grabación de pantalla» y de «Accesibilidad», que se vuelven a mirar al abrir Ajustes o volver a la ventana, un botón «Abrir Ajustes» para cada una (antes piden el permiso, para que macOS ponga la app en la lista) y «Restablecer permisos» (dos clics; `tccutil reset` y vuelve a pedirlos); en Linux el estado de «Escribir en otras apps» y el botón «Activar» (script con `pkexec`). Sección «Conectores (MCP)» con su estado. `add_section(widget)` añade al final una sección (la app empaquetada pone `AppSection`; después va `AboutSection`); `reveal(widget)` hace scroll hasta ella. | `show_status(status)`, `show_mcp(servers)`, `set_window_size`, `window_size_changed(width, height)`, `show_screen_access(bool)`, `show_accessibility(bool)`, `show_typing(ready, busy, error)`, `screen_settings_requested`, `accessibility_settings_requested`, `permissions_reset_requested`, `typing_setup_requested`, `login_requested`, `logout_requested`, `mcp_refresh_requested` |
| `Welcome` | Logo, «Buenas tardes, Nombre» y una pista de qué pedir (menciona el ojo). |

## `ui/app_updates.py` · `UpdateFlow`

Une el `Updater` con `AppSection` y el punto del encabezado: cuándo buscar (`check_if_due`, cada hora se mira si toca; la búsqueda es diaria), qué mostrar, la descarga y el reinicio. Si Claude está respondiendo, deja la app lista y espera al siguiente clic en «Actualizar». Con `auto_update` descarga en silencio e instala en `install_on_quit` o en `look_for_idle` (ver arquitectura). Recibe todo (preferencias, `is_busy`, `quit_app`…) por el constructor para poder probarse sin red.

## `ui/capture_cover.py` · `CaptureCover`

Aparta el panel de las capturas que toma Claude y lo devuelve a su sitio. `MainWindow` lo conecta con
`ClaudeBridge.capture_privacy(hide, region)` (conexión en cola: la señal sale del hilo de asyncio) y su señal
`hidden(bool)` con `ClaudeBridge.panel_hidden`. `hide_if_in_the_way(region)` solo oculta si el panel está visible y se
solapa con la zona (`capture.rects_overlap`; `region` es `None` para la pantalla principal). En macOS usa `hide()` y
`show()` sin activar. En Linux (Wayland) la app no sabe dónde está su ventana: si está visible, se minimiza con Qt
(KWin la guarda donde estaba) y se devuelve con `showNormal()` y un script de KWin de un solo uso
(`kwin_watch.unminimize_script`) que deja el teclado en la app que Claude está mirando. Contesta tras
`HIDE_SETTLE_MS` (300 ms) para que la ventana ya no esté en pantalla; `restore()` solo devuelve lo que ocultó él.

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
- `desktop_actions.py`: actuar en otras apps, con las dos ramas por plataforma. Funciones puras que arman los comandos (`applescript_quote`, `parse_keys` → `Combo`, `mac_type_script`, `mac_keys_script`, `mac_whatsapp_script`, `ydotool_key_args`, `kwin_front_script`, `whatsapp_url`, `normalize_phone`, `contacts_script` y `parse_contacts`) y corrutinas que las ejecutan con `active_window.run_program`: `type_text`, `press_keys` y `whatsapp_send` devuelven un `Outcome(ok, text)`. macOS: un solo `osascript` por acción, con System Events; la espera es un bucle de 2 s como máximo que comprueba que la app está al frente y falla si no llega; pega con el portapapeles y lo devuelve. Linux: `ydotool` para las teclas (códigos de `input-event-codes`), `wl-copy` y `wl-paste` para el portapapeles (solo se restaura texto) y un script de KWin de un solo uso (`kwin_watch.run_once`) para traer la app al frente. Permisos: `accessibility_access()` y `request_accessibility()` (macOS, `AXIsProcessTrusted`), `reset_permissions()` (`tccutil reset`), `typing_ready()` y `ACTIVATE_SCRIPT` con `start_activation()` (Linux: instala `ydotool` y `wl-clipboard`, deja `ydotoold` como servicio con el socket del usuario, todo con `pkexec`, nunca `sudo`). El servicio `claude-panel-ydotoold` queda instalado como root: `scripts/uninstall/linux.sh` no lo quita (no usa `sudo`) y, si existe, imprime el comando con `pkexec`.
- `bundle.py`: `BUNDLE_ID`, `APP_NAME`, `EXECUTABLE`; `info(app)` (su `Info.plist`), `is_misplaced(app)` (desde el `.dmg` o con App Translocation) e `is_writable(app)`.
- `session_notes.py` (macOS): `write_session_notes` (crea `SESSION/CLAUDE.md` solo si falta) y `system_summary`; los usan el script de instalación y `first_run`.
- `login_item.py` (macOS): `launch_agent(app, log)` y `set_enabled(enabled, app)`, que escribe o quita el LaunchAgent con `--hidden`.
- `first_run.py` (macOS, app empaquetada): `setup(app, misplaced)` en cada arranque, antes de la ventana: notas si faltan y LaunchAgent la primera vez.
- `updater.py` (macOS, app empaquetada): `Updater` (`check`, `install`, `apply`; señales `checked`, `staged`, `failed`), `stage(dmg, app, version)`, `write_swap_script`. Ver [arquitectura](arquitectura.md#actualizaciones-solo-la-app-empaquetada).
- `capture.py`: `RegionCapture` usa `spectacle -b -n -r`; en macOS, `screencapture -i -x`. La señal `done(QImage)` lleva una imagen nula si se cancela. `await grab(scope)` captura sin preguntar la ventana de delante (`"window"`) o la pantalla (`"screen"`): en macOS, `screencapture -l` o `-m`; en Linux, `spectacle -f` y recorte con `crop_rect`. Devuelve `None` si falla; nunca cambia una ventana por la pantalla entera. `panel_may_cover(platform, scope)` dice si el panel puede salir en la captura (Linux siempre; macOS solo con `"screen"`), `target_region` la zona y `rects_overlap` si dos rectángulos se solapan.

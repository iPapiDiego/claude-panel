# GPT en Estrela con Codex · versión 1.8.0

Esto sale en la **1.8.0**: ROADMAP con su sección «Versión 1.8.0», y la versión de `pyproject.toml` se sube al publicar (`docs/publicar-version.md`).

Plan aprobado: /Users/diego/.claude/plans/wiggly-kindling-cerf-of-9f214d74-9fd9-40af-9513-dc849541b9f2.md
Fase 1 dirigida por Opus, con Sonnet y agy. Para la fase 2, Codex planifica y revisa la interfaz. GPT-6.2 Sol
escribe el código y las pruebas. La primera implementación se hizo con esfuerzo alto. Desde la segunda vuelta,
Diego eligió esfuerzo bajo. **agy** (Antigravity) ejecuta las pruebas automatizadas.
Tests: `venv/bin/ruff check src tests scripts && venv/bin/ruff format --check src tests scripts && venv/bin/pytest -q -m "" -n auto`
(con UI tocada, además `scripts/ci-local.sh`). Sin commit hasta que Diego lo pida.

## Decisiones (Diego, 2026-12-14)
- Motor Codex (`codex app-server`), instalado por el usuario; CODEX_HOME propio; credenciales en el llavero; por fases.
- Sandbox de comandos: **danger-full-access** (como Claude: la tarjeta es la barrera).
- Búsqueda web de Codex: **encendida** (es del servidor de OpenAI y no pasa por la tarjeta; queda dicho en docs/decisiones.md y CLAUDE.md).

## T0 · Paso 0: comprobar Codex — HECHO
Informe completo: /private/tmp/claude-501/s/439650198040/scratchpad/codex-t0.P7dWLr/REPORTE-T0.md
Resumen: codex-cli 0.177.4 viable con config endurecida. Claves: approvalPolicy "untrusted" solo como override en
thread/start (no en config.toml); `[projects."<cwd>"] trust_level="untrusted"`; quitar write_stdin con tty, view_image, subagentes,
apps/plugins/hooks, shell_snapshot; MCP `default_tools_approval_mode="prompt"`; nunca acceptForSession. Key: proveedor propio
con `auth.command` = keyhelper; suscripción con `cli_auth_credentials_store="keyring"`; entorno sin OPENAI_API_KEY y
`shell_environment_policy.ignore_default_excludes=false`. Uso de tokens en `thread/tokenUsage/updated`.
Pendiente de login: turnos reales, ChatGPT, rateLimits, keyring. Linux sin probar.

## Fase 1
### T1 · Proveedores GPT y cliente Codex (Sonnet) — HECHO (agy: verde salvo test_docs, pendiente de T5)
Archivos: `core/providers.py`, `core/codex_client.py` (nuevo), `core/codex_config.py` (nuevo), `config.py` (CODEX_HOME),
`core/key_check.py`, `tests/fake_codex.py` (nuevo), `tests/test_codex_client.py`, `tests/test_codex_config.py`, `tests/test_providers.py`, `tests/test_key_check.py`.
Criterios: `Provider.engine`; GPT y GPT_API definidos pero **fuera de PROVIDERS** hasta T4; cliente JSON-RPC sin Qt con peticiones,
notificaciones y peticiones del servidor; config.toml endurecido y entorno sin keys, probados; key_check de OpenAI; todo en verde.
### T2 · Decisión de permisos compartida (Sonnet) — HECHO (agy: verde)
Archivos: `core/permissions.py` (nuevo), `core/bridge.py` (solo `_ask_permission`), `tests/test_permissions.py` (nuevo).
Criterios: lógica pura sin SDK ni Qt; `ClaudeBridge` la usa; `tests/test_bridge_permissions.py` sin cambios y en verde.
### T3 · CodexBridge (Sonnet) — HECHO (agy: verde salvo test_docs). En macOS Codex usa zsh (getpwuid, sin opción): GPT pide tarjeta hasta para «ls»; queda en ROADMAP.
`core/codex_bridge.py` con las señales y métodos públicos de `ClaudeBridge`; aprobaciones de Codex → `permissions.decide`;
proteger SESSION_DIR/.claude, .mcp.json, CODEX_HOME y .codex; pruebas por motor en `test_bridge_permissions.py` y `test_codex_permissions.py`;
prueba con el Codex real (se salta si no está instalado) que verifique approvalPolicy "untrusted" y la config.
### T4 · UI y detección de Codex (Sonnet) — HECHO (agy: verde salvo test_docs; ci-local igual). Solo GPT (API key) entra en PROVIDERS; GPT por suscripción en la fase 2. Arreglados además: hilo perdido al retomar, bienvenida doble al cambiar de proveedor (ya pasaba antes) y textos del aviso.
`window._ensure_bridge` por motor; GPT_API en PROVIDERS; `provider_section`/`provider_flow`; `system/codex_cli.py`;
revisar cada `auth == SUBSCRIPTION` de window.py/settings_view.py (hoy significa «suscripción de Claude»).
### T5 · Documentación (Sonnet) — HECHO (test_docs en verde; brew install --cask codex)
README, docs/arquitectura.md, componentes.md, decisiones.md, agregar-funcion.md, ROADMAP «Versión 1.8.0», CLAUDE.md.

### Cierre de la fase 1 · 2026-12-14

Los dos informes de agy llegaron a Orca (`run_f5b4dd942c77`). La revisión no señaló problemas y pasaron
5096 pruebas, con 4 omitidas. Las 866 de interfaz pasaron también en modo lento.

Al repetir la suite falló de forma intermitente el aviso de instalación de Codex. El puente podía emitir el error
antes de que la ventana conectara las señales. Ahora arranca suspendido y la ventana llama a `wake()` al terminar
de conectarlas. Una prueba de regresión fuerza el orden que perdía el aviso.

Otra prueba recorre la ventana, Codex 0.177.4 y una API local con una clave ficticia. Comprueba el modelo
predeterminado, el envío de texto e imagen, la respuesta, los tokens y el cierre de Codex al volver a Claude.

Tras el arreglo, Ruff pasó y la suite completa dio 5098 aprobadas y 4 omitidas tanto en Python 3.12 como en
Python 3.13 (`scripts/ci-local.sh`). Las cuatro omitidas requieren activar la CLI real de Claude.
Pasaron las 868 pruebas de interfaz en modo lento y diez repeticiones de las dos pruebas del aviso de instalación.

#### Rendimiento orientativo en macOS

Una medición de la ventana Qt fuera de pantalla, con el tema de la app y 200 mensajes de muestra.
Se indica la memoria residente del proceso de la interfaz en MiB. Los porcentajes son de CPU de ese proceso.
Claude se simuló en las dos primeras filas. GPT usó Codex instalado con una respuesta local.

| Ventana | Reposo | Carga de 200 mensajes | Tras responder | Oculta |
| --- | ---: | ---: | ---: | ---: |
| Claude en `3094abb` | 171,2 / 1,57 % | 241 ms de CPU | 188,4 / 1,38 % | 188,4 / 0,02 % |
| Claude con los cambios | 168,2 / 2,21 % | 235 ms de CPU | 185,7 / 1,14 % | 185,7 / 0,02 % |
| GPT con los cambios | 168,3 / 1,17 % | 262 ms de CPU | 186,7 / 0,39 % | 187,8 / 0,01 % |

Los procesos de Codex sumaron otros 104,1 MiB al inicio y 144,9 MiB tras responder y recién oculta la ventana.
Al volver a Claude se cerraron. Las muestras de reposo duraron unos 1,5 s y pueden variar entre ejecuciones.

#### Pendiente antes de publicar

- Probar la app instalada en macOS con una cuenta real de OpenAI, incluidos los modelos disponibles, las imágenes,
  la búsqueda web, las tarjetas de permiso y Detener. Verificar también la instalación por Homebrew.
- Repetir en Fedora con KDE y Wayland. Comprobar KWallet, el aislamiento de Codex y el cierre de los procesos.
- Medir con los servicios reales, incluida la GPU. La prueba local solo mide la interfaz y la memoria de los procesos.
- La suscripción de ChatGPT y los límites corresponden a la fase 2. Las herramientas del panel, el historial y
  la memoria de GPT quedan para la fase 3. Ver [ROADMAP.md](ROADMAP.md).

## Fase 2 · Suscripción de ChatGPT y límites de uso

Orca `run_139af3edce60`. Mantener la opción GPT por API key y ofrecer GPT con ChatGPT como opción independiente.
El usuario elegirá su cuenta en el navegador. Estrela conserva su propio inicio de sesión en el llavero.

1. **Sol · Cuenta.** Usar el cliente y el proceso de Codex de Estrela para consultar la cuenta, iniciar sesión,
   cancelar y cerrar sesión. La ventana debe responder durante la espera y manejar errores, cierre y cambios de
   proveedor. Evitar que una respuesta tardía afecte a otra cuenta o chat.
2. **Sol · Interfaz.** Habilitar `gpt` en Ajustes tras comprobar Codex. Mostrar el estado de ChatGPT y su plan,
   ofrecer el inicio de sesión y preservar el borrador si falta la cuenta. Al cambiar de proveedor o de cuenta
   se descarta el contexto anterior. Mantener separados Claude, ChatGPT y las claves de API.
3. **Sol · Uso.** Leer los límites de Codex al conectar una cuenta y aplicar sus actualizaciones. Identificar
   las ventanas por su duración, mostrar consumo y reinicio, y tratar los datos ausentes como desconocidos.
   Mantener los tokens para API y reservar el archivo de límites de Claude para Claude.
4. **Sol · Cobertura y documentación.** Simular los flujos anteriores con el servidor de pruebas. Cubrir errores,
   cancelación, señales tardías, cambios de proveedor y los dos tipos de cuenta GPT. Actualizar la documentación.
5. **agy · Pruebas automatizadas.** Tras la implementación, ejecutar Ruff, la suite completa y
   `scripts/ci-local.sh`, incluida la interfaz en modo lento. Entregar resultados y fallos reproducibles.
6. **Codex · Revisión visual y cierre.** Revisar personalmente las capturas de Ajustes y del chat con y sin sesión,
   los límites, los errores y el cambio de proveedor. Medir el consumo con un chat largo. Devolver a Sol los
   cambios necesarios y a agy su verificación. El ingreso real con ChatGPT requiere la intervención del titular.

Se mantienen los pendientes de validación de la fase 1. Quedan fuera la fase 3, el cambio de versión y la publicación.

### Resultado de la fase 2 · 2026-12-14

La implementación y la validación local están completas. En la segunda vuelta Sol corrigió el contraste
de los proveedores, aclaró los avisos de activación y ajustó las pruebas del nombre de GPT y del llavero.
La suscripción inicia un chat nuevo al volver a abrir la aplicación, porque Estrela solo comprueba en memoria
a quién pertenece el hilo. El aviso de activación explica este comportamiento.

- **agy** confirmó que Ruff pasó en los 208 archivos. En Python 3.12 y 3.13 pasaron 5122 pruebas por versión.
  Las 4 omitidas en cada una requieren habilitar la CLI real de Claude. Pasaron las 882 pruebas de interfaz en
  modo lento. La repetición específica de Codex y proveedores dio 284 aprobadas y una omitida.
- **Codex** revisó capturas de Qt fuera de pantalla en macOS, con anchos de 420 y 640 px y una cuenta simulada.
  Se comprobaron los avisos de activación, el contraste, el acceso, el error al abrir el navegador,
  la espera, los límites, el cierre de sesión y los cambios a API y Claude.
- Con 200 mensajes de muestra, la ventana compacta usó 190,4 MiB de memoria residente tras responder
  y 188,7 MiB recién oculta. La CPU del proceso en esos estados fue del 0,47 % y 0,01 % en muestras de
  unos 1,5 s. El servidor simulado usó otros 18,5 MiB. Falta medir el consumo con el servicio real.

Antes de publicar, probar en la app instalada en macOS y en Fedora con KDE y Wayland. Usar una cuenta real
desde Ajustes → Proveedor → GPT (ChatGPT), comprobar el ingreso en el navegador, enviar un mensaje, cotejar
los límites y reiniciar la aplicación. Comprobar que la cuenta sigue conectada mediante el llavero, que el
chat es nuevo y que cerrar la sesión en Estrela deja intactas las demás cuentas.

## Barra de controles en una fila con modelos largos · plan (2026-12-14)

Cambio de interfaz de Estrela.

**Qué pasa hoy.** `ControlsLayout.two_rows` (`ui/components/controls_layout.py`) baja modelo y esfuerzo a otra fila si la
suma de los *size hints* no cabe. El modelo no encoge nunca (`CompactCombo(shrinks=False)` en `Composer.__init__`). Medido
fuera de pantalla a 420 px, con 370 px útiles: la fila con «GPT-6.2 Astra» ocupa 365 px y pasa a dos filas en cuanto el
esfuerzo es «Muy alto» (378 px). En la captura de la app real ocurre ya con «Esfuerzo medio».

**Criterios de UI**
- Una fila mientras quepan los *mínimos reales*: «+», candado, enviar, el esfuerzo en `MIN_WIDTH` y el modelo en un
  mínimo legible (prefijo más «…», por ejemplo «GPT-6.2…»). Primero encoge el esfuerzo y después el modelo.
- La elipsis aparece solo si falta sitio. Con un ancho suficiente, ninguno de los dos queda cortado.
- Con el modelo cortado, el tooltip lleva el nombre completo seguido de «Modelo», como ya hace el esfuerzo con
  `ElidedCombo._update_tip`.
- El menú que se abre muestra cada opción completa (`ElidedCombo.showPopup`). El resaltado al pasar el ratón es el mismo que
  en Esfuerzo: el mismo QSS `QComboBox QAbstractItemView`, con la misma vista y delegado y sin estilo propio.
- La segunda fila queda solo si esos mínimos no caben en una fila (fuente muy grande o ventana muy estrecha). La decisión
  sigue dependiendo solo del ancho, sin bucle ni histéresis.
- Mínimo soportado: tarjeta de `window_size.MIN_WIDTH` (420 px). Verificar que a 420 px y escala 1.0 todos los modelos de
  todos los proveedores, con cualquier esfuerzo, quedan en una fila. Indicar en qué escala (1.45 u otra) empieza la segunda.

**Archivos**
- `src/claude_panel/ui/components/controls_layout.py`: `two_rows`, `minimumSize` y `_place` usan los mínimos, encogen en
  orden esfuerzo → modelo y actualizan los docstrings.
- `src/claude_panel/ui/components/composer.py`: el modelo encoge con un mínimo propio (`CompactCombo`), sin cambiar el esfuerzo.
- `src/claude_panel/ui/components/elided_combo.py`: solo si la ventana emergente o el *hover* del modelo difieren del esfuerzo.
- `docs/componentes.md` (fila de `ControlsLayout`) y `docs/decisiones.md`: deja de valer «el modelo nunca se corta».
  En ROADMAP, una línea.
- Antes de editar, ejecutar `trace_path(direction="both")` sobre `ControlsLayout`, `CompactCombo` y `Composer.set_provider`.
  Hoy los llama solo `Composer.__init__`, y `set_provider` lo llama además `MainWindow._switch_provider`.

**Pruebas** (`tests/test_settings_layout.py`, con las fixtures `win` y `scaled`)
- Reescribir `test_the_model_always_shows_whole_and_the_effort_gives_way_first` y
  `test_every_provider_shows_its_longest_model_whole_and_only_the_effort_gives_way`. Comprobar una fila a 420 px con escala
  1.0 y que el modelo queda entero cuando cabe. Cuando se corta, el tooltip lleva el nombre completo. El esfuerzo cede antes
  que el modelo y los controles no se solapan.
- `test_the_composer_is_one_row_with_the_usual_font_and_two_rows_only_when_it_does_not_fit`: dos filas solo cuando la suma
  de los mínimos supera el ancho. Revisar el caso de 1.45.
- Nueva: «GPT-6.2 Astra» con «Muy alto» a 420 px da una fila. Probarla también con el modelo más largo de cada proveedor.
- Nueva: el menú del modelo enseña cada opción completa (ancho de la vista ≥ el texto más ancho) y usa la misma vista y
  delegado que Esfuerzo.
- Mantener `test_the_rows_of_the_composer_follow_its_width_without_looping`.
- Ejecutar Ruff, `venv/bin/pytest -q -m "" -n auto`, `CLAUDE_PANEL_SLOW_TESTS=1 venv/bin/pytest -q -m ui -n auto` y
  `scripts/ci-local.sh`.

**Comando de inicio** (revisión visual)
- macOS: `pkill -f 'Estrela.app/Contents/MacOS/python'; sleep 1; open ~/Applications/"Estrela.app"`, o
  `venv/bin/python -m claude_panel`.
- Linux: `kill "$(cat "$XDG_RUNTIME_DIR/claude-panel.pid")"; scripts/toggle.sh`.
- Capturar a 420, 520 y 640 px con GPT-6.2 Astra y GPT-6.3 Astra en «Muy alto», el modelo cortado con su tooltip y el menú
  abierto con el *hover*. Usar `screencapture -x` en macOS y `spectacle -b -n -f -o` en Linux. Hay que probarlo en las
  dos plataformas.

**Medida antes/después.** Medir en la misma máquina sobre `5839b43` y con el cambio, con la ventana Qt fuera de pantalla y
el tema de la app, igual que en la fase 1. Tomar RSS en MiB y CPU del proceso en reposo, durante el redimensionado (barrido
360–640 px de ida y vuelta) y con la ventana oculta. Contar las llamadas a `ControlsLayout.setGeometry` por redimensionado.
Repetir con una conversación larga de 200 mensajes: CPU de carga y RSS tras responder. El cambio no debe añadir timers,
animaciones ni efectos. Si algún valor empeora, se avisa a Diego antes de aplicarlo.

**Resultado.** La app de macOS en ancho compacto (420 px) muestra GPT-6.2 Astra y «Esfuerzo me…» en una fila.
Con los widgets de Estrela sobre Cocoa comprobé el nombre completo en la lista, el resaltado al pasar el ratón o usar
las flechas y la selección por ambos medios. A 520 y 640 px caben los textos completos. A 345 px se abrevia también
el modelo. Una fuente de 20 pt puede requerir la segunda fila a ese ancho.

Ruff y el empaquetado de Python pasaron. La suite completa pasó con 5.133 pruebas y 4 omitidas tanto en el venv de
desarrollo como en `scripts/ci-local.sh -n 6`. Las 893 pruebas de interfaz pasaron también en modo lento.

En tres mediciones alternadas fuera de pantalla, los valores de antes y después fueron 178,9 y 179,1 MiB en reposo
y 0,78 y 0,80 ms de CPU por redimensionado. Con 200 mensajes fueron 210,9 y 211,1 MiB y 112 y 109 ms por
redimensionado. La CPU en reposo fue 1,8 y 1,0 % y con la ventana oculta, 0,32 y 0,18 %. Quedaron pendientes
las medidas de GPU y de un agente activo.

El equipo Fedora recibió el parche en una copia de revisión, pero se perdió la conexión de Orca antes de obtener
el resultado. Queda pendiente comprobar una fila a 420 px, el tooltip y el resaltado del menú en la app real bajo KDE Wayland.

Opus 5.5 planificó, Sonnet 5.5 implementó, GPT-6.2 Sol ajustó las pruebas tras el fallo temporal de la API de
Sonnet, DeepSeek Flash ejecutó la suite y GPT-6.1 Terra revisó Cocoa.

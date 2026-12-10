# Revisión macOS y rendimiento — Claude Panel 1.0

Fecha: 2026-12-10. Rama `main`, sin commit ni push. Revisión de la 1.0 (proveedores, keys, logos, tema,
inicio automático) por la rama macOS, y rendimiento de HEAD `fe90299` contra el árbol actual.

No hay un Mac en esta máquina: la rama macOS se ha revisado en código y con `config.PLATFORM="macos"` en las
pruebas. Lo que necesita el sistema real está en «Por probar en Mac», con pasos.

## Método

- Rendimiento: `QT_QPA_PLATFORM=offscreen`, `HOME`/XDG en una carpeta temporal, un `ClaudeBridge` falso (sin SDK,
  sin CLI, sin red) y el llavero en memoria. HEAD `fe90299` en un `git worktree` temporal (borrado al terminar).
- Cinco ejecuciones intercaladas HEAD/actual, fijadas a una CPU (`taskset -c 2`); se da la mediana.
- Pruebas: `venv/bin/ruff check src tests scripts`, `venv/bin/ruff format`, `venv/bin/pytest -q` y
  `venv/bin/pytest -q -m ""` (3232 pasan, 33 saltadas; verde).
- La CLI real se usó solo para comprobar procesos: HOME temporal, key falsa y `apiKeyHelper` de mentira. No se
  imprimió ninguna key real.

## Antes / después: HEAD `fe90299` contra el árbol actual

Mediana de 5 ejecuciones, arranque hasta `MainWindow` mostrada y un `processEvents()`:

| Métrica (offscreen, puente falso) | HEAD `fe90299` | Actual | Δ |
|---|---:|---:|---:|
| Imports hasta poder crear la ventana | 172,4 ms | 177,6 ms | +5,2 ms (+3 %) |
| Arranque hasta la ventana visible | 241,9 ms | 247,0 ms | +5,1 ms (+2 %) |
| RSS tras arrancar (VmRSS) | 102,5 MB | 103,4 MB | +0,9 MB |
| PSS tras arrancar | 59,0 MB | 59,8 MB | +0,9 MB |
| 20 cambios de modelo (RSS) | ±0 | +0,04 MB | ruido |
| Cambios de proveedor | no existen en HEAD | ver abajo | — |

El +2 % de arranque es el coste de lo nuevo de la 1.0 (sección Proveedor, logos, tema por proveedor); los imports
diferidos y las cachés de iconos lo compensan en parte. HEAD no tiene proveedores: no hay con qué comparar los
cambios de proveedor.

## Fugas: 20/40/60/80 cambios de proveedor (árbol actual)

| Ronda (20 cambios) | PSS | Widgets | Hilos | Caché de iconos |
|---|---:|---:|---:|---|
| Arranque | 61,3 MB | 221 | 1 | 84 fallos / 305 aciertos |
| 20 | 64,1 MB | 224 | 1 | 84 / 1.285 (tras 80) |
| 40 | 64,1 MB | 224 | 1 | — |
| 60 | 64,2 MB | 224 | 1 | — |
| 80 | 65,1 MB | 224 | 1 | 84 fallos / 1.285 aciertos |

Antes de las cachés y de serializar el llavero, la misma prueba daba crecimiento lineal:
PSS 55,7 → 58,9 → 60,2 → 61,5 → 63,2 MB (≈ +1,3 MB por ronda), con 20 hilos del llavero por tanda y el SVG de
cada icono dibujado otra vez en cada cambio. Ahora: una sola subida de ~2,8 MB en la primera ronda (cachés de Qt)
y luego plano; el nº de widgets no crece, los hilos vuelven a 1 y las 80 rondas no vuelven a dibujar ningún icono
(84 fallos en total, siempre los mismos). 20 cambios tardan ~260 ms (antes ~300-330 ms); 80 cambios, ~0,8 s
fijado a una CPU.

- 20 cambios de modelo: +0,04 MB, 3,6 ms (antes 6,5-13,6 ms).
- `apply_theme` repinta 224 widgets por cambio: se mantiene (no hay fuga), pero es lo que domina el tiempo del cambio.
- Logos: `assets/providers` pesa 5 KB; los 4 logos se renderizan 12 veces en total (caché `provider_icon`) y ya no
  se vuelven a dibujar.
- Historial: no se carga al arrancar; el último chat se lee 150 ms después de mostrarse, y la lista al abrir
  Historial. No aparece en el RSS de arranque.

## CPU en reposo y temporizadores

| Temporizador | Antes | Ahora |
|---|---|---|
| Reloj de estado (1 s, `_tick_status`) | siempre encendido: 86.400 despertares/día | solo mientras hay una respuesta en curso |
| Límites del plan (60 s) | siempre encendido (aunque el proveedor no tenga suscripción) | solo con Claude por suscripción |
| Actualización silenciosa (30 s, app empaquetada) | siempre encendido: 2.880/día | solo mientras hay una actualización silenciosa preparada |
| Reposo del CLI (5 min) | una vez, necesario | igual (comprobado) |
| Repaso de memoria (10 min) | una vez, necesario | igual |

CPU en reposo medido (offscreen, ventana oculta): 0,023-0,041 % (HEAD 0,041-0,052 %). En la app real la ventana
visible y el cursor parpadeando dominan la medida de esta máquina; el ahorro real son los despertares que ya no
ocurren (el 0,8 % medido con DeepSeek incluía el reloj de 1 s).

## Qué pesa en la app real (223 MB Python / 168 MB PSS)

Desglose medido en esta máquina, importando por partes:

| Parte | RSS |
|---|---:|
| Python + PySide6 (QtCore/QtGui/QtWidgets/QtSvg) | 42,5 MB |
| `claude_panel.ui.window` y todo lo que importa | +29,0 MB (71,6 MB acumulado) |
| `core.bridge` + `claude_agent_sdk` (mcp, httpx, anyio, pydantic…) | +64,2 MB (135,7 MB acumulado) |
| Ventana Qt real, plugins de plataforma, fuentes, transcripción… | el resto hasta ~223 MB |

El SDK es el bloque grande y no se puede quitar sin cambiar de SDK; ya se importa de forma diferida (solo al
crear el puente, no al arrancar). La app empaquetada arranca sin él hasta que muestra la ventana. No hay una fuga
de logos ni de historial: los logos son 5 KB y el historial se lee bajo demanda.

## CORREGIDO

| Archivo:línea | Gravedad | Qué |
|---|---|---|
| `src/claude_panel/keyhelper.py:18-22` | Alta | En la app empaquetada (`console=False`) `sys.stderr` puede ser `None`: los errores del helper (sin key, llavero cerrado) lanzaban `AttributeError` y la CLI no recibía el motivo. Ahora se escribe con `os.write(2, …)`, como la key con `os.write(1, …)`; también se captura el pipe cerrado. |
| `src/claude_panel/core/key_check.py:27-36,93-95` | Alta | HTTPS de la prueba de key en macOS: el Python empaquetado usa OpenSSL y no lee el Llavero, así que podía dar «Sin conexión» con cualquier key. En macOS se usa el `cacert.pem` de `certifi` (en Linux se mantiene el almacén del sistema). |
| `pyproject.toml:11-12`, `scripts/claude-panel.spec:37-43` | Alta | `certifi` como dependencia y sus datos dentro del `.app` (`collect_data_files("certifi")`). |
| `src/claude_panel/core/providers.py:50,288-302,333-343` | Media | `CLAUDE_CODE_SHELL=/bin/bash` pasa a `provider_env` (macOS) y va también en el `env` inline de `helper_settings`: antes solo estaba en `options.env` y un `.claude/settings.json` de la sesión podía devolver el zsh, contra el que está probada la gramática de `readonly.py`. |
| `src/claude_panel/core/bridge.py:325-327,377`, `core/memory_review.py:64-65` | Media | Pasan la plataforma a `provider_env`/`helper_settings` para que las dos copias del entorno coincidan. |
| `src/claude_panel/theme/fonts.py:17-36` | Media | macOS da `.AppleSystemUIFont`/`.SF NS Text` como fuente del sistema (familias privadas que no están en la lista de instaladas): `usable_family()` las cambia por `sans-serif`/`monospace`, que Qt resuelve a la misma fuente y sí funcionan en QSS. |
| `src/claude_panel/ui/provider_flow.py:53-54,80-112` | Media | Las consultas al llavero se serializan y solo se encola la última: con un KWallet/Llavero bloqueado y 20 cambios de proveedor antes quedaba un hilo por cambio esperando el mismo cerrojo; ahora como mucho uno en curso y uno pendiente. |
| `src/claude_panel/selftest.py:51-58` | Media | El self-test del `.app` comprueba que el backend Keychain de keyring sobrevive al empaquetado (`keyring.backends.macOS.Keyring.priority`), no solo que existe el paquete. |
| `scripts/install/macos.sh:92-98` | Baja | El instalador verifica `import keyring; from keyring.backends import macOS` en el venv y falla con mensaje claro si falta. |
| `src/claude_panel/theme/icons.py:65-89` | Baja (rendimiento) | `icon()` y `hover_icon()` en caché: cambiar de proveedor repinta los mismos iconos sin volver a parsear el SVG ni dibujar el pixmap. |
| `src/claude_panel/ui/window.py:211-218,779-785,1079-1090` | Baja (CPU) | El reloj de 1 s solo corre mientras se responde; el sondeo de límites de 60 s solo con la suscripción. |
| `src/claude_panel/ui/app_updates.py:61-69,75-80,147-176,195-199` | Baja (CPU) | El sondeo de 30 s de la actualización silenciosa solo corre mientras hay una actualización preparada. |
| `src/claude_panel/ui/provider_flow.py:26-30`, `ui/window.py:529` | Baja (arranque) | `key_check` (urllib/http) y `app_updates` (updater) se importan cuando se usan, no al arrancar. |

Pruebas añadidas: `tests/test_window_timers.py` (reloj, límites y reposo de 5 min), `test_fonts.py` (familia
privada de macOS), `test_keyhelper.py` (sin `stderr`, sin Qt ni single-instance), `test_key_check.py` (TLS con
certifi en macOS), `test_providers.py` (shell en macOS y helper del bundle con espacios), `test_provider_section.py`
(consultas al llavero sin apilar hilos), `test_packaged.py` (spec y keyring del instalador), `test_login_item.py`
(LaunchAgent de la app empaquetada), `test_theme.py` (caché de iconos), `test_app_section.py` (temporizador de 30 s).

## NO CORREGIDO

| Archivo:línea | Gravedad | Qué |
|---|---|---|
| `src/claude_panel/ui/components/composer.py` (fila de modelo/esfuerzo) | Baja (visual) | Con 13 pt (el tamaño por defecto de macOS, escala 1,3) el combo de modelo elide «Opus 5.5» a 420 px; el tooltip conserva el texto completo. A 12 pt pasa. Es el archivo que está tocando Sonnet: no lo he modificado. Se comprobó añadiendo 13 pt al test de layout y se revirtió el test para no dejar la suite roja. |
| SDK (`claude_agent_sdk`) | Baja (coste, no fuga) | +64 MB de RSS al importar; es el precio del SDK y ya está diferido hasta crear el puente. Quitarlo pediría otro cliente. |
| `ui/app_updates.py` búsqueda cada hora | Baja | Sigue despertando una vez por hora para ver si toca la búsqueda diaria; es barato y el diseño lo quiere así. |

Además, la fuga de hilos del llavero está corregida en `ProviderFlow.refresh`, pero `_save`/`_use`/`_delete`
siguen lanzando su propio hilo por acción del usuario: son acciones puntuales, no un bucle de cambios.

## Por probar en Mac (pasos concretos)

1. **Build y self-test del `.app`**: `scripts/build-dmg.sh`; luego
   `"build/dist/Claude Panel.app/Contents/MacOS/claude-panel" --self-test` (el build ya lo hace). Debe decir
   `self-test OK 1.0.0`; ahora también falla si el backend Keychain no está.
2. **Keyring dentro del bundle**: abrir el `.app`, guardar una key de DeepSeek en Ajustes › Proveedor y cerrar;
   reabrir y enviar un mensaje. Comprobar que el Llavero tiene la entrada `claude-panel`/`deepseek` y que el
   helper la lee (puede pedir permiso una vez; «Permitir siempre»). Repetir con el `.app` del instalador
   (`~/Applications/Claude Panel.app`) y con el repo: el helper del repo es `venv/bin/python`, el del bundle es
   el propio `.app`; si macOS pregunta por binarios distintos, es lo esperado en el primer acceso.
3. **`--key-helper` del bundle**: con una key guardada, cerrar la app y ejecutar
   `"build/dist/Claude Panel.app/Contents/MacOS/claude-panel" --key-helper deepseek > /tmp/k`; debe escribir solo
   la key y no abrir ventana ni Dock. `wc -c < /tmp/k` igual a la longitud de la key (no pegar el contenido).
4. **TLS de la prueba de key**: con una key real, pulsar «Guardar y probar» en el `.app`; debe responder
   «La key funciona» y no «Sin conexión». Si fallara, comprobar que `certifi` está dentro del bundle
   (`Contents/Frameworks/certifi/cacert.pem` o el `_MEIPASS` de PyInstaller).
5. **Fuentes**: abrir la app con el tamaño de fuente por defecto de macOS (13 pt) y en Ajustes › Apariencia
   cambiar a 12 y 14; no debe haber avisos `QFontDatabase: Cannot find font …` ni textos con otra familia, y los
   títulos deben seguir en la fuente del sistema.
6. **Layout a 13 pt**: en una tarjeta de 420 px, mirar la fila modelo/esfuerzo del compositor: a 13 pt el modelo
   puede elidirse (ver NO CORREGIDO). Si Sonnet ya lo arregló, comprobarlo con la app real.
7. **Inicio automático (app empaquetada)**: mover la app a `~/Applications`, abrirla una vez, comprobar
   `~/Library/LaunchAgents/io.github.claudepanel.plist` y que aparece en Ajustes del Sistema › General › Ítems de
   inicio; reiniciar sesión y ver que arranca oculta en la barra de menús. Repetir tras mover la app de sitio.
8. **Inicio automático (app del instalador)**: `scripts/install.sh` en una Mac, marcar «Abrir al iniciar sesión»,
   reiniciar y comprobar que el LaunchAgent abre la app del repo y escribe en `~/Library/Logs/claude-panel.log`.
9. **Icono de la barra de menús**: en modo claro y oscuro, comprobar que el icono se tiñe (es plantilla, no color)
   y que al cambiar de proveedor sigue siendo la plantilla (no el logo de color).
10. **Proveedor anterior**: abrir el Monitor de Actividad, cambiar de proveedor en Ajustes y comprobar que queda
    un solo proceso `claude` (el nuevo); esperar 5 min sin uso y comprobar que desaparece. Aquí se comprobó con la
    CLI real: tras el primer connect 1 hijo, tras `set_provider` el antiguo desaparece y queda 1, tras `suspend` 0.

## Evidencia de la CLI (sin keys reales)

```
after the first connect: one claude child=True (1)
after set_provider: old CLI gone=True, children=1
after suspend: no claude child=True (0)
```

(La línea `apiKeyHelper failed: … Falta la key de Kimi` del volcado era esperada: el backend falso del proceso de
prueba no es visible para el subproceso del helper; no se usó ninguna key real.)

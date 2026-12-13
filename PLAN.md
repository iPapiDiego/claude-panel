# Plan · Estrela: desplegable de Claude, nombre nuevo e icono

> El plan anterior (0.9.5, skills y memoria) quedó en `PLAN-0.9.5.md`.

## Contexto
Diego pidió tres cosas, en Linux y en macOS:
1. En Ajustes > Proveedor, el desplegable de acceso de Claude («Suscripción» / API key) **al lado** de «Claude · activo», no debajo.
2. Cambiar el **nombre** visible del proyecto a **Estrela** («estrella» en portugués y gallego), con una frase corta en la descripción que explique qué significa.
3. Cambiar el **icono de instalación** (`.app`, `.dmg`, `.desktop`) por el nuevo `assets/estrela-icon.svg` (ya está en el repo, diseño «Aura»). Los iconos de la bandeja y del panel (dinámicos por proveedor) **no se tocan**.

## Decisiones (acordadas con Diego: opción A, cambio visible)
- Cambia solo lo que ve el usuario. **No cambian** los identificadores internos: el paquete `claude_panel`, `BUNDLE_ID` (`io.github.claudepanel`), `EXECUTABLE`, `config.APP_ID`, las carpetas de datos (`~/.config/claude-panel`…), el pid y el log, el servicio del llavero, los nombres D-Bus, los scripts de KWin y `resourceClass` (`claude-panel`), `claude-panel.desktop` (lo usa el atajo Meta+C), el certificado de firma («Claude Panel Self-Signed») ni el nombre del asset del `.dmg` (`claude-panel-X.Y.Z-arm64.dmg`, que buscan las versiones instaladas).
- «Claude» cuando se refiere a la IA o al proveedor **se queda** («Claude ve tu pantalla», el radio «Claude», el tooltip del proveedor). Solo cambia «Claude Panel» o «Claude» cuando nombran **la app**.
- El repo de GitHub y sus URLs **no se tocan** todavía (falta la confirmación de Diego).
- Actualizaciones: las versiones ya instaladas buscan `Claude Panel.app` dentro del `.dmg` (`updater.stage`). El `.dmg` nuevo lleva `Estrela.app` y además un enlace simbólico **oculto** `Claude Panel.app -> Estrela.app` (`ditto` sigue el enlace de arriba: comprobado). El updater nuevo busca `Estrela.app` y, si no está, `Claude Panel.app`.

## Tareas

### T1 · Desplegable de Claude en la misma fila (worker Sonnet A)
- Archivos: `src/claude_panel/ui/components/provider_section.py`, `tests/test_provider_section.py`.
- Cambio: el combo `self.access` va en la misma fila que el radio de Claude, a su derecha. Si no cabe (letra grande del sistema o ventana estrecha), pasa debajo, a la altura del texto del radio, sin cortar nada; con `FlowLayout` o equivalente. Se muestra completo («Suscripción», sin «…») con la letra normal. Sigue siempre visible (nada se mueve al elegir otro proveedor). Actualiza el comentario que explica por qué iba debajo.
- Aceptación: test nuevo que compruebe que, con ancho suficiente, el combo está en la misma fila (misma `y` aproximada) que el radio de Claude y a su derecha, y que su texto no está recortado; los tests existentes pasan. Opus revisa una captura.

### T2 · Nombre «Estrela» e icono de instalación (worker Sonnet B)
- `system/bundle.py`: `APP_NAME = "Estrela"`, y `LEGACY_APP_NAME = "Claude Panel"` para la transición. `core/about.py` y `system/login_item.py` usan el nombre de `bundle` (`login_item` busca `~/Applications/Estrela.app` y, si no está, la vieja).
- `system/updater.py`: `stage` busca `Estrela.app` en el `.dmg` y, si no está, `Claude Panel.app`. Los mensajes dicen Estrela. Test del caso viejo y del nuevo.
- `scripts/build-dmg.sh`: `Estrela.app`, volumen «Estrela» y el enlace oculto `Claude Panel.app -> Estrela.app` en la carpeta del `.dmg` (`chflags -h hidden`). `scripts/claude-panel.spec`: nombre del `.app` e icono `assets/estrela-icon.svg`. `.github/workflows/release.yml`: ruta del self-test y título «Estrela X.Y.Z» (los nombres de los assets no cambian).
- `scripts/install/macos.sh` y `mac_setup.py`: crean `~/Applications/Estrela.app` con el icono nuevo; si existe `~/Applications/Claude Panel.app` **y** su `CFBundleIdentifier` es el nuestro, la borran (nunca la de otro) y el LaunchAgent apunta a la nueva. `uninstall/macos.sh` quita las dos.
- `scripts/install/linux.sh`: `.desktop` con `Name=Estrela`, `Comment` y «Cerrar Estrela», `Icon=…/estrela-icon.svg` (copia `estrela-icon.svg`; `claude-chat.svg` sigue igual porque es el icono de la bandeja). `uninstall/linux.sh` borra el icono viejo y el nuevo. `login_item.py` (Linux): `Name=Estrela` y `Comment`.
- `app.py`: `setApplicationName("Estrela")` (sin tocar `setDesktopFileName`).
- Textos visibles con el nombre de la app → Estrela: `ui/window.py` (aviso de mover, notificación de actualización), `ui/components/tray.py` («Acerca de Estrela»), `about_dialog.py`, `core/tools_server.py`, `core/bridge.py`, `system/desktop_actions.py` (también la `Description` del servicio), `templates/skills/**/SKILL.md`, `scripts/install/*.sh` (mensajes), `scripts/make-signing-cert.sh` (solo comentarios).
- Significado: una frase corta.
  - `README.md`: título `# Estrela` y debajo «*Estrela* significa «estrella» en portugués y gallego: una luz que te guía en tu PC».
  - `pyproject.toml`: `description` en inglés con el significado (sin cambiar `name`).
  - Diálogo «Acerca de»: la misma frase corta en español.
- Docs: `README.md`, `docs/*.md` y `CLAUDE.md` (comandos con `Estrela.app`, una nota de que los ids internos siguen siendo `claude-panel`).
- Borra `assets/claude-panel-icon.svg` (`git rm`) cuando nada lo use.
- Aceptación: `git grep -n "Claude Panel"` solo deja `LEGACY_APP_NAME`, el certificado de firma, la limpieza de la app vieja y los tests de la transición; ningún identificador interno cambió; tests actualizados o nuevos para about, `login_item`, updater (los dos nombres) y docs.

### T3 · Pruebas (worker commandcode / DeepSeek)
`venv/bin/ruff check src tests scripts`, `venv/bin/ruff format --check src tests scripts`, `venv/bin/pytest -q -m ""` y `scripts/ci-local.sh`.

### T4 · Revisión (Opus)
Diff contra los criterios, captura de Ajustes > Proveedor (offscreen) e icono del `.app`. Segunda opinión de GLM sobre el cambio del updater (ruta de actualización).

## Comando de tests
```
venv/bin/ruff check src tests scripts && venv/bin/ruff format --check src tests scripts && venv/bin/pytest -q -m "" && scripts/ci-local.sh
```

## Estado (2026-12-11)
- [x] T1: combo de Claude en la fila del radio (FlowLayout con sangría al bajar); 3 tests nuevos.
- [x] T2: nombre Estrela, icono de instalación, transición de actualizaciones (enlace oculto en el .dmg, `updater._app_in`, limpieza de la app vieja solo si es nuestra, `lsregister -u`), «Acerca de» con el logo de Estrela y su significado.
- [x] T3: ruff OK; `scripts/ci-local.sh` 4101 passed, 1 skipped (también arreglado `${VENV}…` para el bash 3.2 de macOS).
- [x] T4: revisión con capturas (Proveedor y Acerca de) y segunda opinión sobre la ruta de actualización: sin riesgos altos.

Pendiente: renombrar el repo de GitHub (y sus URLs) si Diego lo confirma; probar un .dmg real con `scripts/build-dmg.sh` y la actualización desde la 1.0.0 instalada; commit cuando Diego lo pida.

---

# Plan 2 · Estrela en toda la app (orbe animado y colores)

## Contexto
Diego aprobó, el 2026-12-11, aplicar la identidad de Estrela a toda la app, en Linux y en macOS. El orbe «Aura» (`assets/estrela-icon.svg`, versión animada de referencia en `/private/tmp/claude-501/s/269944661948/scratchpad/icono-aura-animado.svg`) reemplaza los iconos de cada proveedor fuera de Ajustes, y los colores de Estrela reemplazan el acento por proveedor. Hay una rama local `version-1.0.0` con la versión anterior; esto va en `main`.

## Decisiones (de Diego)
- **Orbe** sin la placa oscura de fondo: solo el orbe de luz. Las nubes magenta, cian y azul giran a distintas velocidades y el núcleo blanco y violeta «respira», como en la referencia.
- **Cabecera:** orbe pequeño + «Estrela · listo»; se anima mientras la IA trabaja y queda quieto en reposo.
- **Bienvenida:** orbe grande animado, en lugar del logo del proveedor.
- **Indicador de actividad** (las líneas «Usando skill…», «Construyendo…», «Revisando…»): el orbe pequeño animado en lugar de la estrella de caracteres. Más minimalista.
- **Barra de menús de macOS y bandeja de Linux:** orbe **a color** (no plantilla), con una versión simplificada para 18-24 px (núcleo marcado, legible). Se anima mientras trabaja y está quieto en reposo. Las notificaciones y el icono de la ventana usan el icono de Estrela.
- **Colores:** el acento ya no depende del proveedor. Es la paleta de Estrela (violeta `#8B5CF6` como acento; magenta `#FF2D95`, cian `#22D3EE` y azul `#3B82F6` en el orbe), igual con todos los proveedores. `accent_fill`/`on_accent` siguen garantizando contraste ≥ 4.5.
- **Textos:** el placeholder pasa a «Pregúntale a Estrela…» y lo que nombraba al proveedor como asistente (tooltip del ojo, cabecera) dice Estrela. El nombre del modelo sigue en el selector del composer.
- **Ajustes > Proveedor:** se quedan los logos de cada proveedor (para elegir).
- **Rendimiento:** ninguna animación corre con la ventana oculta, salvo la de la bandeja mientras trabaja (pocos fps, fotogramas precalculados); con la app en reposo, cero timers.

## Tarea (un worker Sonnet, T5)
- Nuevo módulo de dibujo del orbe en `theme/` (QtGui, sin QtWidgets): `paint_orb(painter, rect, phase, simplified=False)` y fotogramas en caché para la bandeja; widget reutilizable `ui/components/orb.py` (`Orb(size, animated)`, `set_active(bool)`) que para su timer cuando no está visible.
- Usarlo en `ui/components/header.py`, `ui/views/welcome.py`, `ui/components/activity.py` y `ui/components/tray.py` (macOS y Linux), conectado al estado de trabajo que ya existe (lo que muestra o para `ActivityIndicator`).
- `theme/palette.py`: acento fijo de Estrela. Si `Provider.accent`, `set_provider_theme` o `refresh_theme` quedan sin uso, elimínalos o simplifícalos con sus pruebas, y actualiza la regla del acento en `CLAUDE.md` y en `docs/`.
- `config.APP_ICON` (ventana, notificaciones) pasa al icono de Estrela. `claude-chat.svg` y los logos de `assets/providers/` solo quedan para Ajustes > Proveedor (si `claude-chat.svg` deja de usarse del todo, bórralo con `git rm` y quita su copia de `scripts/install/linux.sh` y `uninstall`).
- Placeholder y textos del punto «Textos».
- Pruebas: dibujo del orbe (no vacío, cambia con `phase`, versión simplificada legible), el `Orb` sin timer cuando está oculto o en reposo, la bandeja animada solo mientras trabaja, el acento igual con todos los proveedores, el contraste, los textos.
- Capturas offscreen (420 px de ancho) en el scratchpad: bienvenida, cabecera trabajando, indicador de actividad y una tira de 6 fotogramas del orbe a 18 px y a 64 px.

## Comando de tests
Igual que arriba (T3), con `scripts/ci-local.sh` al final.

## Estado
- [x] T5 (orbe en cabecera, bienvenida, actividad y bandeja; acento fijo de Estrela) · [x] pruebas (ci-local.sh: 4118 passed, 1 skipped) · [x] revisión con capturas; falta la revisión de Diego con la app abierta.
- [x] T8 (una sola fila de herramientas en el indicador; firma animada tras la respuesta) · [x] T9/T10 (bandeja estática; reloj de animación común a la frecuencia del monitor, sin tope; sombra de la ventana cacheada) · [x] pruebas (ci-local.sh: 4192 passed, 1 skipped).
- Mediciones a 120 Hz, ventana visible: chat en reposo 2,5 % CPU, bienvenida 6,0 %, trabajando 13,9 %, oculta 0 %. Pendiente: Diego decide si se aplica el ahorro (bienvenida respira lento tras unos segundos; texto a 60 Hz mientras trabaja).
- [x] T6 (textos del asistente → Estrela; centro difuso del orbe de la bandeja) · [x] T7 (líneas de herramientas solo durante el turno) · [x] pruebas (ci-local.sh: 4124 passed, 1 skipped).

---

# Plan · Orbe de Estrela dibujado por la GPU y casi 0 en reposo

## Contexto
Hoy los orbes animados (cabecera, fila «Ejecutando…», firma y bienvenida) se dibujan con la CPU (Qt Widgets/QPainter) a la frecuencia del monitor. Medido en la Mac de Diego (M5, 120 Hz, ventana visible): chat en reposo ~2,5 % de CPU, bienvenida ~6 %, trabajando ~14 %; oculta 0 %; memoria ~160 MB. Diego quiere que, como las apps nativas, la animación la haga la GPU, que en reposo consuma muy poco y que la GPU se libere cuando no se usa, en macOS y Linux. Lo último que pasó (ci-local.sh): 4223 passed, ruff limpio. Todo está sin commit en `main`; la rama `version-1.0.0` tiene la versión anterior.

## Paso 0 · Punto de guardado (antes de tocar nada)
Commits en `main` del estado actual, que ya pasa las pruebas (Conventional Commits, uno por tema; antes, `detect_changes()`): 1) nombre Estrela e icono de instalación, 2) orbe y colores de Estrela, 3) chat (fila única, firma, sin notas de permisos, sin hueco, escritura estable), 4) rendimiento (reloj común, sombra sin QObject, arreglo del SIGSEGV), 5) docs/PLAN. Si el prototipo no convence, se vuelve aquí.

## Paso 1 · Prototipo: el orbe grande de la bienvenida con Qt Quick
- Nuevo `ui/components/gpu_orb.py`: el orbe como escena de Qt Quick (QML en línea, sin archivos sueltos), dentro de la ventana con `QQuickWidget` (o `QWidget.createWindowContainer` de un `QQuickWindow` si mide mejor). Las capas (nubes, halo y núcleo) son las mismas imágenes que ya hace `theme/orb.py:orb_layers`, pasadas una vez como texturas. La animación es de Qt Quick (`RotationAnimator`/`OpacityAnimator`, que corren en el hilo de render, sincronizados con la pantalla), sin QTimer de Python ni repintado de la ventana.
- Misma API que `ui/components/orb.py:Orb` (`set_active`, `set_idle_motion`, tamaño, periodos), para cambiarlo sin tocar a quien lo usa (`ui/views/welcome.py`).
- **Fallback:** si Qt Quick no está o no hay aceleración (máquina virtual, `QSGRendererInterface` en software, error al crear la escena), se usa el `Orb` actual. Nunca debe romper el arranque.
- **Medir en la Mac** (script en el scratchpad, app real, 60 s, `top -stats cpu,power`, `footprint`/`vmmap --summary` y % GPU con `ioreg`/powermetrics si hace falta): bienvenida visible a 120 Hz, en pausa y oculta; comparar con lo actual.
- **Criterio para seguir:** CPU de la bienvenida visible ≤ 1,5 % y memoria extra ≤ 50 MB. Si no se cumple, se descarta Qt Quick y se pasa al Paso 3 con el orbe actual.

## Paso 2 · Extender a todos los orbes (solo si el Paso 1 cumple)
Cabecera (`ui/components/header.py`), fila de actividad (`ui/components/activity.py`), firma (`ui/views/chat_view.py`): mismo `GpuOrb`. El brillo del texto y la escritura siguen en el reloj común (`ui/components/animation_clock.py`). La bandeja sigue estática.

## Paso 3 · Reposo casi 0 y GPU liberada
- **Pausa por inactividad:** si pasan N minutos sin interacción con la ventana (ratón encima, teclado, clic) y sin turno en curso, los orbes se paran suavemente (0 fps). Vuelven al instante al interactuar o al llegar algo del agente. Mientras el agente trabaja, siempre animados.
- **Ajuste** en Ajustes › Ventana, junto a «Animar el icono en reposo»: «Pausar animaciones sin uso tras: 1 min · 5 min · 15 min · 1 hora · Nunca» (por defecto 5 min, en `prefs.json` como `animation_pause_min`). Se respetan también «Reducir movimiento» (`system/macos.py:reduce_motion`) y `animate_idle`.
- **Liberar la GPU:** en pausa o con la ventana oculta, `QQuickWindow.setPersistentGraphics(False)` y `setPersistentSceneGraph(False)` más `releaseResources()`. Con más de 1 min oculta o en pausa, se destruye la escena de Qt Quick. Al volver, primero el orbe como imagen fija (`theme/orb.py:render`) y la escena entra con un fundido, sin retrasar el abrir de la ventana.
- **Empaquetado:** quitar `QtQml` y `QtQuick` de `UNUSED` en `scripts/claude-panel.spec`, y medir cuánto crece el `.dmg`. En Linux, el instalador (`scripts/install/linux.sh`) comprueba `from PySide6 import QtQuick` y, si falta, avisa del paquete de Fedora (`python3-pyside6` / `qt6-qtdeclarative`); la app usa el fallback.

## Archivos principales
`ui/components/gpu_orb.py` (nuevo), `ui/components/orb.py`, `theme/orb.py` (reutilizar `orb_layers`, `render`), `ui/components/animation_clock.py`, `ui/views/welcome.py`, `ui/components/header.py`, `ui/components/activity.py`, `ui/views/chat_view.py`, `ui/views/settings_view.py`, `ui/window.py` (`_set_animate_idle`, pausa por inactividad), `scripts/claude-panel.spec`, `scripts/install/linux.sh`, `CLAUDE.md`/`docs/arquitectura.md` (regla de animación y GPU), tests nuevos `tests/test_gpu_orb.py` y `tests/test_idle_pause.py`.

## Flujo (pipeline, sin GLM)
Sonnet codifica cada paso. DeepSeek corre `ruff check`, `ruff format --check` y `scripts/ci-local.sh`. Opus revisa el diff, las capturas y las mediciones, y relanza la app para Diego. Ninguna medición se da por buena sin la app real.

## Verificación
- Pruebas: fallback sin Qt Quick; misma API que `Orb`; pausa tras N min y reanudación con la interacción o con el agente; animado siempre mientras trabaja; ajuste guardado; liberación de recursos (escena destruida tras 1 min oculta); 0 timers en pausa u oculta; `ci-local.sh` dos veces sin cierres (sigue lo aprendido en T13: no crear QObject dentro de slots o de paintEvent).
- Mediciones en la Mac de Diego, tabla antes y después (CPU, % GPU, memoria): bienvenida visible, chat en reposo, trabajando, en pausa, oculta y oculta más de 1 min. Objetivos: en reposo visible ≤ 1 %, en pausa u oculta 0 %, memoria de vuelta a ~160 MB tras 1 min en pausa u oculta (± unos MB de caché del driver).
- `scripts/build-dmg.sh`: el `.dmg` arranca, `--self-test` pasa y se anota el tamaño.
- Linux: comandos para que Diego mida en Fedora (`nvidia-smi`/`radeontop`, `top`) y comprobación de que el fallback funciona sin Qt Quick.

### Estado (GPU)
- [x] Paso 0: commits c222597 (nombre e icono) y 2babfa0 (orbe, chat y animación).
- [x] Paso 1: prototipo con Qt Quick medido (T14; Diego canceló la tanda antes de acabar). No cumple el criterio: con los mismos ~18 fps gasta menos CPU (2,8 % frente a 6,5 %), pero pasa del 1,5 % y suma 58 MB, y el coste de WindowServer es casi igual. No se integra.
- [x] Paso 2: descartado con el paso 1.
- [x] Paso 3 (T15; ci-local.sh dos veces: 4313 passed, 1 skipped; falta la revisión de Diego, y medir en Linux y en monitores de 144/240 Hz reales): pausa por inactividad y, por decisión de Diego (2026-12-11), tope de 60 fps en lugar de los Hz del monitor: 60 trabajando, 30 en reposo, hasta 120 el scroll y la entrada de mensajes, 0 en pausa u oculta.

# Plan · Versión 1.5.1: la app acepta el nombre nuevo del repo (2026-12-12)

## Contexto
Diego quiere renombrar el repo de GitHub de `iPapiDiego/claude-panel` a `iPapiDiego/estrela`. GitHub redirige la API y la web, pero las
`browser_download_url` del Release llevan el nombre nuevo y `core/updates.py:newer_release` solo acepta las del viejo: la app dejaría de
ver versiones nuevas sin avisar. La 1.5.1 acepta los dos y se publica **antes** de renombrar.

## T20 · Código (worker Sonnet)
- `core/updates.py`: se sigue preguntando a `iPapiDiego/claude-panel` (GitHub redirige tras el cambio) y se aceptan descargas y página del
  Release de `iPapiDiego/claude-panel` y `iPapiDiego/estrela`, de nadie más. El `.dmg` y su `.sha256` deben venir del mismo repo.
- El nombre del `.dmg` (`claude-panel-X.Y.Z-arm64.dmg`), `REPOSITORY`, `about.py` y los ids internos no cambian.
- Pruebas en `tests/test_updates.py`; versión 1.5.1 en `pyproject.toml`; notas `docs/notas-version/1.5.1.md`; `docs/arquitectura.md`.

## Estado
T20 hecha y revisada: ruff limpio, `pytest -m ""` 4396 passed y 4 skipped. Sin commit.

## Después
Hecho el 2026-12-12: 1.5.1 publicada, Mac actualizada, repo renombrado a `iPapiDiego/estrela` y enlaces al día. `REPOSITORY` cambia en la 1.5.2.

# Plan · 1.5.1: cerrar hacia el icono e imagen del enlace (2026-12-12)

## Contexto
Los commits de T20 están en `main` y la CI pasó; la etiqueta `v1.5.1` aún no existe. Diego pidió sumar a la misma versión: (a) al cerrar, la ventana se va hacia
su icono (arriba si la barra está arriba, abajo si está abajo), simple y casi sin consumo; (b) que el enlace del repo se vea bien al compartirlo.

## T21 · Animación de cierre (worker Sonnet A)
Una foto de la ventana, pintada dentro de la propia ventana, se encoge y se desvanece hacia el borde donde está el icono (~180 ms, reloj común, `BRIEF_HZ`); luego se oculta como hoy.
macOS: `QSystemTrayIcon.geometry()`. Linux: el borde del panel de Plasma que tiene la bandeja (D-Bus, asíncrono, en `system/`); sin respuesta, arriba. Con «Reducir movimiento», sin animación.
Capturas, salir y cerrar de verdad siguen siendo inmediatos.

## T22 · Imagen para compartir (worker Sonnet B)
`docs/img/social-preview.png`, 1280×640, menos de 1 MB, hecha con `scripts/make-screenshots.py`. La sube Diego en Settings › General › Social preview.

# Plan · 1.5.1: estirar la ventana sin saltos (2026-12-12)

## Contexto
Al estirar, cada paso cuesta 25 a 133 ms (medido offscreen a 2x con 1, 10 y 40 preguntas). La sombra se redibuja entera en cada tamaño (~20 ms, dos veces desde la
esquina) y el chat recoloca todo su texto. Diego aprobó los pasos 1 y 2; recolocar solo lo visible queda para la 1.5.2.

## T23 · Sombra y ritmo (worker Sonnet)
1. `card_shadow.py`: una imagen por ratio (esquinas y bordes) estirada por trozos al tamaño de la ventana; mismo aspecto. Objetivo: < 1 ms por tamaño nuevo.
2. macOS: como mucho un `setGeometry` por fotograma del reloj común mientras se estira, y siempre el último punto al soltar.
3. Averiguar por qué desde la esquina hay dos cambios de tamaño por paso y quitar el que sobre.

### Estado
T21, T22 y T23 hechas y revisadas. `scripts/ci-local.sh`: 4473 passed, 4 skipped. Falta probar el cierre y el estirado en KDE Plasma real.

## T25 · Estirar en Linux sin trompicones (2026-12-12)
- Causa: cada tamaño recalcula la altura de todos los mensajes (69 ms por paso con 40 preguntas).
- Arreglo: caché de altura por ancho en `ClaudeText` y, al estirar con la mano, solo se recalcula lo visible; el resto al soltar.
- Aceptación: paso de ancho con 40 preguntas ≤ 15 ms offscreen; al soltar, alturas idénticas a las de cero y sin salto de lectura; `pytest -m ""` y `ci-local.sh` en verde. Falta probar en Fedora real.

## T27 · Cerrar y abrir en Linux (2026-12-12)
- Causa (código de Qt): en Wayland `isMinimized()` es False tras minimizar, y el vuelo repinta la ventana antes de la animación de KDE.
- Arreglo: en Linux sin vuelo (anima KDE) y la app recuerda que ocultó la ventana; macOS igual.
- Falta: probar en Fedora real.

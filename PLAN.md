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

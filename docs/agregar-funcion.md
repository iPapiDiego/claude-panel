# Cómo agregar una función

## Pasos

1. **Lógica pura primero** en `core/` (sin widgets). Escríbele una prueba en `tests/`.
2. **Si necesita el SDK**, añade un método público y una señal en `ClaudeBridge`. La
   corrutina va en privado (`_algo`) y se lanza con `self._submit(...)`.
3. **Widget** en `ui/components/` (o una vista en `ui/views/` si es una pantalla).
   Recibe datos y emite señales. No llama al bridge.
4. **Conectar** en `ui/window.py`.
5. **Estilo**: colores en `theme/palette.py`, fuentes y tamaños con `theme/fonts.py` (nunca pt fijos) y reglas QSS en `theme/style.py` con un
   `objectName`. Los iconos nuevos van en `theme/icons.py:PATHS` (trazo 24×24).
6. `ruff check`, `ruff format`, `pytest` (`pytest -m ""` si tocaste `scripts/`), reiniciar la app y
   tomar una captura.
7. Documentarlo en `docs/componentes.md`.

## Si depende del sistema (Linux y macOS)

1. Lo propio de cada sistema va en `system/`, `scripts/` o `templates/`, nunca en `ui/`. A `core/` se le
   pasa la plataforma como argumento (`read_remote_mounts(platform, home)`).
2. Escribe las **dos ramas**. Lee `config.PLATFORM` al llamar, no al importar, y deja lo que se pueda en
   una función pura que reciba la plataforma (`capture.capture_command`, `notify.command`).
3. Prueba las dos en cualquier máquina:
   - `monkeypatch.setattr(config, "PLATFORM", "macos")` (y `"linux"` para ver que no cambió).
   - Programas falsos con `program()` de `tests/conftest.py`.
   - Parchea las llamadas a `system/macos.py`: en Linux no existe Objective-C.
   - Lo que necesite el sistema de verdad: `@pytest.mark.skipif(sys.platform != "darwin", …)`.
4. Sin esperas fijas: `wait_for` (espera una condición) y `settle` (para comprobar que algo *no* pasa),
   con los plazos como constantes del módulo que la prueba acorta. Si mira que un temporizador corto
   **aún no** ha disparado, que controle ella cuándo corre (`setInterval(60_000)` y `start(0)`): en el CI
   de macOS una pasada de eventos puede tardar más que el temporizador. `CLAUDE_PANEL_SLOW_TESTS=1`
   lo reproduce aquí (`scripts/ci-local.sh` lo corre). Lo que ejecute instaladores de
   verdad lleva `@pytest.mark.slow`.
5. **Pruébalo en los dos sistemas.** CI corre las pruebas en Linux y en macOS, pero no ve la ventana: en
   macOS vuelve a correr `scripts/install.sh`; en Fedora reinicia la app. Si solo pudiste probar uno,
   dilo.
6. Si cambia qué comandos pasan sin preguntar, añade casos a `tests/test_readonly.py` para las dos
   plataformas.
7. Si el instalador pone algo nuevo, va en `scripts/install/<sistema>.sh` y su desinstalador en
   `scripts/uninstall/<sistema>.sh` lo quita. `install.sh`, `uninstall.sh` y `dispatch.sh` solo detectan el
   sistema y deben seguir funcionando con bash 3.2.

## Ejemplo: botón «Regenerar»

1. `ClaudeBridge.regenerate()` reenvía el último texto. Guárdalo en `send()`.
2. Los botones de una respuesta no viven en `ClaudeReply`: hay una sola barra flotante, `ReplyTools`
   (`ui/components/messages.py`). Añade ahí un `icon_button("refresh", …)` que emita una señal `regenerate`, visible solo
   sobre la última respuesta.
3. Añade `"refresh"` en `PATHS`.
4. En `MainWindow`, conecta esa señal a `self.bridge.regenerate`.

## Ideas para crecer

- Atajos del sistema: herramientas MCP propias (volumen, brillo, Wi-Fi) con
  `create_sdk_mcp_server` del SDK, que también pasan por el permiso.
- Comandos rápidos `/` en el composer.
- Varias conversaciones en pestañas: una instancia de `ClaudeBridge` por pestaña.
- Tema claro: segundo `palette`, elegido según el esquema de color de KDE.
- Plasmoid nativo (QML) que lance la misma app.
- Empaquetado RPM o Flatpak.

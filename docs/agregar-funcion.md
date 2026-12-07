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
6. `ruff check`, `ruff format`, `pytest`, reiniciar la app y tomar una captura.
7. Documentarlo en `docs/componentes.md`.

## Ejemplo: botón «Regenerar»

1. `ClaudeBridge.regenerate()` reenvía el último texto. Guárdalo en `send()`.
2. En `ClaudeReply`, un `icon_button("refresh", …)` emite una señal `regenerate`.
3. Añade `"refresh"` en `PATHS`.
4. En `MainWindow`, conecta la señal de la última respuesta a `self.bridge.regenerate`.

## Ideas para crecer

- Atajos del sistema: herramientas MCP propias (volumen, brillo, Wi-Fi) con
  `create_sdk_mcp_server` del SDK, que también pasan por el permiso.
- Comandos rápidos `/` en el composer.
- Varias conversaciones en pestañas: una instancia de `ClaudeBridge` por pestaña.
- Tema claro: segundo `palette`, elegido según el esquema de color de KDE.
- Plasmoid nativo (QML) que lance la misma app.
- Empaquetado RPM o Flatpak.

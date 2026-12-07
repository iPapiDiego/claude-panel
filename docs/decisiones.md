# Decisiones

| Decisión | Por qué | Alternativas descartadas |
|---|---|---|
| **Claude Agent SDK** (y no la API directa) | Usa el `claude` instalado con la suscripción del usuario: sin clave de API ni costo aparte. Trae herramientas, permisos, historial y `resume`. | Messages API (requiere clave y reimplementar herramientas). |
| **PySide6 desde Fedora** | Ya está en el sistema y combina con Plasma. El venv `--system-site-packages` pesa menos. | PyPI PySide6 (unos 600 MB más); Electron (RAM). |
| **Ventana Qt aparte** y no un plasmoid | Se itera más rápido y es Python puro. Un plasmoid QML no puede usar el SDK de Python directamente. | Plasmoid QML con backend aparte (pendiente, ver ideas). |
| **asyncio en un hilo + señales Qt** | Es lo mínimo para unir los dos bucles sin dependencias. | qasync (otra dependencia). |
| **KWin JS para colocar la ventana** | Wayland no permite que una app se posicione. Un script KWin sí, y se adapta a cada pantalla. | Regla KWin con posición fija (se rompía al cambiar de resolución). |
| **Sesión fuera del repo** (`~/.local/state`) | El CLI carga los `CLAUDE.md` de los directorios padres: dentro del repo, el asistente leería las notas de desarrollo. | Carpeta `sesion/` en el repo (v0.3). |
| **Esfuerzo = reconectar con `resume`** | El SDK no permite cambiarlo en vivo. Con `resume` se conserva la conversación. | — |
| **Modo de permisos elegible, arranca en «Preguntar»** | Por defecto nada se ejecuta sin un clic (protegido por pruebas). El usuario puede elegir Plan, Aceptar ediciones, Auto o Bypass; Bypass pide confirmación y no sobrevive a un reinicio. | Solo `default` (hasta v0.4). |
| **Código en inglés, interfaz y docs en español** | Es lo habitual para crecer o colaborar. El usuario final habla español. | Todo en español (v0.3). |
| **Seguir en Python** (no Rust ni TypeScript) | El CLI de `claude` (~150 MB) se queda en cualquier lenguaje. Rust no tiene SDK oficial (habría que reimplementar el protocolo y los permisos) y ahorraría unos 50–90 MB. TypeScript necesita Electron o Tauri más Node (más RAM, aspecto web). | Rust, TypeScript + Electron/Tauri. |
| **Apagar el CLI en reposo** | Ahorra ~150 MB mientras no se usa, más que cambiar de lenguaje. Costo: ~1–2 s al reconectar, en segundo plano al activar la ventana. | Mantener el CLI siempre vivo (v0.4). |
| **Fuente y tamaño del sistema** | Respeta la configuración de Plasma (accesibilidad, otra PC con otra fuente). Los tamaños escalan proporcionalmente a la base del sistema (entre 0,7× y 2×). El serif de los títulos se mantiene por estilo. | Inter Variable 10 pt fijos (v0.4). |
| **Root con `pkexec`** | KDE pide la contraseña en su ventana: el usuario no copia comandos a Konsole y la app nunca ve la contraseña. Aunque el modo sea Bypass, root sigue pidiendo confirmación. | `sudo` sin contraseña (NOPASSWD): un agente que lee la web tendría root sin control. Copiar comandos a Konsole (v0.4). |
| **Skills enlazados desde el repo** | `git pull` los actualiza en ambas PCs. Si el usuario tiene su propia carpeta de skills, no se toca. | Copiarlos en cada instalación. |
| **Comandos de solo lectura sin tarjeta** | Diagnósticos como free/df/ps pedían 5 permisos seguidos. Una lista blanca propia, conservadora y probada, los deja pasar; lo demás pregunta. | Reglas `Bash(free:*)` en `allowed_tools` (menos control sobre pipes y flags). Modo Auto para todo. |

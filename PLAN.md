# Plan: poner al día la documentación de Estrela

Origen: auditoría de la documentación del 2026-12-14 (cada hallazgo se comprueba contra el código antes de editar).

## Reglas para todas las tareas
- Solo documentación y tests/test_docs.py. Nada en src/ ni scripts/.
- Hay cambios sin commitear: editar encima, nunca checkout, stash, commit ni push.
- Texto en español, corto y preciso. No borrar archivos (PLAN-0.9.5.md y el .html no están en git).

## Tareas, en orden
1. [x] README.md: permisos (lectura de archivos sin preguntar), keys en el llavero al desinstalar, captura en Fedora.
2. [x] README.md: skills propias, cola y Detener, notificaciones, cuenta desde la app, ventana y sesión.
3. [x] docs/arquitectura.md: los 12 hallazgos (_protect_session, memoria, Detener, Order, la ✕, datos).
4. [x] docs/componentes.md, decisiones.md, agregar-funcion.md: quitar lo que no existe y añadir lo que falta.
5. [x] ROADMAP.md: borrar lo terminado, corregir líneas, módulos y el enlace al plan 0.9.5.
6. [x] Mover PLAN-0.9.5.md y docs/plan-0.9.5.html a docs/planes/ y ajustar los enlaces.
7. [x] CLAUDE.md: resumir «Arquitectura (resumen)» y enlazar a docs/arquitectura.md. No tocar «Reglas».
   El detalle que se quite debe existir antes en arquitectura.md; las prohibiciones se quedan en una línea.
8. [x] CLAUDE.md: regla corta «la doc se actualiza en el mismo cambio», con qué documento toca cada zona.
9. [x] docs/publicar-version.md: paso «revisar la doc de lo que cambió desde la etiqueta anterior».
10. [x] tests/test_docs.py: fallar con enlaces rotos, rutas inexistentes y módulos de src/ sin documentar.

## Criterios de aceptación
- Cada hallazgo queda corregido o anotado como descartado, con el motivo.
- CLAUDE.md queda claramente más corto, sin perder ninguna regla.
- Pasan: venv/bin/ruff check src tests scripts, venv/bin/ruff format --check src tests scripts,
  venv/bin/pytest -q -m "" -n auto

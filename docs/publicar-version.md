# Publicar una versión

Publicar es empujar una etiqueta: GitHub Actions (`.github/workflows/release.yml`) construye el `.dmg` en
`macos-latest` (Apple silicon) y crea el Release. Las apps ya instaladas lo ofrecen solas
(*Ajustes > Aplicación*, ver [arquitectura](arquitectura.md#app-empaquetada-dmg)).

## Pasos

1. Sube la versión en **un solo sitio**, `version` de `pyproject.toml` (`MAJOR.MINOR.PATCH`, sin sufijos: la app
   solo reconoce `X.Y.Z`). El resto la lee de ahí.
2. Deja la rama `main` lista: `ruff check`, `ruff format` y `pytest -m ""` en verde, y commit del cambio.
3. Crea y sube la etiqueta, `v` más la versión:

   ```bash
   git tag v0.5.0
   git push origin v0.5.0
   ```

4. En la pestaña *Actions* del repositorio, el flujo *Release* hace, en orden: comprueba que la etiqueta es
   `v` + la versión de `pyproject.toml` (si no, falla sin publicar nada), corre las pruebas (`pytest -m ""`),
   ejecuta `scripts/build-dmg.sh`, arranca la app empaquetada con `--self-test` y crea el Release con dos
   archivos: `claude-panel-X.Y.Z-arm64.dmg` y `claude-panel-X.Y.Z-arm64.dmg.sha256`.
5. Las notas del Release se generan solas (`--generate-notes`); edítalas en GitHub si quieres: es lo que verá la
   persona en Ajustes junto a «Versión X disponible».

## Si algo falla

- **Falló antes de crear el Release:** corrige, borra la etiqueta (`git push --delete origin v0.5.0` y
  `git tag -d v0.5.0`) y vuelve a crearla sobre el commit bueno.
- **Un Release salió mal:** bórralo en GitHub antes de que nadie actualice; las apps solo ven el último que no
  sea borrador ni prerelease. Publica uno nuevo con la versión siguiente (nunca reutilices un número).
- Un borrador (*draft*) o una prerelease no se ofrece a nadie: sirven para probar un `.dmg` a mano.

## Construir el `.dmg` en tu Mac

```bash
scripts/build-dmg.sh   # dist/claude-panel-X.Y.Z-arm64.dmg y .sha256 (build/ y dist/ no se suben al repo)
```

Hace lo mismo que el flujo: entorno aparte en `build/venv` (Python 3.12 de `uv`, PyInstaller fijado), la app,
firma ad hoc, prueba `--self-test` y el `.dmg`. Necesita una Mac con Apple silicon y `uv`.

## Probar una actualización sin publicar nada

La variable `CLAUDE_PANEL_UPDATE_URL` hace que la app pregunte a otra dirección en vez de a GitHub, pero **solo si
es `http://localhost`, `127.0.0.1` o `[::1]`** (cualquier otra se ignora). Sirve para probar de punta a punta:
construye dos versiones, sirve un JSON como el de `releases/latest` y sus dos archivos con `python3 -m http.server`
y abre la app con `open --env CLAUDE_PANEL_UPDATE_URL=http://127.0.0.1:8765/latest.json …`.

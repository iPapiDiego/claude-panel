# Publicar una versión

Publicar es empujar una etiqueta: GitHub Actions (`.github/workflows/release.yml`) construye el `.dmg` en
`macos-latest` (Apple silicon) y crea el Release. Las apps ya instaladas lo ofrecen solas
(*Ajustes > Aplicación*, ver [arquitectura](arquitectura.md#app-empaquetada-dmg)).

## Pasos

1. Sube la versión en **un solo sitio**, `version` de `pyproject.toml` (`MAJOR.MINOR.PATCH`, sin sufijos: la app
   solo reconoce `X.Y.Z`). El resto la lee de ahí.
2. **Revisa la documentación de lo que cambió desde la etiqueta anterior** y ponla al día antes del commit:

   ```bash
   git diff --stat "$(git describe --tags --abbrev=0)"   # incluye lo que aún no tiene commit
   ```

   Para cada zona tocada, mira su documento (la lista está en `CLAUDE.md`, «Reglas»): `README.md`, `docs/` y
   `ROADMAP.md`. `tests/test_docs.py` avisa de enlaces rotos, rutas que ya no existen y módulos sin documentar, pero no
   de una frase que ya no es cierta.
3. Deja la rama `main` lista: `ruff check`, `ruff format` y `pytest -m ""` en verde, y commit del cambio.
4. Crea y sube la etiqueta, `v` más la versión:

   ```bash
   git tag v1.5.0
   git push origin v1.5.0
   ```

5. En la pestaña *Actions* del repositorio, el flujo *Release* hace, en orden: comprueba que la etiqueta es
   `v` + la versión de `pyproject.toml` (si no, falla sin publicar nada), corre las pruebas (`pytest -m ""`),
   ejecuta `scripts/build-dmg.sh`, arranca la app empaquetada con `--self-test` y crea el Release con dos
   archivos: `claude-panel-X.Y.Z-arm64.dmg` y `claude-panel-X.Y.Z-arm64.dmg.sha256`.
6. Las notas del Release: escribe las de la versión en `docs/notas-version/X.Y.Z.md` (español, cortas) antes de la etiqueta;
   el flujo las pone primero y añade las que genera GitHub (`--generate-notes`). Sin ese archivo salen solo las generadas.
   Puedes editarlas en GitHub: es lo que verá la persona en Ajustes junto a «Versión X disponible».

## Imagen del enlace

Es la tarjeta que sale al pegar el enlace del repositorio (WhatsApp, X, Discord…): `docs/img/social-preview.png`,
1280×640 y menos de 1 MB. Se regenera en una Mac con pantalla Retina:

```bash
venv/bin/python scripts/make-screenshots.py --social
```

Se sube **a mano** (no hay API): GitHub › *Settings* › *General* › *Social preview* › *Edit* › *Upload an image*.
Cambiar el archivo del repositorio no cambia la tarjeta: hay que volver a subirlo. Algunas apps guardan la anterior
un tiempo.

## Si algo falla

- **Falló antes de crear el Release:** corrige, borra la etiqueta (`git push --delete origin v1.5.0` y
  `git tag -d v1.5.0`) y vuelve a crearla sobre el commit bueno.
- **Un Release salió mal:** bórralo en GitHub antes de que nadie actualice; las apps solo ven el último que no
  sea borrador ni prerelease. Publica uno nuevo con la versión siguiente (nunca reutilices un número).
- Un borrador (*draft*) o una prerelease no se ofrece a nadie: sirven para probar un `.dmg` a mano.

## Construir el `.dmg` en tu Mac

```bash
scripts/build-dmg.sh   # dist/claude-panel-X.Y.Z-arm64.dmg y .sha256 (build/ y dist/ no se suben al repo)
```

Hace lo mismo que el flujo: entorno aparte en `build/venv` (Python 3.12 de `uv`, PyInstaller fijado), la app,
firma (con el certificado de la sección siguiente si lo tienes; si no, ad hoc y te avisa), prueba `--self-test` y el
`.dmg`. Al firmar muestra el requisito designado (`codesign -d -r-`). Necesita una Mac con Apple silicon y `uv`.

## Firma estable

macOS recuerda los permisos de una app (Grabación de pantalla, Accesibilidad…) por el **requisito designado** de su
firma. Con la firma ad hoc ese requisito es el `cdhash` del build, que cambia en cada versión: tras cada
actualización macOS pide los permisos otra vez. Con un certificado propio el requisito es siempre el mismo
(`identifier "io.github.claudepanel" and certificate leaf = H"…"`) y los permisos se conservan. No es una firma de
Apple (no quita el aviso de «desarrollador no identificado»); solo hace estable la identidad de la app.

**Una sola vez**, en tu Mac:

1. Crea el certificado (autofirmado, firma de código, 10 años; usa `openssl`, sin `sudo` y sin tocar tu llavero):

   ```bash
   scripts/make-signing-cert.sh
   ```

   Deja `claude-panel-signing.p12` y `password.txt` en `~/.config/claude-panel/signing/` (fuera del repo, con permisos
   600; `.gitignore` además ignora `*.p12` y `/signing/`). Si ya existen no los cambia. **Guarda una copia** (gestor de
   contraseñas): con otro certificado el requisito cambia y macOS vuelve a pedir los permisos una vez.
2. Para firmar en tu Mac, impórtalo en el llavero (el script imprime el comando exacto):

   ```bash
   security import ~/.config/claude-panel/signing/claude-panel-signing.p12 \
     -k ~/Library/Keychains/login.keychain-db -P "$(cat ~/.config/claude-panel/signing/password.txt)" -T /usr/bin/codesign
   ```

   `scripts/build-dmg.sh` firma con la identidad «Claude Panel Self-Signed», o con la que digas en
   `CLAUDE_PANEL_SIGN_IDENTITY` (si la pides y no está, falla en vez de firmar ad hoc).
3. Para que el Release salga firmado, sube el certificado como secretos del repositorio:

   ```bash
   base64 -i ~/.config/claude-panel/signing/claude-panel-signing.p12 | gh secret set MACOS_SIGN_P12
   gh secret set MACOS_SIGN_PASSWORD < ~/.config/claude-panel/signing/password.txt
   ```

**Qué hace el flujo `Release`:**

- Con los dos secretos: crea un llavero temporal, importa el `.p12`, firma con él (`CLAUDE_PANEL_REQUIRE_SIGNATURE=1`:
  si la identidad no aparece, el build falla en vez de bajar a ad hoc) y borra el llavero al final, también si algo falló
  (`if: always()`). Los secretos solo llegan a los dos pasos que los necesitan.
- Sin ellos: firma ad hoc y deja un aviso (`::warning::`) en el resumen de la ejecución. El Release sale igual.

**La primera actualización a la versión firmada todavía pedirá los permisos una vez**: la app instalada tiene la firma
ad hoc, y para macOS la firmada es otra app. A partir de esa versión, mientras uses el mismo certificado, ya no se
vuelven a pedir. Si un permiso viejo no se aplica, restablécelo con `tccutil reset ScreenCapture io.github.claudepanel`
(y `Accessibility` si hace falta).

Para comprobar que dos builds comparten requisito:

```bash
codesign -d -r- "build/dist/Estrela.app" 2>&1 | grep designated   # debe decir «certificate leaf», no «cdhash»
```

El actualizador de la app (`system/updater.py`) no cambia: solo comprueba que la copia descargada esté completa
(`codesign --verify --deep --strict`), y eso vale con cualquier firma.

## Probar una actualización sin publicar nada

La variable `CLAUDE_PANEL_UPDATE_URL` hace que la app pregunte a otra dirección en vez de a GitHub, pero **solo si
es `http://localhost`, `127.0.0.1` o `[::1]`** (cualquier otra se ignora). Sirve para probar de punta a punta:
construye dos versiones, sirve un JSON como el de `releases/latest` y sus dos archivos con `python3 -m http.server`
y abre la app con `open --env CLAUDE_PANEL_UPDATE_URL=http://127.0.0.1:8765/latest.json …`.

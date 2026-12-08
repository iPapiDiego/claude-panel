#!/bin/bash
# Build «Claude Panel.app» and its .dmg for Apple silicon: dist/claude-panel-X.Y.Z-arm64.dmg and its
# .sha256. No Apple developer signature (it is signed ad hoc). Used by the release workflow and by
# hand. Works with the bash 3.2 of macOS.
# Usage: scripts/build-dmg.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
PYINSTALLER="pyinstaller==6.22.3"
BUILD="$ROOT/build"
APP="$BUILD/dist/Claude Panel.app"

fail() { echo "✗ $*" >&2; exit 1; }

if [ "$(uname -s)" != Darwin ] || [ "$(uname -m)" != arm64 ]; then
  fail "Solo se construye en una Mac con Apple silicon."
fi
UV=$(command -v uv || echo "$HOME/.local/bin/uv")
[ -x "$UV" ] || fail "No está uv (https://docs.astral.sh/uv/)."

echo "== Entorno de construcción"
"$UV" venv --quiet --clear --managed-python --python 3.12 "$BUILD/venv"
PY="$BUILD/venv/bin/python"
"$UV" pip install --quiet --python "$PY" -r "$ROOT/pyproject.toml" "$PYINSTALLER"
VERSION=$("$PY" -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["project"]["version"])' \
  "$ROOT/pyproject.toml")

echo "== Claude Panel.app $VERSION"
rm -rf "$BUILD/dist" "$BUILD/work" "$BUILD/dmg"
"$BUILD/venv/bin/pyinstaller" --noconfirm --log-level WARN \
  --distpath "$BUILD/dist" --workpath "$BUILD/work" "$ROOT/scripts/claude-panel.spec"
codesign --force --deep -s - "$APP"
codesign --verify --deep --strict "$APP"

echo "== Prueba de la app empaquetada"
QT_QPA_PLATFORM=offscreen "$APP/Contents/MacOS/claude-panel" --self-test

echo "== .dmg"
DMG="claude-panel-$VERSION-arm64.dmg"
mkdir -p "$BUILD/dmg" "$ROOT/dist"
ditto "$APP" "$BUILD/dmg/Claude Panel.app"
ln -s /Applications "$BUILD/dmg/Applications"
rm -f "$ROOT/dist/$DMG" "$ROOT/dist/$DMG.sha256"
hdiutil create -quiet -volname "Claude Panel" -srcfolder "$BUILD/dmg" -format UDZO "$ROOT/dist/$DMG"
(cd "$ROOT/dist" && shasum -a 256 "$DMG" > "$DMG.sha256")
rm -rf "$BUILD/dmg"

echo "Listo: dist/$DMG y dist/$DMG.sha256"

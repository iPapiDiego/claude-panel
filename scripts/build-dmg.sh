#!/bin/bash
# Build «Claude Panel.app» and its .dmg for Apple silicon: dist/claude-panel-X.Y.Z-arm64.dmg and its
# .sha256. No Apple developer signature: the app is signed with the self-signed certificate made by
# scripts/make-signing-cert.sh (stable permissions in macOS across updates) or, if there is none, ad hoc.
# Used by the release workflow and by hand. Works with the bash 3.2 of macOS.
# Usage: scripts/build-dmg.sh
# Variables:
#   CLAUDE_PANEL_SIGN_IDENTITY   name (CN) of the identity to sign with; default «Claude Panel Self-Signed».
#                                If it is set and is not in the keychain, the build fails.
#   CLAUDE_PANEL_SIGN_KEYCHAIN   look for the identity only in this keychain (the release workflow's).
#   CLAUDE_PANEL_REQUIRE_SIGNATURE  non-empty: no ad hoc fallback, fail if there is no identity.
# `source`d, it only defines its functions (the tests use that).

SIGN_NAME="Claude Panel Self-Signed"

fail() { echo "✗ $*" >&2; exit 1; }

# A warning that GitHub Actions shows in the summary of the run.
warn() {
  if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::warning::$*" >&2; else echo "⚠ $*" >&2; fi
}

# Is there a code-signing identity with this name? Without -v: a self-signed certificate is «not trusted»
# and -v hides it, but codesign signs with it all the same.
has_sign_identity() {
  local keychain=()
  if [ -n "${CLAUDE_PANEL_SIGN_KEYCHAIN:-}" ]; then keychain=("$CLAUDE_PANEL_SIGN_KEYCHAIN"); fi
  security find-identity -p codesigning ${keychain[@]+"${keychain[@]}"} 2>/dev/null \
    | grep -F "\"$1\"" >/dev/null
}

# Prints what to pass to `codesign -s`: the identity asked for, the default one if it is there, or «-» (ad hoc).
# Asking for an identity (or for a signature) and not finding it is an error: never a silent downgrade.
pick_sign_identity() {
  local wanted="${CLAUDE_PANEL_SIGN_IDENTITY:-}"
  local name="${wanted:-$SIGN_NAME}"
  if has_sign_identity "$name"; then
    echo "$name"
  elif [ -n "$wanted" ] || [ -n "${CLAUDE_PANEL_REQUIRE_SIGNATURE:-}" ]; then
    echo "✗ No encuentro la identidad de firma «${name}» en el llavero (scripts/make-signing-cert.sh la crea)." >&2
    return 1
  else
    warn "Sin certificado de firma «${name}»: se firma ad hoc y macOS pedirá otra vez los permisos tras cada actualización (scripts/make-signing-cert.sh)."
    echo "-"
  fi
}

# sign_app APP IDENTITY: signs, checks it and shows the designated requirement (what macOS keeps the permissions by:
# with a certificate it is «certificate leaf = H"…"» and does not change between builds; ad hoc it is a cdhash).
sign_app() {
  local app="$1" identity="$2"
  local args=(--force --deep -s "$identity")
  if [ -n "${CLAUDE_PANEL_SIGN_KEYCHAIN:-}" ]; then args+=(--keychain "$CLAUDE_PANEL_SIGN_KEYCHAIN"); fi
  codesign "${args[@]}" "$app"
  codesign --verify --deep --strict "$app"
  codesign -d -r- "$app" 2>&1 | sed 's/^/   /'
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0   # sourced: functions only

set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
PYINSTALLER="pyinstaller==6.22.3"
BUILD="$ROOT/build"
APP="$BUILD/dist/Claude Panel.app"

if [ "$(uname -s)" != Darwin ] || [ "$(uname -m)" != arm64 ]; then
  fail "Solo se construye en una Mac con Apple silicon."
fi
UV=$(command -v uv || echo "$HOME/.local/bin/uv")
[ -x "$UV" ] || fail "No está uv (https://docs.astral.sh/uv/)."
IDENTITY=$(pick_sign_identity)  # before the long build: a missing identity fails here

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
if [ "$IDENTITY" = "-" ]; then echo "== Firma ad hoc"; else echo "== Firma con «${IDENTITY}»"; fi
sign_app "$APP" "$IDENTITY"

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

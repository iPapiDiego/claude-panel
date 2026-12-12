#!/bin/bash
# Build «Estrela.app» and its .dmg for Apple silicon: dist/claude-panel-X.Y.Z-arm64.dmg and its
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

# make_dmg FOLDER DMG VOLNAME [HIDDEN...]: the compressed .dmg of FOLDER, with the links named in HIDDEN marked as hidden
# (they do not show in Finder). `hdiutil create -srcfolder` drops that flag, so it is set on the mounted volume of a
# writable image, which is then converted. The link «Claude Panel.app -> Estrela.app» is for the updater of the versions
# before the rename (system/updater.py): `ditto` follows a link given on its command line.
make_dmg() {
  local folder="$1" dmg="$2" volname="$3" work mount size name try
  shift 3
  work=$(mktemp -d "${TMPDIR:-/tmp}/estrela-dmg.XXXXXX") || return 1
  mount="$work/mount"
  mkdir "$mount"
  size=$(( $(du -sm "$folder" | cut -f1) * 12 / 10 + 32 ))
  hdiutil create -quiet -size "${size}m" -fs APFS -type UDIF -volname "$volname" "$work/rw.dmg" \
    && hdiutil attach -quiet -nobrowse -noverify -mountpoint "$mount" "$work/rw.dmg" || { rm -rf "$work"; return 1; }
  local status=0
  ditto "$folder" "$mount" || status=1
  for name in "$@"; do chflags -h hidden "$mount/$name" || status=1; done
  for try in 1 2 3 4 5; do  # the volume may still be busy for a moment
    if hdiutil detach -quiet "$mount" >/dev/null 2>&1; then break; fi
    if [ "$try" = 5 ]; then hdiutil detach -quiet -force "$mount" >/dev/null 2>&1 || status=1; else sleep 1; fi
  done
  if [ "$status" = 0 ]; then hdiutil convert -quiet "$work/rw.dmg" -format UDZO -o "$dmg" || status=1; fi
  rm -rf "$work"
  return "$status"
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0   # sourced: functions only

set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
PYINSTALLER="pyinstaller==6.22.3"
BUILD="$ROOT/build"
APP="$BUILD/dist/Estrela.app"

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

echo "== Estrela.app $VERSION"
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
ditto "$APP" "$BUILD/dmg/Estrela.app"
ln -s /Applications "$BUILD/dmg/Applications"
# The app of the versions before the rename looks for «Claude Panel.app» in the .dmg (system/updater.py): a link to the
# new one, hidden by make_dmg, keeps their update working.
ln -s Estrela.app "$BUILD/dmg/Claude Panel.app"
rm -f "$ROOT/dist/$DMG" "$ROOT/dist/$DMG.sha256"
make_dmg "$BUILD/dmg" "$ROOT/dist/$DMG" "Estrela" "Claude Panel.app" || fail "No se pudo crear el .dmg."
(cd "$ROOT/dist" && shasum -a 256 "$DMG" > "$DMG.sha256")
rm -rf "$BUILD/dmg"

echo "Listo: dist/$DMG y dist/$DMG.sha256"

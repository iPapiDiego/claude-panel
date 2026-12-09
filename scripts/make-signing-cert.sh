#!/bin/bash
# Crea, una sola vez, el certificado autofirmado con el que se firma «Claude Panel.app».
#
# Por qué: macOS recuerda los permisos (Grabación de pantalla, Accesibilidad…) por el «requisito designado»
# de la firma. Con la firma ad hoc cambia en cada build y los permisos se pierden tras cada actualización;
# con este certificado el requisito es siempre el mismo (`certificate leaf = H"…"`).
#
# Deja en ~/.config/claude-panel/signing/ (fuera del repo, carpeta 700, archivos 600):
#   claude-panel-signing.p12  certificado y clave privada, protegidos con contraseña
#   password.txt              esa contraseña (sin salto de línea al final, lista para `gh secret set`)
# No toca ningún llavero y no usa sudo. Si el .p12 ya existe no lo cambia: solo repite las instrucciones.
# Funciona con el bash 3.2 de macOS.
#
# Usage: scripts/make-signing-cert.sh
# Variable: CLAUDE_PANEL_SIGN_DIR  (otra carpeta; solo para pruebas)
set -euo pipefail
umask 077

NAME="Claude Panel Self-Signed"
DIR="${CLAUDE_PANEL_SIGN_DIR:-$HOME/.config/claude-panel/signing}"
P12="$DIR/claude-panel-signing.p12"
PASSWORD_FILE="$DIR/password.txt"
YEARS=10

fail() { echo "✗ $*" >&2; exit 1; }

command -v openssl >/dev/null || fail "No está openssl."
mkdir -p "$DIR"
chmod 700 "$DIR"

TMP=""
cleanup() {
  [ -n "$TMP" ] || return 0
  rm -f "$TMP/openssl.cnf" "$TMP/key.pem" "$TMP/cert.pem" "$TMP/new.p12"
  rmdir "$TMP" 2>/dev/null || true
}
trap cleanup EXIT

if [ -e "$P12" ]; then
  [ -s "$PASSWORD_FILE" ] || fail "Existe $P12 pero falta $PASSWORD_FILE: sin la contraseña no sirve. Bórralos tú y vuelve a ejecutar."
  echo "== El certificado ya existe: no se cambia (cambiarlo haría perder otra vez los permisos de macOS)."
else
  echo "== Creando el certificado «${NAME}» ($YEARS años)"
  TMP=$(mktemp -d "${TMPDIR:-/tmp}/claude-panel-cert.XXXXXX")
  cat > "$TMP/openssl.cnf" <<EOF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = ${NAME}
[ext]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
subjectKeyIdentifier = hash
EOF
  openssl req -x509 -newkey rsa:2048 -nodes -days $((YEARS * 365)) -config "$TMP/openssl.cnf" \
    -keyout "$TMP/key.pem" -out "$TMP/cert.pem" 2>/dev/null

  PASSWORD=$(openssl rand -hex 24)
  # OpenSSL 3 cifra el .p12 con algoritmos que «security import» de macOS no abre; LibreSSL (el de macOS) no.
  COMPAT=()
  if openssl version | grep -q '^OpenSSL 3'; then
    COMPAT=(-certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1)
  fi
  CP_P12_PASSWORD="$PASSWORD" openssl pkcs12 -export -name "${NAME}" \
    -inkey "$TMP/key.pem" -in "$TMP/cert.pem" -passout env:CP_P12_PASSWORD \
    ${COMPAT[@]+"${COMPAT[@]}"} -out "$TMP/new.p12"

  printf '%s' "$PASSWORD" > "$PASSWORD_FILE"   # sin salto de línea: `gh secret set` lo guarda tal cual
  mv "$TMP/new.p12" "$P12"
  chmod 600 "$P12" "$PASSWORD_FILE"
fi

FINGERPRINT=$(openssl pkcs12 -in "$P12" -clcerts -nokeys -passin "file:$PASSWORD_FILE" 2>/dev/null \
  | openssl x509 -noout -fingerprint -sha1 2>/dev/null | sed 's/.*=//' || true)

cat <<EOF

Listo.
  Certificado: $P12
  Contraseña:  $PASSWORD_FILE
  Huella SHA-1: ${FINGERPRINT:-?}
Guarda una copia de la carpeta en un sitio seguro (gestor de contraseñas): si la pierdes, el siguiente
certificado será otro y macOS volverá a pedir los permisos una vez.

1) Para firmar en esta Mac, impórtalo en tu llavero de inicio de sesión (una vez):

   security import "$P12" \\
     -k ~/Library/Keychains/login.keychain-db -P "\$(cat "$PASSWORD_FILE")" -T /usr/bin/codesign

   La primera vez que firme, macOS puede preguntar si «codesign» puede usar la clave: elige «Permitir siempre».
   Después, scripts/build-dmg.sh encuentra solo la identidad «${NAME}» (o la que pongas en
   CLAUDE_PANEL_SIGN_IDENTITY) y firma con ella. Comprobarlo:
   security find-identity -p codesigning | grep "${NAME}"

2) Para que GitHub Actions firme el Release, súbelo como secretos del repositorio (hace falta \`gh auth login\`):

   base64 -i "$P12" | gh secret set MACOS_SIGN_P12
   gh secret set MACOS_SIGN_PASSWORD < "$PASSWORD_FILE"

   (o a mano, en Settings > Secrets and variables > Actions: MACOS_SIGN_P12 es el .p12 en base64 y
   MACOS_SIGN_PASSWORD el contenido de password.txt). Sin esos secretos el Release se firma ad hoc y avisa.

Más en docs/publicar-version.md («Firma estable»).
EOF

#!/usr/bin/env bash
# Instala la ventanita de chat de Claude en Fedora + KDE Plasma 6.
# Uso: ./instalar.sh            (sin sudo; avisa qué paquetes faltan)
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
APPS="$HOME/.local/share/applications"
ICONOS="$HOME/.local/share/icons/custom"
DESKTOP="$APPS/claude-panel.desktop"

ok()  { printf '  \e[32m✓\e[0m %s\n' "$*"; }
mal() { printf '  \e[31m✗\e[0m %s\n' "$*"; }

echo "== Revisando requisitos"
faltan=()
python3 -c 'import PySide6' 2>/dev/null && ok "PySide6" || faltan+=(python3-pyside6)
command -v qdbus-qt6 >/dev/null && ok "qdbus-qt6" || faltan+=(qt6-qttools)
command -v spectacle >/dev/null && ok "spectacle" || faltan+=(spectacle)
UV=$(command -v uv || echo "$HOME/.local/bin/uv")
[ -x "$UV" ] && ok "uv" || faltan+=(uv)
if [ ${#faltan[@]} -gt 0 ]; then
  mal "Faltan paquetes. Instálalos y vuelve a correr este script:"
  echo "      sudo dnf install ${faltan[*]}"
  exit 1
fi
if command -v claude >/dev/null; then ok "Claude Code ($(command -v claude))"
else
  mal "No está Claude Code. Instálalo e inicia sesión:"
  echo "      curl -fsSL https://claude.ai/install.sh | bash   y luego: claude  →  /login"
  exit 1
fi

echo "== Entorno de Python (venv)"
[ -d "$DIR/venv" ] || "$UV" venv --system-site-packages --quiet "$DIR/venv"
"$UV" pip install --quiet --python "$DIR/venv/bin/python" -r "$DIR/requirements.txt"
ok "venv listo"

echo "== Notas para Claude (sesion/CLAUDE.md)"
NOMBRE=$(getent passwd "$USER" | cut -d: -f5 | cut -d, -f1 | awk '{print $1}')
NOMBRE=${NOMBRE:-$USER}; NOMBRE="${NOMBRE,,}"; NOMBRE="${NOMBRE^}"
. /etc/os-release
CPU=$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | sed 's/^ *//')
GPU=$(lspci 2>/dev/null | grep -Ei 'vga|3d controller' | sed 's/.*: //' | paste -sd ';' -)
RAM=$(awk '/MemTotal/ {printf "%.0f GB", $2/1048576}' /proc/meminfo)
SISTEMA="$PRETTY_NAME, KDE Plasma 6 (${XDG_SESSION_TYPE:-wayland}), CPU $CPU, GPU $GPU, RAM $RAM."
if [ ! -f "$DIR/sesion/CLAUDE.md" ]; then
  sed -e "s|{NOMBRE}|$NOMBRE|g" -e "s|{SISTEMA}|$SISTEMA|" "$DIR/sesion/CLAUDE.md.plantilla" > "$DIR/sesion/CLAUDE.md"
  ok "creado"
else ok "ya existía, no se toca"; fi

echo "== Icono y lanzador (Meta+C)"
mkdir -p "$APPS" "$ICONOS"
cp "$DIR/extras/claude-chat.svg" "$ICONOS/"
chmod +x "$DIR/alternar.sh"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Claude
Comment=Chat con Claude (abrir/ocultar)
Exec=$DIR/alternar.sh
Icon=$ICONOS/claude-chat.svg
Terminal=false
Categories=Utility;
StartupNotify=false
X-KDE-Shortcuts=Meta+C
EOF
kwriteconfig6 --file kglobalshortcutsrc --group services --group claude-panel.desktop --key _launch "Meta+C"
kbuildsycoca6 >/dev/null 2>&1 || true
ok "lanzador instalado"

echo "== Regla de ventana de KWin (encima, sin barra de tareas)"
if grep -q '^wmclass=claude-panel$' "$HOME/.config/kwinrulesrc" 2>/dev/null; then
  ok "ya existía"
else
  [ -f "$HOME/.config/kwinrulesrc" ] && cp "$HOME/.config/kwinrulesrc" "$HOME/.config/kwinrulesrc.bak-claude"
  G=$(cat /proc/sys/kernel/random/uuid)
  k() { kwriteconfig6 --file kwinrulesrc --group "$G" --key "$1" "$2"; }
  k Description "Ventanita Claude (chat)"
  k wmclass claude-panel; k wmclassmatch 1
  k title Claude; k titlematch 1
  k above true; k aboverule 3
  k skiptaskbar true; k skiptaskbarrule 2
  k skippager true; k skippagerrule 2
  ORD=$(kreadconfig6 --file kwinrulesrc --group General --key Order)
  [ -z "$ORD" ] && ORD=$(kreadconfig6 --file kwinrulesrc --group General --key rules)
  kwriteconfig6 --file kwinrulesrc --group General --key Order "${ORD:+$ORD,}$G"
  qdbus-qt6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
  ok "regla creada"
fi

echo "== Botón en la barra superior"
read -rp "  ¿Agregar el icono de Claude a la barra de arriba? [S/n] " r
if [[ ! "$r" =~ ^[nN] ]]; then
  qdbus-qt6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "
    var ps = panels(), p = ps[0];
    for (var i = 0; i < ps.length; i++) if (ps[i].location == 'top') p = ps[i];
    var w = p.addWidget('org.kde.plasma.icon');
    w.currentConfigGroup = ['General'];
    w.writeConfig('url', 'file://$DESKTOP');
    w.writeConfig('localPath', '$DESKTOP');
  " >/dev/null && ok "icono agregado al final de la barra (muévelo en modo edición si quieres)"
fi

echo
echo "Listo. Abre con el icono o con Meta+C."
echo "Si Meta+C no responde, cierra sesión y vuelve a entrar."

#!/usr/bin/env bash
# Abre / oculta la ventanita de Claude (icono de la barra o Meta+C).
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PIDF="${XDG_RUNTIME_DIR:-/tmp}/claude-panel.pid"
PID=$(cat "$PIDF" 2>/dev/null)

kwin_js() {  # $1 = nombre del script, stdin = código JS
  local js id
  js=$(mktemp --suffix=.js)
  cat > "$js"
  qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript "$1" >/dev/null 2>&1
  id=$(qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$js" "$1")
  qdbus-qt6 org.kde.KWin "/Scripting/Script$id" org.kde.kwin.Script.run >/dev/null
  rm -f "$js"
}

if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
  kwin_js claude-panel-toggle <<JSEOF
for (const w of workspace.windowList()) {
  if (w.pid !== $PID) continue;
  if (workspace.activeWindow === w && !w.minimized) { w.minimized = true; }
  else { w.minimized = false; workspace.activeWindow = w; }
}
JSEOF
  qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript claude-panel-toggle >/dev/null
else
  # Script residente: cuando aparece la ventana la pega arriba a la derecha de la
  # pantalla donde está, a todo lo alto (sirve para cualquier resolución y escala).
  kwin_js claude-panel-colocar <<'JSEOF'
function colocar(w) {
  if (!w || w.resourceClass !== "claude-panel") return;
  const a = workspace.clientArea(KWin.PlacementArea, w);
  const ancho = Math.max(480, Math.min(640, Math.round(a.width * 0.25)));
  w.frameGeometry = { x: a.x + a.width - ancho, y: a.y + 4, width: ancho, height: a.height - 8 };
}
workspace.windowAdded.connect(colocar);
JSEOF
  setsid "$DIR/venv/bin/python" "$DIR/chat.py" \
    >"${XDG_RUNTIME_DIR:-/tmp}/claude-panel.log" 2>&1 &
  echo $! > "$PIDF"
fi

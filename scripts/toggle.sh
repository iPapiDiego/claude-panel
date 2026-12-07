#!/usr/bin/env bash
# Open / hide the Claude window (panel icon or Meta+C).
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
PIDF="${XDG_RUNTIME_DIR:-/tmp}/claude-panel.pid"
PID=$(cat "$PIDF" 2>/dev/null)

kwin_js() {  # $1 = script name, stdin = JS code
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
  # Resident KWin script: dock the window top-right of its screen. The app picks its own
  # size (Ajustes > Ventana) and grows with the chat; when it resizes itself, keep its
  # top-right corner in place (not while the user drags or resizes it by hand).
  kwin_js claude-panel-dock <<'JSEOF'
function dock(w) {
  if (!w || w.resourceClass !== "claude-panel") return;
  const a = workspace.clientArea(KWin.PlacementArea, w);
  const g = w.frameGeometry;
  w.frameGeometry = { x: a.x + a.width - g.width, y: a.y + 4, width: g.width,
                      height: Math.min(g.height, a.height - 8) };
  let last = w.frameGeometry;
  w.frameGeometryChanged.connect(function () {
    const now = w.frameGeometry;
    if (w.move || w.resize) { last = now; return; }  // the user is in control
    const sizeChanged = now.width !== last.width || now.height !== last.height;
    const right = last.x + last.width;
    if (sizeChanged && (now.x !== right - now.width || now.y !== last.y)) {
      const area = workspace.clientArea(KWin.PlacementArea, w);
      const height = Math.min(now.height, area.y + area.height - last.y - 4);
      last = { x: right - now.width, y: last.y, width: now.width, height: height };
      w.frameGeometry = last;
      return;
    }
    last = now;
  });
}
workspace.windowAdded.connect(dock);
JSEOF
  setsid "$ROOT/venv/bin/python" -m claude_panel \
    >"${XDG_RUNTIME_DIR:-/tmp}/claude-panel.log" 2>&1 &
  echo $! > "$PIDF"
fi

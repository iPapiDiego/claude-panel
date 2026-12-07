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
  # Resident KWin script: when the window appears, dock it top-right of its screen,
  # full height (works for any resolution and scale factor).
  kwin_js claude-panel-dock <<'JSEOF'
function dock(w) {
  if (!w || w.resourceClass !== "claude-panel") return;
  const a = workspace.clientArea(KWin.PlacementArea, w);
  const width = Math.max(480, Math.min(640, Math.round(a.width * 0.25)));
  w.frameGeometry = { x: a.x + a.width - width, y: a.y + 4, width: width, height: a.height - 8 };
}
workspace.windowAdded.connect(dock);
JSEOF
  setsid "$ROOT/venv/bin/python" -m claude_panel \
    >"${XDG_RUNTIME_DIR:-/tmp}/claude-panel.log" 2>&1 &
  echo $! > "$PIDF"
fi

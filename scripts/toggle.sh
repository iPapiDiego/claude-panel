#!/usr/bin/env bash
# Open / hide the Claude window (panel icon or Meta+C).
# With an argument, an option of the icon's right-click menu: new-chat, settings or quit.
# `hidden` (the autostart at login): start the app out of sight if it is not running; if it is, do nothing.
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
PIDF="${XDG_RUNTIME_DIR:-/tmp}/claude-panel.pid"
PID=$(cat "$PIDF" 2>/dev/null)
CMD="${1:-}"
case "$CMD" in ""|new-chat|settings|quit|hidden) ;; *) echo "uso: $0 [new-chat|settings|quit|hidden]" >&2; exit 2 ;; esac
HIDDEN=no
if [ "$CMD" = hidden ]; then HIDDEN=yes; CMD=""; fi

command_app() {  # $1 = command for the running app (system/window_dbus.py)
  qdbus-qt6 io.github.claudepanel /Window io.github.claudepanel.Window.Command "$1" >/dev/null 2>&1
}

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
  [ "$HIDDEN" = yes ] && exit 0  # already running: a start at login must not show or hide it
  if [ "$CMD" = quit ]; then
    command_app quit
    exit 0
  fi
  # opacity: a capture makes the window invisible for a moment (ui/capture_cover.py); never leave it so
  if [ -n "$CMD" ]; then HIDE=false; else HIDE=true; fi
  # The app hides itself (it flies to its icon); if it does not answer in a second, KWin minimizes it.
  APP_HIDES=false
  if [ "$HIDE" = true ] && [ "$(timeout 1 qdbus-qt6 io.github.claudepanel /Window \
      io.github.claudepanel.Window.CanPutAway 2>/dev/null)" = true ]; then APP_HIDES=true; fi
  kwin_js claude-panel-toggle <<JSEOF
for (const w of workspace.windowList()) {
  if (w.pid !== $PID) continue;
  w.opacity = 1;
  if ($HIDE && workspace.activeWindow === w && !w.minimized) {
    if ($APP_HIDES) callDBus("io.github.claudepanel", "/Window", "io.github.claudepanel.Window", "Command", "put-away");
    else w.minimized = true;
  }
  else { w.minimized = false; workspace.activeWindow = w; }
}
JSEOF
  qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript claude-panel-toggle >/dev/null
  [ -n "$CMD" ] && command_app "$CMD"
else
  [ "$CMD" = quit ] && exit 0  # nothing to close
  # Where the user left the window last time ("x, y"), or "null": top-right corner.
  SAVED=$(python3 - "${XDG_CONFIG_HOME:-$HOME/.config}/claude-panel/prefs.json" <<'PYEOF'
import json, sys
try:
    x, y = json.load(open(sys.argv[1]))["window_pos"]
    print(f"[{int(x)}, {int(y)}]")
except Exception:
    print("null")
PYEOF
)
  # Resident KWin script: place the window where the user left it (or top-right of the
  # screen) and tell the app over D-Bus when the user moves or stretches it, so it can
  # remember. The app picks its own size (Ajustes > Ventana) and grows with the chat; when
  # it resizes itself, keep its top-right corner in place (not while the user drags it).
  { echo "const SAVED = $SAVED;"; cat <<'JSEOF'; } | kwin_js claude-panel-dock
function place(w) {
  const g = w.frameGeometry;
  if (SAVED) {  // only if it still falls on a screen (a monitor may be gone)
    const cx = SAVED[0] + g.width / 2, cy = SAVED[1] + 10;
    for (const o of workspace.screens) {
      const r = o.geometry;
      if (cx < r.x || cx >= r.x + r.width || cy < r.y || cy >= r.y + r.height) continue;
      const a = workspace.clientArea(KWin.PlacementArea, o, workspace.currentDesktop);
      const h = Math.min(g.height, a.height - 8);
      return { x: Math.min(Math.max(SAVED[0], a.x), a.x + a.width - g.width),
               y: Math.min(Math.max(SAVED[1], a.y), a.y + a.height - h), width: g.width, height: h };
    }
  }
  const a = workspace.clientArea(KWin.PlacementArea, w);
  return { x: a.x + a.width - g.width, y: a.y + 4, width: g.width, height: Math.min(g.height, a.height - 8) };
}
function dock(w) {
  if (!w || w.resourceClass !== "claude-panel") return;
  w.frameGeometry = place(w);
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
  w.interactiveMoveResizeFinished.connect(function () {  // moved or stretched from any side
    const g = w.frameGeometry;
    callDBus("io.github.claudepanel", "/Window", "io.github.claudepanel.Window", "SavePosition",
             Math.round(g.x) + "," + Math.round(g.y));
  });
}
workspace.windowAdded.connect(dock);
JSEOF
  ARGS=()
  [ "$HIDDEN" = yes ] && ARGS=(--hidden)
  setsid "$ROOT/venv/bin/python" -m claude_panel ${ARGS[@]+"${ARGS[@]}"} \
    >"${XDG_RUNTIME_DIR:-/tmp}/claude-panel.log" 2>&1 &
  echo $! > "$PIDF"
  if [ -n "$CMD" ]; then  # once the app answers on D-Bus
    for _ in $(seq 50); do
      sleep 0.2
      command_app "$CMD" && break
    done
  fi
fi

#!/usr/bin/env bash
# PostToolUse(Bash): reindex the code graph only if the working tree changed since last time.
# Edit/Write already reindex through their own hook; this covers sed, scripts, git pull, mv, rm…
cd "${CLAUDE_PROJECT_DIR:?}" || exit 0
state="${XDG_RUNTIME_DIR:-/tmp}/claude-panel-graph.fingerprint"
now=$( { git rev-parse HEAD; git status --porcelain;
         git ls-files -m -o --exclude-standard -z | xargs -0 -r stat -c '%n %Y' 2>/dev/null; } | sha1sum )
[ "$now" = "$(cat "$state" 2>/dev/null)" ] && exit 0
codebase-memory-mcp cli --quiet index_repository --repo-path "$CLAUDE_PROJECT_DIR" </dev/null >/dev/null 2>&1
echo "$now" > "$state"

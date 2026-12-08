#!/usr/bin/env bash
# PostToolUse(Bash): reindex the code graph only if the working tree changed since last time.
# Edit/Write already reindex through their own hook; this covers sed, scripts, git pull, mv, rm…
cd "${CLAUDE_PROJECT_DIR:?}" || exit 0
state="${XDG_RUNTIME_DIR:-/tmp}/claude-panel-graph.fingerprint"
# GNU stat (Linux) takes -c; BSD stat (macOS) takes -f. sha1sum is missing on older macOS.
if stat -c %Y . >/dev/null 2>&1; then named=(-c '%n %Y'); else named=(-f '%N %m'); fi
if command -v sha1sum >/dev/null; then hasher=sha1sum; else hasher=shasum; fi
now=$( { git rev-parse HEAD; git status --porcelain;
         git ls-files -m -o --exclude-standard -z | xargs -0 -r stat "${named[@]}" 2>/dev/null; } | "$hasher" )
[ "$now" = "$(cat "$state" 2>/dev/null)" ] && exit 0
codebase-memory-mcp cli --quiet index_repository --repo-path "$CLAUDE_PROJECT_DIR" </dev/null >/dev/null 2>&1
echo "$now" > "$state"

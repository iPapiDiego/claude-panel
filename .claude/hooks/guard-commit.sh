#!/usr/bin/env bash
# PreToolUse(Bash): block `git commit` until detect_changes() ran after the last file change.
cmd=$(jq -r '.tool_input.command // ""')
printf '%s' "$cmd" | grep -Eq '(^|[;&|[:space:]])git([[:space:]]+-[^[:space:]]+)*[[:space:]]+commit' || exit 0
cd "${CLAUDE_PROJECT_DIR:?}" || exit 0
ok="${XDG_RUNTIME_DIR:-/tmp}/claude-panel-detect-changes.ok"
# GNU stat (Linux) takes -c; BSD stat (macOS) takes -f
if stat -c %Y . >/dev/null 2>&1; then mtime=(-c %Y); else mtime=(-f %m); fi
newest=$(git ls-files -m -o --exclude-standard -z | xargs -0 -r stat "${mtime[@]}" 2>/dev/null | sort -n | tail -1)
if [ -f "$ok" ] && [ "$(stat "${mtime[@]}" "$ok")" -ge "${newest:-0}" ]; then exit 0; fi
jq -n '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny",
  permissionDecisionReason: "CLAUDE.md: antes de commitear llama a detect_changes() de codebase-memory-mcp y comprueba que las pruebas cubren los símbolos afectados. Después vuelve a intentar el commit."}}'

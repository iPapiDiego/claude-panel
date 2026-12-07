#!/usr/bin/env bash
# SessionStart: fresh graph + the mandatory rule, in Claude's context, every session and after compacting.
cd "${CLAUDE_PROJECT_DIR:?}" || exit 0
codebase-memory-mcp cli --quiet index_repository --repo-path "$CLAUDE_PROJECT_DIR" </dev/null >/dev/null 2>&1
rm -f "${XDG_RUNTIME_DIR:-/tmp}/claude-panel-detect-changes.ok"
jq -n --arg ctx "OBLIGATORIO en este repo (CLAUDE.md, sección «Grafo de código»): antes de tocar nada llama a list_projects e index_status de codebase-memory-mcp (el grafo ya se acaba de reindexar). Busca con search_graph / search_code y lee con get_code_snippet, no con grep ni sed. Antes de modificar algo, trace_path(direction=\"both\"). Antes de commitear, detect_changes(): git commit queda bloqueado hasta que lo llames. Y nunca commit ni push salvo que el usuario lo pida." \
  '{hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: $ctx}}'

#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_BIN="${HOME}/.local/bin"
DRY_RUN="${1:-}"

if [[ "${DRY_RUN}" == "--dry-run" ]]; then
  echo "[dry-run] Would symlink ${REPO_DIR}/bin/ai-handoff -> ${TARGET_BIN}/ai-handoff"
  echo "[dry-run] Would symlink ${REPO_DIR}/bin/ai-context-mcp -> ${TARGET_BIN}/ai-context-mcp"
  exit 0
fi

mkdir -p "${TARGET_BIN}" "${HOME}/Workspace/.ai-hub"
chmod +x "${REPO_DIR}/bin/ai-handoff" "${REPO_DIR}/bin/ai-context-mcp"
ln -sf "${REPO_DIR}/bin/ai-handoff" "${TARGET_BIN}/ai-handoff"
ln -sf "${REPO_DIR}/bin/ai-context-mcp" "${TARGET_BIN}/ai-context-mcp"

echo "✅ Installed ai-handoff and ai-context-mcp to ${TARGET_BIN}"
echo "👉 Run 'ai-handoff show' to generate ~/Workspace/.ai-hub/LIVE_CONTEXT.md"
echo "👉 Copy hook/MCP snippets from ${REPO_DIR}/templates/ to connect Claude Code, Codex & Gemini/Antigravity."

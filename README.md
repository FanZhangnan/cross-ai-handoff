# cross-ai-handoff

**Zero-Token Cross-AI Flight Recorder & Automatic Handoff Bus** for **Claude Code**, **Codex**, and **Gemini / Antigravity**.

Stop manually copy-pasting context when switching between AI coding agents. `cross-ai-handoff` runs locally in `<100ms` with **pure Python 3.9+ stdlib (zero dependencies)**, automatically harvesting recent agent actions and injecting a single live source of truth (`LIVE_CONTEXT.md`) at session start.

> 中文说明：专为同时使用 **Claude Code / Codex / Gemini (Antigravity)** 的开发者打造的**零 Token 跨 AI 自动交接总线**。纯 Python 标准库、零第三方依赖、本地 `<100ms` 运行。通过 `SessionStart` 钩子 + Stdio MCP Server，让下一棒 AI 开局自动知道上一棒改了哪些文件、干完了什么、接下来做什么，彻底告别手动复制上下文。

---

## Architecture / 架构总览

```mermaid
flowchart LR
    C["Claude Code / Desktop"] -->|JSONL & SessionStart Hook| BUS["ai-handoff CLI (<100ms, 0 Token)"]
    X["Codex App / CLI"] -->|SQLite & Rollout Logs| BUS
    G["Gemini / Antigravity"] -->|SQLite & SessionStart Hook| BUS
    BUS -->|Atomic Write| MD["LIVE_CONTEXT.md + handoffs.jsonl"]
    MD -->|Stdio MCP| MCP["ai-context-mcp"]
    MCP --> C
    MCP --> X
    MCP --> G
```

## Key Features / 核心特性

- **0 Token Local Harvesting**：Read-only inspection of local Claude JSONL, Codex SQLite, and Antigravity/Gemini transcripts — no LLM summarization cost.
- **Explicit Stage Handoffs**：Record structured stage handoffs (`agent`, `project`, `summary`, `next_steps`, `files`, `blockers`) via CLI or MCP `write_handoff`.
- **Native `SessionStart` / `Stop` Hooks**：Auto-injects `LIVE_CONTEXT.md` when a new Claude Code or Antigravity/Gemini session opens.
- **Universal Stdio MCP Server**：Mount `ai-context-mcp` identically across Claude, Codex, and Gemini (`get_cross_ai_context`, `write_handoff`, `list_workspace`).
- **Zero Dependencies & Atomic Writes**：Pure Python 3.9+ standard library (`sqlite3`, `json`, `pathlib`); uses temp-file `os.replace()` to prevent corrupted reads.

---

## Quick Start / 30 秒上手

```bash
git clone https://github.com/FanZhangnan/cross-ai-handoff.git
cd cross-ai-handoff
./install.sh
```

Verify locally:

```bash
# 1. Record a stage handoff
ai-handoff add --agent claude --project "my-app" \
  --summary "Finished auth API refactor" \
  --next "Add unit tests in Codex" \
  --files "src/auth.py"

# 2. Render & inspect LIVE_CONTEXT.md
ai-handoff show
```

### Connect Your Agents / 接入三端 AI

1. **Claude Code (`~/.claude/settings.json`)**：Merge [`templates/claude-settings.json`](templates/claude-settings.json).
2. **Antigravity / Gemini (`~/.gemini/config/hooks.json`)**：Copy [`templates/antigravity-hooks.json`](templates/antigravity-hooks.json).
3. **MCP Server (Claude / Codex / Gemini)**：Add [`templates/mcp-config.json`](templates/mcp-config.json) pointing to `~/.local/bin/ai-context-mcp`.

### Environment Variables / 环境变量（可选）

| Variable | Default | Description |
|---|---|---|
| `AI_WORKSPACE` | `~/Workspace` | Unified workspace root directory |
| `AI_HUB_DIR` | `$AI_WORKSPACE/.ai-hub` | Directory storing `LIVE_CONTEXT.md` & `handoffs.jsonl` |
| `AI_TZ` | `UTC` | Display timezone (e.g. `Asia/Shanghai`, `Australia/Brisbane`) |
| `AI_HANDOFF_SKIP_LOGS` | `0` | Set `1` to disable local DB/log harvesting (explicit ledger only) |

---

## Run Tests / 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT © [Felix F (@Fferr16)](https://x.com/Fferr16)

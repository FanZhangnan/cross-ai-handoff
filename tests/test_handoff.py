#!/usr/bin/env python3
"""Automated end-to-end test suite for cross-ai-handoff (CLI, Hooks & Stdio MCP)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI = REPO_ROOT / "bin/ai-handoff"
MCP = REPO_ROOT / "bin/ai-context-mcp"


class TestCrossAIHandoff(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = os.environ.copy()
        self.env["AI_WORKSPACE"] = self.tmp.name
        self.env["AI_HUB_DIR"] = str(Path(self.tmp.name) / ".ai-hub")
        self.env["AI_HANDOFF_SKIP_LOGS"] = "1"
        self.env["AI_HANDOFF_BIN"] = str(CLI)
        self.env["AI_TZ"] = "UTC"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cli_add_and_show(self) -> None:
        p_add = subprocess.run(
            [
                sys.executable, str(CLI), "add",
                "--agent", "claude",
                "--project", "demo-app",
                "--summary", "Implemented OAuth refresh",
                "--next", "Run integration tests in Codex",
                "--files", "src/auth.py,tests/test_auth.py",
            ],
            env=self.env, capture_output=True, text=True, check=True,
        )
        res = json.loads(p_add.stdout)
        self.assertTrue(res["ok"])
        self.assertEqual(res["handoff"]["agent"], "claude")

        p_show = subprocess.run(
            [sys.executable, str(CLI), "show"],
            env=self.env, capture_output=True, text=True, check=True,
        )
        self.assertIn("Implemented OAuth refresh", p_show.stdout)
        self.assertIn("Run integration tests in Codex", p_show.stdout)
        self.assertTrue((Path(self.tmp.name) / ".ai-hub/LIVE_CONTEXT.md").exists())

    def test_session_start_hooks(self) -> None:
        subprocess.run(
            [sys.executable, str(CLI), "add", "--agent", "gemini", "--summary", "Built UI"],
            env=self.env, capture_output=True, text=True, check=True,
        )
        p_agy = subprocess.run(
            [sys.executable, str(CLI), "hook-agy-start"],
            input="{}", env=self.env, capture_output=True, text=True, check=True,
        )
        agy_out = json.loads(p_agy.stdout)
        self.assertIn("injectSteps", agy_out)
        self.assertIn("Built UI", agy_out["injectSteps"][0]["systemMessage"]["systemMessage"])

        p_cl = subprocess.run(
            [sys.executable, str(CLI), "hook-claude-start"],
            input="{}", env=self.env, capture_output=True, text=True, check=True,
        )
        cl_out = json.loads(p_cl.stdout)
        self.assertTrue(cl_out["continue"])
        # Claude only reads hookSpecificOutput.additionalContext; systemMessage is user-facing.
        hook_out = cl_out["hookSpecificOutput"]
        self.assertEqual(hook_out["hookEventName"], "SessionStart")
        self.assertIn("Built UI", hook_out["additionalContext"])
        self.assertNotIn("systemMessage", cl_out)

    def test_claude_context_stays_under_hook_cap(self) -> None:
        for i in range(8):
            subprocess.run(
                [sys.executable, str(CLI), "add", "--agent", "codex", "--summary", f"step {i} " + "x" * 4000],
                env=self.env, capture_output=True, text=True, check=True,
            )
        p_cl = subprocess.run(
            [sys.executable, str(CLI), "hook-claude-start"],
            input="{}", env=self.env, capture_output=True, text=True, check=True,
        )
        ctx = json.loads(p_cl.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertLess(len(ctx), 10000)
        self.assertIn("step 7", ctx)  # newest handoff is listed first and must survive the cut
        self.assertIn("Truncated", ctx)

    def test_hooks_never_break_the_host_session(self) -> None:
        blocker = Path(self.tmp.name) / "not-a-dir"
        blocker.write_text("x")
        env = dict(self.env, AI_HUB_DIR=str(blocker / "hub"))  # mkdir will fail
        for cmd in ("hook-claude-start", "hook-claude-stop", "hook-agy-start", "hook-agy-stop"):
            p = subprocess.run(
                [sys.executable, str(CLI), cmd],
                input="{}", env=env, capture_output=True, text=True,
            )
            self.assertEqual(p.returncode, 0, cmd)
            self.assertIsInstance(json.loads(p.stdout), dict, cmd)
            self.assertIn("failed", p.stderr, cmd)

    def test_concurrent_sync_does_not_crash(self) -> None:
        procs = [
            subprocess.Popen(
                [sys.executable, str(CLI), "add", "--agent", "claude", "--summary", f"parallel {i}"],
                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            for i in range(12)
        ]
        for pr in procs:
            _out, err = pr.communicate(timeout=30)
            self.assertEqual(pr.returncode, 0, err)
        hub = Path(self.tmp.name) / ".ai-hub"
        entries = [json.loads(x) for x in (hub / "handoffs.jsonl").read_text().splitlines()]
        self.assertEqual(len(entries), 12)
        self.assertEqual([x.name for x in hub.glob("*.tmp")], [])

    def _mcp(self, requests: list) -> list:
        payload = "\n".join(r if isinstance(r, str) else json.dumps(r) for r in requests) + "\n"
        p = subprocess.run(
            [sys.executable, str(MCP)],
            input=payload, env=self.env, capture_output=True, text=True, check=True,
        )
        return [json.loads(x) for x in p.stdout.strip().splitlines()]

    def test_mcp_tool_failure_keeps_request_id(self) -> None:
        ws = Path(self.tmp.name)
        (ws / "zone").mkdir()
        (ws / "zone" / "dangling").symlink_to(ws / "zone" / "missing-target")
        self.env["AI_HANDOFF_BIN"] = str(ws / "no-such-binary")
        out = self._mcp([
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
             "params": {"name": "list_workspace", "arguments": {"limit_per_zone": "many"}}},
            {"jsonrpc": "2.0", "id": 8, "method": "tools/call",
             "params": {"name": "get_cross_ai_context", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
             "params": {"name": "write_handoff", "arguments": {"agent": "codex", "summary": "  "}}},
            "{not json",
            "[1, 2]",
            {"jsonrpc": "2.0", "id": 10, "method": "ping"},
        ])
        self.assertEqual([r.get("id") for r in out], [7, 8, 9, None, None, 10])
        self.assertFalse(out[0]["result"]["isError"])
        self.assertIn("dangling", out[0]["result"]["content"][0]["text"])
        self.assertTrue(out[1]["result"]["isError"])
        self.assertTrue(out[2]["result"]["isError"])
        self.assertEqual(out[3]["error"]["code"], -32700)
        self.assertEqual(out[4]["error"]["code"], -32600)
        self.assertEqual(out[5]["result"], {})

    def test_mcp_stdio_roundtrip(self) -> None:
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {
                    "name": "write_handoff",
                    "arguments": {
                        "agent": "codex",
                        "project": "api-v2",
                        "summary": "Fixed rate limiter",
                        "next_steps": "Deploy staging",
                        "files": ["api/limit.py"],
                    },
                },
            },
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_cross_ai_context", "arguments": {}}},
        ]
        stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"
        p = subprocess.run(
            [sys.executable, str(MCP)],
            input=stdin_payload, env=self.env, capture_output=True, text=True, check=True,
        )
        lines = [json.loads(x) for x in p.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "cross-ai-handoff")
        tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
        self.assertEqual(tool_names, ["get_cross_ai_context", "write_handoff", "list_workspace"])
        self.assertFalse(lines[2]["result"]["isError"])
        self.assertIn("Fixed rate limiter", lines[3]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()

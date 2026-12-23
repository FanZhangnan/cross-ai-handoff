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
        self.assertIn("Built UI", cl_out["systemMessage"])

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

"""Tests for on-demand AI usage, tool call, web search, and MCP telemetry + HIL loop integration."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
HIL_BIN = REPO_ROOT / "bin" / "hil"
sys.path.insert(0, str(SRC_DIR))

from harness_loop.audit import build_pre_audit_report, format_pre_audit_markdown, measure_overhead  # noqa: E402
from harness_loop.impact import build_impact_report, compare_before_after_improvement  # noqa: E402
from harness_loop.install import canonical_skills_root, inspect_plugin_package  # noqa: E402
from harness_loop.metrics import build_metrics_report, format_metrics_markdown  # noqa: E402
from harness_loop.models import ValidationError, new_improvement, new_incident, validate_usage_snapshot  # noqa: E402
from harness_loop.store import ProjectStore  # noqa: E402
from harness_loop.usage import (  # noqa: E402
    build_usage_report,
    classify_tool_call,
    encode_claude_project_dir_candidates,
    format_usage_markdown,
)


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


class TestAIUsageAndToolTracking(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.repo = self.tmp / "demo-app"
        self.repo.mkdir()
        self.other_repo = self.tmp / "other-app"
        self.other_repo.mkdir()
        self.claude_dir = self.tmp / "claude_projects"
        self.ag_dir = self.tmp / "antigravity_brain"
        self.claude_dir.mkdir()
        self.ag_dir.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_hil(self, args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["HIL_CLAUDE_PROJECTS_DIR"] = str(self.claude_dir)
        env["HIL_ANTIGRAVITY_BRAIN_DIR"] = str(self.ag_dir)
        return subprocess.run(
            [sys.executable, str(HIL_BIN), *args],
            cwd=str(cwd or self.repo),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def _create_claude_session(
        self,
        session_id: str,
        *,
        timestamp_start: str = "2026-12-01T10:00:00Z",
        timestamp_end: str = "2026-12-01T10:12:00Z",
        with_cost_state: bool = True,
        web_searches: int = 6,
        mcp_calls: int = 4,
        mcp_failures: int = 2,
        include_subagent: bool = True,
        project_root: Path | None = None,
    ) -> Path:
        target_root = (project_root or self.repo).resolve()
        encoded = sorted(encode_claude_project_dir_candidates(target_root))[0]
        sess_path = self.claude_dir / encoded / f"{session_id}.jsonl"

        rows: list[dict] = [
            {
                "type": "user",
                "timestamp": timestamp_start,
                "cwd": str(target_root),
                "gitBranch": "feat/usage",
                "message": {
                    "role": "user",
                    "content": "Fix billing bug with secret sk-ant-api03-FAKE1234567890ABCDEFGHIJKLMN",
                },
            }
        ]

        tool_blocks: list[dict] = [
            {"type": "tool_use", "id": "tu_read_1", "name": "Read", "input": {"file_path": str(target_root / "app.py")}},
            {"type": "tool_use", "id": "tu_skill_1", "name": "Skill", "input": {"skill": "observe"}},
        ]
        for i in range(web_searches):
            tool_blocks.append(
                {"type": "tool_use", "id": f"tu_ws_{i}", "name": "WebSearch", "input": {"query": f"docs {i}"}}
            )
        tool_blocks.append({"type": "tool_use", "id": "tu_wf_1", "name": "WebFetch", "input": {"url": "https://example.com"}})
        for i in range(mcp_calls):
            tool_blocks.append(
                {
                    "type": "tool_use",
                    "id": f"tu_mcp_{i}",
                    "name": "mcp__linear__list_issues" if i % 2 == 0 else "mcp__linear__update_issue",
                    "input": {"team": "ENG"},
                }
            )
        tool_blocks.append({"type": "tool_use", "id": "tu_mcp_gh", "name": "mcp__github__get_pr", "input": {"pr": 12}})

        # Emit duplicate streaming chunk with same message.id and tool_use.id to verify deduplication
        assistant_msg = {
            "id": "msg_001",
            "model": "claude-sonnet-4-6",
            "usage": {
                "input_tokens": 12000,
                "output_tokens": 2500,
                "cache_read_input_tokens": 48000,
                "cache_creation_input_tokens": 3000,
                "server_tool_use": {"web_search_requests": web_searches, "web_fetch_requests": 1},
            },
            "content": tool_blocks,
        }
        rows.append({"type": "assistant", "timestamp": timestamp_start, "cwd": str(target_root), "message": assistant_msg})
        rows.append({"type": "assistant", "timestamp": timestamp_end, "cwd": str(target_root), "message": assistant_msg})

        # Tool results with MCP errors
        result_blocks = []
        for i in range(mcp_failures):
            result_blocks.append({"type": "tool_result", "tool_use_id": f"tu_mcp_{i}", "is_error": True, "content": "500"})
        if result_blocks:
            rows.append(
                {
                    "type": "user",
                    "timestamp": timestamp_end,
                    "cwd": str(target_root),
                    "message": {"role": "user", "content": result_blocks},
                }
            )

        if with_cost_state:
            rows.append(
                {
                    "type": "cost-state",
                    "timestamp": timestamp_end,
                    "sessionId": session_id,
                    "totalCostUSD": 0.425,
                    "totalDuration": 720000,
                    "totalAPIDuration": 120000,
                    "totalToolDuration": 90000,
                    "totalLinesAdded": 42,
                    "totalLinesRemoved": 7,
                    "modelUsage": {
                        "claude-sonnet-4-6": {
                            "inputTokens": 15000,
                            "outputTokens": 3000,
                            "thinkingTokens": 500,
                            "cacheReadInputTokens": 60000,
                            "cacheCreationInputTokens": 4000,
                            "webSearchRequests": web_searches,
                            "costUSD": 0.425,
                        }
                    },
                }
            )

        _write_jsonl(sess_path, rows)

        if include_subagent:
            sub_path = sess_path.parent / session_id / "subagents" / "agent-sub1.jsonl"
            _write_jsonl(
                sub_path,
                [
                    {
                        "type": "assistant",
                        "timestamp": timestamp_end,
                        "message": {
                            "id": "msg_sub_001",
                            "model": "claude-haiku-4-5",
                            "usage": {"input_tokens": 3000, "output_tokens": 500},
                            "content": [
                                {"type": "tool_use", "id": "tu_sub_bash", "name": "Bash", "input": {"command": "pytest"}}
                            ],
                        },
                    }
                ],
            )
        return sess_path

    def _create_antigravity_session(
        self,
        conv_id: str,
        *,
        target_root: Path | None = None,
        timestamp_start: str = "2026-12-02T08:00:00Z",
        timestamp_end: str = "2026-12-02T08:05:00Z",
        web_searches: int = 2,
        mcp_calls: int = 2,
        mcp_failed: bool = True,
    ) -> Path:
        root = (target_root or self.repo).resolve()
        tpath = self.ag_dir / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
        tool_calls = [
            {"name": "read_file", "args": {"Path": json.dumps(str(root / "src" / "main.py"))}},
            {"name": "read_file", "args": {"Path": json.dumps(str(root / "skills" / "audit" / "SKILL.md"))}},
            {"name": "edit_file", "args": {"Path": json.dumps(str(root / "src" / "main.py"))}},
            {"name": "invoke_subagent", "args": {"TypeName": '"research"'}},
        ]
        for i in range(web_searches):
            tool_calls.append({"name": "search_web", "args": {"query": f'"query {i}"'}})
        for i in range(mcp_calls):
            tool_calls.append({"name": "mcp_notion_search", "args": {"query": f'"doc {i}"'}})

        rows: list[dict] = [
            {
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "status": "DONE",
                "created_at": timestamp_start,
                "content": "Raw secret prompt ghp_FAKE1234567890123456789012345678901234",
            },
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "status": "DONE",
                "created_at": timestamp_start,
                "input_tokens": 8000,
                "output_tokens": 1200,
                "cache_read_tokens": 16000,
                "tool_calls": tool_calls,
            },
        ]
        # Corresponding GENERIC tool result steps
        for idx, tc in enumerate(tool_calls):
            is_err = mcp_failed and tc["name"] == "mcp_notion_search"
            rows.append(
                {
                    "step_index": 2 + idx,
                    "source": "MODEL",
                    "type": "GENERIC",
                    "status": "ERROR" if is_err else "DONE",
                    "created_at": timestamp_end,
                    "content": "ok",
                }
            )
        rows.append(
            {
                "step_index": 99,
                "source": "SYSTEM",
                "type": "ERROR_MESSAGE",
                "status": "DONE",
                "created_at": timestamp_end,
                "error": "API 503 retry",
            }
        )
        _write_jsonl(tpath, rows)
        return tpath

    def test_01_tool_classification_handles_builtin_web_mcp_and_subagents(self) -> None:
        self.assertEqual(classify_tool_call("Read"), ("builtin", None, None))
        self.assertEqual(classify_tool_call("WebSearch"), ("web_search", None, None))
        self.assertEqual(classify_tool_call("search_web"), ("web_search", None, None))
        self.assertEqual(classify_tool_call("WebFetch"), ("web_fetch", None, None))
        self.assertEqual(classify_tool_call("Agent"), ("subagent", None, None))
        self.assertEqual(classify_tool_call("invoke_subagent"), ("subagent", None, None))
        self.assertEqual(classify_tool_call("Skill"), ("skill", None, None))
        self.assertEqual(classify_tool_call("mcp__github__list_prs"), ("mcp", "github", "list_prs"))
        self.assertEqual(classify_tool_call("mcp_linear_create_issue"), ("mcp", "linear", "create_issue"))
        self.assertEqual(classify_tool_call("mcp:postgres:query"), ("mcp", "postgres", "query"))

    def test_02_claude_and_antigravity_parsing_workspace_filter_and_lazy_init(self) -> None:
        self._create_claude_session("sess-claude-1", with_cost_state=True, web_searches=6, mcp_calls=4, mcp_failures=2)
        self._create_claude_session("sess-other-repo", project_root=self.other_repo)
        self._create_antigravity_session("conv-ag-1", target_root=self.repo, web_searches=2, mcp_calls=2, mcp_failed=True)
        self._create_antigravity_session("conv-ag-other", target_root=self.other_repo)

        store = ProjectStore(self.repo)
        rep = build_usage_report(
            store,
            claude_projects_dir=self.claude_dir,
            antigravity_brain_dir=self.ag_dir,
        )
        # Read-only usage report must NEVER initialize .harness-loop/
        self.assertFalse((self.repo / ".harness-loop").exists())

        s = rep["summary"]
        self.assertEqual(s["sessions_count"], 2)
        self.assertEqual(set(s["by_agent"].keys()), {"antigravity", "claude-code"})
        # Tokens: Claude cost-state (15000+3000) + Antigravity (8000+1200)
        self.assertEqual(s["tokens"]["input"], 23000)
        self.assertEqual(s["tokens"]["output"], 4200)
        self.assertEqual(s["tokens"]["total"], 27200)
        self.assertEqual(s["tokens"]["cache_read"], 76000)
        # Cost known ONLY from Claude (never fabricated for Antigravity)
        self.assertAlmostEqual(s["cost_usd_known_total"], 0.425, places=4)
        self.assertEqual(s["sessions_with_cost"], 1)
        self.assertIsNone(s["by_agent"]["antigravity"]["cost_usd"])
        # Web search & fetch: 6 (Claude, not double-counted!) + 2 (Antigravity) = 8
        self.assertEqual(s["web_search_requests"], 8)
        self.assertEqual(s["web_fetch_requests"], 1)
        # MCP calls: 4 linear + 1 github (Claude) + 2 notion (Antigravity) = 7
        self.assertEqual(s["mcp_calls_total"], 7)
        mcp_by_srv = {m["server"]: m for m in s["by_mcp_server"]}
        self.assertEqual(mcp_by_srv["linear"]["calls"], 4)
        self.assertEqual(mcp_by_srv["linear"]["failed"], 2)
        self.assertEqual(mcp_by_srv["github"]["calls"], 1)
        self.assertEqual(mcp_by_srv["notion"]["calls"], 2)
        self.assertEqual(mcp_by_srv["notion"]["failed"], 2)
        # Skills detected across both providers
        self.assertIn("observe", s["skills_invoked"])
        self.assertIn("audit", s["skills_invoked"])
        # Signals detected: frequent_web_search (sess-claude-1 has >=5) and mcp_server_high_failure_rate
        sig_types = {sig["signal_type"] for sig in rep["signals"]}
        self.assertIn("frequent_web_search", sig_types)
        self.assertIn("mcp_server_high_failure_rate", sig_types)

        # Markdown renders cleanly
        md = format_usage_markdown(rep)
        self.assertIn("AI Usage & Tool Telemetry", md)
        self.assertIn("linear", md)
        self.assertIn("notion", md)

        # --all-projects finds all 4 sessions across both repos
        all_rep = build_usage_report(
            store,
            all_projects=True,
            claude_projects_dir=self.claude_dir,
            antigravity_brain_dir=self.ag_dir,
        )
        self.assertEqual(all_rep["summary"]["sessions_count"], 4)

    def test_03_claude_streaming_dedup_without_cost_state(self) -> None:
        self._create_claude_session(
            "sess-no-cost",
            with_cost_state=False,
            web_searches=2,
            mcp_calls=1,
            mcp_failures=0,
            include_subagent=False,
        )
        store = ProjectStore(self.repo)
        rep = build_usage_report(
            store,
            claude_projects_dir=self.claude_dir,
            antigravity_brain_dir=self.ag_dir,
        )
        s = rep["summary"]
        self.assertEqual(s["sessions_count"], 1)
        # Deduplicated streaming chunk must be counted ONCE, not twice
        self.assertEqual(s["tokens"]["input"], 12000)
        self.assertEqual(s["tokens"]["output"], 2500)
        self.assertEqual(s["web_search_requests"], 2)
        self.assertEqual(s["mcp_calls_total"], 2)  # 1 linear + 1 github
        self.assertIsNone(s["cost_usd_known_total"])

    def test_04_snapshot_sync_privacy_idempotency_and_retention_after_log_deletion(self) -> None:
        c_path = self._create_claude_session("sess-retain-1", web_searches=3, mcp_calls=2, mcp_failures=1)
        a_path = self._create_antigravity_session("conv-retain-1", web_searches=1, mcp_calls=1, mcp_failed=False)

        # Sync via CLI
        r1 = self._run_hil(["usage", "--sync", "--json"])
        self.assertEqual(r1.returncode, 0, r1.stderr)
        data1 = json.loads(r1.stdout)
        self.assertEqual(data1["sync_result"]["created"], 2)
        self.assertEqual(data1["sync_result"]["updated"], 0)

        # Snapshots exist in .harness-loop/usage/ and contain ZERO raw prompt text or secrets
        usage_dir = self.repo / ".harness-loop" / "usage"
        snaps = sorted(usage_dir.glob("USG-*.json"))
        self.assertEqual(len(snaps), 2)
        for sp in snaps:
            raw_text = sp.read_text(encoding="utf-8")
            self.assertNotIn("sk-ant-api03", raw_text)
            self.assertNotIn("ghp_FAKE", raw_text)
            self.assertNotIn("Fix billing bug", raw_text)
            validate_usage_snapshot(json.loads(raw_text))

        # Re-sync is idempotent (unchanged)
        r2 = self._run_hil(["usage", "--sync", "--json"])
        self.assertEqual(r2.returncode, 0, r2.stderr)
        data2 = json.loads(r2.stdout)
        self.assertEqual(data2["sync_result"]["created"], 0)
        self.assertEqual(data2["sync_result"]["unchanged"], 2)

        # `hil show USG-...` works
        usg_id = snaps[0].stem
        r_show = self._run_hil(["show", usg_id])
        self.assertEqual(r_show.returncode, 0, r_show.stderr)
        self.assertEqual(json.loads(r_show.stdout)["usage_id"], usg_id)

        # Delete original live provider logs -> HIL still retains usage from snapshots!
        c_path.unlink()
        a_path.unlink()
        r3 = self._run_hil(["usage", "--json"])
        self.assertEqual(r3.returncode, 0, r3.stderr)
        data3 = json.loads(r3.stdout)
        self.assertEqual(data3["summary"]["sessions_count"], 2)
        self.assertEqual(data3["sources"]["live_discovered"], 0)
        self.assertEqual(data3["sources"]["snapshots_loaded"], 2)

        # Privacy guard rejects raw transcript keys in snapshot validation
        bad = json.loads(snaps[0].read_text(encoding="utf-8"))
        bad["prompts"] = ["secret"]
        with self.assertRaises(ValidationError):
            validate_usage_snapshot(bad)

    def test_05_full_loop_integration_capture_task_audit_metrics_and_before_after_impact(self) -> None:
        # Session BEFORE improvement (high web search & MCP calls)
        self._create_claude_session(
            "sess-before",
            timestamp_start="2026-12-01T10:00:00Z",
            timestamp_end="2026-12-01T10:10:00Z",
            web_searches=8,
            mcp_calls=6,
            mcp_failures=3,
        )

        # 1. Capture resource_inefficiency incident auto-populated from latest session
        r_cap = self._run_hil(
            [
                "capture",
                "--agent",
                "claude-code",
                "--trigger",
                "user_reported_waste",
                "--category",
                "resource_inefficiency",
                "--symptom",
                "Repeated web searches and failing MCP calls on simple task",
                "--expected",
                "Use local docs and healthy MCP contract",
                "--actual",
                "8 web searches and 3 failed linear MCP calls",
                "--value-vs-cost",
                "Simple 1-file lookup consumed 18k io tokens and 8 web searches due to missing local docs",
                "--from-latest-session",
                "--json",
            ]
        )
        self.assertEqual(r_cap.returncode, 0, r_cap.stderr)
        inc = json.loads(r_cap.stdout)["saved"]
        res_ev = inc["resource_evidence"]
        self.assertEqual(res_ev["measured_tokens"]["input"], 15000)
        self.assertEqual(res_ev["measured_tokens"]["source"], "claude_session_cost_state")
        self.assertEqual(res_ev["tool_usage"]["web_search_requests"], 8)
        self.assertEqual(res_ev["tool_usage"]["mcp_calls_total"], 7)
        self.assertEqual(res_ev["tool_usage"]["by_mcp_server"]["linear"], 6)
        # Session was also snapshotted automatically
        self.assertEqual(len(ProjectStore(self.repo).list_usage_snapshots()), 1)

        # 2. Task log with --from-latest-session auto-populates agent, model, and tool_usage
        r_tsk = self._run_hil(
            [
                "task",
                "log",
                "--summary",
                "Investigate billing retry handler",
                "--outcome",
                "completed_with_rework",
                "--category",
                "bugfix",
                "--from-latest-session",
                "--json",
            ]
        )
        self.assertEqual(r_tsk.returncode, 0, r_tsk.stderr)
        tsk = json.loads(r_tsk.stdout)
        self.assertEqual(tsk["coding_agent"], "claude-code")
        self.assertEqual(tsk["model"], "claude-sonnet-4-6")
        self.assertEqual(tsk["resource_evidence"]["tool_usage"]["web_search_requests"], 8)

        # 3. Audit surfaces usage_summary and deterministic signals
        store = ProjectStore(self.repo)
        audit_rep = build_pre_audit_report(
            store,
            claude_projects_dir=self.claude_dir,
            antigravity_brain_dir=self.ag_dir,
        )
        self.assertEqual(audit_rep["usage_summary"]["web_search_requests"], 8)
        audit_sig_types = {s["signal_type"] for s in audit_rep["usage_summary"]["signals"]}
        self.assertIn("frequent_web_search", audit_sig_types)
        self.assertIn("mcp_server_high_failure_rate", audit_sig_types)
        audit_md = format_pre_audit_markdown(audit_rep)
        self.assertIn("AI Usage & Tool Signals", audit_md)

        # 4. Propose, approve, and implement an improvement at cutoff 2026-12-03T00:00:00Z
        imp = new_improvement(
            project_id=store.get_project_id(),
            motivating_incidents=[inc["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="knowledge_or_decision_record",
            original_problem="Agents repeatedly web-searched internal API conventions",
            baseline_evidence=[inc["incident_id"]],
            intervention="Add concise local API reference doc",
            expected_outcome="Fewer web searches and MCP retries per session",
            verification_procedure="Check doc exists and measure subsequent sessions",
            rollback_criteria="Remove doc if unused",
        )
        saved_imp = store.save_improvement(imp)

        def _implement(rec: dict) -> None:
            rec["human_decision"] = {
                "decision": "approved",
                "decided_at": "2026-12-03T00:00:00Z",
                "rationale": "approved",
            }
            rec["status"] = "implemented"
            rec["implemented_at"] = "2026-12-03T00:00:00Z"

        store.update_improvement(saved_imp["improvement_id"], _implement)

        # Session AFTER improvement (lower web search & MCP calls)
        self._create_claude_session(
            "sess-after",
            timestamp_start="2026-12-05T10:00:00Z",
            timestamp_end="2026-12-05T10:04:00Z",
            web_searches=1,
            mcp_calls=1,
            mcp_failures=0,
            include_subagent=False,
        )

        # 5. Metrics includes ai_usage_telemetry & per-improvement usage_before_after
        met = build_metrics_report(
            store,
            claude_projects_dir=self.claude_dir,
            antigravity_brain_dir=self.ag_dir,
        )
        self.assertEqual(met["ai_usage_telemetry"]["summary"]["sessions_count"], 2)
        rec_row = met["repo_harness_effectiveness"]["post_intervention_recurrence"][0]
        ba = rec_row["usage_before_after"]
        self.assertIsNotNone(ba)
        self.assertEqual(ba["before"]["avg_web_search_per_session"], 8.0)
        self.assertEqual(ba["after"]["avg_web_search_per_session"], 1.0)
        met_md = format_metrics_markdown(met)
        self.assertIn("AI Usage, Tool, Web Search & MCP Telemetry", met_md)

        # 6. Impact & before/after comparison include usage telemetry
        old_c = os.environ.get("HIL_CLAUDE_PROJECTS_DIR")
        old_a = os.environ.get("HIL_ANTIGRAVITY_BRAIN_DIR")
        try:
            os.environ["HIL_CLAUDE_PROJECTS_DIR"] = str(self.claude_dir)
            os.environ["HIL_ANTIGRAVITY_BRAIN_DIR"] = str(self.ag_dir)
            imp_rep = build_impact_report([store])
            self.assertEqual(imp_rep["adoption_and_usage"]["ai_usage_summary"]["sessions_count"], 2)
            self.assertEqual(imp_rep["adoption_and_usage"]["ai_usage_summary"]["web_search_requests"], 9)

            comp = compare_before_after_improvement(store, saved_imp["improvement_id"])
            self.assertEqual(comp["period_a"]["usage_telemetry"]["avg_web_search_per_session"], 8.0)
            self.assertEqual(comp["period_b"]["usage_telemetry"]["avg_web_search_per_session"], 1.0)
        finally:
            if old_c is None:
                os.environ.pop("HIL_CLAUDE_PROJECTS_DIR", None)
            else:
                os.environ["HIL_CLAUDE_PROJECTS_DIR"] = old_c
            if old_a is None:
                os.environ.pop("HIL_ANTIGRAVITY_BRAIN_DIR", None)
            else:
                os.environ["HIL_ANTIGRAVITY_BRAIN_DIR"] = old_a

    def test_06_zero_startup_overhead_and_session_start_only_hook_preserved(self) -> None:
        pkg = inspect_plugin_package(REPO_ROOT)
        self.assertEqual(pkg["plugin_discovery"]["hook_events"], ["SessionStart"])
        self.assertFalse(pkg["plugin_discovery"]["has_per_tool_hooks"])
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        self.assertLessEqual(ov["plugin_skills_progressive_disclosure"]["auto_eligible_level1_bytes"], 512)


if __name__ == "__main__":
    unittest.main()

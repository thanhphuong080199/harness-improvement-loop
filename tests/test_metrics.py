"""Tests for deterministic Repo Harness & HIL Self-Effectiveness Metrics (`hil metrics`)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
HIL_BIN = REPO_ROOT / "bin" / "hil"
sys.path.insert(0, str(SRC_DIR))

from harness_loop.audit import measure_overhead  # noqa: E402
from harness_loop.install import canonical_skills_root  # noqa: E402
from harness_loop.metrics import build_metrics_report, format_metrics_markdown  # noqa: E402
from harness_loop.models import new_improvement, new_incident  # noqa: E402
from harness_loop.store import ProjectStore  # noqa: E402


def _run_hil(args, cwd):
    return subprocess.run(
        [sys.executable, str(HIL_BIN), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


class TestEffectivenessMetrics(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "orders-api"
        self.repo.mkdir()
        self.store = ProjectStore(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # 1. Read-only on uninitialized repo; never fabricates rates on 0 samples
    def test_01_uninitialized_repo_metrics_is_read_only_and_honest(self) -> None:
        report = build_metrics_report(self.store)
        self.assertFalse(report["store_initialized"])
        self.assertFalse((self.repo / ".harness-loop").exists())

        repo_eff = report["repo_harness_effectiveness"]
        hil_eff = report["hil_self_effectiveness"]
        self.assertEqual(repo_eff["incident_counts"]["total"], 0)
        self.assertIsNone(repo_eff["improvement_outcomes"]["observed_effective_rate"])
        self.assertIsNone(repo_eff["improvement_outcomes"]["rollback_rate"])
        self.assertIsNone(hil_eff["noise_rate_dismissed"])
        self.assertIsNone(hil_eff["invocation_source_breakdown"]["auto_capture_share"])
        self.assertIsNone(hil_eff["proposal_approval_rate"])
        self.assertGreaterEqual(len(report["evidence_sufficiency"]["sample_size_warnings"]), 2)
        self.assertGreaterEqual(len(report["evidence_sufficiency"]["blind_spots"]), 2)

        md = format_metrics_markdown(report)
        self.assertIn("n/a (0/0)", md)
        self.assertIn("Blind spot", md)

    # 2. Full lifecycle calculation: auto/manual/legacy, noise, approval, rollback & post-fix recurrence
    def test_02_full_lifecycle_metrics_and_post_intervention_recurrence(self) -> None:
        # 2a. Two baseline incidents (1 auto, 1 manual) for compaction_loss BEFORE fix
        inc1 = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="human_correction",
            category="context_loss",
            classification="deficient_existing_harness",
            user_reported_symptom="Dropped constraint after compaction #1",
            expected_behavior="Preserve constraint",
            actual_behavior="Re-introduced excluded field",
            concerns=["context_management"],
            failure_modes=["compaction_loss"],
            suspected_harness_gap="compaction_or_context_rot",
            invocation_source="auto",
        )
        inc1["timestamp"] = "2026-10-01T10:00:00Z"
        inc1, _ = self.store.save_incident(inc1, invocation_source="auto")

        inc2 = new_incident(
            project_id="orders-api",
            coding_agent="codex",
            trigger="human_correction",
            category="context_loss",
            classification="deficient_existing_harness",
            user_reported_symptom="Dropped retry constraint after compaction #2",
            expected_behavior="Preserve retry constraint",
            actual_behavior="Re-tried rejected approach",
            concerns=["context_management"],
            failure_modes=["compaction_loss"],
            suspected_harness_gap="compaction_or_context_rot",
            invocation_source="manual",
        )
        inc2["timestamp"] = "2026-10-05T10:00:00Z"
        inc2, _ = self.store.save_incident(inc2, force_new=True, invocation_source="manual")

        # 2b. One dismissed noise incident (auto) + one isolated bug triaged no-harness-change (manual)
        inc_noise = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="auto_capture",
            category="runtime_bug",
            user_reported_symptom="Accidental TDD red test captured",
            expected_behavior="Ignore TDD",
            actual_behavior="Captured noise",
            invocation_source="auto",
        )
        inc_noise["timestamp"] = "2026-10-06T10:00:00Z"
        inc_noise["resolution_status"] = "dismissed"
        inc_noise, _ = self.store.save_incident(inc_noise, force_new=True, invocation_source="auto")

        inc_iso = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="user_reported_runtime_bug",
            category="runtime_bug",
            classification="ordinary_software_defect",
            user_reported_symptom="Off-by-one in discount rounding",
            expected_behavior="Round half up",
            actual_behavior="Truncated cent",
            invocation_source="manual",
        )
        inc_iso["timestamp"] = "2026-10-07T10:00:00Z"
        inc_iso["resolution_status"] = "triaged_no_harness_change"
        inc_iso, _ = self.store.save_incident(inc_iso, force_new=True, invocation_source="manual")

        # 2c. Legacy v1.0 incident lacking 'invocation_source' -> counted cleanly under unknown_legacy
        legacy = {
            "schema_version": "1.0",
            "incident_id": "INC-20261008-1111",
            "timestamp": "2026-10-08T10:00:00Z",
            "updated_at": "2026-10-08T10:00:00Z",
            "project_id": "orders-api",
            "coding_agent": "claude-code",
            "trigger": "manual",
            "category": "verification_gap",
            "classification": "deficient_existing_harness",
            "severity": "medium",
            "resolution_status": "resolved",
            "facts": {
                "user_reported_symptom": "Legacy middleware bug",
                "expected_behavior": "200",
                "actual_behavior": "500",
                "affected_components": ["src/api.py"],
                "evidence_refs": ["curl 500"],
                "existing_relevant_harness": ["tests/"],
            },
            "analysis": {
                "root_cause_status": "unverified",
                "root_cause": {"statement": "", "verification_evidence": []},
                "hypotheses": [],
                "suspected_harness_gap": "inadequate_runtime_verification",
                "harness_engineering_concepts": [],
            },
            "links": {"related_incidents": [], "proposed_improvement_id": None},
            "validation_evidence": [],
            "redactions_applied": [],
        }
        self.store.incident_path("INC-20261008-1111").write_text(json.dumps(legacy, indent=2), encoding="utf-8")

        # 2d. Improvement #1: approved, implemented on 2026-10-10, observed_effective
        imp1 = self.store.save_improvement(
            new_improvement(
                project_id="orders-api",
                motivating_incidents=[inc1["incident_id"], inc2["incident_id"]],
                outcome_type="add_new_capability",
                intervention_type="checkpoint_or_handoff_workflow",
                original_problem="Constraints dropped during compaction",
                baseline_evidence=[inc1["incident_id"], inc2["incident_id"]],
                simpler_alternatives=["Repeat manually in chat"],
                intervention="Add HANDOFF.md checklist for invariants",
                expected_outcome="Zero post-compaction constraint drops",
                verification_procedure="Fresh session reads HANDOFF.md",
                rollback_criteria="Remove if unused",
                target_concerns=["context_management"],
                target_failure_modes=["compaction_loss"],
            )
        )

        def _make_effective(rec):
            rec["human_decision"] = {"decision": "approved", "decided_at": "2026-10-09T10:00:00Z", "rationale": "ok"}
            rec["implemented_at"] = "2026-10-10T10:00:00Z"
            rec["status"] = "observed_effective"
            rec["validation"]["regression_verified_at"] = "2026-10-10T11:00:00Z"
            rec["validation"]["regression_evidence"] = ["fresh session check passed"]
            rec["validation"]["actual_results"] = "Preserved invariants"
            rec["validation"]["real_world_observed_at"] = "2026-10-20T10:00:00Z"
            rec["validation"]["real_world_observations"] = ["Clean over 4 sessions"]

        self.store.update_improvement(imp1["improvement_id"], _make_effective)

        # 2e. Improvement #2: approved, implemented, later rolled back
        imp2 = self.store.save_improvement(
            new_improvement(
                project_id="orders-api",
                motivating_incidents=["INC-20261008-1111"],
                outcome_type="add_new_capability",
                intervention_type="regression_test",
                original_problem="Middleware smoke gap",
                baseline_evidence=["INC-20261008-1111"],
                simpler_alternatives=["Manual curl"],
                intervention="Heavy full Docker test",
                expected_outcome="Catch 500s",
                verification_procedure="Run docker test",
                rollback_criteria="Rollback if flaky",
            )
        )

        def _make_rolled_back(rec):
            rec["human_decision"] = {"decision": "approved", "decided_at": "2026-10-11T10:00:00Z", "rationale": "try"}
            rec["implemented_at"] = "2026-10-12T10:00:00Z"
            rec["status"] = "rolled_back"

        self.store.update_improvement(imp2["improvement_id"], _make_rolled_back)

        # 2f. Improvement #3: rejected by human
        imp3 = self.store.save_improvement(
            new_improvement(
                project_id="orders-api",
                motivating_incidents=[inc_iso["incident_id"]],
                outcome_type="add_new_capability",
                intervention_type="reusable_workflow",
                original_problem="Overkill workflow for 1-off bug",
                baseline_evidence=[inc_iso["incident_id"]],
                simpler_alternatives=["Fix defect only"],
                intervention="Add complex review workflow",
                expected_outcome="Less bugs",
                verification_procedure="Observe",
                rollback_criteria="Delete",
                estimated_cost="high",
            )
        )

        def _make_rejected(rec):
            rec["human_decision"] = {"decision": "rejected", "decided_at": "2026-10-13T10:00:00Z", "rationale": "bloat"}
            rec["status"] = "rejected"

        self.store.update_improvement(imp3["improvement_id"], _make_rejected)

        # 2g. ONE new recurrence of compaction_loss AFTER imp1 implemented_at (2026-10-10)
        inc_post = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="human_correction",
            category="context_loss",
            classification="deficient_existing_harness",
            user_reported_symptom="Compaction dropped new tax rule after HANDOFF added",
            expected_behavior="Keep tax rule",
            actual_behavior="Dropped tax rule",
            concerns=["context_management"],
            failure_modes=["compaction_loss"],
            suspected_harness_gap="compaction_or_context_rot",
            invocation_source="auto",
        )
        inc_post["timestamp"] = "2026-11-02T10:00:00Z"
        inc_post, _ = self.store.save_incident(inc_post, force_new=True, invocation_source="auto")

        report = build_metrics_report(self.store)
        repo_eff = report["repo_harness_effectiveness"]
        hil_eff = report["hil_self_effectiveness"]

        # Verify counts & monthly trend
        self.assertEqual(repo_eff["incident_counts"]["total"], 6)
        self.assertEqual(repo_eff["incident_counts"]["active"], 5)
        self.assertEqual(repo_eff["incident_counts"]["dismissed"], 1)
        self.assertEqual(repo_eff["monthly_active_incidents"], {"2026-10": 4, "2026-11": 1})

        # Effective rate = 1/2 = 0.5, Rollback rate = 1/2 = 0.5
        self.assertEqual(repo_eff["improvement_outcomes"]["observed_effective_rate"], 0.5)
        self.assertEqual(repo_eff["improvement_outcomes"]["rollback_rate"], 0.5)

        # Post-intervention recurrence for imp1: exactly 1 post-fix recurrence (inc_post)
        recur = repo_eff["post_intervention_recurrence"]
        self.assertEqual(len(recur), 1)
        self.assertEqual(recur[0]["improvement_id"], imp1["improvement_id"])
        self.assertEqual(recur[0]["post_fix_recurrence_count"], 1)
        self.assertEqual(recur[0]["post_fix_incident_ids"], [inc_post["incident_id"]])

        # HIL self-effectiveness checks
        # Noise: 1 dismissed / 6 total
        self.assertAlmostEqual(hil_eff["noise_rate_dismissed"], round(1 / 6, 3))
        # Invocation breakdown: 3 auto, 2 manual, 1 legacy_unknown -> auto share = 3/5 = 0.6
        inv_b = hil_eff["invocation_source_breakdown"]
        self.assertEqual(inv_b["auto"], 3)
        self.assertEqual(inv_b["manual"], 2)
        self.assertEqual(inv_b["unknown_legacy"], 1)
        self.assertEqual(inv_b["auto_capture_share"], 0.6)
        # Approval rate: 2 approved / 3 decided
        self.assertAlmostEqual(hil_eff["proposal_approval_rate"], round(2 / 3, 3))
        # No-harness-change share: 1 / (1 resolved + 1 no_change) = 0.5
        self.assertEqual(hil_eff["no_harness_change_share"], 0.5)
        # Anti-bloat warned improvements catches imp3
        self.assertIn(imp3["improvement_id"], hil_eff["anti_bloat_warned_improvements"])
        # Enough samples (>=5 active, >=2 implemented) -> zero sample-size warnings!
        self.assertEqual(report["evidence_sufficiency"]["sample_size_warnings"], [])

    # 3. CLI end-to-end: persists invocation_source on capture, runs hil metrics, zero L1 overhead regression
    def test_03_cli_persists_invocation_source_runs_metrics_and_preserves_l1_overhead(self) -> None:
        r_cap = _run_hil(
            [
                "capture",
                "--agent",
                "claude-code",
                "--trigger",
                "user_reported_runtime_bug",
                "--category",
                "verification_gap",
                "--symptom",
                "API 500 despite green unit tests",
                "--expected",
                "HTTP 200",
                "--actual",
                "HTTP 500",
                "--invocation-source",
                "auto",
                "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_cap.returncode, 0, r_cap.stderr)
        saved = json.loads(r_cap.stdout)["saved"]
        self.assertEqual(saved["invocation_source"], "auto")

        r_met_json = _run_hil(["metrics", "--json"], cwd=self.repo)
        self.assertEqual(r_met_json.returncode, 0, r_met_json.stderr)
        met = json.loads(r_met_json.stdout)
        self.assertEqual(met["hil_self_effectiveness"]["invocation_source_breakdown"]["auto"], 1)

        r_met_md = _run_hil(["metrics"], cwd=self.repo)
        self.assertEqual(r_met_md.returncode, 0, r_met_md.stderr)
        self.assertIn("Is This Repository's Harness Improving?", r_met_md.stdout)
        self.assertIn("Is `hil` Itself Helping or Creating Noise?", r_met_md.stdout)

        # Auto-eligible L1 overhead stays 392 B unchanged
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        self.assertEqual(ov["plugin_skills_progressive_disclosure"]["auto_eligible_level1_bytes"], 392)


if __name__ == "__main__":
    unittest.main(verbosity=2)

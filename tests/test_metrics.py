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

    # 4. Specific `custom:<slug>` failure modes prevent cross-convention false recurrences
    def test_04_specific_custom_failure_modes_prevent_cross_convention_contamination(self) -> None:
        inc_comments = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="human_correction",
            category="convention_violation",
            user_reported_symptom="Agent added unnecessary explanatory comments",
            expected_behavior="No explanatory comments in code",
            actual_behavior="Added 12 inline comments",
            concerns=["instruction_governance", "architecture_and_codebase_integrity"],
            failure_modes=["instruction_drift", "custom:no_extra_comments"],
        )
        inc_comments["timestamp"] = "2026-10-01T10:00:00Z"
        inc_comments, _ = self.store.save_incident(inc_comments)

        inc_class = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="human_correction",
            category="convention_violation",
            user_reported_symptom="Agent built service class without required BaseService pattern",
            expected_behavior="Inherit BaseService with explicit deps",
            actual_behavior="Plain class with global singleton",
            concerns=["instruction_governance", "architecture_and_codebase_integrity"],
            failure_modes=["instruction_drift", "custom:service_class_pattern"],
        )
        inc_class["timestamp"] = "2026-10-02T10:00:00Z"
        inc_class, _ = self.store.save_incident(inc_class, force_new=True)

        imp_comments = self.store.save_improvement(
            new_improvement(
                project_id="orders-api",
                motivating_incidents=[inc_comments["incident_id"]],
                outcome_type="add_new_capability",
                intervention_type="executable_architecture_constraint",
                original_problem="Unwanted inline comments added repeatedly",
                baseline_evidence=[inc_comments["incident_id"]],
                simpler_alternatives=["Add prose line in CLAUDE.md"],
                intervention="Add AST lint check rejecting non-TODO inline comments in diff",
                expected_outcome="Block unwanted comments automatically",
                verification_procedure="Run linter on sample file with inline comment",
                rollback_criteria="Disable if false positives exceed 2/week",
                target_failure_modes=["instruction_drift", "custom:no_extra_comments"],
            )
        )
        imp_class = self.store.save_improvement(
            new_improvement(
                project_id="orders-api",
                motivating_incidents=[inc_class["incident_id"]],
                outcome_type="improve_existing_capability",
                intervention_type="improve_documentation",
                original_problem="Service classes ignore BaseService pattern",
                baseline_evidence=[inc_class["incident_id"]],
                simpler_alternatives=["Correct manually in review"],
                intervention="Add BaseService example in .claude/rules/services.md",
                expected_outcome="New service classes follow BaseService pattern",
                verification_procedure="Create sample service class in fresh session",
                rollback_criteria="Upgrade to structural test if pattern recurs",
                target_failure_modes=["instruction_drift", "custom:service_class_pattern"],
            )
        )

        for imp_rec in (imp_comments, imp_class):
            def _impl(rec):
                rec["human_decision"] = {"decision": "approved", "decided_at": "2026-10-03T10:00:00Z", "rationale": "ok"}
                rec["implemented_at"] = "2026-10-04T10:00:00Z"
                rec["status"] = "implemented"

            self.store.update_improvement(imp_rec["improvement_id"], _impl)

        # Post-fix incident hits ONLY service_class_pattern (plus generic instruction_drift)
        inc_class_again = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="human_correction",
            category="convention_violation",
            user_reported_symptom="New billing service skipped BaseService again",
            expected_behavior="Inherit BaseService",
            actual_behavior="Standalone class",
            concerns=["instruction_governance"],
            failure_modes=["instruction_drift", "custom:service_class_pattern"],
        )
        inc_class_again["timestamp"] = "2026-10-15T10:00:00Z"
        inc_class_again, _ = self.store.save_incident(inc_class_again, force_new=True)

        report = build_metrics_report(self.store)
        by_imp = {
            r["improvement_id"]: r
            for r in report["repo_harness_effectiveness"]["post_intervention_recurrence"]
        }

        # Comment linter (mechanical) MUST have 0 recurrences (no cross-contamination from class pattern!)
        c_row = by_imp[imp_comments["improvement_id"]]
        self.assertEqual(c_row["matching_strategy"], "specific_custom_failure_mode")
        self.assertEqual(c_row["tracked_failure_modes"], ["custom:no_extra_comments"])
        self.assertEqual(c_row["enforcement_kind"], "mechanical")
        self.assertEqual(c_row["post_fix_recurrence_count"], 0)
        self.assertIsNone(c_row["escalation_hint"])

        # Soft class doc rule recurred -> count=1 AND triggers mechanical escalation hint!
        s_row = by_imp[imp_class["improvement_id"]]
        self.assertEqual(s_row["matching_strategy"], "specific_custom_failure_mode")
        self.assertEqual(s_row["tracked_failure_modes"], ["custom:service_class_pattern"])
        self.assertEqual(s_row["enforcement_kind"], "soft")
        self.assertEqual(s_row["post_fix_recurrence_count"], 1)
        self.assertEqual(s_row["post_fix_incident_ids"], [inc_class_again["incident_id"]])
        self.assertIn("upgrading to a mechanical check", s_row["escalation_hint"])

        md = format_metrics_markdown(report)
        self.assertIn("enforcement=`mechanical`", md)
        self.assertIn("enforcement=`soft`", md)
        self.assertIn("upgrading to a mechanical check", md)

    # 5. Read-only Git exposure distinguishes unexposed vs repo-wide vs component-touched
    def test_05_git_exposure_distinguishes_unexposed_vs_exposed_and_component_touches(self) -> None:
        def _git(args, env=None):
            return subprocess.run(
                ["git", *args],
                cwd=str(self.repo),
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )

        _git(["init"])
        _git(["config", "user.email", "test@example.com"])
        _git(["config", "user.name", "Test User"])
        (self.repo / "src").mkdir()
        (self.repo / "src" / "auth.py").write_text("def login(): return 200\n", encoding="utf-8")
        (self.repo / "src" / "other.py").write_text("x = 1\n", encoding="utf-8")
        _git(["add", "."])
        import os

        env_t0 = os.environ.copy()
        env_t0["GIT_AUTHOR_DATE"] = "2026-10-01T10:00:00Z"
        env_t0["GIT_COMMITTER_DATE"] = "2026-10-01T10:00:00Z"
        _git(["commit", "-m", "initial"], env=env_t0)

        inc = new_incident(
            project_id="orders-api",
            coding_agent="claude-code",
            trigger="user_reported_runtime_bug",
            category="verification_gap",
            user_reported_symptom="Auth endpoint crashed on missing header",
            expected_behavior="HTTP 200",
            actual_behavior="HTTP 500",
            affected_components=["src/auth.py"],
            failure_modes=["verification_blind_spot"],
        )
        inc["timestamp"] = "2026-10-02T10:00:00Z"
        inc, _ = self.store.save_incident(inc)

        imp = self.store.save_improvement(
            new_improvement(
                project_id="orders-api",
                motivating_incidents=[inc["incident_id"]],
                outcome_type="add_new_capability",
                intervention_type="regression_test",
                original_problem="Missing auth middleware smoke test",
                baseline_evidence=[inc["incident_id"]],
                simpler_alternatives=["Manual curl"],
                intervention="Add auth smoke test",
                expected_outcome="Catch 500s",
                verification_procedure="pytest tests/test_auth_smoke.py",
                rollback_criteria="Remove if flaky",
                target_failure_modes=["verification_blind_spot"],
            )
        )

        def _impl(rec):
            rec["human_decision"] = {"decision": "approved", "decided_at": "2026-10-05T09:00:00Z", "rationale": "ok"}
            rec["implemented_at"] = "2026-10-05T10:00:00Z"
            rec["status"] = "regression_verified"
            rec["validation"]["regression_verified_at"] = "2026-10-05T11:00:00Z"
            rec["validation"]["regression_evidence"] = ["pytest ok"]
            rec["validation"]["actual_results"] = "Passed"

        self.store.update_improvement(imp["improvement_id"], _impl)

        # Stage A: 0 commits after 2026-10-05 -> strictly 'unexposed'
        rep_a = build_metrics_report(self.store)
        exp_a = rep_a["repo_harness_effectiveness"]["post_intervention_recurrence"][0]["exposure"]
        self.assertTrue(exp_a["git_available"])
        self.assertEqual(exp_a["repo_commits_since_fix"], 0)
        self.assertEqual(exp_a["exposure_status"], "unexposed")

        # Stage B: Commit touching ONLY src/other.py after fix -> repo_wide_exposed_component_unexposed
        (self.repo / "src" / "other.py").write_text("x = 2\n", encoding="utf-8")
        _git(["add", "src/other.py"])
        env_t1 = os.environ.copy()
        env_t1["GIT_AUTHOR_DATE"] = "2026-10-08T10:00:00Z"
        env_t1["GIT_COMMITTER_DATE"] = "2026-10-08T10:00:00Z"
        _git(["commit", "-m", "touch unrelated"], env=env_t1)

        rep_b = build_metrics_report(self.store)
        exp_b = rep_b["repo_harness_effectiveness"]["post_intervention_recurrence"][0]["exposure"]
        self.assertEqual(exp_b["repo_commits_since_fix"], 1)
        self.assertEqual(exp_b["component_commits_since_fix"], 0)
        self.assertEqual(exp_b["exposure_status"], "repo_wide_exposed_component_unexposed")

        # Stage C: Commit touching src/auth.py after fix -> fully 'exposed'
        (self.repo / "src" / "auth.py").write_text("def login(): return 201\n", encoding="utf-8")
        _git(["add", "src/auth.py"])
        env_t2 = os.environ.copy()
        env_t2["GIT_AUTHOR_DATE"] = "2026-10-12T10:00:00Z"
        env_t2["GIT_COMMITTER_DATE"] = "2026-10-12T10:00:00Z"
        _git(["commit", "-m", "touch auth"], env=env_t2)

        rep_c = build_metrics_report(self.store)
        exp_c = rep_c["repo_harness_effectiveness"]["post_intervention_recurrence"][0]["exposure"]
        self.assertEqual(exp_c["repo_commits_since_fix"], 2)
        self.assertEqual(exp_c["component_commits_since_fix"], 1)
        self.assertEqual(exp_c["exposure_status"], "exposed")


if __name__ == "__main__":
    unittest.main(verbosity=2)

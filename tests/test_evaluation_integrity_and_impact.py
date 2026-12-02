"""Synthetic-fixture validation tests for Evaluation Integrity & Product Impact Reporting.

NOTE: All records created in this file are SYNTHETIC FIXTURES constructed solely to verify
metric formulas, epistemic guardrails, missing-data handling, period reconstruction,
sanitization, and claim-integrity rules. None of these fixtures represent real-world
production development history or demonstrated HIL effectiveness.
"""

from __future__ import annotations

import csv
import io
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

from harness_loop.audit import measure_overhead  # noqa: E402
from harness_loop.impact import (  # noqa: E402
    build_case_study,
    build_impact_report,
    compare_periods,
    format_case_study_markdown,
    format_impact_csv,
    format_impact_markdown,
    resolve_unique_stores,
)
from harness_loop.install import canonical_skills_root  # noqa: E402
from harness_loop.metrics import build_metrics_report  # noqa: E402
from harness_loop.models import (  # noqa: E402
    ValidationError,
    build_resource_evidence,
    new_improvement,
    new_incident,
    new_observer_feedback,
    new_task,
)
from harness_loop.store import ProjectStore  # noqa: E402


def _run_hil(args, cwd):
    return subprocess.run(
        [sys.executable, str(HIL_BIN), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


def _save_synthetic_task(store: ProjectStore, ts: str, **kwargs) -> dict:
    rec = new_task(project_id=store.get_project_id(), **kwargs)
    rec["timestamp"] = ts
    rec["completed_at"] = ts if rec["outcome"] != "unknown" else None
    return store.save_task(rec)


def _save_synthetic_incident(store: ProjectStore, ts: str, idx: int, **kwargs) -> dict:
    defaults = dict(
        project_id=store.get_project_id(),
        coding_agent="claude-code",
        trigger="human_correction",
        category="verification_gap",
        user_reported_symptom=f"Synthetic symptom #{idx} token_{idx}",
        expected_behavior=f"Expected behavior #{idx}",
        actual_behavior=f"Actual failure #{idx}",
        concerns=["verification_and_evaluation_integrity"],
        failure_modes=["verification_blind_spot"],
        invocation_source="auto",
    )
    defaults.update(kwargs)
    rec = new_incident(**defaults)
    rec["timestamp"] = ts
    rec["updated_at"] = ts
    rec["status_history"] = [{"timestamp": ts, "status": rec["resolution_status"]}]
    saved, _ = store.save_incident(
        rec,
        force_new=True,
        invocation_source=defaults["invocation_source"],
    )
    return saved


class TestEvaluationIntegrityScenarios(unittest.TestCase):
    """Covers all 12 Evaluation Integrity scenarios (Part 1 §16) & Product Impact validations (Part 2 §14)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "synthetic-app"
        self.repo.mkdir()
        self.store = ProjectStore(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # Scenario 1: More absolute incidents (10 -> 15), fewer incidents per comparable task (20 -> 100 tasks: 0.50 -> 0.15)
    def test_scenario_01_more_incidents_but_fewer_per_comparable_task(self) -> None:
        for i in range(10):
            _save_synthetic_incident(self.store, f"2026-10-{1 + (i % 20):02d}T10:00:00Z", i)
        for i in range(20):
            _save_synthetic_task(
                self.store,
                f"2026-10-{1 + (i % 20):02d}T12:00:00Z",
                summary=f"Period A feature task {i}",
                outcome="completed_cleanly" if i < 12 else "completed_with_rework",
                coding_agent="claude-code",
                task_category="feature",
                model="claude-sonnet-4-6",
                first_pass_success=(i < 12),
                human_corrections=0 if i < 12 else 2,
            )

        for i in range(15):
            _save_synthetic_incident(self.store, f"2026-11-{1 + (i % 25):02d}T10:00:00Z", 100 + i)
        for i in range(100):
            _save_synthetic_task(
                self.store,
                f"2026-11-{1 + (i % 25):02d}T12:00:00Z",
                summary=f"Period B feature task {i}",
                outcome="completed_cleanly" if i < 85 else "completed_with_rework",
                coding_agent="claude-code",
                task_category="feature",
                model="claude-sonnet-4-6",
                first_pass_success=(i < 85),
                human_corrections=0 if i < 85 else 1,
            )

        comp = compare_periods(
            self.store,
            period_a_since="2026-10-01",
            period_a_until="2026-10-31",
            period_b_since="2026-11-01",
            period_b_until="2026-11-30",
        )
        self.assertEqual(comp["period_a"]["active_incidents"], 10)
        self.assertEqual(comp["period_a"]["logged_tasks"], 20)
        self.assertEqual(comp["period_a"]["incidents_per_task"], 0.5)
        self.assertEqual(comp["period_b"]["active_incidents"], 15)
        self.assertEqual(comp["period_b"]["logged_tasks"], 100)
        self.assertEqual(comp["period_b"]["incidents_per_task"], 0.15)
        self.assertEqual(comp["comparability_status"], "comparable_with_caveats")
        self.assertFalse(comp["causal_attribution_allowed"])
        self.assertTrue(
            any("Denominator effect detected" in n for n in comp["interpretation_notes"])
        )

    # Scenario 2: Better observation recall resulting in more recorded incidents
    def test_scenario_02_better_observation_recall_explains_more_incidents(self) -> None:
        for i in range(5):
            _save_synthetic_task(
                self.store, f"2026-10-{1+i:02d}T10:00:00Z",
                summary=f"Oct task {i}", outcome="completed_cleanly", task_category="bugfix", model="claude-sonnet-4-6",
            )
            _save_synthetic_task(
                self.store, f"2026-11-{1+i:02d}T10:00:00Z",
                summary=f"Nov task {i}", outcome="completed_cleanly", task_category="bugfix", model="claude-sonnet-4-6",
            )
        for i in range(2):
            _save_synthetic_incident(self.store, f"2026-10-0{i+1}T11:00:00Z", i)
        for i in range(5):
            _save_synthetic_incident(self.store, f"2026-11-0{i+1}T11:00:00Z", 10 + i)

        fb_a = new_observer_feedback(
            project_id=self.store.get_project_id(),
            feedback_type="session_spot_check",
            summary="Oct spot check: low recall",
            caught_count=2,
            missed_count=3,
            noisy_count=0,
        )
        fb_a["timestamp"] = "2026-10-20T10:00:00Z"
        self.store.save_observer_feedback(fb_a)

        fb_b = new_observer_feedback(
            project_id=self.store.get_project_id(),
            feedback_type="session_spot_check",
            summary="Nov spot check: improved recall",
            caught_count=9,
            missed_count=1,
            noisy_count=0,
        )
        fb_b["timestamp"] = "2026-11-20T10:00:00Z"
        self.store.save_observer_feedback(fb_b)

        comp = compare_periods(
            self.store,
            period_a_since="2026-10-01",
            period_a_until="2026-10-31",
            period_b_since="2026-11-01",
            period_b_until="2026-11-30",
        )
        self.assertEqual(comp["period_a"]["reviewed_spot_check_recall"], 0.4)
        self.assertEqual(comp["period_b"]["reviewed_spot_check_recall"], 0.9)
        self.assertTrue(
            any("Observability gain confound" in n for n in comp["interpretation_notes"])
        )

    # Scenario 3: Fewer recorded incidents caused by observer degradation
    def test_scenario_03_fewer_incidents_caused_by_observer_degradation(self) -> None:
        for i in range(5):
            _save_synthetic_task(
                self.store, f"2026-10-{1+i:02d}T10:00:00Z",
                summary=f"Oct task {i}", outcome="completed_cleanly", task_category="bugfix", model="claude-sonnet-4-6",
            )
            _save_synthetic_task(
                self.store, f"2026-11-{1+i:02d}T10:00:00Z",
                summary=f"Nov task {i}", outcome="completed_cleanly", task_category="bugfix", model="claude-sonnet-4-6",
            )
        for i in range(5):
            _save_synthetic_incident(self.store, f"2026-10-0{i+1}T11:00:00Z", i)
        _save_synthetic_incident(self.store, "2026-11-02T11:00:00Z", 20)

        fb_a = new_observer_feedback(
            project_id=self.store.get_project_id(),
            feedback_type="session_spot_check",
            summary="Oct healthy observer",
            caught_count=8,
            missed_count=2,
            noisy_count=0,
        )
        fb_a["timestamp"] = "2026-10-15T10:00:00Z"
        self.store.save_observer_feedback(fb_a)

        fb_b = new_observer_feedback(
            project_id=self.store.get_project_id(),
            feedback_type="session_spot_check",
            summary="Nov degraded observer missed most failures",
            caught_count=1,
            missed_count=4,
            noisy_count=0,
        )
        fb_b["timestamp"] = "2026-11-15T10:00:00Z"
        self.store.save_observer_feedback(fb_b)

        comp = compare_periods(
            self.store,
            period_a_since="2026-10-01",
            period_a_until="2026-10-31",
            period_b_since="2026-11-01",
            period_b_until="2026-11-30",
        )
        self.assertTrue(
            any("Observer degradation warning" in n for n in comp["interpretation_notes"])
        )
        rep_nov = build_metrics_report(self.store, since="2026-11-01", until="2026-11-30")
        self.assertTrue(
            any(
                "observer degradation" in w.lower()
                for w in rep_nov["hil_self_effectiveness"]["observer_quality"]["observer_health_warnings"]
            )
        )

    # Scenario 4 & 11: Missing task/usage info + abandoned task NOT excluded from success denominator
    def test_scenario_04_and_11_missing_data_and_abandoned_task_in_denominator(self) -> None:
        # 3 clean, 1 abandoned, 1 unknown outcome (missing usage & human_corrections)
        for i in range(3):
            res_ev = (
                build_resource_evidence(
                    measured_total_tokens=12000,
                    measured_source="claude /cost",
                    observed_quota_consumption="3% 5h window",
                )
                if i == 0
                else None
            )
            _save_synthetic_task(
                self.store,
                f"2026-10-0{i+1}T10:00:00Z",
                summary=f"Clean task {i}",
                outcome="completed_cleanly",
                first_pass_success=True,
                human_corrections=0 if i < 2 else None,
                resource_evidence=res_ev,
            )

        # Epistemic guard: abandoned task CANNOT claim first_pass_success=True
        with self.assertRaises(ValidationError):
            new_task(
                project_id=self.store.get_project_id(),
                summary="Invalid abandoned first-pass",
                outcome="abandoned",
                first_pass_success=True,
            )

        _save_synthetic_task(
            self.store,
            "2026-10-04T10:00:00Z",
            summary="Abandoned spike due to rabbit hole",
            outcome="abandoned",
            first_pass_success=False,
            human_corrections=3,
        )
        _save_synthetic_task(
            self.store,
            "2026-10-05T10:00:00Z",
            summary="Interrupted session with unknown final status",
            outcome="unknown",
            first_pass_success=None,
            human_corrections=None,
        )

        rep = build_metrics_report(self.store)
        eng = rep["engineering_outcomes"]
        self.assertEqual(eng["total_logged"], 5)
        self.assertEqual(eng["known_outcome_count"], 4)
        self.assertEqual(eng["unknown_outcome_count"], 1)
        self.assertEqual(eng["abandoned_included_in_denominator"], 1)
        # 3 succeeded / 4 known (including abandoned!) = 0.75 (NOT 3/3 = 1.0!)
        self.assertEqual(eng["task_success_rate"], 0.75)
        self.assertEqual(eng["first_pass_success_rate"], 0.75)
        self.assertEqual(eng["first_pass_unknown_count"], 1)
        self.assertEqual(eng["human_corrections_sample_size"], 3)
        self.assertEqual(eng["human_corrections_missing_count"], 2)
        self.assertEqual(eng["usage_coverage"]["measured_token_tasks"], 1)
        self.assertEqual(eng["usage_coverage"]["quota_observation_tasks"], 1)
        self.assertEqual(eng["usage_coverage"]["missing_usage_tasks"], 4)
        self.assertEqual(eng["usage_coverage"]["measured_tokens_per_successful_task_avg"], 12000.0)

    # Scenario 5, 6, 7, 12: Insufficient real-world evidence, correctness+cost tradeoff,
    # approved-then-ineffective / post-validation regression, and overhead-exceeds-benefit removal
    def test_scenarios_05_06_07_12_intervention_verdicts_cost_tradeoffs_and_funnel_integrity(self) -> None:
        inc1 = _save_synthetic_incident(
            self.store, "2026-10-01T10:00:00Z", 1, failure_modes=["custom:rule_a"]
        )
        inc2 = _save_synthetic_incident(
            self.store, "2026-10-02T10:00:00Z", 2, failure_modes=["custom:rule_b"]
        )
        inc3 = _save_synthetic_incident(
            self.store, "2026-10-03T10:00:00Z", 3, failure_modes=["custom:rule_c"]
        )

        # IMP-1 (Scenario 5): regression_verified, observed with verdict=insufficient_evidence -> stays regression_verified!
        r_p1 = _run_hil(
            [
                "improve", "propose", "--incidents", inc1["incident_id"],
                "--outcome", "add_new_capability", "--intervention-type", "regression_test",
                "--problem", "Rule A gap", "--baseline", inc1["incident_id"],
                "--simpler-alt", "Manual check", "--intervention", "Add unit check A",
                "--expected-outcome", "Zero Rule A bugs", "--success-criteria", "0 recurrences over 10 tasks",
                "--verify", "pytest", "--rollback", "Delete test",
                "--failure-mode", "custom:rule_a", "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_p1.returncode, 0, r_p1.stderr)
        imp1_id = json.loads(r_p1.stdout)["saved"]["improvement_id"]
        _run_hil(["improve", "decide", imp1_id, "--decision", "approved", "--rationale", "ok"], cwd=self.repo)
        _run_hil(["improve", "mark-implemented", imp1_id], cwd=self.repo)
        _run_hil(
            ["improve", "verify-regression", imp1_id, "--evidence", "pytest pass", "--results", "Caught bug"],
            cwd=self.repo,
        )
        r_obs1 = _run_hil(
            [
                "improve", "observe", imp1_id,
                "--observation", "Only 1 session so far; too early to tell",
                "--verdict", "insufficient_evidence", "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_obs1.returncode, 0, r_obs1.stderr)
        imp1_after = json.loads(r_obs1.stdout)
        self.assertEqual(imp1_after["status"], "regression_verified")
        self.assertEqual(imp1_after["validation"]["effectiveness_verdict"], "insufficient_evidence")

        # IMP-2 (Scenario 6 & 7): approved, effective WITH increased resource cost, then suffers post-validation recurrence!
        r_p2 = _run_hil(
            [
                "improve", "propose", "--incidents", inc2["incident_id"],
                "--outcome", "add_new_capability", "--intervention-type", "targeted_verification_workflow",
                "--problem", "Rule B gap", "--baseline", inc2["incident_id"],
                "--simpler-alt", "Manual check", "--intervention", "Heavy integration check B",
                "--expected-outcome", "Zero Rule B bugs", "--verify", "run_it.sh", "--rollback", "Remove check",
                "--failure-mode", "custom:rule_b", "--json",
            ],
            cwd=self.repo,
        )
        imp2_id = json.loads(r_p2.stdout)["saved"]["improvement_id"]
        _run_hil(["improve", "decide", imp2_id, "--decision", "approved", "--rationale", "try"], cwd=self.repo)
        _run_hil(["improve", "mark-implemented", imp2_id], cwd=self.repo)
        _run_hil(
            ["improve", "verify-regression", imp2_id, "--evidence", "run_it pass", "--results", "Passed"],
            cwd=self.repo,
        )
        r_obs2 = _run_hil(
            [
                "improve", "observe", imp2_id,
                "--observation", "Prevented bug in 3 runs but added +45s and +8k tokens per run",
                "--verdict", "effective", "--cost-impact", "increased",
                "--cost-note", "+45s per test run", "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_obs2.returncode, 0, r_obs2.stderr)
        imp2_rec = json.loads(r_obs2.stdout)
        self.assertEqual(imp2_rec["status"], "observed_effective")
        self.assertEqual(imp2_rec["validation"]["observed_cost_impact"], "increased")

        # Simulate a post-validation recurrence of custom:rule_b in the future
        _save_synthetic_incident(
            self.store, "2099-01-01T10:00:00Z", 99, failure_modes=["custom:rule_b"]
        )

        # IMP-3 (Scenario 7 & 12): approved, regression-verified, then proved ineffective with increased overhead -> removed!
        r_p3 = _run_hil(
            [
                "improve", "propose", "--incidents", inc3["incident_id"],
                "--outcome", "add_new_capability", "--intervention-type", "improve_documentation",
                "--problem", "Rule C gap", "--baseline", inc3["incident_id"],
                "--simpler-alt", "Nothing", "--intervention", "Verbose 200-line prompt rule",
                "--expected-outcome", "Zero Rule C bugs", "--verify", "Manual review", "--rollback", "Delete rule",
                "--failure-mode", "custom:rule_c", "--json",
            ],
            cwd=self.repo,
        )
        imp3_id = json.loads(r_p3.stdout)["saved"]["improvement_id"]
        _run_hil(["improve", "decide", imp3_id, "--decision", "approved", "--rationale", "test"], cwd=self.repo)
        _run_hil(["improve", "mark-implemented", imp3_id], cwd=self.repo)
        _run_hil(
            ["improve", "verify-regression", imp3_id, "--evidence", "checklist ok", "--results", "Read rule"],
            cwd=self.repo,
        )
        r_obs3 = _run_hil(
            [
                "improve", "observe", imp3_id,
                "--observation", "Ignored by agent and bloated context by 3KB",
                "--verdict", "ineffective", "--cost-impact", "increased",
                "--cost-note", "+3KB always-loaded prose", "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_obs3.returncode, 0, r_obs3.stderr)
        self.assertEqual(json.loads(r_obs3.stdout)["status"], "ineffective")

        rep = build_metrics_report(self.store)
        imp_o = rep["repo_harness_effectiveness"]["improvement_outcomes"]
        # ALL 3 passed regression verification (funnel preserves regression_verified even when IMP-3 is ineffective!)
        self.assertEqual(imp_o["regression_verified"], 3)
        self.assertEqual(imp_o["observed_effective"], 1)
        self.assertEqual(imp_o["ineffective"], 1)
        # IMP-3 flagged for removal because overhead increased + ineffective; IMP-2 flagged because cost increased + recurred
        self.assertIn(imp3_id, imp_o["overhead_removal_candidates"])
        self.assertIn(imp2_id, imp_o["overhead_removal_candidates"])

        by_imp = {
            r["improvement_id"]: r
            for r in rep["repo_harness_effectiveness"]["post_intervention_recurrence"]
        }
        self.assertTrue(by_imp[imp2_id]["regressed_after_validation"])
        self.assertIsNotNone(by_imp[imp3_id]["cost_tradeoff_warning"])

        # Now remove IMP-3 and verify rollback/removal preserves regression_verified funnel count + case study honesty
        r_rem = _run_hil(
            [
                "improve", "observe", imp3_id,
                "--observation", "Removed bloated rule because overhead exceeded zero benefit",
                "--verdict", "removed", "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_rem.returncode, 0, r_rem.stderr)
        self.assertEqual(json.loads(r_rem.stdout)["status"], "removed")
        self.assertIsNotNone(json.loads(r_rem.stdout)["removed_at"])

        rep_after = build_metrics_report(self.store)
        self.assertEqual(rep_after["repo_harness_effectiveness"]["improvement_outcomes"]["regression_verified"], 3)
        self.assertEqual(rep_after["repo_harness_effectiveness"]["improvement_outcomes"]["removed"], 1)

        cs = build_case_study(self.store, imp3_id, sanitize=True)
        self.assertEqual(cs["outcome_classification"], "unsuccessful_or_reverted")
        cs_md = format_case_study_markdown(cs)
        self.assertIn("unsuccessful_or_reverted", cs_md)
        self.assertIn("Overhead", cs_md.replace("overhead", "Overhead"))

    # Scenario 8 & 9: Different models / disjoint task categories -> incomparable; small sample -> insufficient_sample
    def test_scenarios_08_and_09_incomparable_confounders_and_small_sample_guards(self) -> None:
        # First test small sample (<5 tasks) -> insufficient_sample & insufficient_evidence claim
        for i in range(2):
            _save_synthetic_task(
                self.store, f"2026-10-0{i+1}T10:00:00Z",
                summary=f"Small A {i}", outcome="completed_cleanly", task_category="docs", model="gpt-4o",
            )
            _save_synthetic_task(
                self.store, f"2026-11-0{i+1}T10:00:00Z",
                summary=f"Small B {i}", outcome="completed_cleanly", task_category="refactor", model="claude-opus-4-6",
            )
        comp_small = compare_periods(
            self.store,
            period_a_since="2026-10-01", period_a_until="2026-10-31",
            period_b_since="2026-11-01", period_b_until="2026-11-30",
        )
        self.assertEqual(comp_small["comparability_status"], "insufficient_sample")

        imp_small = build_impact_report([self.store], since="2026-10-01", until="2026-10-31")
        task_claims = [c for c in imp_small["evidence_backed_claims"] if c["metric_name"] == "observed_task_outcomes"]
        self.assertEqual(len(task_claims), 1)
        self.assertEqual(task_claims[0]["evidence_quality"], "insufficient_evidence")

        # Add more tasks so both periods have >=5 tasks, but completely different models & categories -> incomparable!
        for i in range(4):
            _save_synthetic_task(
                self.store, f"2026-10-1{i}T10:00:00Z",
                summary=f"Docs A {i}", outcome="completed_cleanly", task_category="docs", model="gpt-4o",
            )
            _save_synthetic_task(
                self.store, f"2026-11-1{i}T10:00:00Z",
                summary=f"Refactor B {i}", outcome="completed_with_rework", task_category="refactor", model="claude-opus-4-6",
            )
        comp_conf = compare_periods(
            self.store,
            period_a_since="2026-10-01", period_a_until="2026-10-31",
            period_b_since="2026-11-01", period_b_until="2026-11-30",
        )
        self.assertEqual(comp_conf["comparability_status"], "incomparable_confounders_detected")
        self.assertTrue(any("Model shift" in c for c in comp_conf["confounding_variables"]))
        self.assertTrue(any("Disjoint task categories" in c for c in comp_conf["confounding_variables"]))

    # Scenario 10: Zero incidents with incomplete observation coverage (and observe_mode downgrade history)
    def test_scenario_10_zero_incidents_with_incomplete_coverage_and_mode_history(self) -> None:
        self.store.set_observe_mode("manual")
        self.store.set_observe_mode("off")
        rep = build_metrics_report(self.store)
        obs_q = rep["hil_self_effectiveness"]["observer_quality"]
        self.assertEqual(rep["repo_harness_effectiveness"]["incident_counts"]["total"], 0)
        self.assertEqual(len(obs_q["observe_mode_transitions"]), 2)
        self.assertTrue(
            any("do not interpret 0 incidents as proof of zero failures" in w for w in obs_q["observer_health_warnings"])
        )
        self.assertTrue(
            any("Observe mode was downgraded" in w for w in obs_q["observer_health_warnings"])
        )

    # Part 2 §14: Historical period reconstruction, multi-repo worktree dedup, export sanitization & non-causal claims
    def test_part2_historical_periods_worktree_dedup_sanitization_and_exports(self) -> None:
        # Setup Repo 1 with git + linked worktree, plus separate Repo 2
        repo1 = Path(self._tmp.name) / "secret-fintech-core"
        repo1.mkdir()
        subprocess.run(["git", "init"], cwd=str(repo1), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=str(repo1), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=str(repo1), capture_output=True, check=True)
        (repo1 / "app.py").write_text("x = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=str(repo1), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=str(repo1), capture_output=True, check=True)

        wt1 = Path(self._tmp.name) / "secret-fintech-wt"
        subprocess.run(["git", "worktree", "add", "-b", "feat-1", str(wt1)], cwd=str(repo1), capture_output=True, check=True)

        repo2 = Path(self._tmp.name) / "internal-billing-svc"
        repo2.mkdir()

        store1 = ProjectStore(repo1)
        store2 = ProjectStore(repo2)

        # Synthetic incident in Oct with local path + fake secret (redacted on export)
        inc_oct = _save_synthetic_incident(
            store1,
            "2026-10-05T10:00:00Z",
            1,
            user_reported_symptom="Failed loading /Users/alice/secret-fintech-core/config.py",
            evidence_refs=["/Users/alice/secret-fintech-core/tests/test_app.py:42"],
        )
        # Improvement proposed in Oct, verified & rolled back in Nov (tests period vs cumulative distinction!)
        imp = new_improvement(
            project_id=store1.get_project_id(),
            motivating_incidents=[inc_oct["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="regression_test",
            original_problem="Missing config check in /Users/alice/secret-fintech-core",
            baseline_evidence=[inc_oct["incident_id"]],
            simpler_alternatives=["Manual check"],
            intervention="Add config check",
            expected_outcome="Catch bad config",
            verification_procedure="pytest",
            rollback_criteria="Revert if noisy",
        )
        imp["created_at"] = "2026-10-10T10:00:00Z"
        imp["status_history"] = [{"timestamp": "2026-10-10T10:00:00Z", "status": "proposed"}]
        store1.save_improvement(imp)

        def _advance(rec):
            rec["human_decision"] = {"decision": "approved", "decided_at": "2026-10-12T10:00:00Z", "rationale": "ok"}
            rec["implemented_at"] = "2026-11-02T10:00:00Z"
            rec["validation"]["regression_verified_at"] = "2026-11-03T10:00:00Z"
            rec["validation"]["regression_evidence"] = ["pytest ok"]
            rec["validation"]["actual_results"] = "passed"
            rec["rolled_back_at"] = "2026-11-15T10:00:00Z"
            rec["status"] = "rolled_back"
            rec["status_history"] = [
                {"timestamp": "2026-10-10T10:00:00Z", "status": "proposed"},
                {"timestamp": "2026-10-12T10:00:00Z", "status": "approved"},
                {"timestamp": "2026-11-02T10:00:00Z", "status": "implemented"},
                {"timestamp": "2026-11-03T10:00:00Z", "status": "regression_verified"},
                {"timestamp": "2026-11-15T10:00:00Z", "status": "rolled_back"},
            ]

        store1.update_improvement(imp["improvement_id"], _advance)

        # Repo 2 has 5 clean tasks in Nov
        for i in range(5):
            _save_synthetic_task(
                store2, f"2026-11-0{i+1}T10:00:00Z",
                summary=f"Billing task {i}", outcome="completed_cleanly", first_pass_success=True,
                coding_agent="codex", model="gpt-5",
            )

        # Pass repo1 + its linked worktree wt1 + repo2 -> MUST deduplicate to 2 participating repos!
        stores = resolve_unique_stores([repo1, wt1, repo2])
        self.assertEqual(len(stores), 2)

        # Oct-only report: proposed=1, approved=1, implemented=0 (implemented happened in Nov!)
        rep_oct = build_impact_report(stores, since="2026-10-01", until="2026-10-31")
        self.assertEqual(rep_oct["adoption_and_usage"]["participating_repositories_count"], 2)
        fn_oct = rep_oct["improvement_funnel_and_evolution"]
        self.assertEqual(fn_oct["created_in_period"]["proposed_count"], 1)
        self.assertEqual(fn_oct["reached_milestone_in_period"]["approved"]["count"], 1)
        self.assertEqual(fn_oct["reached_milestone_in_period"]["implemented"]["count"], 0)
        self.assertEqual(fn_oct["cumulative_as_of_period_end"]["implemented"], 0)

        # Nov-only sanitized report with repo-name redaction: proposed_in_period=0, implemented_in_period=1, rolled_back=1
        rep_nov = build_impact_report(
            stores, since="2026-11-01", until="2026-11-30", sanitize=True, redact_repo_names=True
        )
        fn_nov = rep_nov["improvement_funnel_and_evolution"]
        self.assertEqual(fn_nov["created_in_period"]["proposed_count"], 0)
        self.assertEqual(fn_nov["reached_milestone_in_period"]["implemented"]["count"], 1)
        self.assertEqual(fn_nov["reached_milestone_in_period"]["regression_verified"]["count"], 1)
        self.assertEqual(fn_nov["reached_milestone_in_period"]["rolled_back"]["count"], 1)
        self.assertEqual(fn_nov["cumulative_as_of_period_end"]["ineffective_removed_or_rolled_back"], 1)

        # Verify sanitization removed absolute paths and private repo names
        dumped = json.dumps(rep_nov)
        self.assertNotIn("/Users/alice", dumped)
        self.assertNotIn("secret-fintech-core", dumped)
        self.assertNotIn("internal-billing-svc", dumped)

        # Verify no unsupported causal wording in any claim
        for claim in rep_nov["evidence_backed_claims"]:
            self.assertFalse(claim["causal_claim_allowed"])
            self.assertNotIn("caused", claim["claim_text"].lower())
            self.assertNotIn("hours saved", claim["claim_text"].lower())

        # Verify Markdown & CSV export formatting
        md = format_impact_markdown(rep_nov)
        self.assertIn("HIL Product Impact Report", md)
        csv_text = format_impact_csv(rep_nov)
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        by_name = {r["metric_name"]: r for r in rows}
        self.assertEqual(by_name["participating_repositories"]["value"], "2")
        self.assertEqual(by_name["improvements_regression_verified_cumulative"]["value"], "1")
        self.assertEqual(by_name["improvements_ineffective_removed_or_rolled_back_cumulative"]["value"], "1")

        # Verify CLI refuses unsanitized --out export by default, succeeds with --sanitize
        out_file = Path(self._tmp.name) / "impact.md"
        r_block = _run_hil(["impact", "--out", str(out_file)], cwd=repo1)
        self.assertEqual(r_block.returncode, 2)
        r_ok = _run_hil(
            ["impact", "--repos", str(repo1), str(wt1), str(repo2), "--sanitize", "--redact-repo-names", "--out", str(out_file)],
            cwd=repo1,
        )
        self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
        self.assertTrue(out_file.is_file())
        self.assertNotIn("secret-fintech-core", out_file.read_text(encoding="utf-8"))

        # Verify zero L1 auto-eligible context overhead regression (stays 392 B!)
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        self.assertEqual(ov["plugin_skills_progressive_disclosure"]["auto_eligible_level1_bytes"], 392)


if __name__ == "__main__":
    unittest.main(verbosity=2)

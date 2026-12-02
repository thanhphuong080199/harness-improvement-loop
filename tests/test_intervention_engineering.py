"""Deterministic contract & synthetic-fixture validation tests for Intervention Engineering,
Historical Learning, Progressive Recall, and Level D Experience Utilization.

NOTE: All records created in this file are SYNTHETIC FIXTURES constructed solely to verify
schemas, deterministic guards, progressive recall, freshness detection, and metrics/impact
compatibility. They do NOT represent live LLM behavioral compliance or proven real-world
compounding capability.
"""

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

from harness_loop.audit import (  # noqa: E402
    build_historical_recall,
    build_pre_audit_report,
    evaluate_proposal_proportion,
    format_historical_recall_markdown,
    format_pre_audit_markdown,
    measure_overhead,
)
from harness_loop.impact import build_impact_report  # noqa: E402
from harness_loop.install import canonical_skills_root  # noqa: E402
from harness_loop.metrics import build_metrics_report, classify_enforcement_kind  # noqa: E402
from harness_loop.models import (  # noqa: E402
    ValidationError,
    new_improvement,
    new_incident,
    new_task,
    validate_improvement,
)
from harness_loop.store import ProjectStore  # noqa: E402
from harness_loop.taxonomy import (  # noqa: E402
    INTERVENTION_FAMILIES,
    INTERVENTION_MECHANISMS,
    format_taxonomy_markdown,
    get_taxonomy_snapshot,
)


def _run_hil(args, cwd):
    return subprocess.run(
        [sys.executable, str(HIL_BIN), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


class TestInterventionEngineering(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "demo-service"
        self.repo.mkdir()
        self.store = ProjectStore(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _add_incident(self, idx: int, **kwargs) -> dict:
        defaults = dict(
            project_id="demo-service",
            coding_agent="claude-code",
            trigger="human_correction",
            category="architectural_correction",
            classification="deficient_existing_harness",
            severity="medium",
            user_reported_symptom=f"Synthetic symptom #{idx} unique_{idx}",
            expected_behavior=f"Expected #{idx}",
            actual_behavior=f"Actual #{idx}",
            affected_components=["src/domain/orders.py"],
            concerns=["architecture_and_codebase_integrity"],
            failure_modes=["architectural_or_convention_erosion"],
            invocation_source="manual",
        )
        defaults.update(kwargs)
        rec = new_incident(**defaults)
        saved, _ = self.store.save_incident(rec, force_new=True, invocation_source="manual")
        return saved

    # 1. Extensible intervention taxonomy & progressive lookup (zero startup cost)
    def test_01_extensible_intervention_taxonomy_and_progressive_lookup(self) -> None:
        self.assertEqual(len(INTERVENTION_FAMILIES), 13)
        self.assertGreaterEqual(len(INTERVENTION_MECHANISMS), 18)

        snap = get_taxonomy_snapshot(section="interventions", family_filter="verification_and_feedback")
        self.assertEqual(snap["family_filter"], "verification_and_feedback")
        self.assertEqual(len(snap["intervention_families"]), 1)
        mech_ids = {m["id"] for m in snap["intervention_mechanisms"]}
        self.assertIn("regression_test", mech_ids)
        self.assertIn("independent_verification_gate", mech_ids)

        md = format_taxonomy_markdown(section="interventions", family_filter="context_engineering")
        self.assertIn("Backfire risk", md)
        self.assertIn("ETH Zurich", md)

        # CLI progressive lookup
        res = _run_hil(["taxonomy", "--interventions", "--family", "capability_lifecycle", "--json"], self.repo)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["family_filter"], "capability_lifecycle")

        # Extensible custom:<slug> intervention type accepted; malformed rejected
        inc = self._add_incident(1)
        custom_imp = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc["incident_id"]],
            outcome_type="experiment_first",
            intervention_type="custom:schema_diff_preview",
            original_problem="Migration diffs are hard to review",
            baseline_evidence=["INC-1"],
            simpler_alternatives=["Manual review checklist"],
            intervention="Add custom migration diff preview script",
            expected_outcome="Catch destructive column drops",
            verification_procedure="Run preview on fixture migration",
            rollback_criteria="Remove if unused over 10 migrations",
        )
        validate_improvement(custom_imp)

        with self.assertRaises(ValidationError):
            new_improvement(
                project_id="demo-service",
                motivating_incidents=[inc["incident_id"]],
                outcome_type="experiment_first",
                intervention_type="NOT A VALID TYPE!",
                original_problem="Bad type",
                baseline_evidence=["INC-1"],
                intervention="x",
                expected_outcome="y",
                verification_procedure="z",
                rollback_criteria="r",
            )

    # 2. Scenarios 1, 5, 8, 9, 15: existing discovery, security containment without recurrence,
    # isolated low-impact no-op, software architecture & runtime diagnostic types
    def test_02_scenarios_1_5_8_9_15_failure_nature_and_mechanism_diversity(self) -> None:
        # Scenario 8: single isolated low-impact ordinary defect -> no_harness_change_likely_sufficient
        self._add_incident(
            1,
            category="runtime_bug",
            classification="ordinary_software_defect",
            severity="low",
            concerns=["unclassified"],
            failure_modes=["unclassified"],
        )
        rep1 = build_pre_audit_report(self.store)
        self.assertEqual(rep1["default_recommendation"], "no_harness_change_likely_sufficient")

        # Scenario 9: single critical security incident -> audit_candidates_present WITHOUT waiting for recurrence
        sec_inc = self._add_incident(
            2,
            category="other",
            classification="missing_harness_capability",
            severity="critical",
            concerns=["security_and_permission_boundaries"],
            failure_modes=["permission_or_security_boundary_violation"],
            user_reported_symptom="Agent attempted to read production .env secrets",
        )
        rep2 = build_pre_audit_report(self.store)
        self.assertEqual(rep2["default_recommendation"], "audit_candidates_present")
        self.assertIn(sec_inc["incident_id"], rep2["high_impact_open_incidents"])

        # Scenarios 5 & 15: runtime diagnostic & software architecture interventions classify mechanically
        self.assertEqual(classify_enforcement_kind("software_architecture_improvement"), "mechanical")
        self.assertEqual(classify_enforcement_kind("runtime_diagnostic_or_inspection_tool"), "mechanical")

        arch_imp = new_improvement(
            project_id="demo-service",
            motivating_incidents=[sec_inc["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="software_architecture_improvement",
            original_problem="Secrets and config loaded in same module causing accidental reads",
            baseline_evidence=[sec_inc["incident_id"]],
            simpler_alternatives=["Add CLAUDE.md warning (advisory only)"],
            intervention="Split secret loader behind isolated interface and deny .env reads",
            expected_outcome="Eliminate accidental secret access by design",
            verification_procedure="Run boundary test confirming config module never touches .env",
            rollback_criteria="Revert module split if build breaks",
            time_horizon="preventive_improvement",
            diagnosis_confidence="high",
            provider_scope="portable",
        )
        self.store.save_improvement(arch_imp)

    # 3. Scenarios 10 & 22: Repeat-failure historical guard + positive reuse & Level D metrics
    def test_03_scenarios_10_and_22_historical_learning_guard_and_level_d_utilization(self) -> None:
        inc1 = self._add_incident(1)
        inc2 = self._add_incident(2)

        # Previous attempt using improve_documentation ended ineffective
        imp_old = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc1["incident_id"], inc2["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="improve_documentation",
            original_problem="Agents keep importing repository layer directly from handlers",
            baseline_evidence=[inc1["incident_id"], inc2["incident_id"]],
            simpler_alternatives=["Do nothing"],
            intervention="Add architecture boundary paragraph to AGENTS.md",
            expected_outcome="Reduce layer violations",
            verification_procedure="Check AGENTS.md",
            rollback_criteria="Remove if violations recur",
            target_concerns=["architecture_and_codebase_integrity"],
            target_failure_modes=["architectural_or_convention_erosion"],
        )
        imp_old = self.store.save_improvement(imp_old)

        def _mark_ineffective(rec: dict) -> None:
            rec["human_decision"]["decision"] = "approved"
            rec["status"] = "ineffective"
            rec["implemented_at"] = "2026-10-01T10:00:00Z"
            rec["validation"]["effectiveness_verdict"] = "ineffective"
            rec["validation"]["real_world_observations"] = ["Violations recurred in next 2 PRs despite prose rule"]

        imp_old = self.store.update_improvement(imp_old["improvement_id"], _mark_ineffective)

        # Scenario 10: Proposing the SAME failed mechanism WITHOUT citing imp_old triggers deterministic warning!
        inc3 = self._add_incident(3)
        res_repeat = _run_hil(
            [
                "improve", "propose",
                "--incidents", inc3["incident_id"],
                "--outcome", "improve_existing_capability",
                "--intervention-type", "improve_documentation",
                "--problem", "Layer violations still happening",
                "--baseline", inc3["incident_id"],
                "--simpler-alt", "Do nothing",
                "--intervention", "Add stronger bold reminder to AGENTS.md",
                "--expected-outcome", "Agents read it",
                "--verify", "Check doc",
                "--rollback", "Delete paragraph",
                "--concern", "architecture_and_codebase_integrity",
                "--failure-mode", "architectural_or_convention_erosion",
                "--json",
            ],
            self.repo,
        )
        self.assertEqual(res_repeat.returncode, 0, res_repeat.stderr)
        payload_repeat = json.loads(res_repeat.stdout)
        warnings_repeat = payload_repeat["proportion_warnings"]
        self.assertTrue(
            any("Historical learning guard" in w and imp_old["improvement_id"] in w for w in warnings_repeat),
            f"Expected historical learning guard warning, got: {warnings_repeat}",
        )

        # Scenario 22: New proposal cites imp_old via --prior-experience and upgrades to executable constraint
        res_reuse = _run_hil(
            [
                "improve", "propose",
                "--incidents", inc3["incident_id"],
                "--outcome", "replace_capability",
                "--intervention-type", "executable_architecture_constraint",
                "--problem", "Prose rule failed; enforce layer boundary mechanically",
                "--baseline", inc3["incident_id"],
                "--simpler-alt", f"Prose reminder already failed in {imp_old['improvement_id']}",
                "--intervention", "Add import-linter boundary rule in CI and local test suite",
                "--expected-outcome", "Deterministically block handler -> repo imports",
                "--verify", "Run import-linter against fixture violation",
                "--rollback", "Disable rule if false positives block valid refactors",
                "--concern", "architecture_and_codebase_integrity",
                "--failure-mode", "architectural_or_convention_erosion",
                "--prior-experience", imp_old["improvement_id"],
                "--diagnosis-confidence", "high",
                "--time-horizon", "preventive_improvement",
                "--provider-scope", "portable",
                "--json",
            ],
            self.repo,
        )
        self.assertEqual(res_reuse.returncode, 0, res_reuse.stderr)
        payload_reuse = json.loads(res_reuse.stdout)
        self.assertFalse(
            any("Historical learning guard" in w for w in payload_reuse["proportion_warnings"])
        )

        # Audit surfaces unsuccessful_or_reverted AND relevant historical experience
        audit_rep = build_pre_audit_report(self.store)
        unsuc_ids = [u["improvement_id"] for u in audit_rep["improvements"]["unsuccessful_or_reverted"]]
        self.assertIn(imp_old["improvement_id"], unsuc_ids)
        md = format_pre_audit_markdown(audit_rep)
        self.assertIn("Unsuccessful / reverted / rejected historical interventions", md)

        # Level D Experience Utilization tracked in metrics & impact
        met = build_metrics_report(self.store)
        exp_u = met["repo_harness_effectiveness"]["experience_utilization"]
        self.assertEqual(exp_u["improvements_referencing_prior_experience"], 1)
        self.assertIn(imp_old["improvement_id"], exp_u["unique_prior_experience_refs"])
        self.assertEqual(exp_u["unsuccessful_interventions_preserved"], 1)

        imp_rep = build_impact_report([self.store])
        imp_exp_u = imp_rep["improvement_funnel_and_evolution"]["experience_utilization"]
        self.assertEqual(imp_exp_u["improvements_referencing_prior_experience"], 1)

    # 4. Scenarios 11 & 13: Harmful verdict + cost overhead flagging + insufficient evidence guard
    def test_04_scenarios_11_and_13_harmful_partial_and_insufficient_evidence(self) -> None:
        inc1 = self._add_incident(1)
        imp = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc1["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="provider_hook_or_scoped_rule",
            original_problem="Block bad formatting",
            baseline_evidence=[inc1["incident_id"]],
            simpler_alternatives=["Run ruff in CI"],
            intervention="Add PreToolUse formatting hook",
            expected_outcome="Auto-block unformatted edits",
            verification_procedure="Run hook script",
            rollback_criteria="Remove if friction exceeds benefit",
            provider_scope="provider_specific",
            applicable_providers=["claude-code"],
            provider_compatibility_note="Claude Code PreToolUse only; Codex/Gemini unaffected",
        )
        imp = self.store.save_improvement(imp)
        _run_hil(["improve", "decide", imp["improvement_id"], "--decision", "approved"], self.repo)
        _run_hil(["improve", "mark-implemented", imp["improvement_id"]], self.repo)
        _run_hil(
            [
                "improve", "verify-regression", imp["improvement_id"],
                "--evidence", "hook exit 2 on test file",
                "--results", "Blocks unformatted file write",
            ],
            self.repo,
        )

        # Scenario 13: insufficient_evidence does NOT promote to observed_effective
        res_ins = _run_hil(
            [
                "improve", "observe", imp["improvement_id"],
                "--observation", "Only 1 trivial session since implementation; insufficient data",
                "--verdict", "insufficient_evidence",
                "--json",
            ],
            self.repo,
        )
        self.assertEqual(res_ins.returncode, 0, res_ins.stderr)
        self.assertEqual(json.loads(res_ins.stdout)["status"], "regression_verified")

        # Scenario 11: excessive maintenance/friction -> verdict=harmful + cost_impact=increased
        res_harm = _run_hil(
            [
                "improve", "observe", imp["improvement_id"],
                "--observation", "Hook repeatedly broke normal TDD saves and added high friction",
                "--verdict", "harmful",
                "--cost-impact", "increased",
                "--cost-note", "High developer friction and maintenance burden",
                "--json",
            ],
            self.repo,
        )
        self.assertEqual(res_harm.returncode, 0, res_harm.stderr)
        self.assertEqual(json.loads(res_harm.stdout)["status"], "harmful")

        met = build_metrics_report(self.store)
        io = met["repo_harness_effectiveness"]["improvement_outcomes"]
        self.assertEqual(io["harmful"], 1)
        self.assertIn(imp["improvement_id"], io["overhead_removal_candidates"])

    # 5. Scenarios 12 & 16: Provider compatibility guard & low-confidence uncertainty guard
    def test_05_scenarios_12_and_16_provider_limitations_and_low_confidence(self) -> None:
        inc1 = self._add_incident(1)
        # Missing --provider-note on provider_specific + low diagnosis confidence with add_new_capability
        imp_risky = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc1["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="provider_hook_or_scoped_rule",
            original_problem="Ambiguous intermittent issue",
            baseline_evidence=[inc1["incident_id"]],
            simpler_alternatives=["Run targeted investigation first"],
            intervention="Add .claude/rules scoped rule",
            expected_outcome="Maybe prevent issue",
            verification_procedure="Inspect rule",
            rollback_criteria="Delete rule",
            diagnosis_confidence="low",
            provider_scope="provider_specific",
            applicable_providers=["claude-code"],
        )
        ws = evaluate_proposal_proportion(imp_risky, [inc1])
        self.assertTrue(any("Provider compatibility guard" in w for w in ws), ws)
        self.assertTrue(any("Diagnosis confidence is 'low'" in w for w in ws), ws)

        # Scenario 16 proper response: gather_more_evidence + targeted_investigation triggers zero warnings
        imp_inv = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc1["incident_id"]],
            outcome_type="gather_more_evidence",
            intervention_type="targeted_investigation",
            original_problem="Multiple plausible explanations for intermittent timeout",
            baseline_evidence=[inc1["incident_id"]],
            simpler_alternatives=["Wait for next occurrence"],
            intervention="Capture timing trace on next 3 runs to isolate DB lock vs network retry",
            expected_outcome="Disprove at least one competing root-cause hypothesis",
            verification_procedure="Confirm reproducible trace identifies root cause",
            rollback_criteria="Remove temporary logging after 3 runs",
            diagnosis_confidence="low",
            time_horizon="investigation_or_noop",
            provider_scope="portable",
        )
        self.assertEqual(evaluate_proposal_proportion(imp_inv, [inc1]), [])

    # 6. Scenarios 3, 14, 19: Cumulative harness complexity signals & consolidation/removal tracking
    def test_06_scenarios_3_14_19_cumulative_complexity_and_simplification(self) -> None:
        # Simulate bloated always-loaded CLAUDE.md (>12 KiB) and 4 auto-eligible skills
        (self.repo / "CLAUDE.md").write_text("# Bloated rules\n" + ("rule line\n" * 1400), encoding="utf-8")
        for sname in ("skill-a", "skill-b", "skill-c", "skill-d"):
            sdir = self.repo / ".claude" / "skills" / sname
            sdir.mkdir(parents=True)
            (sdir / "SKILL.md").write_text(
                f"---\nname: {sname}\ndescription: Overlapping skill {sname}\n---\nBody\n",
                encoding="utf-8",
            )

        audit_rep = build_pre_audit_report(self.store)
        sigs = audit_rep["cumulative_complexity_signals"]
        self.assertTrue(any(">12 KiB" in s for s in sigs), sigs)
        self.assertTrue(any("auto-eligible skills" in s for s in sigs), sigs)

        # Propose & implement consolidation/simplification
        inc1 = self._add_incident(
            1,
            category="excessive_complexity_or_cost",
            concerns=["harness_maintainability_and_evolution", "resource_and_model_efficiency"],
            failure_modes=["harness_bloat_or_staleness"],
        )
        imp = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc1["incident_id"]],
            outcome_type="consolidate_or_simplify",
            intervention_type="consolidate_or_simplify_capabilities",
            original_problem="4 overlapping skills inflate context and confuse routing",
            baseline_evidence=[inc1["incident_id"]],
            simpler_alternatives=["Add a meta-router skill (worse: adds complexity)"],
            intervention="Merge 4 overlapping skills into 1 manual-only skill and prune CLAUDE.md",
            expected_outcome="Lower startup bytes and clearer skill selection",
            verification_procedure="Run hil measure before vs after",
            rollback_criteria="Restore via git if merged skill loses coverage",
        )
        imp = self.store.save_improvement(imp)
        _run_hil(["improve", "decide", imp["improvement_id"], "--decision", "approved"], self.repo)
        _run_hil(["improve", "mark-implemented", imp["improvement_id"]], self.repo)

        met = build_metrics_report(self.store)
        self.assertEqual(
            met["repo_harness_effectiveness"]["improvement_outcomes"]["simplification_or_removal_implemented"],
            1,
        )

    # 7. Scenarios 17 & 18: Cross-agent progressive recall (`hil recall`) & stale/obsolete history detection
    def test_07_scenarios_17_and_18_progressive_recall_and_staleness_detection(self) -> None:
        (self.repo / "AGENTS.md").write_text("Initial harness v1\n", encoding="utf-8")

        inc1 = self._add_incident(
            1,
            coding_agent="claude-code",
            affected_components=["src/api/auth.py"],
            concerns=["verification_and_evaluation_integrity"],
            failure_modes=["verification_blind_spot"],
        )
        inc_other = self._add_incident(
            2,
            coding_agent="claude-code",
            affected_components=["src/billing/invoice.py"],
            concerns=["context_management"],
            failure_modes=["compaction_loss"],
        )

        # Claude Code implements and validates an improvement at harness revision H1
        imp1 = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc1["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="regression_test",
            original_problem="Auth unit tests mock middleware and miss 500s",
            baseline_evidence=[inc1["incident_id"]],
            simpler_alternatives=["Manual curl"],
            intervention="Add TestClient middleware smoke test",
            expected_outcome="Catch unhandled header KeyErrors",
            verification_procedure="Run pytest tests/test_auth_smoke.py",
            rollback_criteria="Remove if >3s",
            target_concerns=["verification_and_evaluation_integrity"],
            target_failure_modes=["verification_blind_spot"],
            applicability_conditions=["Applies while FastAPI middleware handles X-Trace-Id"],
        )
        imp1 = self.store.save_improvement(imp1)
        _run_hil(["improve", "decide", imp1["improvement_id"], "--decision", "approved"], self.repo)
        _run_hil(["improve", "mark-implemented", imp1["improvement_id"]], self.repo)
        _run_hil(
            [
                "improve", "verify-regression", imp1["improvement_id"],
                "--evidence", "pytest pass", "--results", "Catches missing header",
            ],
            self.repo,
        )
        _run_hil(
            [
                "improve", "observe", imp1["improvement_id"],
                "--observation", "Zero auth middleware bugs in next 4 PRs",
                "--verdict", "effective",
            ],
            self.repo,
        )

        # Unrelated improvement in another domain should NOT pollute targeted recall
        imp2 = new_improvement(
            project_id="demo-service",
            motivating_incidents=[inc_other["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="checkpoint_or_handoff_workflow",
            original_problem="Billing compaction loss",
            baseline_evidence=[inc_other["incident_id"]],
            simpler_alternatives=["None"],
            intervention="Add HANDOFF.md",
            expected_outcome="Keep billing constraints",
            verification_procedure="Check HANDOFF.md",
            rollback_criteria="Delete",
            target_concerns=["context_management"],
            target_failure_modes=["compaction_loss"],
        )
        self.store.save_improvement(imp2)

        # Scenario 17: New agent (Codex/Gemini) selectively recalls auth/verification history only
        recall_cur = build_historical_recall(
            self.store,
            concern="verification_and_evaluation_integrity",
            component="auth.py",
        )
        self.assertEqual(recall_cur["summary"]["matched_improvements"], 1)
        self.assertEqual(recall_cur["historical_improvements"][0]["improvement_id"], imp1["improvement_id"])
        self.assertEqual(
            recall_cur["historical_improvements"][0]["freshness"]["freshness_status"], "current"
        )

        # Scenario 18: Harness changes (AGENTS.md updated) -> freshness flags staleness for verification!
        (self.repo / "AGENTS.md").write_text("Updated harness v2 with new architecture\n", encoding="utf-8")
        res_cli = _run_hil(
            ["recall", "--failure-mode", "verification_blind_spot", "--json"],
            self.repo,
        )
        self.assertEqual(res_cli.returncode, 0, res_cli.stderr)
        recall_stale = json.loads(res_cli.stdout)
        self.assertEqual(
            recall_stale["historical_improvements"][0]["freshness"]["freshness_status"],
            "harness_changed_verify_applicability",
        )
        self.assertEqual(recall_stale["summary"]["stale_or_regressed_matches"], 1)
        md = format_historical_recall_markdown(recall_stale)
        self.assertIn("harness_changed_verify_applicability", md)
        self.assertIn("NOT permanent automatic rules", md)

        # Scenario 18b: Matching failure recurs after implementation -> regressed_or_invalidated!
        inc_rec = self._add_incident(
            3,
            coding_agent="codex",
            affected_components=["src/api/auth.py"],
            concerns=["verification_and_evaluation_integrity"],
            failure_modes=["verification_blind_spot"],
        )
        # Ensure timestamp strictly after implemented_at
        self.store.update_incident(
            inc_rec["incident_id"],
            lambda r: r.__setitem__("timestamp", "2099-01-01T00:00:00Z"),
        )
        recall_reg = build_historical_recall(self.store, failure_mode="verification_blind_spot")
        self.assertEqual(
            recall_reg["historical_improvements"][0]["freshness"]["freshness_status"],
            "regressed_or_invalidated",
        )

    # 8. Scenarios 20 & 21: Self-dogfooding approval integrity + Activity vs Value separation
    def test_08_scenarios_20_and_21_self_dogfooding_and_activity_vs_value(self) -> None:
        # Scenario 20: Meta-incident targeting HIL itself must still obey human approval gate
        meta_inc = self._add_incident(
            1,
            category="other",
            classification="deficient_existing_harness",
            affected_components=["skills/audit/SKILL.md"],
            user_reported_symptom="HIL audit missed prior rolled-back improvement",
        )
        meta_imp = new_improvement(
            project_id="demo-service",
            motivating_incidents=[meta_inc["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="improve_existing_skill",
            original_problem="Audit skill did not check historical failures",
            baseline_evidence=[meta_inc["incident_id"]],
            simpler_alternatives=["Manual grep of .harness-loop/improvements/"],
            intervention="Add hil recall step to skills/audit/SKILL.md",
            expected_outcome="Surface failed interventions during audit",
            verification_procedure="Run unit test for historical learning guard",
            rollback_criteria="Revert skill edit if noisy",
        )
        meta_imp = self.store.save_improvement(meta_imp)
        # Attempting to bypass human approval fails deterministically
        with self.assertRaises(ValidationError):
            self.store.update_improvement(
                meta_imp["improvement_id"],
                lambda r: r.__setitem__("status", "implemented"),
            )

        # Scenario 21: Implemented improvements increase, yet task outcomes fail -> impact exposes disconnect
        _run_hil(["improve", "decide", meta_imp["improvement_id"], "--decision", "approved"], self.repo)
        _run_hil(["improve", "mark-implemented", meta_imp["improvement_id"]], self.repo)
        for i in range(6):
            self.store.save_task(
                new_task(
                    project_id="demo-service",
                    summary=f"Task {i}",
                    outcome="failed" if i < 4 else "completed_with_rework",
                    first_pass_success=False,
                    human_corrections=3,
                )
            )
        impact = build_impact_report([self.store])
        cum = impact["improvement_funnel_and_evolution"]["cumulative_as_of_period_end"]
        self.assertEqual(cum["implemented"], 1)
        self.assertEqual(cum["observed_effective"], 0)
        self.assertEqual(cum["unverified_real_world"], 1)
        self.assertLess(impact["engineering_outcomes"]["task_success_rate"], 0.5)

    # 9. Backward compatibility with legacy v1.0 IMP-* & ZERO auto-eligible startup overhead regression
    def test_09_legacy_v1_improvement_compat_and_zero_startup_overhead_regression(self) -> None:
        inc = self._add_incident(1)
        # Legacy v1.0 improvement lacking all new optional fields
        legacy_imp = {
            "schema_version": "1.0",
            "improvement_id": "IMP-20260101-abcd",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
            "project_id": "demo-service",
            "motivating_incidents": [inc["incident_id"]],
            "outcome_type": "improve_existing_capability",
            "intervention_type": "regression_test",
            "status": "proposed",
            "human_decision": {"decision": "pending", "decided_at": None, "rationale": ""},
            "problem": {
                "original_problem": "Legacy problem",
                "baseline_evidence": [inc["incident_id"]],
                "existing_relevant_capabilities": [],
                "simpler_alternatives": ["Do nothing"],
                "why_not_do_nothing": "Recurred",
            },
            "proposal": {
                "intervention": "Add legacy test",
                "expected_outcome": "Catch bug",
                "estimated_cost": "low",
                "priority": "medium",
                "verification_procedure": "pytest",
                "rollback_criteria": "delete test",
                "remaining_uncertainty": "",
            },
            "validation": {
                "regression_verified_at": None,
                "regression_evidence": [],
                "actual_results": "",
                "real_world_observed_at": None,
                "real_world_observations": [],
                "remaining_limitations": "",
            },
            "harness_engineering_concepts": [],
            "redactions_applied": [],
        }
        validate_improvement(legacy_imp)
        self.store.save_improvement(legacy_imp)

        # Audit, recall, and metrics all succeed on legacy record
        self.assertEqual(build_pre_audit_report(self.store)["improvements"]["total"], 1)
        self.assertEqual(build_historical_recall(self.store)["summary"]["total_improvements_scanned"], 1)
        self.assertEqual(
            build_metrics_report(self.store)["repo_harness_effectiveness"]["improvement_outcomes"]["proposed"],
            1,
        )

        # Zero startup overhead regression: auto-eligible Level-1 bytes remain strictly 392 B
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        self.assertEqual(ov["plugin_skills_progressive_disclosure"]["auto_eligible_level1_bytes"], 392)


if __name__ == "__main__":
    unittest.main()

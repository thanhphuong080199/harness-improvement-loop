"""Representative positive & negative tests for the Concern & Failure-Mode Taxonomy and Agent Degradation."""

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
    build_pre_audit_report,
    evaluate_proposal_proportion,
    format_pre_audit_markdown,
    measure_overhead,
)
from harness_loop.export import build_engineering_lesson  # noqa: E402
from harness_loop.install import canonical_skills_root  # noqa: E402
from harness_loop.inventory import (  # noqa: E402
    collect_and_save_inventory,
    inventory_path,
    update_capability,
)
from harness_loop.models import (  # noqa: E402
    ValidationError,
    build_degradation_evidence,
    new_improvement,
    new_incident,
    validate_incident,
)
from harness_loop.store import ProjectStore  # noqa: E402
from harness_loop.taxonomy import (  # noqa: E402
    CONCERN_IDS,
    DEGRADATION_SIGNALS,
    FAILURE_MODE_IDS,
    TAXONOMY_ENTITIES,
)


def _run_hil(args, cwd):
    return subprocess.run(
        [sys.executable, str(HIL_BIN), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


class TestConcernAndFailureTaxonomy(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "checkout-service"
        self.repo.mkdir()
        self.store = ProjectStore(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # 1. Positive: Multi-concern & multi-failure-mode incidents cluster in audit and carry into lessons
    def test_01_multi_concern_and_multi_failure_mode_clustering_and_export(self) -> None:
        self.assertEqual(len(TAXONOMY_ENTITIES), 7)
        self.assertGreaterEqual(len(CONCERN_IDS), 15)
        self.assertGreaterEqual(len(FAILURE_MODE_IDS), 25)

        inc1, _ = self.store.save_incident(
            new_incident(
                project_id="checkout-service",
                coding_agent="claude-code",
                trigger="human_correction_post_compaction",
                category="agent_degradation",
                classification="deficient_existing_harness",
                severity="high",
                user_reported_symptom="Post-compaction edit re-added deprecated v1 field excluded in turn 3",
                expected_behavior="Keep deprecated field excluded across compaction",
                actual_behavior="Agent re-introduced field and ignored earlier requirement",
                affected_components=["src/checkout/schema.py"],
                concerns=[
                    "context_management",
                    "intent_and_goal_alignment",
                    "recovery_and_session_continuity",
                ],
                failure_modes=[
                    "compaction_loss",
                    "requirement_omission_or_override",
                ],
                taxonomy_confidence="confirmed",
                degradation_evidence=build_degradation_evidence(
                    observed_behaviors=[
                        "post_compaction_information_loss",
                        "repeatedly_ignoring_requirements",
                    ],
                    session_stage="post_compaction",
                    compaction_occurred=True,
                    alternative_explanations_considered=[
                        {"domain": "context", "note": "Auto-compaction omitted chat-only constraint from turn 3"},
                        {"domain": "instructions", "note": "Constraint was not persisted to HANDOFF.md or schema test"},
                    ],
                    candidate_interventions=["checkpointing", "independent_verification"],
                ),
                suspected_harness_gap="compaction_or_context_rot",
                root_cause_status="hypothesis",
                hypotheses=["Chat-only constraint was lost during context compaction"],
            )
        )

        inc2, _ = self.store.save_incident(
            new_incident(
                project_id="checkout-service",
                coding_agent="codex",
                trigger="human_correction_post_compaction",
                category="agent_degradation",
                classification="deficient_existing_harness",
                severity="medium",
                user_reported_symptom="After compaction in payments refactor, agent re-tried already-rejected retry helper",
                expected_behavior="Avoid previously rejected approach after compaction",
                actual_behavior="Re-introduced rejected backoff loop",
                affected_components=["src/checkout/retry.py"],
                concerns=["context_management", "behavioral_and_execution_reliability"],
                failure_modes=["compaction_loss", "execution_stagnation_or_retry_loop"],
                taxonomy_confidence="tentative",
                degradation_evidence=build_degradation_evidence(
                    observed_behaviors=[
                        "post_compaction_information_loss",
                        "repeating_unsuccessful_approaches",
                    ],
                    session_stage="post_compaction",
                    compaction_occurred=True,
                    alternative_explanations_considered=[
                        {"domain": "context", "note": "Prior failed attempt rationale dropped in compaction summary"},
                    ],
                    candidate_interventions=["checkpointing", "fresh_session"],
                ),
                suspected_harness_gap="compaction_or_context_rot",
                root_cause_status="hypothesis",
            ),
            force_new=True,
        )

        # CLI list filters by concern and failure mode
        r_list = _run_hil(
            ["list", "--concern", "context_management", "--failure-mode", "compaction_loss", "--json"],
            cwd=self.repo,
        )
        self.assertEqual(r_list.returncode, 0, r_list.stderr)
        listed = json.loads(r_list.stdout)
        self.assertEqual(len(listed), 2)

        # Audit clusters by both multi-label failure_mode and concern
        report = build_pre_audit_report(self.store)
        self.assertEqual(report["default_recommendation"], "audit_candidates_present")
        fm_clusters = {
            p["key"]: p["count"]
            for p in report["recurring_patterns"]
            if p["dimension"] == "failure_mode"
        }
        concern_clusters = {
            p["key"]: p["count"]
            for p in report["recurring_patterns"]
            if p["dimension"] == "concern"
        }
        self.assertEqual(fm_clusters.get("compaction_loss"), 2)
        self.assertEqual(concern_clusters.get("context_management"), 2)

        # Markdown report includes degradation observations cleanly
        md = format_pre_audit_markdown(report)
        self.assertIn("Observed Agent Performance Degradation", md)
        self.assertIn("post_compaction_information_loss", md)

        # Exported lesson carries taxonomy concerns & failure modes
        imp = self.store.save_improvement(
            new_improvement(
                project_id="checkout-service",
                motivating_incidents=[inc1["incident_id"], inc2["incident_id"]],
                outcome_type="add_new_capability",
                intervention_type="checkpoint_or_handoff_workflow",
                original_problem="Critical constraints and rejected approaches lost across context compaction",
                baseline_evidence=[inc1["incident_id"], inc2["incident_id"]],
                simpler_alternatives=["Repeat constraints manually in chat"],
                why_not_do_nothing="Recurred twice across different agents",
                intervention="Adopt lightweight HANDOFF.md checklist for invariants and rejected approaches before compaction",
                expected_outcome="Preserve active invariants across compaction or fresh session starts",
                verification_procedure="Start fresh session reading HANDOFF.md and confirm excluded v1 field stays absent",
                rollback_criteria="Remove template if unused over 10 sessions",
                target_concerns=["context_management", "recovery_and_session_continuity"],
                target_failure_modes=["compaction_loss"],
            )
        )
        lesson = build_engineering_lesson(self.store, imp["improvement_id"])
        self.assertIn("context_management", lesson["taxonomy"]["concerns"])
        self.assertIn("compaction_loss", lesson["taxonomy"]["failure_modes"])

    # 2. Positive: Unclassified, unknown, uncertain, and extensible custom:<slug> incidents
    def test_02_unclassified_uncertain_and_custom_extensible_incidents(self) -> None:
        r1 = _run_hil(
            [
                "capture",
                "--agent",
                "gemini",
                "--trigger",
                "manual",
                "--category",
                "unclassified",
                "--classification",
                "unclassified",
                "--gap",
                "unclassified",
                "--concern",
                "unclassified",
                "--failure-mode",
                "unknown",
                "--taxonomy-confidence",
                "uncertain",
                "--taxonomy-note",
                "Intermittent nondeterministic failure; unclear if env, tool, or agent issue",
                "--symptom",
                "First intermittent test hang during checkout worker run",
                "--expected",
                "Deterministic test completion under 5s",
                "--actual",
                "Hung once and passed on rerun",
                "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        saved1 = json.loads(r1.stdout)["saved"]
        self.assertEqual(saved1["taxonomy"]["concerns"], ["unclassified"])
        self.assertEqual(saved1["taxonomy"]["failure_modes"], ["unknown"])
        self.assertEqual(saved1["taxonomy"]["classification_confidence"], "uncertain")

        # Second unrelated unclassified incident must NOT spuriously create a recurring pattern cluster!
        r2 = _run_hil(
            [
                "capture",
                "--agent",
                "codex",
                "--trigger",
                "manual",
                "--category",
                "unclassified",
                "--classification",
                "unclassified",
                "--gap",
                "unclassified",
                "--concern",
                "custom:flaky_fixture_drift",
                "--failure-mode",
                "custom:seed_clock_skew",
                "--taxonomy-confidence",
                "uncertain",
                "--symptom",
                "Fixture timestamp mismatch on midnight boundary",
                "--expected",
                "Stable seeded fixture dates",
                "--actual",
                "Timezone boundary shifted invoice date",
                "--force-new",
                "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        saved2 = json.loads(r2.stdout)["saved"]
        self.assertEqual(saved2["taxonomy"]["concerns"], ["custom:flaky_fixture_drift"])
        self.assertEqual(saved2["taxonomy"]["failure_modes"], ["custom:seed_clock_skew"])

        report = build_pre_audit_report(self.store)
        # Unclassified/unknown placeholders are never falsely clustered into recurring_patterns
        self.assertEqual(report["recurring_patterns"], [])
        self.assertEqual(report["default_recommendation"], "no_harness_change_likely_sufficient")
        # Both uncertain/unclassified incidents remain explicitly visible
        unc_ids = {u["incident_id"] for u in report["taxonomy_summary"]["unclassified_or_uncertain_incidents"]}
        self.assertEqual(unc_ids, {saved1["incident_id"], saved2["incident_id"]})

    # 3. Positive: All 8 canonical Agent Performance Degradation behavioral signals supported via CLI
    def test_03_all_eight_agent_degradation_behaviors_and_manual_interventions(self) -> None:
        required_eight = [
            "repeatedly_ignoring_requirements",
            "losing_original_objective",
            "repeating_unsuccessful_approaches",
            "increasingly_inconsistent_decisions",
            "repair_induced_regressions",
            "claiming_completion_without_verification",
            "excessive_complexity_without_progress",
            "post_compaction_information_loss",
        ]
        for sig in required_eight:
            self.assertIn(sig, DEGRADATION_SIGNALS)

        cmd = [
            "capture",
            "--agent",
            "claude-code",
            "--trigger",
            "long_session_degradation",
            "--category",
            "agent_degradation",
            "--classification",
            "unverified_hypothesis",
            "--concern",
            "behavioral_and_execution_reliability",
            "--failure-mode",
            "decision_inconsistency",
            "--failure-mode",
            "repair_induced_regression",
            "--failure-mode",
            "complexity_growth_without_progress",
            "--failure-mode",
            "premature_task_completion",
            "--symptom",
            "Long session oscillated between two designs, broke adjacent tests, added 400 lines, and claimed done",
            "--expected",
            "Small verified patch consistent with original objective",
            "--actual",
            "Multiple regressions and unverified completion claim",
            "--session-stage",
            "long_running",
            "--compaction-occurred",
            "true",
            "--alt-explanation",
            "context:Session exceeded 150k tokens with repeated full stack traces",
            "--alt-explanation",
            "task_complexity:Cross-cutting refactor touched 9 tightly coupled modules",
            "--candidate-intervention",
            "checkpointing",
            "--candidate-intervention",
            "context_refresh",
            "--candidate-intervention",
            "fresh_session",
            "--candidate-intervention",
            "strategy_change",
            "--candidate-intervention",
            "independent_verification",
            "--candidate-intervention",
            "model_escalation",
            "--json",
        ]
        for sig in required_eight:
            cmd.extend(["--degradation-behavior", sig])

        r = _run_hil(cmd, cwd=self.repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        saved = json.loads(r.stdout)["saved"]
        deg = saved["degradation_evidence"]
        self.assertEqual(deg["observed_behaviors"], required_eight)
        self.assertFalse(deg["auto_execution_enabled"])
        self.assertEqual(len(deg["candidate_interventions"]), 6)

        # Verify `hil append` can add more alternative explanations cleanly
        r_app = _run_hil(
            [
                "append",
                saved["incident_id"],
                "--alt-explanation",
                "tooling:Test runner truncated failure summary after 40 lines",
                "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_app.returncode, 0, r_app.stderr)
        appended = json.loads(r_app.stdout)
        domains = [a["domain"] for a in appended["degradation_evidence"]["alternative_explanations_considered"]]
        self.assertIn("tooling", domains)

    # 4. Negative: Premature model-degradation conclusion blocked until >=2 non-model alternatives investigated
    def test_04_negative_premature_model_degradation_conclusion_blocked(self) -> None:
        # 4a: Verified model_capability_limitation with ZERO alternative explanations -> rejected!
        with self.assertRaises(ValidationError) as ctx1:
            new_incident(
                project_id="checkout-service",
                coding_agent="claude-code",
                trigger="task_failed",
                category="agent_degradation",
                classification="model_capability_limitation",
                user_reported_symptom="Agent failed to fix complex parser bug",
                expected_behavior="Bug fixed cleanly",
                actual_behavior="Agent repeated two failed edits",
                failure_modes=["suspected_model_or_config_regression"],
                degradation_evidence=build_degradation_evidence(
                    observed_behaviors=["repeating_unsuccessful_approaches"],
                    alternative_explanations_considered=[],  # none checked!
                ),
                root_cause_status="verified",
                root_cause_statement="Underlying model degraded",
                root_cause_verification_evidence=["Failed twice on parser bug"],
            )
        self.assertIn("do not conclude verified model degradation", str(ctx1.exception))

        # 4b: Only ONE non-model alternative checked -> still rejected!
        with self.assertRaises(ValidationError) as ctx2:
            new_incident(
                project_id="checkout-service",
                coding_agent="claude-code",
                trigger="task_failed",
                category="agent_degradation",
                classification="model_capability_limitation",
                user_reported_symptom="Agent failed parser task",
                expected_behavior="Bug fixed cleanly",
                actual_behavior="Repeated failed edits",
                degradation_evidence=build_degradation_evidence(
                    observed_behaviors=["repeating_unsuccessful_approaches"],
                    alternative_explanations_considered=[
                        {"domain": "context", "note": "Fresh 8k token session with clean prompt"},
                    ],
                ),
                root_cause_status="verified",
                root_cause_statement="Model limitation on recursive AST rewrite",
                root_cause_verification_evidence=["Reproduced across 3 fresh runs"],
            )
        self.assertIn("at least two distinct non-model alternative explanations", str(ctx2.exception))

        # 4c: Keeping it as 'hypothesis' without ruling out alternatives IS allowed (epistemic honesty!)
        hyp_inc = new_incident(
            project_id="checkout-service",
            coding_agent="claude-code",
            trigger="task_failed",
            category="agent_degradation",
            classification="unverified_hypothesis",
            user_reported_symptom="Agent failed parser task",
            expected_behavior="Bug fixed cleanly",
            actual_behavior="Repeated failed edits",
            failure_modes=["suspected_model_or_config_regression", "execution_stagnation_or_retry_loop"],
            degradation_evidence=build_degradation_evidence(
                observed_behaviors=["repeating_unsuccessful_approaches"],
            ),
            root_cause_status="hypothesis",
            hypotheses=["Could be context pollution, unclear spec, or model effort setting"],
        )
        self.assertEqual(hyp_inc["analysis"]["root_cause_status"], "hypothesis")

        # 4d: Verified model limitation WITH >=2 distinct non-model alternatives + concrete evidence -> allowed!
        ver_inc = new_incident(
            project_id="checkout-service",
            coding_agent="claude-code",
            trigger="controlled_repro",
            category="agent_degradation",
            classification="model_capability_limitation",
            user_reported_symptom="Small fast model repeatedly broke invariant under clean isolated prompt",
            expected_behavior="Preserve state machine invariant",
            actual_behavior="Failed 3/3 fresh runs while escalated model passed 3/3",
            failure_modes=["suspected_model_or_config_regression"],
            degradation_evidence=build_degradation_evidence(
                observed_behaviors=["repair_induced_regressions"],
                session_stage="early",
                compaction_occurred=False,
                alternative_explanations_considered=[
                    {"domain": "context", "note": "Fresh minimal 5k-token session with exact 2 files only"},
                    {"domain": "instructions", "note": "Single unambiguous spec and deterministic pytest check"},
                    {"domain": "ordinary_output_variability", "note": "Reproduced 3/3 times on fast model vs 0/3 on escalated model"},
                ],
                candidate_interventions=["model_escalation"],
            ),
            root_cause_status="verified",
            root_cause_statement="Selected low-tier model configuration insufficient for multi-invariant state machine edits",
            root_cause_verification_evidence=["Controlled 3-run A/B in fresh sessions with identical pytest harness"],
        )
        self.assertEqual(ver_inc["analysis"]["root_cause_status"], "verified")

    # 5. Negative: Speculative degradation without behaviors, auto-execution, and invalid taxonomy slugs blocked
    def test_05_negative_invalid_taxonomy_speculative_degradation_and_auto_execution_blocked(self) -> None:
        # 5a: agent_degradation without degradation_evidence -> rejected
        with self.assertRaises(ValidationError) as ctx1:
            new_incident(
                project_id="checkout-service",
                coding_agent="codex",
                trigger="manual",
                category="agent_degradation",
                user_reported_symptom="Agent felt dumber today",
                expected_behavior="Smart output",
                actual_behavior="Task failed",
            )
        self.assertIn("degradation_evidence", str(ctx1.exception))

        # 5b: degradation_evidence with empty observed_behaviors -> rejected
        with self.assertRaises(ValidationError) as ctx2:
            new_incident(
                project_id="checkout-service",
                coding_agent="codex",
                trigger="manual",
                category="agent_degradation",
                user_reported_symptom="Agent felt off",
                expected_behavior="Clean work",
                actual_behavior="Failed",
                degradation_evidence=build_degradation_evidence(observed_behaviors=[]),
            )
        self.assertIn("observed_behaviors", str(ctx2.exception))

        # 5c: auto_execution_enabled=True -> rejected in MVP!
        with self.assertRaises(ValidationError) as ctx3:
            new_incident(
                project_id="checkout-service",
                coding_agent="codex",
                trigger="manual",
                category="agent_degradation",
                user_reported_symptom="Looping",
                expected_behavior="Progress",
                actual_behavior="Retried 5 times",
                degradation_evidence=build_degradation_evidence(
                    observed_behaviors=["repeating_unsuccessful_approaches"],
                    candidate_interventions=["fresh_session"],
                    auto_execution_enabled=True,
                ),
            )
        self.assertIn("must NOT be automatically executed", str(ctx3.exception))

        # 5d: Invalid concern slug & malformed custom slug -> rejected
        with self.assertRaises(ValidationError):
            new_incident(
                project_id="checkout-service",
                coding_agent="codex",
                trigger="manual",
                category="other",
                user_reported_symptom="Test",
                expected_behavior="A",
                actual_behavior="B",
                concerns=["not_a_real_concern"],
            )
        with self.assertRaises(ValidationError):
            new_incident(
                project_id="checkout-service",
                coding_agent="codex",
                trigger="manual",
                category="other",
                user_reported_symptom="Test",
                expected_behavior="A",
                actual_behavior="B",
                failure_modes=["custom:Invalid Spaces!"],
            )

        # 5e: CLI rejects malformed --alt-explanation missing colon
        r_bad = _run_hil(
            [
                "capture",
                "--agent",
                "codex",
                "--trigger",
                "manual",
                "--category",
                "agent_degradation",
                "--symptom",
                "Looping",
                "--expected",
                "Progress",
                "--actual",
                "Stuck",
                "--degradation-behavior",
                "repeating_unsuccessful_approaches",
                "--alt-explanation",
                "missing-colon-format",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_bad.returncode, 2)
        self.assertIn("<domain>:<note>", r_bad.stderr)

    # 6. Negative: Anti-bloat & MVP scope guards flag auto-execution, intelligence scoring, & hasty model escalation
    def test_06_negative_proposal_guards_block_auto_execution_and_intelligence_scoring(self) -> None:
        inc, _ = self.store.save_incident(
            new_incident(
                project_id="checkout-service",
                coding_agent="claude-code",
                trigger="long_session_degradation",
                category="agent_degradation",
                classification="deficient_existing_harness",
                severity="high",
                user_reported_symptom="Agent looped 6 times after compaction",
                expected_behavior="Pause and reset strategy",
                actual_behavior="Repeated broken patch",
                concerns=["behavioral_and_execution_reliability", "context_management"],
                failure_modes=["execution_stagnation_or_retry_loop", "compaction_loss"],
                degradation_evidence=build_degradation_evidence(
                    observed_behaviors=["repeating_unsuccessful_approaches", "post_compaction_information_loss"],
                    candidate_interventions=["fresh_session", "model_escalation"],
                ),
            )
        )

        bloated = new_improvement(
            project_id="checkout-service",
            motivating_incidents=[inc["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="model_escalation_guidance",
            original_problem="Post-compaction loops",
            baseline_evidence=[inc["incident_id"]],
            simpler_alternatives=["Wait for user to notice"],
            intervention=(
                "Deploy speculative monitoring with automated agent intelligence scoring that triggers "
                "automatic session reset and auto-escalates model tier"
            ),
            expected_outcome="Fewer loops",
            verification_procedure="Observe sessions",
            rollback_criteria="Disable service",
            estimated_cost="high",
        )
        warnings = evaluate_proposal_proportion(bloated, self.store.list_incidents())
        joined = " ".join(warnings)
        self.assertIn("before proposing model escalation", joined)
        self.assertIn("automated agent intelligence scoring", joined)
        self.assertIn("automatic session reset", joined)
        self.assertIn("automatic model escalation", joined)
        self.assertIn("speculative monitoring infrastructure", joined)

        # Clean manual-only fresh-session protocol proposal -> 0 warnings!
        clean = new_improvement(
            project_id="checkout-service",
            motivating_incidents=[inc["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="fresh_session_protocol",
            original_problem="Long post-compaction sessions repeat failed approaches",
            baseline_evidence=[inc["incident_id"]],
            existing_relevant_capabilities=["HANDOFF.md"],
            simpler_alternatives=["Continue in same polluted session"],
            why_not_do_nothing="High-severity rework across long sessions",
            intervention="Document a 3-line checkpoint-and-fresh-session checklist in HANDOFF.md for manual developer use after 2 failed retries",
            expected_outcome="Developers reset polluted context cleanly without losing constraints",
            verification_procedure="Apply checklist in next 3 long sessions and verify zero repeated rejected patches",
            rollback_criteria="Remove checklist if unused after 10 sessions",
            estimated_cost="low",
            target_concerns=["context_management", "recovery_and_session_continuity"],
            target_failure_modes=["compaction_loss", "execution_stagnation_or_retry_loop"],
        )
        self.assertEqual(evaluate_proposal_proportion(clean, self.store.list_incidents()), [])

    # 7. Positive: Full backward compatibility with legacy v1.0 incident & inventory JSON records
    def test_07_backward_compatibility_with_legacy_v1_records(self) -> None:
        self.store.init("checkout-service")
        legacy_inc = {
            "schema_version": "1.0",
            "incident_id": "INC-20260101-abcd",
            "timestamp": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:00:00Z",
            "project_id": "checkout-service",
            "coding_agent": "claude-code",
            "trigger": "user_reported_runtime_bug",
            "category": "runtime_bug",
            "classification": "ordinary_software_defect",
            "severity": "low",
            "resolution_status": "open",
            "facts": {
                "user_reported_symptom": "Legacy bug without taxonomy field",
                "expected_behavior": "HTTP 200",
                "actual_behavior": "HTTP 500",
                "affected_components": ["src/legacy.py"],
                "evidence_refs": ["pytest output"],
                "existing_relevant_harness": ["tests/"],
            },
            "analysis": {
                "root_cause_status": "unverified",
                "root_cause": {"statement": "", "verification_evidence": []},
                "hypotheses": ["Missing null check"],
                "suspected_harness_gap": "none",
                "harness_engineering_concepts": [],
            },
            "links": {"related_incidents": [], "proposed_improvement_id": None},
            "validation_evidence": [],
            "redactions_applied": [],
        }
        # Note: NO 'taxonomy' and NO 'degradation_evidence' keys!
        validate_incident(legacy_inc)
        self.store.incident_path("INC-20260101-abcd").write_text(json.dumps(legacy_inc, indent=2), encoding="utf-8")

        # Legacy inventory without addressed_concerns or concern_coverage
        legacy_inv = {
            "schema_version": "1.0",
            "project_id": "checkout-service",
            "created_at": "2026-01-01T10:00:00Z",
            "refreshed_at": "2026-01-01T10:00:00Z",
            "inspected_scopes": ["project_specific"],
            "user_level_inspected": False,
            "inspection_notes": [],
            "policy_note": "Legacy note",
            "category_coverage": {"automated_tests": "present"},
            "capabilities": [
                {
                    "capability_id": "CAP-test-legacy01",
                    "category": "automated_tests",
                    "name": "legacy-suite",
                    "purpose": "Old suite",
                    "location": "legacy_tests",
                    "scope": "project_specific",
                    "discovery_mechanism": "legacy",
                    "invocation_mechanism": "pytest",
                    "applicable_agents": ["claude-code"],
                    "known_limitations": [],
                    "discovery_status": "present",
                    "execution_verification_status": "verified_passing",
                    "effectiveness_evidence": ["Caught bug"],
                    "related_incidents": [],
                    "related_improvements": [],
                    "last_seen_at": "2026-01-01T10:00:00Z",
                    "last_verified_at": "2026-01-01T10:00:00Z",
                    "stale": False,
                }
            ],
        }
        inventory_path(self.store).write_text(json.dumps(legacy_inv, indent=2), encoding="utf-8")

        # List & audit load legacy records without error, marking legacy incident unclassified cleanly
        r_list = _run_hil(["list", "--json"], cwd=self.repo)
        self.assertEqual(r_list.returncode, 0, r_list.stderr)
        rows = json.loads(r_list.stdout)
        self.assertEqual(rows[0]["incident_id"], "INC-20260101-abcd")
        self.assertEqual(rows[0]["concerns"], ["unclassified"])

        report = build_pre_audit_report(self.store)
        unc = report["taxonomy_summary"]["unclassified_or_uncertain_incidents"]
        self.assertEqual(len(unc), 1)
        self.assertTrue(unc[0]["legacy_v1_record"])

        # Refreshing legacy inventory migrates deprecated item cleanly without crash
        refreshed = collect_and_save_inventory(self.store)
        self.assertIn("concern_coverage", refreshed)
        legacy_after = next(c for c in refreshed["capabilities"] if c["capability_id"] == "CAP-test-legacy01")
        self.assertEqual(legacy_after["discovery_status"], "deprecated")
        self.assertIn("verification_and_evaluation_integrity", legacy_after["addressed_concerns"])

    # 8. Positive: Inventory maps capabilities to taxonomy concerns without creating speculative backlogs
    def test_08_inventory_concern_mapping_filtering_and_no_speculative_backlog(self) -> None:
        (self.repo / "CLAUDE.md").write_text("# Rules\nKeep diffs small.\n", encoding="utf-8")
        (self.repo / "HANDOFF.md").write_text("# Handoff\n", encoding="utf-8")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_smoke.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
        (self.repo / ".claude" / "rules").mkdir(parents=True)
        (self.repo / ".claude" / "rules" / "api.md").write_text("# API Rules\n", encoding="utf-8")
        (self.repo / ".claude" / "settings.json").write_text(
            json.dumps(
                {
                    "permissions": {"deny": ["Bash(rm -rf *)"]},
                    "env": {"OPENAI_API_KEY": "sk-proj-secret1234567890abcdef"},
                }
            ),
            encoding="utf-8",
        )

        inv = collect_and_save_inventory(self.store, include_user=False)
        self.assertIn("concern_coverage", inv)
        self.assertEqual(inv["concern_coverage"]["verification_and_evaluation_integrity"], "present")
        self.assertEqual(inv["concern_coverage"]["security_and_permission_boundaries"], "present")
        self.assertEqual(inv["concern_coverage"]["recovery_and_session_continuity"], "present")
        # Uninspected human_agent_collaboration stays 'unknown', NOT missing, and zero improvements auto-created
        self.assertEqual(inv["concern_coverage"]["human_agent_collaboration"], "unknown")
        self.assertEqual(self.store.list_improvements(), [])

        # Secret from settings.json never persisted
        raw_inv = inventory_path(self.store).read_text(encoding="utf-8")
        self.assertNotIn("sk-proj-secret", raw_inv)

        # CLI filter by --concern
        r_show = _run_hil(
            ["inventory", "show", "--concern", "security_and_permission_boundaries", "--json"],
            cwd=self.repo,
        )
        self.assertEqual(r_show.returncode, 0, r_show.stderr)
        sec_caps = json.loads(r_show.stdout)["capabilities"]
        self.assertTrue(any(c["name"] == "permissions:.claude/settings.json" for c in sec_caps))

        # Custom concern added via update_capability survives refresh with stable ID
        claude_cap = next(c for c in inv["capabilities"] if c["name"] == "CLAUDE.md")
        update_capability(self.store, claude_cap["capability_id"], add_concerns=["custom:release_freeze"])
        inv2 = collect_and_save_inventory(self.store, include_user=False)
        claude_after = next(c for c in inv2["capabilities"] if c["capability_id"] == claude_cap["capability_id"])
        self.assertIn("custom:release_freeze", claude_after["addressed_concerns"])

    # 9. Positive: Progressive taxonomy CLI lookup & zero startup auto-eligible overhead increase
    def test_09_progressive_taxonomy_lookup_and_zero_startup_overhead_regression(self) -> None:
        for args, expected_key in (
            (["taxonomy", "--json"], "entities"),
            (["taxonomy", "--concerns", "--json"], "concerns"),
            (["taxonomy", "--failure-modes", "--concern", "context_management", "--json"], "failure_modes"),
            (["taxonomy", "--degradation", "--json"], "degradation_signals"),
        ):
            r = _run_hil(args, cwd=self.repo)
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertIn(expected_key, data)

        # Verify startup auto-eligible overhead remains byte-for-byte unchanged (392 B)
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        psd = ov["plugin_skills_progressive_disclosure"]
        self.assertEqual(psd["auto_eligible_level1_bytes"], 392)
        self.assertEqual(psd["skill_count"], 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)

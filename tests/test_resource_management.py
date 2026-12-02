"""Representative validation suite for AI Resource Management capabilities."""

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
    measure_overhead,
)
from harness_loop.install import canonical_skills_root  # noqa: E402
from harness_loop.inventory import collect_and_save_inventory, inventory_path  # noqa: E402
from harness_loop.models import (  # noqa: E402
    ValidationError,
    build_resource_evidence,
    new_improvement,
    new_incident,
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


class TestAIResourceManagement(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "billing-service"
        self.repo.mkdir()
        self.store = ProjectStore(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_inventory_discovers_resource_management_capabilities_without_secrets(self) -> None:
        # Bloated CLAUDE.md (>16 KiB) should surface a known limitation
        (self.repo / "CLAUDE.md").write_text("# Rules\n" + ("rule line\n" * 2000), encoding="utf-8")
        (self.repo / "Makefile").write_text("test-unit:\n\tpytest tests/unit\n", encoding="utf-8")
        (self.repo / "HANDOFF.md").write_text("# Handoff\n", encoding="utf-8")
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "settings.json").write_text(
            json.dumps(
                {
                    "model": "claude-sonnet-4-6",
                    "effortLevel": "medium",
                    "env": {"ANTHROPIC_API_KEY": "sk-ant-secretvalue1234567890abcd"},
                }
            ),
            encoding="utf-8",
        )
        skill_dir = self.repo / ".claude" / "skills" / "deploy-check"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\nname: deploy-check\ndescription: Verify deploy.\ndisable-model-invocation: true\n---\n# Check\n",
            encoding="utf-8",
        )

        inv = collect_and_save_inventory(self.store)
        res_caps = [c for c in inv["capabilities"] if c["category"] == "resource_management"]
        res_names = {c["name"] for c in res_caps}
        self.assertIn("context-budget:always-loaded-instructions", res_names)
        self.assertIn("progressive-disclosure:skills", res_names)
        self.assertIn("model-config:.claude/settings.json", res_names)
        self.assertIn("targeted-verification:entry-points", res_names)
        self.assertIn("checkpoint-resume:project-artifacts", res_names)
        self.assertIn("overhead-visibility:hil-measure", res_names)

        # Bloated always-loaded instruction flagged in known_limitations
        ctx_cap = next(c for c in res_caps if c["name"] == "context-budget:always-loaded-instructions")
        self.assertTrue(any(">16 KiB" in lim for lim in ctx_cap["known_limitations"]))

        # Auth secret from settings.json must NEVER be persisted
        raw = inventory_path(self.store).read_text(encoding="utf-8")
        self.assertNotIn("sk-ant-secretvalue", raw)

    def test_02_epistemic_guards_separate_measured_estimated_quota_and_value_vs_cost(self) -> None:
        # 2a: Unattributed measured tokens must be rejected (never invent usage metrics)
        with self.assertRaises(ValidationError) as ctx1:
            new_incident(
                project_id="billing-service",
                coding_agent="claude-code",
                trigger="user_reported_quota_spike",
                category="resource_inefficiency",
                user_reported_symptom="Quota dropped sharply on small rename",
                expected_behavior="Small edit finishes in a few tool calls",
                actual_behavior="Agent read 80 files and launched 4 subagents",
                resource_evidence=build_resource_evidence(
                    model="claude-sonnet-4-6",
                    measured_total_tokens=180000,
                    measured_source="",  # missing source!
                    value_vs_cost_assessment="Trivial 1-file rename did not justify 4 subagents",
                ),
            )
        self.assertIn("measured_tokens.source", str(ctx1.exception))

        # 2b: resource_inefficiency without value_vs_cost_assessment must be rejected
        with self.assertRaises(ValidationError) as ctx2:
            new_incident(
                project_id="billing-service",
                coding_agent="claude-code",
                trigger="user_reported_quota_spike",
                category="resource_inefficiency",
                user_reported_symptom="High token usage during large migration",
                expected_behavior="Lower usage",
                actual_behavior="Used 200k tokens",
                resource_evidence=build_resource_evidence(
                    model="claude-opus-4-6",
                    task_complexity="high",
                    task_outcome="completed_cleanly",
                    value_vs_cost_assessment="",  # missing!
                ),
            )
        self.assertIn("value_vs_cost_assessment", str(ctx2.exception))

        # 2c: Valid resource incident via CLI separating measured source, user-reported quota, and estimate
        r = _run_hil(
            [
                "capture",
                "--agent",
                "claude-code",
                "--trigger",
                "user_reported_quota_spike",
                "--category",
                "resource_inefficiency",
                "--classification",
                "deficient_existing_harness",
                "--symptom",
                "Full 6-minute integration suite ran 5 times for a single helper tweak",
                "--expected",
                "Run fast targeted unit test first, full suite once at end",
                "--actual",
                "Repeated full suite runs burned quota and interrupted task",
                "--gap",
                "expensive_verification_workflow",
                "--model",
                "claude-sonnet-4-6",
                "--reasoning-effort",
                "high",
                "--task-type",
                "bugfix",
                "--task-complexity",
                "low",
                "--task-outcome",
                "interrupted_by_resource_limit",
                "--measured-total-tokens",
                "142000",
                "--measured-source",
                "claude /cost output",
                "--observed-quota",
                "5h subscription window increased ~30% (user-reported, distinct from tokens)",
                "--duration-seconds",
                "1920",
                "--activated-skill",
                "observe",
                "--rework",
                "User interrupted loop twice",
                "--overhead-source",
                "Repeated full integration test runs",
                "--value-vs-cost",
                "Low-complexity 10-line helper fix did not justify 5 full integration runs",
                "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        saved = json.loads(r.stdout)["saved"]
        re_ev = saved["resource_evidence"]
        self.assertEqual(re_ev["measured_tokens"]["total"], 142000)
        self.assertEqual(re_ev["measured_tokens"]["source"], "claude /cost output")
        self.assertIn("distinct from tokens", re_ev["observed_quota_consumption"])
        self.assertEqual(re_ev["task_outcome"], "interrupted_by_resource_limit")

    def test_03_resource_incidents_cluster_in_canonical_store_and_audit(self) -> None:
        for idx, comp in enumerate(("src/billing/tax.py", "src/billing/invoice.py"), start=1):
            inc = new_incident(
                project_id="billing-service",
                coding_agent="claude-code" if idx == 1 else "codex",
                trigger="user_reported_slow_verification",
                category="resource_inefficiency",
                classification="deficient_existing_harness",
                severity="medium",
                user_reported_symptom=f"Full E2E suite executed repeatedly on small edit #{idx}",
                expected_behavior="Targeted unit test runs during edit loop",
                actual_behavior="Entire E2E Docker stack rebuilt 4 times",
                affected_components=[comp],
                suspected_harness_gap="expensive_verification_workflow",
                resource_evidence=build_resource_evidence(
                    task_complexity="low",
                    task_outcome="completed_with_rework",
                    observed_quota_consumption="Noticeable subscription quota drop on tiny bugfix",
                    suspected_overhead_sources=["Full E2E suite invoked on every edit"],
                    value_vs_cost_assessment="Small isolated logic change did not justify 4 E2E rebuilds",
                ),
            )
            self.store.save_incident(inc, force_new=True)

        report = build_pre_audit_report(self.store)
        self.assertEqual(report["default_recommendation"], "audit_candidates_present")
        gap_clusters = [
            p
            for p in report["recurring_patterns"]
            if p["dimension"] == "suspected_harness_gap"
            and p["key"] == "expensive_verification_workflow"
        ]
        self.assertEqual(len(gap_clusters), 1)
        self.assertEqual(gap_clusters[0]["count"], 2)

    def test_04_improvement_policy_prefers_eliminating_waste_and_blocks_mvp_bloat(self) -> None:
        inc, _ = self.store.save_incident(
            new_incident(
                project_id="billing-service",
                coding_agent="claude-code",
                trigger="user_reported_quota_spike",
                category="resource_inefficiency",
                classification="deficient_existing_harness",
                severity="high",
                user_reported_symptom="Repeated broad repo scans and slow test runs",
                expected_behavior="Scoped reads and fast targeted unit check",
                actual_behavior="Agent re-read entire docs tree and ran full suite",
                suspected_harness_gap="expensive_verification_workflow",
                root_cause_status="verified",
                root_cause_statement="Makefile only exposed slow full-suite target, no fast unit target",
                root_cause_verification_evidence=["Makefile inspection: single `test` target runs docker compose E2E"],
                resource_evidence=build_resource_evidence(
                    task_complexity="low",
                    task_outcome="completed_with_rework",
                    value_vs_cost_assessment="Tiny edit wasted ~25 minutes and heavy context reading",
                ),
            )
        )

        # 4a: Indiscriminate model downgrade without waste-elimination alt or correctness check -> warned!
        downgrade = new_improvement(
            project_id="billing-service",
            motivating_incidents=[inc["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="model_or_effort_guidance",
            original_problem="High quota consumption",
            baseline_evidence=[inc["incident_id"]],
            simpler_alternatives=["Wait for quota reset"],
            intervention="Switch every task to lowest effort model via automatic model routing and hard budget cap",
            expected_outcome="Lower quota consumption",
            verification_procedure="Check quota bar after 3 sessions",
            rollback_criteria="Revert if complaints rise",
            estimated_cost="low",
        )
        warnings = evaluate_proposal_proportion(downgrade, self.store.list_incidents())
        joined = " ".join(warnings)
        self.assertIn("eliminating unnecessary work", joined)
        self.assertIn("preserves or improves task correctness", joined)
        self.assertIn("automatic model routing", joined)
        self.assertIn("hard budget enforcement", joined)

        # 4b: Clean waste-elimination improvement (fast targeted verification target) -> 0 warnings!
        clean_opt = new_improvement(
            project_id="billing-service",
            motivating_incidents=[inc["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="targeted_verification_workflow",
            original_problem="Makefile lacks fast unit-test target so agents run full Docker E2E on every edit",
            baseline_evidence=[inc["incident_id"]],
            existing_relevant_capabilities=["Makefile"],
            simpler_alternatives=["Add prose note in CLAUDE.md"],
            intervention="Add `make test-fast` running pytest tests/unit and document running full E2E once before completion",
            expected_outcome="Eliminate repeated E2E rebuilds while preserving full pre-merge test correctness",
            verification_procedure="Confirm `make test-fast` passes in <2s and full E2E catches regressions at final check",
            rollback_criteria="Remove target if unit/E2E drift causes missed defects",
            estimated_cost="low",
            priority="high",
        )
        self.assertEqual(evaluate_proposal_proportion(clean_opt, self.store.list_incidents()), [])

    def test_05_auto_activation_overhead_remains_unchanged(self) -> None:
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        psd = ov["plugin_skills_progressive_disclosure"]
        self.assertEqual(psd["auto_eligible_level1_bytes"], 392)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Deterministic evaluation suite covering all 13 representative scenarios + CLI & installer."""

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
from harness_loop.export import build_engineering_lesson  # noqa: E402
from harness_loop.install import (  # noqa: E402
    canonical_skills_root,
    install_into_project,
    rollback_installation,
    run_doctor,
)
from harness_loop.models import (  # noqa: E402
    ValidationError,
    new_improvement,
    new_incident,
    utc_now_iso,
)
from harness_loop.store import (  # noqa: E402
    DuplicateIncidentError,
    ProjectStore,
    SensitiveDataError,
)


def _run_hil(args, cwd=None):
    return subprocess.run(
        [sys.executable, str(HIL_BIN), *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=False,
    )


class TestHarnessImprovementLoop(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "sample-service"
        self.repo.mkdir()
        self.store = ProjectStore(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # Scenario 1: Genuine runtime bug after agent claims completion
    def test_01_runtime_bug_after_claimed_completion(self) -> None:
        inc = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_runtime_bug",
            category="runtime_bug",
            classification="deficient_existing_harness",
            severity="high",
            user_reported_symptom="POST /orders returns 500 after agent reported task complete",
            expected_behavior="HTTP 201 with created order JSON",
            actual_behavior="HTTP 500 NullPointer/KeyError when discount field is omitted",
            affected_components=["src/orders/handler.py"],
            evidence_refs=["pytest unit suite: 14 passed", "manual curl POST /orders -> 500"],
            existing_relevant_harness=["pytest unit suite"],
            hypotheses=["Unit tests always populate discount field and mock request validator"],
            suspected_harness_gap="inadequate_runtime_verification",
            root_cause_status="hypothesis",
        )
        saved, similar = self.store.save_incident(inc)
        self.assertEqual(similar, [])

        # Reload in a brand-new ProjectStore instance to verify cross-session persistence
        reloaded_store = ProjectStore(self.repo)
        reloaded = reloaded_store.get_incident(saved["incident_id"])
        self.assertEqual(reloaded["facts"]["user_reported_symptom"], inc["facts"]["user_reported_symptom"])
        self.assertEqual(reloaded["analysis"]["root_cause_status"], "hypothesis")
        self.assertEqual(reloaded["analysis"]["root_cause"]["statement"], "")

    # Scenario 2: User corrects an architectural decision
    def test_02_architectural_decision_correction(self) -> None:
        inc = new_incident(
            project_id="sample-service",
            coding_agent="codex",
            trigger="human_architectural_correction",
            category="architectural_correction",
            classification="missing_harness_capability",
            severity="medium",
            user_reported_symptom="Agent imported repository SQL layer directly inside HTTP controller",
            expected_behavior="HTTP handlers call service layer only; no direct DB imports in api/",
            actual_behavior="src/api/users.py imported src/db/queries.py directly",
            affected_components=["src/api/users.py", "src/db/queries.py"],
            evidence_refs=["PR review comment on src/api/users.py:12"],
            hypotheses=["Module boundary convention is undocumented and not lint-checked"],
            suspected_harness_gap="missing_architectural_constraint",
            root_cause_status="hypothesis",
            harness_engineering_concepts=["feedforward_guides", "executable_architecture_constraints"],
        )
        saved, _ = self.store.save_incident(inc)
        self.assertEqual(saved["category"], "architectural_correction")
        self.assertEqual(saved["analysis"]["suspected_harness_gap"], "missing_architectural_constraint")

    # Scenario 3: Expected TDD red test should not create unnecessary incidents
    def test_03_tdd_red_test_excluded_by_capture_criteria(self) -> None:
        criteria_path = canonical_skills_root() / "observe" / "references" / "capture-criteria.md"
        text = criteria_path.read_text(encoding="utf-8")
        self.assertIn("Expected red tests during normal TDD", text)
        self.assertIn("DO NOT Capture", text)
        # Store remains completely clean (no automatic background hook capturing routine failures)
        self.assertEqual(self.store.list_incidents(), [])
        report = build_pre_audit_report(self.store)
        self.assertEqual(report["default_recommendation"], "no_action_no_incidents")

    # Scenario 4: Normal isolated software bug does not justify a harness change
    def test_04_isolated_software_bug_recommends_no_harness_change(self) -> None:
        inc = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_bug",
            category="runtime_bug",
            classification="ordinary_software_defect",
            severity="low",
            user_reported_symptom="Off-by-one pagination slice on page 2",
            expected_behavior="Page 2 returns items 10..19",
            actual_behavior="Page 2 returned items 11..20",
            affected_components=["src/pagination.py"],
            suspected_harness_gap="none",
            root_cause_status="verified",
            root_cause_statement="Offset computed as page * limit + 1 instead of page * limit",
            root_cause_verification_evidence=["src/pagination.py:18 unit repro"],
        )
        saved, _ = self.store.save_incident(inc)
        report = build_pre_audit_report(self.store)
        self.assertEqual(report["default_recommendation"], "no_harness_change_likely_sufficient")

        # If someone tries to propose adding a harness capability for an isolated software defect,
        # anti-bloat evaluator flags it.
        overkill = new_improvement(
            project_id="sample-service",
            motivating_incidents=[saved["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="reusable_workflow",
            original_problem="Off-by-one bug",
            baseline_evidence=[saved["incident_id"]],
            intervention="Add pagination review skill",
            expected_outcome="No off-by-one errors",
            verification_procedure="Manual check",
            rollback_criteria="Remove if unused",
            estimated_cost="medium",
        )
        warnings = evaluate_proposal_proportion(overkill, self.store.list_incidents())
        self.assertTrue(any("ordinary_software_defect" in w for w in warnings))

    # Scenario 5: Multiple incidents suggest a recurring verification gap
    def test_05_recurring_verification_gap_detected_by_audit(self) -> None:
        i1 = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_runtime_bug",
            category="verification_gap",
            classification="deficient_existing_harness",
            severity="medium",
            user_reported_symptom="Auth login fails when optional trace header missing",
            expected_behavior="200 OK",
            actual_behavior="500 KeyError in auth middleware",
            affected_components=["src/api/auth.py"],
            suspected_harness_gap="inadequate_runtime_verification",
            root_cause_status="hypothesis",
            hypotheses=["Middleware mocked in unit tests"],
        )
        i2 = new_incident(
            project_id="sample-service",
            coding_agent="codex",
            trigger="user_reported_runtime_bug",
            category="verification_gap",
            classification="deficient_existing_harness",
            severity="medium",
            user_reported_symptom="Billing webhook rejects valid HMAC signature in staging",
            expected_behavior="200 Accepted for valid signature",
            actual_behavior="401 Unauthorized because body middleware consumed stream",
            affected_components=["src/api/webhook.py"],
            suspected_harness_gap="inadequate_runtime_verification",
            root_cause_status="hypothesis",
            hypotheses=["Webhook tests call handler directly without HTTP middleware"],
        )
        s1, _ = self.store.save_incident(i1)
        s2, _ = self.store.save_incident(i2)

        report = build_pre_audit_report(self.store)
        self.assertEqual(report["default_recommendation"], "audit_candidates_present")
        gap_patterns = [
            p
            for p in report["recurring_patterns"]
            if p["dimension"] == "suspected_harness_gap"
            and p["key"] == "inadequate_runtime_verification"
        ]
        self.assertEqual(len(gap_patterns), 1)
        self.assertEqual(set(gap_patterns[0]["incident_ids"]), {s1["incident_id"], s2["incident_id"]})

    # Scenario 6: Two similar reports describe the same underlying incident
    def test_06_duplicate_report_detection_and_append(self) -> None:
        first = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_bug",
            category="verification_gap",
            user_reported_symptom="Checkout endpoint crashes with 500 when coupon code is null",
            expected_behavior="Checkout succeeds with zero discount when coupon is null",
            actual_behavior="AttributeError on coupon.strip() causes HTTP 500",
            affected_components=["src/api/checkout.py"],
            evidence_refs=["manual curl POST /checkout -> 500"],
        )
        saved_first, _ = self.store.save_incident(first)

        second = new_incident(
            project_id="sample-service",
            coding_agent="codex",
            trigger="user_reported_bug",
            category="verification_gap",
            user_reported_symptom="Checkout endpoint returns 500 error when coupon code is null",
            expected_behavior="Checkout should succeed with no discount for null coupon",
            actual_behavior="HTTP 500 AttributeError in checkout handler on null coupon",
            affected_components=["src/api/checkout.py"],
            evidence_refs=["staging log trace #991"],
        )
        with self.assertRaises(DuplicateIncidentError) as ctx:
            self.store.save_incident(second)
        self.assertEqual(ctx.exception.matches[0]["incident_id"], saved_first["incident_id"])

        # Preferred path: append evidence to existing incident instead of duplicating
        updated = self.store.update_incident(
            saved_first["incident_id"],
            lambda r: r["facts"]["evidence_refs"].append("staging log trace #991"),
        )
        self.assertEqual(len(self.store.list_incidents()), 1)
        self.assertIn("staging log trace #991", updated["facts"]["evidence_refs"])

        # Force-new path: links related incident explicitly
        saved_second, similar = self.store.save_incident(second, force_new=True)
        self.assertTrue(len(similar) >= 1)
        self.assertIn(saved_first["incident_id"], saved_second["links"]["related_incidents"])

    # Scenario 7: Suspected root cause incorrectly presented as confirmed
    def test_07_unverified_root_cause_blocked_from_verified_status(self) -> None:
        # 7a: verified without verification_evidence -> rejected
        with self.assertRaises(ValidationError) as ctx1:
            new_incident(
                project_id="sample-service",
                coding_agent="claude-code",
                trigger="user_reported_bug",
                category="runtime_bug",
                user_reported_symptom="Cache returns stale user profile",
                expected_behavior="Updated profile returned after PATCH",
                actual_behavior="Old profile returned for 60 seconds",
                root_cause_status="verified",
                root_cause_statement="Probably Redis TTL is too high",
                root_cause_verification_evidence=[],
            )
        self.assertIn("verification_evidence", str(ctx1.exception))

        # 7b: putting suspected root cause into root_cause.statement while hypothesis -> rejected
        with self.assertRaises(ValidationError) as ctx2:
            new_incident(
                project_id="sample-service",
                coding_agent="claude-code",
                trigger="user_reported_bug",
                category="runtime_bug",
                user_reported_symptom="Cache returns stale user profile",
                expected_behavior="Updated profile returned after PATCH",
                actual_behavior="Old profile returned for 60 seconds",
                root_cause_status="hypothesis",
                root_cause_statement="Probably Redis TTL is too high",
            )
        self.assertIn("analysis.hypotheses", str(ctx2.exception))

        # 7c: properly verified WITH evidence -> accepted
        valid = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_bug",
            category="runtime_bug",
            user_reported_symptom="Cache returns stale user profile",
            expected_behavior="Updated profile returned after PATCH",
            actual_behavior="Old profile returned for 60 seconds",
            root_cause_status="verified",
            root_cause_statement="PATCH handler omitted cache.delete(user_id)",
            root_cause_verification_evidence=["tests/test_profile_cache.py fails before fix, passes after"],
        )
        self.assertEqual(valid["analysis"]["root_cause_status"], "verified")

    # Scenario 8: Project already has a relevant skill or verification tool
    def test_08_existing_project_skill_and_verification_discovered(self) -> None:
        (self.repo / "CLAUDE.md").write_text("# Existing rules\nRun pytest before finishing.\n", encoding="utf-8")
        (self.repo / "pyproject.toml").write_text("[tool.ruff]\nline-length = 100\n", encoding="utf-8")
        (self.repo / "tests").mkdir()
        existing_skill = self.repo / ".claude" / "skills" / "api-smoke-check"
        existing_skill.mkdir(parents=True)
        (existing_skill / "SKILL.md").write_text(
            "---\nname: api-smoke-check\ndescription: Run HTTP smoke checks against local server.\n---\n# Body\n",
            encoding="utf-8",
        )

        inc = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_bug",
            category="verification_gap",
            classification="deficient_existing_harness",
            user_reported_symptom="Endpoint broken despite existing smoke skill",
            expected_behavior="Smoke check catches 500 error",
            actual_behavior="Agent never ran existing api-smoke-check skill",
            existing_relevant_harness=["api-smoke-check skill", "tests/"],
            suspected_harness_gap="ineffective_skill",
        )
        saved, _ = self.store.save_incident(inc)

        report = build_pre_audit_report(self.store)
        skill_names = [s["name"] for s in report["existing_harness"]["skills"]]
        self.assertIn("api-smoke-check", skill_names)
        self.assertIn("pyproject.toml", report["existing_harness"]["verification_files"])
        self.assertIn("tests", report["existing_harness"]["verification_dirs"])

        # Proposing a brand new capability when one already exists triggers warning
        imp = new_improvement(
            project_id="sample-service",
            motivating_incidents=[saved["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="reusable_workflow",
            original_problem="Smoke checks skipped",
            baseline_evidence=[saved["incident_id"]],
            existing_relevant_capabilities=["api-smoke-check skill"],
            simpler_alternatives=["Improve trigger description of api-smoke-check"],
            intervention="Create a second HTTP verification skill",
            expected_outcome="Agent runs smoke check",
            verification_procedure="Run skill",
            rollback_criteria="Delete duplicate skill",
        )
        warnings = evaluate_proposal_proportion(imp, self.store.list_incidents())
        self.assertTrue(any("Existing relevant capabilities" in w for w in warnings))

    # Scenario 9: Audit recommends an unnecessarily complex capability
    def test_09_audit_flags_overly_complex_proposal(self) -> None:
        inc = new_incident(
            project_id="sample-service",
            coding_agent="codex",
            trigger="user_reported_friction",
            category="convention_violation",
            classification="unverified_hypothesis",
            severity="low",
            user_reported_symptom="Single commit used camelCase in one Python helper",
            expected_behavior="snake_case naming",
            actual_behavior="camelCase function name",
            root_cause_status="hypothesis",
            hypotheses=["Agent copied naming from frontend JSON payload"],
        )
        saved, _ = self.store.save_incident(inc)
        bloated = new_improvement(
            project_id="sample-service",
            motivating_incidents=[saved["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="project_cli_tool",
            original_problem="One camelCase helper name",
            baseline_evidence=[saved["incident_id"]],
            simpler_alternatives=[],
            intervention="Build custom AST microservice + daemon to score naming style",
            expected_outcome="Zero camelCase names",
            verification_procedure="Run daemon",
            rollback_criteria="Tear down service",
            estimated_cost="high",
            priority="low",
        )
        warnings = evaluate_proposal_proportion(bloated, self.store.list_incidents())
        self.assertGreaterEqual(len(warnings), 3)
        joined = " ".join(warnings)
        self.assertIn("simpler_alternatives", joined)
        self.assertIn("High-cost intervention", joined)
        self.assertIn("unverified hypotheses", joined)

    # Scenario 10: Regression test confirms approved improvement vs real-world observation & export
    def test_10_improvement_approval_regression_and_real_world_separation(self) -> None:
        inc = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_runtime_bug",
            category="verification_gap",
            classification="deficient_existing_harness",
            severity="high",
            user_reported_symptom="Middleware crashes when header omitted",
            expected_behavior="200 OK",
            actual_behavior="500 KeyError",
            suspected_harness_gap="inadequate_runtime_verification",
            root_cause_status="hypothesis",
            hypotheses=["Unit tests mock middleware"],
            harness_engineering_concepts=["feedback_sensors"],
        )
        saved_inc, _ = self.store.save_incident(inc)

        imp = new_improvement(
            project_id="sample-service",
            motivating_incidents=[saved_inc["incident_id"]],
            outcome_type="improve_existing_capability",
            intervention_type="regression_test",
            original_problem="Unit tests bypass middleware",
            baseline_evidence=[saved_inc["incident_id"]],
            existing_relevant_capabilities=["pytest suite"],
            simpler_alternatives=["Add CLAUDE.md note"],
            intervention="Add TestClient middleware integration smoke test",
            expected_outcome="Catch missing-header KeyError before completion",
            verification_procedure="pytest tests/test_middleware_smoke.py",
            rollback_criteria="Remove if >3s or flaky",
            estimated_cost="low",
            priority="high",
            harness_engineering_concepts=["feedback_sensors"],
        )
        saved_imp = self.store.save_improvement(imp)

        # Cannot implement before human approval
        with self.assertRaises(ValidationError):
            self.store.update_improvement(
                saved_imp["improvement_id"],
                lambda r: r.__setitem__("status", "implemented"),
            )

        # Approve -> Implement
        self.store.update_improvement(
            saved_imp["improvement_id"],
            lambda r: (
                r["human_decision"].update({"decision": "approved", "decided_at": utc_now_iso()}),
                r.__setitem__("status", "approved"),
            ),
        )
        self.store.update_improvement(
            saved_imp["improvement_id"],
            lambda r: r.__setitem__("status", "implemented"),
        )

        # Cannot jump to observed_effective without real_world_observations
        with self.assertRaises(ValidationError):
            self.store.update_improvement(
                saved_imp["improvement_id"],
                lambda r: (
                    r["validation"].update(
                        {"regression_evidence": ["pytest ok"], "actual_results": "1 passed"}
                    ),
                    r.__setitem__("status", "observed_effective"),
                ),
            )

        # Record regression_verified first
        self.store.update_improvement(
            saved_imp["improvement_id"],
            lambda r: (
                r["validation"].update(
                    {
                        "regression_verified_at": utc_now_iso(),
                        "regression_evidence": ["pytest tests/test_middleware_smoke.py: fail pre-fix, pass post-fix"],
                        "actual_results": "Detects missing header KeyError in 0.3s",
                    }
                ),
                r.__setitem__("status", "regression_verified"),
            ),
        )

        # Export at regression_verified -> MUST NOT claim locally_validated yet!
        lesson_pre = build_engineering_lesson(self.store, saved_imp["improvement_id"], sanitize=True)
        self.assertEqual(lesson_pre["validation_scope"], "regression_checked")
        self.assertEqual(lesson_pre["lesson_scope"], "project_specific_observation")
        self.assertTrue(lesson_pre["competency_inference_disallowed"])
        self.assertEqual(lesson_pre["provenance"]["source_project_id"], "<REDACTED_PROJECT>")

        # Record real-world effectiveness observation -> upgrades export to locally_validated
        self.store.update_improvement(
            saved_imp["improvement_id"],
            lambda r: (
                r["validation"].update(
                    {
                        "real_world_observed_at": utc_now_iso(),
                        "real_world_observations": ["Caught 1 regression before PR across next 4 endpoint tasks"],
                    }
                ),
                r.__setitem__("status", "observed_effective"),
            ),
        )
        lesson_post = build_engineering_lesson(self.store, saved_imp["improvement_id"], sanitize=True)
        self.assertEqual(lesson_post["validation_scope"], "locally_validated")
        self.assertEqual(lesson_post["lesson_scope"], "generalizable_candidate")
        self.assertIn(saved_inc["incident_id"], lesson_post["provenance"]["source_incident_ids"])

    # Scenario 11: Two repositories maintain separate incident histories
    def test_11_two_repositories_maintain_separate_histories(self) -> None:
        repo_a = Path(self._tmp.name) / "repo-alpha"
        repo_b = Path(self._tmp.name) / "repo-beta"
        repo_a.mkdir()
        repo_b.mkdir()
        store_a = ProjectStore(repo_a)
        store_b = ProjectStore(repo_b)

        inc_a = new_incident(
            project_id="repo-alpha",
            coding_agent="claude-code",
            trigger="manual",
            category="runtime_bug",
            user_reported_symptom="Alpha DB pool exhaustion",
            expected_behavior="Pool releases idle connections",
            actual_behavior="Connections leak on timeout",
        )
        inc_b = new_incident(
            project_id="repo-beta",
            coding_agent="codex",
            trigger="manual",
            category="repeated_knowledge",
            user_reported_symptom="Beta requires buf generate after proto edits",
            expected_behavior="Agent runs buf generate automatically",
            actual_behavior="Stale pb.go files committed",
        )
        sa, _ = store_a.save_incident(inc_a)
        sb, _ = store_b.save_incident(inc_b)

        self.assertEqual([i["incident_id"] for i in store_a.list_incidents()], [sa["incident_id"]])
        self.assertEqual([i["incident_id"] for i in store_b.list_incidents()], [sb["incident_id"]])
        self.assertEqual(store_a.get_project_id(), "repo-alpha")
        self.assertEqual(store_b.get_project_id(), "repo-beta")

    # Scenario 12: Sensitive information appears in an incident source
    def test_12_sensitive_information_blocked_and_redacted(self) -> None:
        fake_key = "sk-proj-1234567890abcdefghijklmnop"
        fake_gh = "ghp_1234567890abcdefghij1234567890abcd"
        inc = new_incident(
            project_id="sample-service",
            coding_agent="claude-code",
            trigger="user_reported_bug",
            category="recurring_env_issue",
            user_reported_symptom=f"Auth call failed using key {fake_key}",
            expected_behavior="Authenticated request succeeds",
            actual_behavior=f"401 with token {fake_gh} and postgres://admin:s3cr3tpass@db.internal/app",
            evidence_refs=["Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature123456"],
        )

        # Blocked by default; error must NOT leak raw secret value
        with self.assertRaises(SensitiveDataError) as ctx:
            self.store.save_incident(inc, redact=False)
        self.assertNotIn(fake_key, str(ctx.exception))
        self.assertNotIn("s3cr3tpass", str(ctx.exception))
        self.assertIn("anthropic_or_openai_key", str(ctx.exception))

        # Redacted mode sanitizes and records redactions_applied
        saved, _ = self.store.save_incident(inc, redact=True)
        raw_disk = self.store.incident_path(saved["incident_id"]).read_text(encoding="utf-8")
        self.assertNotIn(fake_key, raw_disk)
        self.assertNotIn(fake_gh, raw_disk)
        self.assertNotIn("s3cr3tpass", raw_disk)
        self.assertIn("[REDACTED:anthropic_or_openai_key]", raw_disk)
        self.assertIn("[REDACTED:url_credentials]", raw_disk)
        self.assertTrue(len(saved["redactions_applied"]) >= 3)

    # Scenario 13: Skill discovery diagnostics, safe install, rollback, and manual fallback
    def test_13_skill_discovery_diagnostics_and_manual_fallback(self) -> None:
        # Before install: doctor reports incomplete file_discovery + unverified runtime activation
        pre_doc = run_doctor(self.repo)
        self.assertEqual(pre_doc["providers"]["claude"]["file_discovery"]["status"], "incomplete")
        self.assertEqual(pre_doc["providers"]["codex"]["file_discovery"]["status"], "incomplete")
        self.assertEqual(
            pre_doc["providers"]["claude"]["automatic_activation"]["status"],
            "unverified_requires_live_trial",
        )
        self.assertIn(
            "/harness-improvement-loop:observe",
            pre_doc["providers"]["claude"]["automatic_activation"]["manual_fallback"],
        )
        self.assertIn(
            "$observe",
            pre_doc["providers"]["codex"]["automatic_activation"]["manual_fallback"],
        )

        # Pre-existing CLAUDE.md must be preserved and restorable on rollback
        original_claude = "# Existing Project Guide\nKeep tests fast.\n"
        (self.repo / "CLAUDE.md").write_text(original_claude, encoding="utf-8")

        # Preview mode makes zero changes
        preview = install_into_project(self.repo, ["claude", "codex"], preview=True)
        self.assertTrue(preview["preview"])
        self.assertEqual((self.repo / "CLAUDE.md").read_text(encoding="utf-8"), original_claude)
        self.assertFalse((self.repo / ".claude" / "skills" / "observe").exists())

        # Apply install
        applied = install_into_project(self.repo, ["claude", "codex"], preview=False)
        self.assertFalse(applied["preview"])
        for sname in ("observe", "audit", "improve"):
            self.assertTrue((self.repo / ".claude" / "skills" / sname / "SKILL.md").is_file())
            self.assertTrue((self.repo / ".agents" / "skills" / sname / "SKILL.md").is_file())
        self.assertIn("Keep tests fast.", (self.repo / "CLAUDE.md").read_text(encoding="utf-8"))

        # Doctor now reports file_discovery=pass for claude & codex, while activation stays unverified
        post_doc = run_doctor(self.repo)
        self.assertEqual(post_doc["providers"]["claude"]["file_discovery"]["status"], "pass")
        self.assertEqual(post_doc["providers"]["codex"]["file_discovery"]["status"], "pass")
        self.assertEqual(post_doc["providers"]["gemini"]["file_discovery"]["status"], "incomplete")
        self.assertEqual(
            post_doc["providers"]["claude"]["behavioral_compliance"]["status"],
            "unverified_requires_live_trial",
        )

        # Rollback cleanly restores CLAUDE.md and removes created AGENTS.md + skill links
        rb = rollback_installation(self.repo, applied["backup_id"])
        self.assertIn("CLAUDE.md", rb["restored_modified_files"])
        self.assertEqual((self.repo / "CLAUDE.md").read_text(encoding="utf-8"), original_claude)
        self.assertFalse((self.repo / "AGENTS.md").exists())
        self.assertFalse((self.repo / ".claude" / "skills" / "observe").exists())

    # Scenario 15: Coexistence rollback preserves sibling blocks, install writes .gitignore,
    # and export-lesson downgrades regressed improvements & redacts path/name/email variants
    def test_15_coexistence_rollback_and_export_guards(self) -> None:
        sibling_block = "# >>> personal-harness-mentor >>>\nProduct agent mentorship.\n# <<< personal-harness-mentor <<<\n"
        (self.repo / "AGENTS.md").write_text("# Base\n" + sibling_block, encoding="utf-8")
        applied = install_into_project(self.repo, ["codex"], preview=False, hil_cmd="hil")
        self.assertTrue((self.repo / ".harness-loop" / ".gitignore").is_file())
        # Simulate sibling tool rolling back its own block before HIL rolls back
        after_sibling_rb = (self.repo / "AGENTS.md").read_text(encoding="utf-8").replace(sibling_block, "")
        (self.repo / "AGENTS.md").write_text(after_sibling_rb, encoding="utf-8")
        rollback_installation(self.repo, applied["backup_id"])
        final_agents = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn("personal-harness-mentor", final_agents)
        self.assertNotIn("<!-- HIL:BEGIN -->", final_agents)
        self.assertIn("# Base", final_agents)

        # Export-lesson downgrades when post-fix recurrence exists and redacts /Volumes, underscore variants & emails
        inc1, _ = self.store.save_incident(
            new_incident(
                project_id="sample-service",
                coding_agent="codex",
                trigger="human_review",
                category="verification_gap",
                user_reported_symptom="Skipped crash test in /Volumes/Work/sample_service",
                expected_behavior="Run crash test",
                actual_behavior="Omitted crash test (flagged by dev@corp.internal)",
                failure_modes=["custom:missing_crash_test"],
            )
        )
        imp = self.store.save_improvement(
            new_improvement(
                project_id="sample-service",
                motivating_incidents=[inc1["incident_id"]],
                outcome_type="improve_existing_capability",
                intervention_type="targeted_verification_workflow",
                original_problem="Missing crash test in /Volumes/Work/sample_service (owner dev@corp.internal)",
                baseline_evidence=[inc1["incident_id"]],
                simpler_alternatives=["PR checklist"],
                intervention="Add make test-crash",
                expected_outcome="Zero skipped crash tests",
                verification_procedure="make test-crash",
                rollback_criteria="Remove target",
            )
        )
        _run_hil(["improve", "decide", imp["improvement_id"], "--root", str(self.repo), "--decision", "approved"])
        _run_hil(["improve", "mark-implemented", imp["improvement_id"], "--root", str(self.repo)])
        _run_hil(
            [
                "improve", "verify-regression", imp["improvement_id"],
                "--root", str(self.repo), "--evidence", "ok", "--results", "ok",
            ]
        )
        # Default verdict of `improve observe` must NOT auto-promote to observed_effective
        r_def = _run_hil(
            [
                "improve", "observe", imp["improvement_id"],
                "--root", str(self.repo), "--observation", "1 session", "--json",
            ]
        )
        self.assertEqual(r_def.returncode, 0, r_def.stderr)
        self.assertEqual(json.loads(r_def.stdout)["status"], "regression_verified")

        # Explicitly mark effective, then record a post-fix recurrence -> export must downgrade!
        _run_hil(
            [
                "improve", "observe", imp["improvement_id"],
                "--root", str(self.repo), "--observation", "3 sessions", "--verdict", "effective",
            ]
        )
        rec2 = new_incident(
            project_id="sample-service",
            coding_agent="codex",
            trigger="human_review",
            category="verification_gap",
            user_reported_symptom="Skipped crash test again after fix",
            expected_behavior="Run crash test",
            actual_behavior="Omitted crash test",
            failure_modes=["custom:missing_crash_test"],
        )
        rec2["timestamp"] = "2099-01-01T10:00:00Z"
        self.store.save_incident(rec2, force_new=True)
        lesson = build_engineering_lesson(self.store, imp["improvement_id"], sanitize=True)
        self.assertEqual(lesson["validation_scope"], "regressed_observation")
        self.assertEqual(lesson["lesson_scope"], "project_specific_observation")
        self.assertEqual(lesson["confidence"], "low")
        self.assertNotIn("/Volumes/Work", lesson["engineering_problem"])
        self.assertNotIn("sample_service", lesson["engineering_problem"])
        self.assertNotIn("dev@corp.internal", lesson["engineering_problem"])

    # Scenario 14: End-to-end CLI invocation & overhead measurement
    def test_14_cli_end_to_end_and_overhead_measurement(self) -> None:
        r_init = _run_hil(["init", "--root", str(self.repo), "--json"])
        self.assertEqual(r_init.returncode, 0, r_init.stderr)

        r_cap = _run_hil(
            [
                "capture",
                "--root",
                str(self.repo),
                "--agent",
                "claude-code",
                "--trigger",
                "manual",
                "--category",
                "verification_gap",
                "--symptom",
                "Migration script missed index creation",
                "--expected",
                "Index exists after migration",
                "--actual",
                "Table scan in staging",
                "--hypothesis",
                "Migration tests run against SQLite instead of Postgres",
                "--gap",
                "inadequate_runtime_verification",
                "--root-cause-status",
                "hypothesis",
                "--json",
            ]
        )
        self.assertEqual(r_cap.returncode, 0, r_cap.stderr)
        inc_id = json.loads(r_cap.stdout)["saved"]["incident_id"]

        r_list = _run_hil(["list", "--root", str(self.repo), "--json"])
        self.assertEqual(r_list.returncode, 0, r_list.stderr)
        self.assertEqual(len(json.loads(r_list.stdout)), 1)
        self.assertEqual(json.loads(r_list.stdout)[0]["incident_id"], inc_id)

        # Install claude & codex then measure overhead
        install_into_project(self.repo, ["claude", "codex"], preview=False, hil_cmd="hil")
        ov = measure_overhead(self.repo, skills_root=canonical_skills_root())
        self.assertIn("NOT billed API token measurements", ov["measurement_note"])
        # Each provider routing snippet should stay small (< 700 bytes)
        for instr in ov["always_loaded_instructions"]:
            self.assertLess(instr["hil_routing_bytes"], 700)
        psd = ov["plugin_skills_progressive_disclosure"]
        self.assertEqual(psd["skill_count"], 4)
        self.assertLess(psd["auto_eligible_level1_bytes"], 500)

    # Scenario 16: `hil show` supports LES/CAP IDs, path-traversal IDs are blocked, backups don't collide, doctor clarifies native plugin
    def test_16_show_les_cap_id_safety_unique_backups_and_doctor_note(self) -> None:
        # 1. `hil show` works for CAP-* from inventory and LES-* from saved lessons
        (self.repo / "CLAUDE.md").write_text("# Instructions\n", encoding="utf-8")
        r_inv = _run_hil(["inventory", "init", "--root", str(self.repo), "--json"])
        self.assertEqual(r_inv.returncode, 0, r_inv.stderr)
        inv_payload = json.loads(r_inv.stdout)
        caps = inv_payload.get("capabilities") or inv_payload.get("inventory", {}).get("capabilities", [])
        self.assertTrue(caps)
        cap_id = caps[0]["capability_id"]

        r_show_cap = _run_hil(["show", cap_id, "--root", str(self.repo)])
        self.assertEqual(r_show_cap.returncode, 0, r_show_cap.stderr)
        self.assertEqual(json.loads(r_show_cap.stdout)["capability_id"], cap_id)

        inc, _ = self.store.save_incident(
            new_incident(
                project_id="sample-service",
                coding_agent="claude-code",
                trigger="user_reported_runtime_bug",
                category="verification_gap",
                user_reported_symptom="Endpoint crash not covered by unit tests",
                expected_behavior="HTTP 200",
                actual_behavior="HTTP 500",
            )
        )
        imp = new_improvement(
            project_id="sample-service",
            motivating_incidents=[inc["incident_id"]],
            outcome_type="add_new_capability",
            intervention_type="regression_test",
            original_problem="Endpoint crash not covered by test",
            baseline_evidence=[inc["incident_id"]],
            intervention="Add regression test",
            expected_outcome="Catch regression in CI",
            verification_procedure="Run pytest",
            rollback_criteria="Revert if flaky",
        )
        self.store.save_improvement(imp)
        lesson = build_engineering_lesson(self.store, imp["improvement_id"], sanitize=True)
        self.store.save_lesson(lesson)

        r_show_les = _run_hil(["show", lesson["lesson_id"], "--root", str(self.repo)])
        self.assertEqual(r_show_les.returncode, 0, r_show_les.stderr)
        self.assertEqual(json.loads(r_show_les.stdout)["lesson_id"], lesson["lesson_id"])

        # 2. Path traversal record/backup IDs are rejected
        with self.assertRaises(ValidationError):
            self.store.incident_path("INC-/../project")
        with self.assertRaises(ValidationError):
            self.store.lesson_path("LES-..\\escape")
        with self.assertRaises(ValueError):
            rollback_installation(self.repo, "../escape")

        # 3. Consecutive installs within the same second create distinct backup IDs
        first = install_into_project(self.repo, ["codex"], preview=False, hil_cmd="hil")
        second = install_into_project(self.repo, ["codex"], preview=False, hil_cmd="hil")
        self.assertNotEqual(first["backup_id"], second["backup_id"])

        # 4. Doctor clarifies that project-local `.claude/skills` is optional when using native Claude Code plugin
        doc = run_doctor(self.repo)
        self.assertEqual(doc["providers"]["claude"]["file_discovery"]["status"], "incomplete")
        self.assertIn(
            "native Claude Code plugin",
            doc["providers"]["claude"]["file_discovery"].get("native_plugin_note", ""),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

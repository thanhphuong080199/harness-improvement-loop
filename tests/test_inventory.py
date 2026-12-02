"""Verification suite for the Initial Harness Inventory extension (all 8 criteria)."""

from __future__ import annotations

import hashlib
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

from harness_loop.audit import build_pre_audit_report, measure_overhead  # noqa: E402
from harness_loop.install import canonical_skills_root  # noqa: E402
from harness_loop.inventory import (  # noqa: E402
    collect_and_save_inventory,
    inventory_path,
    load_inventory,
    update_capability,
)
from harness_loop.models import new_incident  # noqa: E402
from harness_loop.store import ProjectStore  # noqa: E402


def _run_hil(args, cwd):
    return subprocess.run(
        [sys.executable, str(HIL_BIN), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


def _sha256_tree(root: Path, rel_paths: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for rel in rel_paths:
        p = root / rel
        if p.is_file():
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


class TestHarnessInventory(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.repo = self.tmp / "payments-api"
        self.repo.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _populate_sample_repo(self, target: Path) -> list[str]:
        files = {
            "CLAUDE.md": "# Project Rules\nRun pytest before finishing.\n",
            "AGENTS.md": "# Agent Guide\nKeep handlers thin.\n",
            "ARCHITECTURE.md": "# Architecture\nClean layered backend.\n",
            "Makefile": "test:\n\tpytest\n",
            "pyproject.toml": "[tool.ruff]\nline-length = 100\n[tool.mypy]\nstrict = true\n",
            "tests/test_health.py": "def test_ok(): assert True\n",
            ".github/workflows/ci.yml": "name: CI\non: [push]\n",
            "docker-compose.yml": "services:\n  db:\n    image: postgres:16\n",
            "HANDOFF.md": "# Session Handoff\n",
            ".mcp.json": json.dumps(
                {
                    "mcpServers": {
                        "postgres-local": {
                            "command": "npx",
                            "args": ["-y", "@modelcontextprotocol/server-postgres"],
                            "env": {
                                "API_KEY": "sk-proj-supersecret1234567890abcdef",
                                "DATABASE_URL": "postgres://admin:s3cr3tpass@localhost/app",
                            },
                        }
                    }
                }
            ),
            ".claude/skills/smoke-check/SKILL.md": (
                "---\nname: smoke-check\ndescription: Run local HTTP smoke checks.\n---\n# Smoke\n"
            ),
        }
        for rel, content in files.items():
            p = target / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return list(files.keys())

    # Criterion 1: Works before any incidents exist
    def test_01_inventory_works_before_any_incidents_exist(self) -> None:
        self._populate_sample_repo(self.repo)
        store = ProjectStore(self.repo)
        self.assertEqual(store.list_incidents(), [])

        r_init = _run_hil(["inventory", "init", "--json"], cwd=self.repo)
        self.assertEqual(r_init.returncode, 0, r_init.stderr)
        inv = json.loads(r_init.stdout)
        self.assertEqual(inv["project_id"], "payments-api")
        self.assertGreaterEqual(len(inv["capabilities"]), 8)
        self.assertTrue(inventory_path(store).is_file())
        # Private gitignore created automatically
        self.assertTrue((self.repo / ".harness-loop" / ".gitignore").is_file())
        # Discovery must NOT claim execution correctness
        for cap in inv["capabilities"]:
            self.assertEqual(cap["execution_verification_status"], "unverified")
            self.assertIsNone(cap["last_verified_at"])

    # Criterion 2: Existing capabilities discovered across categories without leaking secrets
    def test_02_existing_capabilities_discovered_without_leaking_secrets(self) -> None:
        self._populate_sample_repo(self.repo)
        store = ProjectStore(self.repo)
        inv = collect_and_save_inventory(store)

        cats_present = {c["category"] for c in inv["capabilities"] if c["discovery_status"] == "present"}
        for expected_cat in (
            "project_instructions",
            "architecture_docs",
            "skills_plugins_workflows",
            "dev_tools_and_scripts",
            "mcp_integrations",
            "architecture_constraints",
            "automated_tests",
            "ci_quality_gates",
            "observability_debugging",
            "task_and_handoff",
        ):
            self.assertIn(expected_cat, cats_present)

        # Verify MCP server name discovered, while secret env values are NEVER persisted on disk
        raw_inv = inventory_path(store).read_text(encoding="utf-8")
        self.assertIn("mcp:postgres-local", raw_inv)
        self.assertNotIn("sk-proj-supersecret", raw_inv)
        self.assertNotIn("s3cr3tpass", raw_inv)

    # Criterion 3: Different projects maintain separate inventories
    def test_03_different_projects_maintain_separate_inventories(self) -> None:
        repo_a = self.tmp / "service-a"
        repo_b = self.tmp / "service-b"
        repo_a.mkdir()
        repo_b.mkdir()
        (repo_a / "Makefile").write_text("all:\n\techo a\n", encoding="utf-8")
        (repo_b / "tsconfig.json").write_text("{}\n", encoding="utf-8")

        inv_a = collect_and_save_inventory(ProjectStore(repo_a))
        inv_b = collect_and_save_inventory(ProjectStore(repo_b))

        names_a = {c["name"] for c in inv_a["capabilities"]}
        names_b = {c["name"] for c in inv_b["capabilities"]}
        self.assertIn("Makefile", names_a)
        self.assertNotIn("tsconfig.json", names_a)
        self.assertIn("tsconfig.json", names_b)
        self.assertNotIn("Makefile", names_b)

    # Criterion 4: Unknown capabilities are not incorrectly classified as missing
    def test_04_unknown_capabilities_not_misclassified_as_missing(self) -> None:
        # Empty repo with user-level scope NOT inspected
        store = ProjectStore(self.repo)
        inv = collect_and_save_inventory(store, include_user=False)
        self.assertFalse(inv["user_level_inspected"])
        # Scopes that may live at user/runtime level must be 'unknown', NOT 'missing'
        self.assertEqual(inv["category_coverage"]["mcp_integrations"], "unknown")
        self.assertEqual(inv["category_coverage"]["skills_plugins_workflows"], "unknown")
        self.assertEqual(inv["category_coverage"]["observability_debugging"], "unknown")
        # Never auto-generates any backlog of improvements from empty categories
        self.assertEqual(store.list_improvements(), [])

        # Authorized user-level inspection discovers global plugins/instructions cleanly
        fake_home = self.tmp / "fake-home"
        (fake_home / ".claude").mkdir(parents=True)
        (fake_home / ".claude" / "CLAUDE.md").write_text("# Global rules\n", encoding="utf-8")
        (fake_home / ".claude" / "settings.json").write_text(
            json.dumps({"enabledPlugins": {"superpowers@superpowers-marketplace": True}}),
            encoding="utf-8",
        )
        inv_user = collect_and_save_inventory(store, include_user=True, user_home=fake_home)
        self.assertTrue(inv_user["user_level_inspected"])
        global_names = {c["name"] for c in inv_user["capabilities"] if c["scope"] == "global"}
        self.assertIn("~/.claude/CLAUDE.md", global_names)
        self.assertIn("global-plugin:superpowers@superpowers-marketplace", global_names)

    # Criterion 5: Audit references existing persisted capability records
    def test_05_audit_references_existing_capability_records(self) -> None:
        self._populate_sample_repo(self.repo)
        store = ProjectStore(self.repo)
        inc, _ = store.save_incident(
            new_incident(
                project_id="payments-api",
                coding_agent="claude-code",
                trigger="user_reported_runtime_bug",
                category="verification_gap",
                classification="deficient_existing_harness",
                user_reported_symptom="Endpoint broke despite existing smoke-check skill",
                expected_behavior="Smoke check catches 500",
                actual_behavior="Agent did not invoke smoke-check skill",
                existing_relevant_harness=["smoke-check", "tests/"],
                suspected_harness_gap="ineffective_skill",
            )
        )
        collect_and_save_inventory(store)

        report = build_pre_audit_report(store)
        inv_sum = report["inventory_summary"]
        self.assertTrue(inv_sum["initialized"])
        smoke_caps = [c for c in inv_sum["capabilities"] if "smoke-check" in c["name"]]
        self.assertEqual(len(smoke_caps), 1)
        self.assertIn(inc["incident_id"], smoke_caps[0]["related_incidents"])

    # Criterion 6: Refresh preserves stable IDs, verification status, and avoids duplication
    def test_06_refresh_preserves_stable_ids_and_avoids_duplication(self) -> None:
        self._populate_sample_repo(self.repo)
        store = ProjectStore(self.repo)
        inv1 = collect_and_save_inventory(store)
        ids_1 = [c["capability_id"] for c in inv1["capabilities"]]
        self.assertEqual(len(ids_1), len(set(ids_1)))

        # Manually verify execution & add effectiveness evidence for Makefile
        make_cap = next(c for c in inv1["capabilities"] if c["name"] == "Makefile")
        updated = update_capability(
            store,
            make_cap["capability_id"],
            execution_verification_status="verified_passing",
            add_effectiveness=["Caught lint/test failures in 3 PRs"],
        )
        self.assertEqual(updated["execution_verification_status"], "verified_passing")
        self.assertIsNotNone(updated["last_verified_at"])

        # Remove HANDOFF.md, then refresh -> stable IDs kept, zero duplicates, Makefile verification preserved, HANDOFF deprecated+stale
        (self.repo / "HANDOFF.md").unlink()
        inv2 = collect_and_save_inventory(store)
        ids_2 = [c["capability_id"] for c in inv2["capabilities"]]
        self.assertEqual(len(ids_2), len(set(ids_2)))
        self.assertEqual(set(ids_1), set(ids_2))

        make_after = next(c for c in inv2["capabilities"] if c["capability_id"] == make_cap["capability_id"])
        self.assertEqual(make_after["execution_verification_status"], "verified_passing")
        self.assertIn("Caught lint/test failures in 3 PRs", make_after["effectiveness_evidence"])
        self.assertFalse(make_after["stale"])

        handoff_after = next(c for c in inv2["capabilities"] if c["name"] == "HANDOFF.md")
        self.assertEqual(handoff_after["discovery_status"], "deprecated")
        self.assertTrue(handoff_after["stale"])

        # CLI inspect & show work cleanly
        r_insp = _run_hil(["inventory", "inspect", make_cap["capability_id"]], cwd=self.repo)
        self.assertEqual(r_insp.returncode, 0, r_insp.stderr)
        self.assertEqual(json.loads(r_insp.stdout)["capability_id"], make_cap["capability_id"])

    # Criterion 7: Inventory collection does not modify discovered configurations
    def test_07_inventory_collection_does_not_modify_discovered_configs(self) -> None:
        rel_files = self._populate_sample_repo(self.repo)
        before_hashes = _sha256_tree(self.repo, rel_files)

        store = ProjectStore(self.repo)
        collect_and_save_inventory(store)
        collect_and_save_inventory(store)

        after_hashes = _sha256_tree(self.repo, rel_files)
        self.assertEqual(before_hashes, after_hashes)

    # Criterion 8: Zero extra auto-activation context overhead in ordinary coding sessions
    def test_08_zero_extra_auto_activation_overhead_in_ordinary_coding_sessions(self) -> None:
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        psd = ov["plugin_skills_progressive_disclosure"]
        auto_skills = [s for s in psd["skills"] if not s["disable_model_invocation"]]
        self.assertEqual([s["skill"] for s in auto_skills], ["observe"])
        self.assertEqual(psd["auto_eligible_level1_bytes"], 392)
        inv_skill = next(s for s in psd["skills"] if s["skill"] == "inventory")
        self.assertTrue(inv_skill["disable_model_invocation"])
        self.assertTrue(inv_skill["user_invocable"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

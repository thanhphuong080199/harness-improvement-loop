"""Verification suite for native Claude Code plugin packaging, workspace isolation, and CLI lifecycle."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
HIL_BIN = REPO_ROOT / "bin" / "hil"
sys.path.insert(0, str(SRC_DIR))

from harness_loop.audit import measure_overhead  # noqa: E402
from harness_loop.install import canonical_skills_root, inspect_plugin_package  # noqa: E402
from harness_loop.models import new_incident  # noqa: E402
from harness_loop.store import (  # noqa: E402
    ProjectStore,
    StoreError,
    detect_workspace_kind,
    inspect_workspace,
    resolve_project_root,
)


def _find_claude_bin() -> str | None:
    for candidate in ("/opt/homebrew/bin/claude", "/usr/local/bin/claude", shutil.which("claude")):
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _run_claude(claude_bin: str, args: list[str], fake_home: Path, cwd: Path | None = None):
    env = os.environ.copy()
    env["HOME"] = str(fake_home)
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    return subprocess.run(
        [claude_bin, *args],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _run_git(args: list[str], cwd: Path):
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


class TestClaudeCodePluginPackaging(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.claude_bin = _find_claude_bin()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_plugin_and_marketplace_manifests_valid_via_claude_cli(self) -> None:
        self.assertTrue((REPO_ROOT / ".claude-plugin" / "plugin.json").is_file())
        self.assertTrue((REPO_ROOT / ".claude-plugin" / "marketplace.json").is_file())
        if not self.claude_bin:
            self.skipTest("claude CLI not installed on host")

        fake_home = self.tmp / "home"
        fake_home.mkdir()
        for target in (".", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
            res = _run_claude(self.claude_bin, ["plugin", "validate", target], fake_home)
            self.assertEqual(res.returncode, 0, f"Validation failed for {target}:\n{res.stdout}\n{res.stderr}")
            self.assertIn("Validation passed", res.stdout)

    def test_02_skill_activation_policies_and_zero_hooks(self) -> None:
        pkg = inspect_plugin_package(REPO_ROOT)
        self.assertEqual(pkg["plugin_discovery"]["status"], "pass")
        self.assertEqual(pkg["plugin_discovery"]["plugin_name"], "harness-improvement-loop")
        self.assertFalse(pkg["plugin_discovery"]["has_hooks"])
        self.assertFalse(pkg["plugin_discovery"]["has_mcp_servers"])

        self.assertEqual(pkg["skill_discovery"]["status"], "pass")
        skills = pkg["skill_discovery"]["skills"]
        # observe: eligible for auto-activation + manual fallback
        self.assertFalse(skills["observe"]["disable_model_invocation"])
        self.assertTrue(skills["observe"]["user_invocable"])
        # audit & improve: explicitly user-invoked only
        self.assertTrue(skills["audit"]["disable_model_invocation"])
        self.assertTrue(skills["audit"]["user_invocable"])
        self.assertTrue(skills["improve"]["disable_model_invocation"])
        self.assertTrue(skills["improve"]["user_invocable"])
        # Honest separation of runtime verification layers
        self.assertEqual(pkg["automatic_activation"]["status"], "unverified_requires_live_trial")
        self.assertEqual(pkg["behavioral_compliance"]["status"], "unverified_requires_live_trial")

    def test_03_git_root_subdirectory_worktree_and_non_git_resolution(self) -> None:
        # 1. Real git repository + nested subdirectory
        repo = self.tmp / "main-repo"
        repo.mkdir()
        _run_git(["init"], repo)
        _run_git(["config", "user.email", "test@example.com"], repo)
        _run_git(["config", "user.name", "Test User"], repo)
        (repo / "README.md").write_text("# Main Repo\n", encoding="utf-8")
        _run_git(["add", "README.md"], repo)
        _run_git(["commit", "-m", "init"], repo)

        sub = repo / "services" / "billing"
        sub.mkdir(parents=True)

        prev_cwd = Path.cwd()
        try:
            os.chdir(sub)
            resolved_sub = resolve_project_root()
            self.assertEqual(resolved_sub, repo.resolve())
            self.assertEqual(detect_workspace_kind(resolved_sub), "git_repo")

            # 2. Real git worktree + subdirectory inside worktree
            wt = self.tmp / "feature-worktree"
            _run_git(["worktree", "add", "-b", "feat/x", str(wt)], repo)
            wt_sub = wt / "pkg"
            wt_sub.mkdir()
            os.chdir(wt_sub)
            resolved_wt = resolve_project_root()
            self.assertEqual(resolved_wt, wt.resolve())
            self.assertEqual(detect_workspace_kind(resolved_wt), "git_worktree")
            # Ensure worktree has a .git file (not dir) and gets its own isolated store
            self.assertTrue((wt / ".git").is_file())
            wt_store = ProjectStore(resolved_wt)
            meta = wt_store.init()
            self.assertEqual(meta["workspace_kind"], "git_worktree")
            self.assertFalse((repo / ".harness-loop").exists())

            # 3. Non-repository directory (no .git anywhere above inside tmp)
            non_git = self.tmp / "plain-folder"
            non_git.mkdir()
            os.chdir(non_git)
            resolved_ng = resolve_project_root()
            self.assertEqual(resolved_ng, non_git.resolve())
            self.assertEqual(detect_workspace_kind(resolved_ng), "non_git_dir")
        finally:
            os.chdir(prev_cwd)

    def test_04_plugin_cache_write_guard_blocks_all_plugin_dirs(self) -> None:
        # 1. Path under ~/.claude/plugins/cache/... must ALWAYS be blocked
        fake_cache = self.tmp / "home" / ".claude" / "plugins" / "cache" / "mkt" / "harness-improvement-loop" / "0.2.0"
        fake_cache.mkdir(parents=True)
        cache_store = ProjectStore(fake_cache)
        with self.assertRaises(StoreError) as ctx:
            cache_store.init()
        self.assertIn("plugin", str(ctx.exception).lower())
        self.assertFalse((fake_cache / ".harness-loop").exists())

        # 2. CLAUDE_PLUGIN_ROOT env var guard blocks accidental writes into plugin root
        fake_plugin_root = self.tmp / "plugin-dir"
        fake_plugin_root.mkdir()
        old_root = os.environ.get("CLAUDE_PLUGIN_ROOT")
        old_data = os.environ.get("CLAUDE_PLUGIN_DATA")
        try:
            os.environ["CLAUDE_PLUGIN_ROOT"] = str(fake_plugin_root)
            ws = inspect_workspace(str(fake_plugin_root))
            self.assertFalse(ws["workspace_safe_for_writes"])
            with self.assertRaises(StoreError):
                ProjectStore(fake_plugin_root).init()

            # 3. CLAUDE_PLUGIN_DATA env var guard blocks accidental writes into plugin data dir
            fake_plugin_data = self.tmp / "plugin-data"
            fake_plugin_data.mkdir()
            os.environ["CLAUDE_PLUGIN_DATA"] = str(fake_plugin_data)
            with self.assertRaises(StoreError):
                ProjectStore(fake_plugin_data).init()

            # 4. Separate active workspace succeeds cleanly even when CLAUDE_PLUGIN_ROOT is set
            active_repo = self.tmp / "active-app"
            active_repo.mkdir()
            meta = ProjectStore(active_repo).init()
            self.assertEqual(meta["project_id"], "active-app")
            self.assertTrue((active_repo / ".harness-loop" / "project.json").is_file())
            self.assertFalse((fake_plugin_root / ".harness-loop").exists())
        finally:
            if old_root is None:
                os.environ.pop("CLAUDE_PLUGIN_ROOT", None)
            else:
                os.environ["CLAUDE_PLUGIN_ROOT"] = old_root
            if old_data is None:
                os.environ.pop("CLAUDE_PLUGIN_DATA", None)
            else:
                os.environ["CLAUDE_PLUGIN_DATA"] = old_data

    def test_05_real_claude_cli_lifecycle_and_incident_data_preservation(self) -> None:
        if not self.claude_bin:
            self.skipTest("claude CLI not installed on host")

        # Copy plugin source to a temp directory so we can test a real version bump (0.2.0 -> 0.2.1)
        plugin_src = self.tmp / "plugin-src"
        shutil.copytree(
            REPO_ROOT,
            plugin_src,
            ignore=shutil.ignore_patterns("__pycache__", ".harness-loop", ".git"),
        )
        fake_home = self.tmp / "home"
        fake_home.mkdir()

        # 1. Add local marketplace & install at user scope
        r_add = _run_claude(self.claude_bin, ["plugin", "marketplace", "add", str(plugin_src)], fake_home)
        self.assertEqual(r_add.returncode, 0, r_add.stderr + r_add.stdout)

        r_ins = _run_claude(
            self.claude_bin,
            ["plugin", "install", "harness-improvement-loop@harness-improvement-loop-marketplace", "--scope", "user"],
            fake_home,
        )
        self.assertEqual(r_ins.returncode, 0, r_ins.stderr + r_ins.stdout)

        r_list = _run_claude(self.claude_bin, ["plugin", "list"], fake_home)
        self.assertIn("harness-improvement-loop@harness-improvement-loop-marketplace", r_list.stdout)
        self.assertIn("0.2.0", r_list.stdout)
        self.assertIn("enabled", r_list.stdout)

        # 2. Locate cached plugin binary & execute it against TWO separate repositories
        cached_root = (
            fake_home
            / ".claude"
            / "plugins"
            / "cache"
            / "harness-improvement-loop-marketplace"
            / "harness-improvement-loop"
            / "0.2.0"
        )
        cached_hil = cached_root / "bin" / "hil"
        self.assertTrue(cached_hil.is_file(), f"Cached hil not found at {cached_hil}")
        for sname in ("observe", "audit", "improve"):
            self.assertTrue((cached_root / "skills" / sname / "SKILL.md").is_file())

        repo_a = self.tmp / "repo-alpha"
        repo_b = self.tmp / "repo-beta"
        repo_a.mkdir()
        repo_b.mkdir()

        env_plugin = os.environ.copy()
        env_plugin["CLAUDE_PLUGIN_ROOT"] = str(cached_root)

        cap_a = subprocess.run(
            [
                sys.executable,
                str(cached_hil),
                "capture",
                "--agent",
                "claude-code",
                "--trigger",
                "user_reported_runtime_bug",
                "--category",
                "verification_gap",
                "--symptom",
                "Alpha endpoint fails on missing header",
                "--expected",
                "HTTP 200",
                "--actual",
                "HTTP 500",
                "--json",
            ],
            cwd=str(repo_a),
            env=env_plugin,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cap_a.returncode, 0, cap_a.stderr)
        inc_a_id = json.loads(cap_a.stdout)["saved"]["incident_id"]

        cap_b = subprocess.run(
            [
                sys.executable,
                str(cached_hil),
                "capture",
                "--agent",
                "claude-code",
                "--trigger",
                "human_architectural_correction",
                "--category",
                "architectural_correction",
                "--symptom",
                "Beta controller bypassed service layer",
                "--expected",
                "Controller calls service",
                "--actual",
                "Controller queried DB directly",
                "--json",
            ],
            cwd=str(repo_b),
            env=env_plugin,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cap_b.returncode, 0, cap_b.stderr)
        inc_b_id = json.loads(cap_b.stdout)["saved"]["incident_id"]

        # Verify total isolation and zero writes inside plugin cache
        self.assertEqual([i["incident_id"] for i in ProjectStore(repo_a).list_incidents()], [inc_a_id])
        self.assertEqual([i["incident_id"] for i in ProjectStore(repo_b).list_incidents()], [inc_b_id])
        self.assertFalse((cached_root / ".harness-loop").exists())

        # Attempting to run cached hil with cwd inside cached_root must fail cleanly
        cap_cache = subprocess.run(
            [sys.executable, str(cached_hil), "init"],
            cwd=str(cached_root),
            env=env_plugin,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(cap_cache.returncode, 0)
        self.assertFalse((cached_root / ".harness-loop").exists())

        # 3. Disable & re-enable
        r_dis = _run_claude(
            self.claude_bin,
            ["plugin", "disable", "harness-improvement-loop@harness-improvement-loop-marketplace"],
            fake_home,
        )
        self.assertEqual(r_dis.returncode, 0, r_dis.stderr)
        r_list2 = _run_claude(self.claude_bin, ["plugin", "list"], fake_home)
        self.assertIn("disabled", r_list2.stdout)

        r_en = _run_claude(
            self.claude_bin,
            ["plugin", "enable", "harness-improvement-loop@harness-improvement-loop-marketplace"],
            fake_home,
        )
        self.assertEqual(r_en.returncode, 0, r_en.stderr)

        # 4. Simulate version bump 0.2.0 -> 0.2.1 and run marketplace update + plugin update
        for rel in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
            p = plugin_src / rel
            p.write_text(p.read_text(encoding="utf-8").replace("0.2.0", "0.2.1"), encoding="utf-8")

        r_mu = _run_claude(
            self.claude_bin,
            ["plugin", "marketplace", "update", "harness-improvement-loop-marketplace"],
            fake_home,
        )
        self.assertEqual(r_mu.returncode, 0, r_mu.stderr + r_mu.stdout)

        r_upd = _run_claude(
            self.claude_bin,
            ["plugin", "update", "harness-improvement-loop@harness-improvement-loop-marketplace"],
            fake_home,
        )
        self.assertEqual(r_upd.returncode, 0, r_upd.stderr + r_upd.stdout)
        r_list3 = _run_claude(self.claude_bin, ["plugin", "list"], fake_home)
        self.assertIn("0.2.1", r_list3.stdout)

        # Incident data in both repos is 100% preserved after plugin update
        self.assertEqual(ProjectStore(repo_a).get_incident(inc_a_id)["incident_id"], inc_a_id)
        self.assertEqual(ProjectStore(repo_b).get_incident(inc_b_id)["incident_id"], inc_b_id)

        # 5. Uninstall plugin -> verify plugin gone, incident data STILL 100% preserved!
        r_un = _run_claude(
            self.claude_bin,
            ["plugin", "uninstall", "harness-improvement-loop@harness-improvement-loop-marketplace"],
            fake_home,
        )
        self.assertEqual(r_un.returncode, 0, r_un.stderr)
        r_list4 = _run_claude(self.claude_bin, ["plugin", "list"], fake_home)
        self.assertNotIn("harness-improvement-loop@", r_list4.stdout)

        self.assertEqual(ProjectStore(repo_a).get_incident(inc_a_id)["incident_id"], inc_a_id)
        self.assertEqual(ProjectStore(repo_b).get_incident(inc_b_id)["incident_id"], inc_b_id)

    def test_06_coexistence_with_mock_superpowers_and_ponytail_plugins(self) -> None:
        if not self.claude_bin:
            self.skipTest("claude CLI not installed on host")

        fake_home = self.tmp / "home"
        fake_home.mkdir()

        # Build minimal synthetic mock plugins representing Superpowers & Ponytail
        for mock_name, skill_name in (("superpowers", "brainstorming"), ("ponytail", "review")):
            mp = self.tmp / f"mock-{mock_name}"
            (mp / ".claude-plugin").mkdir(parents=True)
            (mp / "skills" / skill_name).mkdir(parents=True)
            (mp / ".claude-plugin" / "plugin.json").write_text(
                json.dumps({"name": mock_name, "version": "1.0.0", "description": f"Mock {mock_name}"}),
                encoding="utf-8",
            )
            (mp / ".claude-plugin" / "marketplace.json").write_text(
                json.dumps(
                    {
                        "name": f"{mock_name}-marketplace",
                        "owner": {"name": "Mock"},
                        "plugins": [{"name": mock_name, "source": "./", "description": f"Mock {mock_name}"}],
                    }
                ),
                encoding="utf-8",
            )
            (mp / "skills" / skill_name / "SKILL.md").write_text(
                f"---\nname: {skill_name}\ndescription: Mock {mock_name} skill.\n---\n# Mock\n",
                encoding="utf-8",
            )
            r1 = _run_claude(self.claude_bin, ["plugin", "marketplace", "add", str(mp)], fake_home)
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            r2 = _run_claude(
                self.claude_bin,
                ["plugin", "install", f"{mock_name}@{mock_name}-marketplace", "--scope", "user"],
                fake_home,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)

        # Now install harness-improvement-loop alongside both
        r_add = _run_claude(self.claude_bin, ["plugin", "marketplace", "add", str(REPO_ROOT)], fake_home)
        self.assertEqual(r_add.returncode, 0, r_add.stderr + r_add.stdout)
        r_ins = _run_claude(
            self.claude_bin,
            ["plugin", "install", "harness-improvement-loop@harness-improvement-loop-marketplace", "--scope", "user"],
            fake_home,
        )
        self.assertEqual(r_ins.returncode, 0, r_ins.stderr + r_ins.stdout)

        r_list = _run_claude(self.claude_bin, ["plugin", "list"], fake_home)
        self.assertIn("superpowers@superpowers-marketplace", r_list.stdout)
        self.assertIn("ponytail@ponytail-marketplace", r_list.stdout)
        self.assertIn("harness-improvement-loop@harness-improvement-loop-marketplace", r_list.stdout)

    def test_07_overhead_measurement_separates_auto_eligible_vs_manual_skills(self) -> None:
        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        psd = ov["plugin_skills_progressive_disclosure"]
        self.assertEqual(psd["skill_count"], 3)
        # Only `observe` is auto-eligible; `audit` and `improve` have disable-model-invocation: true
        auto_skills = [s["skill"] for s in psd["skills"] if not s["disable_model_invocation"]]
        manual_skills = sorted(s["skill"] for s in psd["skills"] if s["disable_model_invocation"])
        self.assertEqual(auto_skills, ["observe"])
        self.assertEqual(manual_skills, ["audit", "improve"])
        self.assertLess(psd["auto_eligible_level1_bytes"], 500)


if __name__ == "__main__":
    unittest.main(verbosity=2)

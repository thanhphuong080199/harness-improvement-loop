"""Tests for project-scoped Ponytail-style observe modes (auto/on, manual, off) and SessionStart banner."""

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

from harness_loop.audit import measure_overhead  # noqa: E402
from harness_loop.install import canonical_skills_root  # noqa: E402
from harness_loop.models import new_incident  # noqa: E402
from harness_loop.store import ObserveModeBlockedError, ProjectStore  # noqa: E402


def _run_hil(args, cwd, stdin_text=None, env=None):
    return subprocess.run(
        [sys.executable, str(HIL_BIN), *args],
        cwd=str(cwd),
        input=stdin_text,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _run_git(args, cwd):
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


class TestProjectObserveModeAndSessionStart(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.repo = self.tmp / "alpha-app"
        self.repo.mkdir()
        self.store = ProjectStore(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _sample_incident(self, symptom: str = "Post-completion auth crash") -> dict:
        return new_incident(
            project_id="alpha-app",
            coding_agent="claude-code",
            trigger="user_reported_runtime_bug",
            category="runtime_bug",
            user_reported_symptom=symptom,
            expected_behavior="HTTP 200",
            actual_behavior="HTTP 500",
        )

    # 1. Default when freshly installed is ON (auto), and reading/session-start preserves lazy init
    def test_01_default_on_auto_and_lazy_init_preserved(self) -> None:
        # Read mode & run session-start before `.harness-loop/` exists
        r_mode = _run_hil(["mode", "--json"], cwd=self.repo)
        self.assertEqual(r_mode.returncode, 0, r_mode.stderr)
        info = json.loads(r_mode.stdout)
        self.assertEqual(info["mode"], "auto")
        self.assertTrue(info["auto_eligible"])
        self.assertEqual(info["source"], "default")
        # True lazy init: reading mode must NOT create `.harness-loop/`
        self.assertFalse((self.repo / ".harness-loop").exists())

        r_ss = _run_hil(["session-start"], cwd=self.repo)
        self.assertEqual(r_ss.returncode, 0, r_ss.stderr)
        hook_out = json.loads(r_ss.stdout)
        self.assertIn("observe: ON (auto)", hook_out["systemMessage"])
        self.assertIn("alpha-app", hook_out["systemMessage"])
        self.assertEqual(hook_out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("observe_mode=auto", hook_out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("coding-agent development workflow", hook_out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("product AI agent", hook_out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("urgent incidents", hook_out["hookSpecificOutput"]["additionalContext"])
        # SessionStart hook is read-only and must NOT create `.harness-loop/`
        self.assertFalse((self.repo / ".harness-loop").exists())

    # 2. Project-scoped toggles (`off`, `manual`, `on`/`auto`) stay isolated across projects & shared across worktrees
    def test_02_project_scope_isolation_and_git_worktree_sharing(self) -> None:
        repo_a = self.tmp / "repo-a"
        repo_b = self.tmp / "repo-b"
        repo_a.mkdir()
        repo_b.mkdir()
        _run_git(["init"], repo_a)
        _run_git(["config", "user.email", "test@example.com"], repo_a)
        _run_git(["config", "user.name", "Test User"], repo_a)
        (repo_a / "README.md").write_text("# A\n", encoding="utf-8")
        _run_git(["add", "README.md"], repo_a)
        _run_git(["commit", "-m", "init"], repo_a)

        wt = self.tmp / "repo-a-wt"
        _run_git(["worktree", "add", "-b", "feat/x", str(wt)], repo_a)
        sub_wt = wt / "nested" / "dir"
        sub_wt.mkdir(parents=True)

        # Turn OFF in repo-a from inside a linked worktree subdirectory
        r_off = _run_hil(["mode", "off", "--json"], cwd=sub_wt)
        self.assertEqual(r_off.returncode, 0, r_off.stderr)
        self.assertEqual(json.loads(r_off.stdout)["mode"], "off")

        # repo-a primary root sees OFF; repo-b remains default ON (auto)
        r_a = _run_hil(["mode", "--json"], cwd=repo_a)
        r_b = _run_hil(["mode", "--json"], cwd=repo_b)
        self.assertEqual(json.loads(r_a.stdout)["mode"], "off")
        self.assertEqual(json.loads(r_b.stdout)["mode"], "auto")
        self.assertFalse((repo_b / ".harness-loop").exists())

        # Switch repo-a to manual, then back to on (alias for auto)
        r_man = _run_hil(["mode", "manual", "--json"], cwd=repo_a)
        self.assertEqual(json.loads(r_man.stdout)["mode"], "manual")
        self.assertFalse(json.loads(r_man.stdout)["auto_eligible"])

        r_on = _run_hil(["mode", "on", "--json"], cwd=repo_a)
        self.assertEqual(json.loads(r_on.stdout)["mode"], "auto")
        self.assertTrue(json.loads(r_on.stdout)["auto_eligible"])

    # 3. Deterministic capture enforcement across auto, manual, and off modes
    def test_03_deterministic_capture_enforcement_by_mode(self) -> None:
        # Mode = auto (default): auto-triggered capture succeeds
        saved, _ = self.store.save_incident(self._sample_incident("Auto capture in auto mode"), invocation_source="auto")
        self.assertTrue(saved["incident_id"].startswith("INC-"))

        # Mode = manual: auto-triggered capture is deterministically blocked, manual capture succeeds
        self.store.set_observe_mode("manual")
        with self.assertRaises(ObserveModeBlockedError) as ctx_man:
            self.store.save_incident(
                self._sample_incident("Stray auto capture while manual"),
                invocation_source="auto",
                force_new=True,
            )
        self.assertIn("Auto-observation is disabled", str(ctx_man.exception))

        saved_man, _ = self.store.save_incident(
            self._sample_incident("Explicit user manual capture"),
            invocation_source="manual",
            force_new=True,
        )
        self.assertTrue(saved_man["incident_id"].startswith("INC-"))

        # Mode = off: both auto and manual captures are blocked via CLI unless --allow-when-off is passed
        self.store.set_observe_mode("off")
        r_blocked = _run_hil(
            [
                "capture",
                "--agent",
                "claude-code",
                "--trigger",
                "manual",
                "--category",
                "runtime_bug",
                "--symptom",
                "Blocked while observe is off",
                "--expected",
                "OK",
                "--actual",
                "Fail",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_blocked.returncode, 2)
        self.assertIn("Observation is turned OFF", r_blocked.stderr)

        # Audit remains available even while observe_mode=off
        r_audit = _run_hil(["audit", "--json"], cwd=self.repo)
        self.assertEqual(r_audit.returncode, 0, r_audit.stderr)

        # Explicit --allow-when-off succeeds
        r_override = _run_hil(
            [
                "capture",
                "--agent",
                "claude-code",
                "--trigger",
                "manual",
                "--category",
                "runtime_bug",
                "--symptom",
                "One-off override while observe is off",
                "--expected",
                "OK",
                "--actual",
                "Fail",
                "--allow-when-off",
                "--force-new",
                "--json",
            ],
            cwd=self.repo,
        )
        self.assertEqual(r_override.returncode, 0, r_override.stderr)

    # 4. SessionStart hook reads cwd from Claude stdin JSON and reports exact status for all 3 modes
    def test_04_session_start_hook_stdin_cwd_and_all_mode_banners(self) -> None:
        stdin_payload = json.dumps({"cwd": str(self.repo), "source": "startup"})

        # Default: auto (ON)
        r_auto = _run_hil(["session-start"], cwd=self.tmp, stdin_text=stdin_payload)
        self.assertEqual(r_auto.returncode, 0, r_auto.stderr)
        out_auto = json.loads(r_auto.stdout)
        self.assertIn("observe: ON (auto)", out_auto["systemMessage"])

        # Manual
        self.store.set_observe_mode("manual")
        r_man = _run_hil(["session-start"], cwd=self.tmp, stdin_text=stdin_payload)
        out_man = json.loads(r_man.stdout)
        self.assertIn("observe: MANUAL-ONLY (auto off)", out_man["systemMessage"])
        self.assertIn("Do NOT auto-invoke observe", out_man["hookSpecificOutput"]["additionalContext"])

        # Off
        self.store.set_observe_mode("off")
        r_off = _run_hil(["session-start"], cwd=self.tmp, stdin_text=stdin_payload)
        out_off = json.loads(r_off.stdout)
        self.assertIn("observe: OFF", out_off["systemMessage"])
        self.assertIn("observe_mode=off", out_off["hookSpecificOutput"]["additionalContext"])

        # Safe non-crashing behavior if invoked inside a plugin cache directory
        fake_cache = self.tmp / ".claude" / "plugins" / "cache" / "hil"
        fake_cache.mkdir(parents=True)
        r_cache = _run_hil(
            ["session-start"],
            cwd=fake_cache,
            stdin_text=json.dumps({"cwd": str(fake_cache)}),
        )
        self.assertEqual(r_cache.returncode, 0, r_cache.stderr)
        self.assertIn("INACTIVE", json.loads(r_cache.stdout)["systemMessage"])

    # 5. hooks/hooks.json structure & zero auto-eligible Level-1 overhead increase
    def test_05_hooks_json_valid_and_zero_l1_overhead_increase(self) -> None:
        hooks_file = REPO_ROOT / "hooks" / "hooks.json"
        self.assertTrue(hooks_file.is_file())
        data = json.loads(hooks_file.read_text(encoding="utf-8"))
        self.assertEqual(list(data["hooks"].keys()), ["SessionStart"])
        cmd = data["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}", cmd)
        self.assertIn("session-start", cmd)

        ov = measure_overhead(REPO_ROOT, skills_root=canonical_skills_root())
        self.assertEqual(ov["plugin_skills_progressive_disclosure"]["auto_eligible_level1_bytes"], 392)

    # 6. SessionStart hook & --root resolve subdirectories of git repos and linked worktrees to primary root
    def test_06_session_start_and_explicit_root_resolve_subdirectories_and_worktrees(self) -> None:
        repo = self.tmp / "monorepo-app"
        repo.mkdir()
        _run_git(["init"], repo)
        _run_git(["config", "user.email", "test@example.com"], repo)
        _run_git(["config", "user.name", "Test User"], repo)
        (repo / "README.md").write_text("# Monorepo\n", encoding="utf-8")
        _run_git(["add", "README.md"], repo)
        _run_git(["commit", "-m", "init"], repo)

        sub = repo / "services" / "billing"
        sub.mkdir(parents=True)

        wt = self.tmp / "monorepo-wt"
        _run_git(["worktree", "add", "-b", "feat/sub", str(wt)], repo)
        wt_sub = wt / "packages" / "api"
        wt_sub.mkdir(parents=True)

        # Turn OFF observe mode at primary repo root
        r_off = _run_hil(["mode", "off", "--json"], cwd=repo)
        self.assertEqual(r_off.returncode, 0, r_off.stderr)

        # SessionStart invoked with stdin cwd pointing to nested repo subdir must see primary repo & OFF
        r_ss_sub = _run_hil(
            ["session-start"],
            cwd=self.tmp,
            stdin_text=json.dumps({"cwd": str(sub), "source": "startup"}),
        )
        self.assertEqual(r_ss_sub.returncode, 0, r_ss_sub.stderr)
        out_sub = json.loads(r_ss_sub.stdout)
        self.assertIn("observe: OFF", out_sub["systemMessage"])
        self.assertIn("monorepo-app", out_sub["systemMessage"])
        self.assertNotIn("project: billing", out_sub["systemMessage"])
        self.assertFalse((sub / ".harness-loop").exists())

        # SessionStart invoked with stdin cwd inside a linked worktree subdir must also resolve to primary repo & OFF
        r_ss_wt = _run_hil(
            ["session-start"],
            cwd=self.tmp,
            stdin_text=json.dumps({"cwd": str(wt_sub), "source": "startup"}),
        )
        self.assertEqual(r_ss_wt.returncode, 0, r_ss_wt.stderr)
        out_wt = json.loads(r_ss_wt.stdout)
        self.assertIn("observe: OFF", out_wt["systemMessage"])
        self.assertIn("monorepo-app", out_wt["systemMessage"])
        self.assertFalse((wt / ".harness-loop").exists())
        self.assertFalse((wt_sub / ".harness-loop").exists())

        # Explicit --root on a nested subdirectory or worktree subdir resolves to primary repo
        r_mode_sub = _run_hil(["mode", "--root", str(sub), "--json"], cwd=self.tmp)
        self.assertEqual(r_mode_sub.returncode, 0, r_mode_sub.stderr)
        mode_sub = json.loads(r_mode_sub.stdout)
        self.assertEqual(mode_sub["mode"], "off")
        self.assertEqual(Path(mode_sub["project_root"]), repo.resolve())

        r_ws_wt = _run_hil(["workspace", "--root", str(wt_sub), "--json"], cwd=self.tmp)
        self.assertEqual(r_ws_wt.returncode, 0, r_ws_wt.stderr)
        ws_wt = json.loads(r_ws_wt.stdout)
        self.assertEqual(Path(ws_wt["active_workspace"]), repo.resolve())
        self.assertEqual(ws_wt["workspace_kind"], "git_worktree_shared")


if __name__ == "__main__":
    unittest.main(verbosity=2)

# Harness Improvement Loop (MVP — v0.4.0)

A lightweight, evidence-driven loop for continuously improving each repository's AI coding-agent development harness — including AI resource efficiency — based on real failures, human corrections, and observed engineering friction.

- **Native Claude Code Plugin**: `.claude-plugin/plugin.json` + `.claude-plugin/marketplace.json` + read-only `hooks/hooks.json` (`SessionStart` status banner; zero per-tool hooks) exposing `/harness-improvement-loop:observe` (auto-eligible + manual + per-project `on|manual|off|status` toggle, default **ON** on install), `/harness-improvement-loop:audit` (manual-only), `/harness-improvement-loop:improve` (manual-only), and `/harness-improvement-loop:inventory` (manual-only baseline discovery).
- **Reusable by Codex & Gemini**: The exact same `skills/{observe,audit,improve,inventory}` directories install project-locally into `.agents/skills/` via `hil install`.
- **One zero-dependency CLI (`bin/hil`)**: Pure Python 3.9+ stdlib — no databases, no daemons, no MCP servers, no per-tool hooks, no extra LLM calls.
- **Strict project storage & privacy**: One canonical `<project_root>/.harness-loop/` store shared across Claude Code, Codex, Gemini, nested directories, and linked Git worktrees; lazily initialized on first valid incident (or explicit `hil inventory init`); auto-excluded from Git via `.harness-loop/.gitignore` (`*`); refuses writes inside plugin caches.

## Quickstart

### Option A: Native Claude Code Plugin (Recommended for Claude Code)
```bash
# Session-only test in any repository (zero global config changes)
cd /path/to/your-project
claude --plugin-dir /path/to/harness-improvement-loop

# Validate manifests offline
claude plugin validate /path/to/harness-improvement-loop
```
See [docs/claude-code-plugin.md](docs/claude-code-plugin.md) for all 7 exact commands (session-only, persistent user-scope install, GitHub marketplace, validate, update, disable, uninstall).

### Option B: Project-Local Install for Codex / Gemini (or Non-Plugin Claude Code)
```bash
# Preview (dry-run by default; zero changes)
./bin/hil install --target /path/to/repo --providers codex

# Apply with automatic backup for rollback
./bin/hil install --target /path/to/repo --providers codex --apply

# Diagnostics & overhead measurement
./bin/hil doctor --target /path/to/repo
./bin/hil measure --target /path/to/repo
```

## Verified Overhead Measurements (Measured on This Repo)

*Bytes and line counts are measured directly via `./bin/hil measure --target .`; token figures are heuristic estimates (`chars / 4`), not billed API measurements.*

| Context Tier | Measured Size | Heuristic Token Estimate | When Loaded |
| :--- | :--- | :--- | :--- |
| Native Claude plugin auto-eligible L1 (`observe`) | **392 B** | **~98 tokens** | Startup (auto-selection) |
| Manual-only L1 (`audit` + `improve` + `inventory`, `disable-model-invocation: true`) | 943 B | ~236 tokens | Slash menu only |
| Optional Codex/Gemini routing snippet (`AGENTS.md`) | 549 B (6 lines) | ~137 tokens | Always loaded (Codex/Gemini) |
| Level 2 `SKILL.md` bodies (`observe` / `audit` / `improve` / `inventory`) | 5,873 B / 3,742 B / 3,918 B / 3,342 B | ~1,468 / ~936 / ~980 / ~836 | Only on invocation |
| Level 3 `references/` (3 files, plus on-demand `hil taxonomy`) | 23,810 B total | ~5,953 total | Only on demand |
| `.harness-loop/` incident history | **0 B** | **0 tokens** | Never auto-injected |

## Verification Results

```bash
/usr/bin/python3 -m unittest discover -s tests -v
```
- **49 / 49 tests pass** on macOS built-in Python `3.9.6` and Homebrew Python `3.14.6`, covering:
  - All 13 representative failure/guardrail scenarios + CLI end-to-end (`tests/test_harness_loop.py`).
  - Native Claude Code plugin manifest & `hooks/hooks.json` validation, real `claude 2.1.89` lifecycle (`marketplace add`, `install`, `list`, `disable`, `enable`, version bump `0.4.0` -> `0.4.1` + `update`, `uninstall`) in an isolated temp `HOME`, canonical primary-repo resolution across nested subdirs & linked Git worktrees (with incident survival after `git worktree remove`), true lazy init, private `.harness-loop/.gitignore` exclusion + intentional sanitized `--out` export, plugin cache write guard, and coexistence with mock `superpowers`/`ponytail` plugins (`tests/test_claude_plugin.py`).
  - All 8 Initial Harness Inventory criteria (`tests/test_inventory.py`).
  - AI Resource Management inventory discovery, measured-vs-estimated-vs-quota epistemic guards, value-vs-cost validation, audit clustering, and waste-elimination-first improvement policy (`tests/test_resource_management.py`).
  - Extensible Concern & Failure-Mode Taxonomy (7-entity separation, multi-label clustering, `unclassified`/`unknown`/`custom:<slug>`, all 8 Agent Performance Degradation behavioral signals, anti-premature-model-blame guardrails, MVP no-auto-execution / no-intelligence-scoring guards, Inventory concern mapping, legacy v1.0 backward compatibility, and zero startup overhead regression in `tests/test_taxonomy_and_degradation.py`).
  - Project-scoped Ponytail-style observe mode toggles (`on`/`auto`, `manual`, `off`, `status`), default-ON lazy-init behavior, Git worktree sharing & cross-project isolation, deterministic capture enforcement, and read-only `SessionStart` banner hook (`tests/test_observe_mode.py`).
- Live interactive LLM skill activation and side-by-side testing with your real installed plugins remain **unverified until live session trials** (see [docs/live-trial-protocol.md](docs/live-trial-protocol.md)).

## Documentation Index

- [docs/concern-and-failure-taxonomy.md](docs/concern-and-failure-taxonomy.md) — Evidence-backed Concern Map, extensible Failure-Mode Taxonomy, Agent Performance Degradation protocol, known limitations & unresolved research questions.
- [docs/claude-code-plugin.md](docs/claude-code-plugin.md) — Native Claude Code plugin guide, all 7 lifecycle commands, verification matrix, provider limitations.
- [docs/research-summary.md](docs/research-summary.md) — Targeted research, local host inspection, rejected alternatives, verified references.
- [docs/architecture.md](docs/architecture.md) — Storage ADR, deterministic guardrails, known limitations, evidence-driven future backlog.
- [docs/installation-and-rollback.md](docs/installation-and-rollback.md) — Project-local install, preview, backup, rollback for Codex/Gemini/Claude.
- [docs/harness-lab-export-boundary.md](docs/harness-lab-export-boundary.md) — Future Harness Lab export contract.
- [docs/live-trial-protocol.md](docs/live-trial-protocol.md) — Live session trial protocol (including `--plugin-dir` + Superpowers/Ponytail side-by-side test).

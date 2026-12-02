# Installation, Usage, and Rollback Guide

This tool installs **project-local** integrations by default and **refuses** to touch global home/agent directories (`~/.claude`, `~/.codex`, `~/.gemini`).

## 1. Provider Integration Matrix

For **Claude Code**, the recommended distribution path is the **native Claude Code plugin** (see [claude-code-plugin.md](claude-code-plugin.md) for all 7 lifecycle commands). The project-local `hil install` tool below serves **Codex**, **Gemini CLI**, and optional non-plugin project-local Claude Code setups.

| Provider | Skill Discovery Path | Routing File | Manual Fallback | Verification Status |
| :--- | :--- | :--- | :--- | :--- |
| **Claude Code (Native Plugin — Recommended)** | `.claude-plugin/plugin.json` -> `skills/{observe,audit,improve,inventory}/SKILL.md` | None required | `/harness-improvement-loop:observe`, `/harness-improvement-loop:audit`, `/harness-improvement-loop:improve`, `/harness-improvement-loop:inventory` | Manifests + full lifecycle (`install`/`disable`/`enable`/`update`/`uninstall`) **verified** in isolated `HOME` with `claude 2.1.89`; live LLM activation **unverified**. |
| **OpenAI Codex** | `.agents/skills/{observe,audit,improve,inventory}/SKILL.md` | `AGENTS.md` | `$observe`, `$audit`, `$improve`, `$inventory` or `hil ...` | File discovery **verified**; live activation **unverified** (CLI not in local PATH). |
| **Gemini CLI** | `.agents/skills/{observe,audit,improve,inventory}/SKILL.md` (shared with Codex) | `GEMINI.md` (optional) | `/skills` or direct `SKILL.md` read / `hil ...` | Feasibility confirmed via Gemini CLI docs; file discovery supported; live activation **unverified**. |

## 2. Optional Convenience: Put `hil` on PATH

```bash
# Example (run manually if you want `hil` available in all repos):
ln -s /path/to/harness-improvement-loop/bin/hil /usr/local/bin/hil
# Or invoke directly by absolute path without touching PATH:
/path/to/harness-improvement-loop/bin/hil --version
```

## 3. Safe Project-Local Installation (Preview -> Apply -> Verify)

### Step 1: Preview (dry-run; makes ZERO changes)
```bash
/path/to/harness-improvement-loop/bin/hil install \
  --target /path/to/your-project \
  --providers claude,codex
```
Add `,gemini` to `--providers` if you also want a `GEMINI.md` routing block. Use `--mode copy` if you prefer copied skill files over symlinks.

### Step 2: Apply (automatically creates a timestamped backup)
```bash
/path/to/harness-improvement-loop/bin/hil install \
  --target /path/to/your-project \
  --providers claude,codex \
  --apply
```
Note the returned `backup_id` (stored in `<target>/.harness-loop/.backups/<backup_id>/manifest.json`). Existing content in `CLAUDE.md`, `AGENTS.md`, or `GEMINI.md` is preserved; only a 6-line block fenced between `<!-- HIL:BEGIN -->` and `<!-- HIL:END -->` is appended (and updated idempotently on re-runs).

### Step 3: Verify File Discovery & Overhead
```bash
/path/to/harness-improvement-loop/bin/hil doctor --target /path/to/your-project
/path/to/harness-improvement-loop/bin/hil measure --target /path/to/your-project
```

### Git Tracking Choice for `.harness-loop/`
- **Team / versioned repo history**: Commit `.harness-loop/` (the `.gitignore` rule already excludes `.harness-loop/.lock` and `.harness-loop/.backups/`).
- **Strictly personal local loop**: Add `.harness-loop/` to `<target>/.git/info/exclude`.

## 4. Rollback Procedure

To undo an installation and restore any pre-existing `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` files verbatim:

```bash
/path/to/harness-improvement-loop/bin/hil rollback \
  --target /path/to/your-project \
  --backup <backup_id>
```

## 5. Global Installation Policy (Not Automated)

Global user configurations (`~/.claude/skills/`, `~/.agents/skills/`, `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`) are **never** modified by `hil install`. Only copy or symlink globally by hand after dogfooding project-locally on 1–2 repositories and confirming the workflow fits your daily habits.

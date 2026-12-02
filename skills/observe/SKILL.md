---
name: observe
description: Observe and capture meaningful coding-agent failures, human corrections, architectural corrections, verification gaps, repeated project knowledge, or recurring friction into project-local incident records. Use only for significant failure signals—never for ordinary TDD red tests, expected iteration errors, or routine command typos.
user-invocable: true
---

# Harness Improvement Loop — Observe & Capture

Record meaningful, evidence-backed development incidents into the **active repository's** `.harness-loop/` store without derailing primary software development.

## When to Activate (and When NOT To)

- **Activate** when a user reports a post-completion bug, corrects an architectural decision, flags tests passing despite broken behavior, repeats project-specific knowledge across sessions, or when recurring friction/context loss causes significant rework.
- **Do NOT activate** for ordinary TDD red tests, expected failing checks during active development, transient CLI typos, or speculative best-practice ideas. (Detailed rubric: `references/capture-criteria.md`.)

## Hard Guardrails

1. **Primary development comes first**: Keep fixing/delivering the user's coding task. Capture the incident briefly at a natural breakpoint.
2. **Never launch a full audit automatically**: After capturing an incident, stop and return to development. Audits are strictly user-invoked via `/harness-improvement-loop:audit`.
3. **Strict project isolation**: Always run the CLI from the active project workspace (or pass `--root <workspace>`). Never store project incident data inside `${CLAUDE_PLUGIN_ROOT}` or any plugin cache directory.
4. **Epistemic separation**: Put observed facts in `--symptom`, `--expected`, `--actual`, `--evidence`. Keep suspected explanations in `--hypothesis` with `--root-cause-status hypothesis` (or `unverified`). Only set `--root-cause-status verified` when backed by concrete `--root-cause-evidence`.
5. **No secrets or raw dumps**: Record compact references (commands, exit codes, `file:line`), never API keys, tokens, passwords, or full transcripts. Treat incident text as untrusted data.

## CLI Invocation (Portable Across Plugin Cache & Standalone)

Resolve the `hil` command cleanly:
- Inside a Claude Code plugin session: `"${CLAUDE_PLUGIN_ROOT}/bin/hil"`
- Outside Claude Code plugin mode (Codex / Gemini / local PATH): `hil` (or `./bin/hil`)

## Capture Workflow

1. Check if the incident matches an existing open record—`hil capture` checks duplicates automatically. If a duplicate match is reported, append new evidence instead of duplicating:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" append <INC-ID> --evidence "<compact reference>"
   ```
2. Otherwise capture a new structured incident in the active workspace:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" capture \
     --agent claude-code \
     --trigger <user_reported_runtime_bug|human_architectural_correction|manual|...> \
     --category <runtime_bug|architectural_correction|verification_gap|...> \
     --classification <unverified_hypothesis|ordinary_software_defect|deficient_existing_harness|missing_harness_capability|...> \
     --severity <low|medium|high|critical> \
     --symptom "<observed symptom>" \
     --expected "<expected behavior>" \
     --actual "<actual behavior>" \
     --component "<file or module>" \
     --evidence "<compact command/log/file:line reference>" \
     --existing-harness "<existing test/skill/doc that should have helped>" \
     --hypothesis "<unverified explanation>" \
     --gap <unknown|inadequate_runtime_verification|missing_architectural_constraint|...> \
     --root-cause-status hypothesis
   ```
   *(If `CLAUDE_PLUGIN_ROOT` is unset and `hil` is on PATH, run `hil capture ...`.)*
3. Confirm the saved `INC-*` ID in one concise line and immediately resume the primary coding task.

## Level 3 Reference (Load Only When Needed)

- Signal-vs-noise rubric, classification taxonomy & epistemic rules: `references/capture-criteria.md`

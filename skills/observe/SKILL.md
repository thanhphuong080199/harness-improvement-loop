---
name: observe
description: Capture coding-agent workflow failures, human or architectural corrections, verification gaps, repeated repo knowledge, or recurring friction into project-local incident records. Never activate for ordinary TDD red tests, routine typos, urgent incidents, read-only reviews, or product AI agent runtime, design, or evaluation decisions.
user-invocable: true
---

# Harness Improvement Loop — Observe & Capture

Record meaningful, evidence-backed development incidents into the **active repository's** `.harness-loop/` store without derailing primary software development.

## Project-Scoped Observe Mode Control (Ponytail-Style Toggle)

If the user invokes `/harness-improvement-loop:observe` (or `$observe`) with a mode argument (`status`, `on`, `auto`, `manual`, or `off`), **do NOT capture an incident**—instead run:

```bash
"${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" mode <status|on|auto|manual|off>
```

and reply concisely with the updated project-scoped status:
- `on` / `auto` *(default when freshly installed)*: Auto-eligible observation is **ON** + manual capture works.
- `manual`: Auto-eligible observation is **OFF**; capture ONLY when the user explicitly asks or invokes `/harness-improvement-loop:observe`.
- `off`: Observation is **OFF** for this project (until re-enabled with `on`); `audit`, `inventory`, and `improve` remain available.

*(Each Claude Code session start automatically displays the active project's observe status via the lightweight read-only `SessionStart` hook.)*

## When to Activate (and When NOT To)

- **Respect project mode first**: If the session banner or `hil mode` reports `observe_mode=manual` or `off`, **do NOT auto-invoke** this skill.
- **Scope strictly to the coding-agent development workflow**: Activate (when `observe_mode=auto` or explicitly invoked by the user) when a coding agent produces a post-completion bug, receives an architectural/convention correction, passes tests despite broken behavior, repeats project-specific knowledge across sessions, or shows recurring friction, context/compaction loss, or observable agent performance degradation causing significant rework.
- **Do NOT activate** for ordinary TDD red tests, expected failing checks during active development, transient CLI typos, speculative best-practice ideas, **decisions/bugs belonging to a product AI agent's own runtime/design/evaluation**, **urgent production incidents**, or **read-only review/audit sessions inspecting synthetic fixtures**. (Detailed rubric & taxonomy: `references/capture-criteria.md`.)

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
     --gap <unknown|unclassified|inadequate_runtime_verification|compaction_or_context_rot|...> \
     --concern <concern_id|unclassified> \
     --failure-mode <failure_mode_id|unclassified> \
     --invocation-source <auto|manual> \
     --root-cause-status hypothesis
   ```
   *(Pass `--invocation-source auto` when self-triggered without an explicit user request so `hil` deterministically enforces `manual`/`off` project modes; pass `manual` when explicitly requested by the user. Pass multiple `--concern` / `--failure-mode` flags when applicable, or leave `unclassified` / `unknown` for ambiguous observations. Query slices on demand via `hil taxonomy --concerns`, `hil taxonomy --failure-modes`, or `hil taxonomy --degradation`. If `CLAUDE_PLUGIN_ROOT` is unset and `hil` is on PATH, run `hil capture ...`.)*
3. Confirm the saved `INC-*` ID in one concise line and immediately resume the primary coding task.

## Level 3 Reference (Load Only When Needed)

- Signal-vs-noise rubric, extensible concern/failure-mode taxonomy, agent degradation rules & epistemic guards: `references/capture-criteria.md`

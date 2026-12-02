---
name: audit
description: Run an on-demand, evidence-driven audit of a project's recorded incidents and existing development harness to identify recurring gaps or confirm no harness change is needed. Explicitly user-invoked only.
disable-model-invocation: true
user-invocable: true
---

# Harness Improvement Loop — On-Demand Audit

Inspect the **active repository's** `.harness-loop/` incident history alongside its existing development harness to decide whether any proportionate harness improvement is warranted.

## Hard Guardrails

1. **Explicit user invocation only**: Never run automatically during normal coding or after a single incident capture.
2. **Zero blind self-modification**: An audit analyzes evidence and presents findings/recommendations; it must NEVER edit instructions, skills, hooks, or workflows without explicit user approval.
3. **Default to doing nothing for isolated defects**: Do not force one-off software bugs into systemic harness gaps. Concluding "no harness change needed" is a first-class valid outcome.
4. **Check existing capabilities first**: Always inspect what the repository already has (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, skills, tests, linters, scripts) before proposing anything new.
5. **Progressive disclosure**: Start from the deterministic pre-audit report; open individual `INC-*` records (`hil show <ID>`) only for candidate clusters or high-impact open incidents.

## Audit Workflow

1. Run the deterministic pre-audit in the active workspace (0 extra model calls):
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" audit
   # Optional: inspect repo improvement & HIL self-effectiveness metrics
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" metrics
   ```
   *(Use `hil audit` if `CLAUDE_PLUGIN_ROOT` is unset and `hil` is on PATH.)*
2. Read `references/audit-policy.md` before forming recommendations.
3. Inspect:
   - `recurring_patterns` (`>= 2` incidents sharing a failure mode, concern, gap, category, or component) vs isolated 1-off defects.
   - `taxonomy_summary` (multi-label concerns/failure modes, `unclassified_or_uncertain_incidents` — never force premature categories — and `degradation_observations` showing whether non-model alternative explanations were checked).
   - `inventory_summary` (persisted `CAP-*` baseline, `concern_coverage`, stale/unverified capabilities) AND live `existing_harness` inventory.
   - Classify each incident's harness relationship using the inventory before proposing anything new:
     1. Missing capability
     2. Existing capability that was **not discovered**
     3. Existing capability that was **not invoked**
     4. Existing capability **used incorrectly**
     5. Existing capability that was **ineffective**
     6. **Conflicting** capabilities
     7. Problem **unrelated to the development harness**
   - `unresolved_hypotheses` (do not propose permanent complexity on top of unverified guesses).
   - `improvements` (pending decisions, unverified implementations, anti-bloat warnings).
   - **Never** treat an empty inventory category as an automatic backlog of missing capabilities.
4. Load specific details only where needed:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" show <INC-ID>
   ```
5. For every significant finding, report concisely:
   - Observed problem & supporting `INC-*` IDs
   - Existing relevant capabilities in this repo
   - Verified root cause OR current hypothesis + remaining uncertainty
   - Impact & recurrence
   - Proposed smallest effective intervention + simpler alternatives + estimated cost
   - Verification method & rollback criteria + priority
6. Ask the user which findings (if any) they want to record as proposals via `/harness-improvement-loop:improve`.

## Level 3 Reference (Load Only When Needed)

- Seven-question gate, smallest-intervention ladder & anti-bloat rules: `references/audit-policy.md`

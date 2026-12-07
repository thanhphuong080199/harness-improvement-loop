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
   # Optional: inspect AI tokens, tool calls, web searches & MCP calls (0 extra LLM calls; add --sync to snapshot)
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" usage --days 30
   # Optional: inspect repo improvement, experience utilization & HIL self-effectiveness metrics
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" metrics
   # Optional: selectively retrieve relevant historical interventions & lessons (with freshness status)
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" recall --concern <concern_id>
   ```
   *(Use `hil audit` if `CLAUDE_PLUGIN_ROOT` is unset and `hil` is on PATH.)*
2. Read `references/audit-policy.md` before forming recommendations (and query `hil taxonomy --interventions [--family <id>]` on demand for mechanism trade-offs and backfire risks).
3. Inspect:
   - `recurring_patterns` (`>= 2` incidents sharing a failure mode, concern, gap, category, or component) vs isolated 1-off defects (note: severe high/critical security or data-loss risks justify immediate containment without waiting for recurrence).
   - `taxonomy_summary` (multi-label concerns/failure modes, `unclassified_or_uncertain_incidents` — never force premature categories — and `degradation_observations` showing whether non-model alternative explanations were checked).
   - `inventory_summary` (persisted `CAP-*` baseline, `concern_coverage`, stale/unverified capabilities) AND live `existing_harness` inventory.
   - `historical_experience` & `improvements.unsuccessful_or_reverted` (check both effective AND previously ineffective/harmful/rolled-back interventions + freshness flags before recommending; never repeat a failed approach without new justification, and never blindly reuse stale history).
   - `cumulative_complexity_signals` (check whether simplification, consolidation, or removal beats adding another capability).
   - `usage_summary` (read-only AI tokens, tool calls, web searches, MCP server calls & deterministic usage signals — never treat high usage alone as a failure without checking task complexity and engineering value).
   - Classify each incident's harness relationship using the inventory before proposing anything new:
     1. Missing capability
     2. Existing capability that was **not discovered**
     3. Existing capability that was **not invoked**
     4. Existing capability **used incorrectly**
     5. Existing capability that was **ineffective**
     6. **Conflicting** capabilities
     7. Problem **unrelated to the development harness** (or rooted in **software architecture** rather than the AI harness)
   - `unresolved_hypotheses` (do not propose permanent complexity on top of unverified guesses; recommend `gather_more_evidence` / `targeted_investigation` when diagnosis confidence is low).
   - `improvements` (pending decisions, unverified implementations, anti-bloat & historical-learning warnings).
   - **Never** treat an empty inventory category as an automatic backlog of missing capabilities.
4. Load specific details only where needed:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" show <INC-ID-or-IMP-ID>
   ```
5. For every significant finding, report concisely (proportionate to risk/complexity):
   - Observed problem, supporting `INC-*` IDs & diagnosis confidence (explicitly separating known facts, assumptions, and what would disprove the diagnosis)
   - Existing relevant capabilities & relevant historical interventions (`IMP-*` / `LES-*`, including prior failures & freshness)
   - Time horizon (`immediate_remediation` vs `preventive_improvement` vs `long_term_capability` vs `investigation_or_noop`)
   - Recommended smallest effective mechanism (including consolidation/removal/architecture improvement/no-change where appropriate) + simpler alternatives + provider compatibility notes + lifecycle cost/risks
   - Pre-defined success criteria, verification method, rollback/reconsideration criteria & priority
6. Ask the user which findings (if any) they want to record as proposals via `/harness-improvement-loop:improve`.

## Level 3 Reference (Load Only When Needed)

- Decision quality gate, intervention selection, enforcement spectrum, historical learning & anti-bloat rules: `references/audit-policy.md`

# Harness Audit Policy & Smallest-Intervention Ladder

Load this reference during an on-demand Harness Audit before proposing changes.

## 1. Seven Questions Before Proposing Any New Capability

Answer all seven explicitly:

1. **What concrete problem are we solving?** (Cite `INC-*` IDs.)
2. **Is the problem sufficiently demonstrated?** (Recurrence >= 2, or single high/critical systemic risk?)
3. **Does the project already have a solution?** (Check `hil audit` inventory: tests, linters, skills, scripts, docs.)
4. **Can an existing capability be improved instead of adding a new one?**
5. **What is the simplest viable intervention?**
6. **What would justify doing nothing?**
7. **How will we verify improvement (both regression check and real-world effectiveness)?**

## 2. Smallest-Intervention Ladder (Prefer Top Over Bottom)

Choose the **smallest effective intervention** that addresses the verified or well-evidenced gap:

1. **Do nothing / Fix software defect only** (`fix_defect_only`, `defer`, `reject`) — default for isolated bugs.
2. **Remove friction / prune bloat** (`remove_conflicting_instructions`, `remove_harness_complexity`, `remove_ineffective_capability`).
3. **Clarify requirements or concise targeted doc / error message** (`clarify_requirements`, `improve_documentation`, `improve_error_messages`).
4. **Strengthen existing verification** (`regression_test`, improve existing test/check script).
5. **Deterministic mechanical check** (`executable_architecture_constraint`, linter rule, small project CLI `project_cli_tool`) — prefer over adding yet another natural-language rule to `CLAUDE.md`/`AGENTS.md` when recurrence and consequences justify the maintenance cost.
6. **Improve an existing skill or context discovery** (`improve_existing_skill`, `improve_context_discovery`).
7. **Add a new reusable workflow or approval boundary** (`reusable_workflow`, `approval_or_permission_boundary`, `experiment_first`) — only after lower-cost options are ruled out.

## 3. Anti-Bloat Rules

- Do **not** force every incident into a systemic harness failure.
- Do **not** add prose to `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` for one-off issues—always-loaded instructions consume context budget on every turn.
- Prefer **improving or deleting** an ineffective harness artifact over stacking a new one on top.
- Require explicit **rollback or removal criteria** on every proposed improvement (e.g., "Remove if zero catches over 20 sessions or if false positives exceed 2 per week").
- Never conflate passing a regression test (`regression_verified`) with proven real-world improvement (`observed_effective`).

## 4. AI Resource Optimization Policy

When auditing `resource_inefficiency` / `excessive_complexity_or_cost` incidents:

1. **Eliminate unnecessary work BEFORE reducing reasoning quality**:
   - Prefer `context_or_skill_pruning` (shrinking always-loaded instructions, marking manual skills `disable-model-invocation: true`, removing redundant reads/subagents), `targeted_verification_workflow` (fast scoped checks before full suite), `retry_or_stopping_guardrail`, or `checkpoint_or_handoff_workflow` over indiscriminately downgrading model/reasoning effort.
2. **Preserve or improve correctness**:
   - Every resource optimization proposal (especially `model_or_effort_guidance`) must explicitly state how task correctness/output quality will be verified.
3. **Out of scope for MVP (do NOT propose)**:
   - Automatic model routing, external monitoring services, continuous telemetry collection, hard budget enforcement, or bypassing provider limits / reading auth secrets. Reuse native provider visibility (`/cost`, `/context`, `/compact`, `/resume`) and local `hil measure`.

## 5. Agent Performance Degradation & Taxonomy Audit Policy

When auditing `agent_degradation` incidents or multi-concern/multi-failure-mode clusters:

1. **Separate observed behavior from root causes**:
   - Review `degradation_observations` in `hil audit` as factual behavioral signals, not proof of model decay.
   - Require checking alternative explanations (`context`, `tooling`, `instructions`, `environment`, `task_complexity`, `model_configuration`, `ordinary_output_variability`) before attributing a verified root cause to model regression/limitation.
2. **Respect unclassified and uncertain incidents**:
   - Never force ambiguous `unclassified` or `uncertain` observations into predefined categories just to build a cluster. Keep them visible until concrete evidence accumulates, or define an extensible `custom:<slug>` tag if a recurring local pattern emerges.
3. **Manual-only degradation interventions in MVP (lowest-cost first)**:
   - Prefer lightweight, human-approved workflow/harness interventions before model escalation:
     - `checkpoint_or_handoff_workflow` (durable progress/handoff state)
     - `context_refresh_workflow` or `fresh_session_protocol` (resetting degraded/polluted context)
     - `strategy_change_guardrail` or `retry_or_stopping_guardrail` (breaking ineffective retry loops)
     - `independent_verification_gate` (preventing premature completion or test tampering)
     - `model_escalation_guidance` (only after ruling out cheaper context/tooling/instruction/verification fixes)
   - **Out of scope for MVP (do NOT propose)**: automatic execution of degradation interventions (auto-escalation, automatic session resets), automated agent intelligence scoring, or speculative monitoring subsystems.

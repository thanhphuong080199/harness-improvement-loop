# Harness Audit Policy, Intervention Selection & Engineering Decision Quality

Load this reference during an on-demand Harness Audit before proposing changes. Query `hil taxonomy --interventions [--family <id>]` on demand for mechanism-specific preconditions and backfire risks, and `hil recall` for selective historical experience.

## 1. Calibrated Engineering Judgment Gate (Before Proposing Any Change)

Answer concisely (proportionate to risk and complexity):

1. **What do we actually know vs. assume?** (Cite `INC-*` IDs, facts vs. hypotheses, and diagnosis confidence.)
2. **What evidence would disprove our diagnosis?** (If confidence is low or multiple explanations are plausible, prefer `gather_more_evidence` / `targeted_investigation` over permanent harness edits.)
3. **Is intervention justified now?** (Recurrence >= 2, OR single high/critical security/data-loss risk justifying immediate containment?)
4. **Does the project already have a capability?** (Check `hil audit` inventory: missing vs. not discovered vs. not invoked vs. misused vs. ineffective vs. conflicting vs. unrelated to harness.)
5. **What does historical experience say?** (Check `historical_experience` / `hil recall` for prior effective AND ineffective/harmful/rolled-back `IMP-*` records; verify freshness before reusing.)
6. **What alternatives exist across mechanism families?** (Include removing/consolidating complexity, improving software architecture, environmental affordances, or doing nothing.)
7. **What are the lifecycle costs, conflicts, and provider limits?** (Always-loaded context cost, maintenance burden, false-positive friction, and Claude Code / Codex / Gemini portability.)
8. **How will we validate effectiveness—and when should we reconsider or remove it?** (Separate technical verification from real-world effectiveness; define explicit rollback/removal triggers.)

## 2. Time Horizons & Minimal Effective Intervention Principle

Distinguish time horizons explicitly—do **not** conflate immediate remediation with recurrence prevention:
- **Immediate remediation**: Fix the immediate defect, stop a loop, contain a severe security hazard, or reset a polluted session.
- **Preventive improvement**: Close a recurring verification blind spot, improve discovery, prune conflicting rules, or enforce a critical boundary.
- **Long-term capability development**: Establish durable institutional memory, diagnostic tooling, or cleaner software architecture.

**Minimal Effective Intervention Principle**: Choose the smallest intervention sufficiently likely to address the underlying cause, verifiable in practice, and positive in **total lifecycle value** (not merely fewest lines of code—a tiny always-loaded prose rule can cost >20% extra tokens forever, whereas a compact CLI or linter check costs zero per-turn attention).

### Preference Ladder (Context-Sensitive, NOT Rigid Mappings)

1. **Do nothing / Fix software defect only / Gather evidence** (`fix_defect_only`, `gather_more_evidence`, `defer`, `reject`) — default for isolated low-impact bugs or low-confidence diagnoses.
2. **Subtract, prune, or consolidate** (`remove_conflicting_instructions`, `context_or_skill_pruning`, `consolidate_or_simplify_capabilities`, `stale_knowledge_cleanup`, `remove_harness_complexity`) — "addition by subtraction" beats stacking new rules.
3. **Improve discovery, clarity, or software design** (`improve_context_discovery`, `clarify_requirements`, `improve_error_messages`, `knowledge_or_decision_record`, `software_architecture_improvement` when code structure is the true root cause).
4. **Strengthen verification & diagnostics** (`regression_test`, `targeted_verification_workflow`, `runtime_diagnostic_or_inspection_tool`, `independent_verification_gate`).
5. **Environmental affordances & deterministic constraints** (`project_cli_tool`, `executable_architecture_constraint`, `approval_or_permission_boundary`, `provider_hook_or_scoped_rule`) — prefer portable linters/tests/CLIs over provider-locked hooks or prose checklists when recurrence or risk justifies maintenance cost.
6. **Improve or add on-demand workflows** (`improve_existing_skill`, `reusable_workflow`, `experiment_first`) — only after ruling out lower-overhead options.

## 3. Enforcement Strength Spectrum (Avoid Both Under- and Over-Enforcement)

| Strength | Mechanisms | Use When | Avoid When |
| :--- | :--- | :--- | :--- |
| **Advisory / Docs** | `CLAUDE.md`/`AGENTS.md` essentials, ADRs, examples | Non-inferable build/test commands, nuanced trade-offs | Repeatedly ignored rules (ETH Zurich 2026: verbose prose hurts & adds >20% cost) |
| **Scoped / On-Demand** | `.claude/rules/`, on-demand skills, workflows | Domain-specific procedures or localized conventions | Portable deterministic checks already exist |
| **Affordance / Tool** | Project CLIs, fixtures, runtime inspection tools | Multi-step error-prone shell tasks or opaque runtime state | Standard CLI works cleanly (avoid Vercel 16-micro-tool bloat) |
| **Automated Feedback** | Targeted tests, regression suites, independent review | Verification blind spots or premature completion | Mock-heavy/flaky tests that give false green signals |
| **Deterministic Gate** | Linters, type/schema checks, architecture fitness tests, permissions, hooks | Recurring boundary violations or high-impact security hazards | Evolving rules with frequent legitimate exceptions (false-positive friction) |

## 4. Historical Learning, Conflicts & Anti-Bloat Rules

- **Consult history before deciding, never follow it blindly**: Check `hil recall` and `historical_experience`. Preserve failed (`ineffective`/`harmful`/`rolled_back`) interventions as negative evidence—never repeat them without new justification (`--prior-experience`). Verify `freshness_status` before reusing past effective interventions (stale memory causes error propagation; ACL 2026).
- **Check conflicts & cumulative complexity**: Inspect `cumulative_complexity_signals` and existing skills/instructions for contradictions, duplicate triggers, provider asymmetries (Claude Code vs. Codex vs. Gemini), or hooks interfering with normal TDD.
- **No prose inflation**: Never add one-off rules to always-loaded `CLAUDE.md` / `AGENTS.md` / `GEMINI.md`.
- **Two-stage evaluation honesty**: Never conflate `implemented` or `regression_verified` with `observed_effective`. Record `partially_effective`, `ineffective`, `harmful`, or `insufficient_evidence` honestly alongside cost/maintenance impact.
- **Explicit rollback & reconsideration criteria**: Every proposal must state when to adapt, disable, or remove it.

## 5. AI Resource Optimization Policy

When auditing `resource_inefficiency` / `excessive_complexity_or_cost` incidents:

1. **Eliminate unnecessary work BEFORE reducing reasoning quality**:
   - Prefer `context_or_skill_pruning` (shrinking always-loaded instructions, marking manual skills `disable-model-invocation: true`, removing redundant reads/subagents), `targeted_verification_workflow` (fast scoped checks before full suite), `retry_or_stopping_guardrail`, or `checkpoint_or_handoff_workflow` over indiscriminately downgrading model/reasoning effort.
2. **Preserve or improve correctness**:
   - Every resource optimization proposal (especially `model_or_effort_guidance`) must explicitly state how task correctness/output quality will be verified.
3. **Out of scope for MVP (do NOT propose)**:
   - Automatic model routing, external monitoring services, continuous telemetry collection, hard budget enforcement, or bypassing provider limits / reading auth secrets. Reuse native provider visibility (`/cost`, `/context`, `/compact`, `/resume`) and local `hil measure`.

## 6. Agent Performance Degradation & Taxonomy Audit Policy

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

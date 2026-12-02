# Incident Capture Criteria & Failure Taxonomy

Load this reference when deciding whether an event deserves an incident record or how to classify it.

## 1. Meaningful Failure Signals (DO Capture)

Capture an incident when one or more of the following occurs:

- User reports an implemented feature does not work after the agent claimed completion (`runtime_bug` / `verification_gap`).
- User corrects an incorrect architectural or design decision (`architectural_correction`).
- Agent repeatedly misunderstands project requirements (`requirement_misunderstanding`).
- A supposedly completed task requires significant rework (`significant_rework`).
- Tests pass, yet actual application behavior is broken (`verification_gap`).
- Agent violates established project conventions or module boundaries (`convention_violation`).
- Agent lacks a needed inspection, diagnostic, or verification tool (`missing_tool_or_inspection`).
- Agent repeatedly hits the same local environment setup/tooling issue (`recurring_env_issue`).
- User must repeat project-specific knowledge across sessions (`repeated_knowledge`).
- Context loss or compaction loss causes duplicated or incorrect work (`context_loss` / `compaction_loss`).
- Unnecessary complexity or excessive resource/context consumption creates friction (`excessive_complexity_or_cost` / `resource_inefficiency`).
- Observable agent performance degradation occurs (`agent_degradation`) — record concrete observed behaviors without jumping to model-degradation root causes.
- An ambiguous or novel systemic failure occurs that does not cleanly fit a predefined category (`unclassified` — never force premature categorization).

### Agent Performance Degradation Signals (`category = agent_degradation` or `--degradation-behavior`)

Capture **observable behaviors** (facts) separately from speculative root causes:
- `repeatedly_ignoring_requirements`: Repeatedly ignoring previously established requirements.
- `losing_original_objective`: Losing awareness of the original objective.
- `repeating_unsuccessful_approaches`: Repeating unsuccessful approaches without changing strategy.
- `increasingly_inconsistent_decisions`: Producing increasingly inconsistent decisions.
- `repair_induced_regressions`: Introducing regressions while attempting repairs.
- `claiming_completion_without_verification`: Claiming completion without adequate verification.
- `excessive_complexity_without_progress`: Excessive complexity growth without meaningful progress.
- `post_compaction_information_loss`: Losing important information after context compaction.

**Anti-Speculation & Model-Blame Guardrails:**
- Do **not** conclude that the model has degraded merely because a task failed.
- Investigate alternative explanations (`--alt-explanation <domain>:<note>`) across: `context`, `tooling`, `instructions`, `environment`, `task_complexity`, `model_configuration`, and `ordinary_output_variability`.
- `hil` blocks setting `--root-cause-status verified` for model degradation/limitation unless at least two distinct non-model alternative explanation domains are documented alongside concrete verification evidence.
- Candidate interventions (`checkpointing`, `context_refresh`, `fresh_session`, `strategy_change`, `independent_verification`, `model_escalation`) are recorded for human review only — **never auto-executed in MVP**.

### Multi-Label Concern & Failure-Mode Taxonomy (Progressively Loaded)

Distinguish the 7 conceptual entities: **Concern** (quality attribute) ≠ **Capability** (`CAP-*`) ≠ **Failure Mode** (recognizable failure pattern) ≠ **Incident** (`INC-*`) ≠ **Root Cause** (verified/suspected explanation) ≠ **Intervention** (`IMP-*`) ≠ **Validation** (regression + real-world proof).

- An incident may relate to **multiple** `--concern` and `--failure-mode` values.
- Use `unclassified`, `unknown`, or extensible `custom:<slug>` (e.g., `custom:flaky_fixture_drift`) whenever an observation is ambiguous or novel; set `--taxonomy-confidence uncertain` (or `unclassified`) and explain briefly via `--taxonomy-note`.
- Load only the taxonomy slice you need on demand via CLI:
  - `hil taxonomy --concerns` (15 core concerns across 4 domains)
  - `hil taxonomy --failure-modes --concern <concern_id>`
  - `hil taxonomy --degradation`

### Resource-Related Failure Signals (`category = resource_inefficiency`)

Capture when resource usage is **disproportionate to task complexity, output quality, and expected engineering value**:
- Unexpected subscription quota exhaustion.
- Excessive context consumption or redundant file reads / broad research.
- Unnecessary skill activation or excessive subagent usage.
- Repeated unsuccessful execution/retry loops.
- Inappropriate model or reasoning-effort selection.
- Excessively expensive verification workflows (e.g., running full slow suites for tiny isolated edits).
- Interrupted tasks caused by resource/context/quota limits.

**Do NOT classify high resource consumption as a failure** on a legitimately complex, high-value task that delivered strong output quality.

**Resource Evidence Epistemic Rules:**
- Separate **measured tokens** (MUST cite `--measured-source`, e.g., `claude /cost output`), **user-reported subscription quota** (`--observed-quota` — never assume quota maps 1:1 to token counts), **estimates** (`--estimated-total-tokens` + `--estimated-basis`), and **suspected overhead hypotheses** (`--overhead-source`).
- Always provide `--value-vs-cost` when using `--category resource_inefficiency`.
- Never invent usage metrics or access provider auth secrets.

## 2. Noise Signals (DO NOT Capture)

Do **not** create incidents for:

- Expected red tests during normal TDD or iterative feature development.
- Routine compiler/type/lint errors that the agent immediately notices and fixes within the normal feedback loop.
- One-off command typos, temporary network blips, or transient user experiments.
- Speculative "best practice" ideas not grounded in an actual observed failure.

## 3. Classification Discipline

Distinguish clearly—do not lump everything into a "harness gap":

| Classification | When to use |
| :--- | :--- |
| `ordinary_software_defect` | Isolated logic bug with no indication of a systemic environment/verification weakness. |
| `coding_agent_mistake` | One-off reasoning/editing slip despite adequate project context and checks. |
| `missing_harness_capability` | The project lacks a needed test layer, tool, constraint, or documented invariant. |
| `deficient_existing_harness` | A relevant test, instruction, or skill exists, but failed to catch or prevent the failure. |
| `environmental_limitation` | Local OS, sandbox, dependency, or external service constraint outside the codebase. |
| `model_capability_limitation` | Model struggled with task complexity even with clear context and feedback. |
| `unclear_or_changing_requirement` | Specification was ambiguous or shifted during implementation. |
| `unverified_hypothesis` | Default when the cause is not yet established. |

## 4. Epistemic Rules Enforced by `hil`

- Put **what happened** in `facts` (`--symptom`, `--expected`, `--actual`, `--evidence`, `--component`).
- Put **suspected explanations** in `--hypothesis` with `--root-cause-status hypothesis` (or `unverified`).
- Only use `--root-cause-status verified` + `--root-cause` when you also supply concrete `--root-cause-evidence` (e.g., reproducing command, stack trace location, git bisect/diff verification).
- Never invent evidence or fabricate verification outputs.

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
- Context loss causes duplicated or incorrect work (`context_loss`).
- Unnecessary complexity or excessive resource/context consumption creates friction (`excessive_complexity_or_cost`).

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

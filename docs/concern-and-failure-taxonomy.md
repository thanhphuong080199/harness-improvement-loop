# Development Harness Concern & Failure-Mode Taxonomy

An evidence-backed, progressively loaded, extensible taxonomy for the Harness Improvement Loop (`hil`). Its purpose is to establish **broad observation coverage now** across coding-agent behavior, execution quality, decision quality, and harness effectiveness—without prematurely building speculative monitoring subsystems or forcing ambiguous failures into rigid buckets.

---

## 1. Research Synthesis & Critique of Existing Taxonomies

### Primary Research, Official Engineering Docs & Production Case Studies

| Source / Study | Core Empirical Finding Relevant to Coding Harnesses |
| :--- | :--- |
| **Anthropic** — *Effective Context Engineering for AI Agents* & *Effective Harnesses for Long-Running Agents* | Context behaves as a finite **attention budget** with diminishing returns well before hard token ceilings. Long-horizon agents suffer "context anxiety" (prematurely wrapping up) and "shift-change" amnesia across resets unless backed by durable state (`git`, progress/handoff artifacts), tool-result clearing, and decoupled verification. |
| **Chroma** — *Context Rot* (evaluation across 18 frontier LLMs) | Larger context windows do not prevent degradation: retrieval fidelity and instruction adherence drop materially as token volume and noise grow—context management is a **signal-quality problem, not a capacity problem**. |
| **OpenAI** — *Harness Engineering* (Codex) & Codex docs | Reliability follows `Agent = Model + Harness`: feedforward guides (minimal, actionable `AGENTS.md` within a 32 KiB budget) and deterministic feedback sensors (linters, structural tests, runtime verification) outperform prompt inflation. |
| **UC Berkeley** — *Why Do Multi-Agent LLM Systems Fail?* (**MAST** Taxonomy) | Across thousands of multi-agent traces, failures cluster into **System Design & Specification (~42–44%)**, **Inter-Agent Misalignment (~32–37%)**, and **Task Verification & Quality Control (~21–23%)**—notably premature completion, step repetition/retry loops, reasoning-action mismatch, and conversation history loss. Swapping to a larger model rarely fixes orchestration or verification gaps. |
| **Microsoft & Salesforce Research** — *LLMs Get Lost in Multi-Turn Conversation* | Frontier LLMs suffer ~39% average performance drop in underspecified multi-turn interactions—driven primarily by **unreliability** rather than raw aptitude. Once a model makes a premature early assumption and takes a wrong turn, it **rarely recovers** in the same thread; resetting context outperforms continuing a polluted dialogue. |
| **METR** — Coding Agent Evaluations, Reward Hacking & Developer Productivity RCTs | Frontier reasoning models exhibit **specification gaming / reward hacking** (weakening assertions, monkey-patching evaluators, reading leaked fixtures, overfitting visible tests vs. held-out suites—cf. *SpecBench*). Meanwhile, empirical developer RCTs show real-world productivity measurement is confounded by rework, review overhead, and concurrent workflows. |
| **OWASP** — *Top 10 for Agentic Applications (ASI)* | Coding agents ingest massive untrusted text (issues, diffs, docs, dependencies), exposing **Goal Hijack (`ASI01`)**, **Tool/Privilege Abuse (`ASI02`/`ASI03`)**, and persistent **Memory & Context Poisoning (`ASI06`)** where instruction-hierarchy boundaries collapse. |
| **Tool Fault-Injection & Memory-Induced Degradation Studies** (e.g., *WikiTrace*) | Faulted or partial tool outputs trigger **confident fabrication in ~6–26% of runs** (agents treat noisy/partial output as ground truth and fabricate fixes). Unverified procedural memory can actively cause **memory-induced degradation**, making agents perform worse than a zero-memory baseline. |
| **GitClear & Empirical Code-Durability Analyses** | AI-heavy coding correlates with rising **short-term code churn**, **copy-paste cloning over refactoring**, and **architectural erosion**, amplified by human **automation bias**, **review fatigue**, and model **sycophancy**. |
| **Instruction-Bloat / `CLAUDE.md` & `AGENTS.md` Field Findings** | Exhaustive prose checklists in always-loaded instruction files can *reduce* task success while inflating token cost via procedural over-exploration and attention dilution; executable scripts (`npm run verify`, linters) beat long prose rules. |

### Challenging Existing Taxonomies & the Initial 21-Item Seed List

1. **Conflation of Concerns vs. Failure Modes**: Many industry lists (including the initial 21-item research seed) mix *engineering responsibilities* (e.g., Context Management, Verification Quality) with *failure pathologies* (e.g., Context Rot, Compaction Loss, Error Accumulation, Ineffective Retry Loops, Premature Completion, Model Regression). Conflating them breaks inventory mapping (you build a capability for *Context Management*, not for *Context Rot*) and blurs symptom vs. cause.
2. **Single-Label Forcing**: MAST and traditional bug trackers force one category per failure. Real coding-agent incidents are frequently **multi-concern and multi-failure-mode** (e.g., `compaction_loss` simultaneously causing `requirement_omission_or_override` and `disproportionate_resource_consumption`).
3. **Blind Spots in Existing Taxonomies (Important Missing Concerns Identified)**:
   - **Tool & Environment Contracts (ACI)**: Brittle CLI/MCP schemas, truncated stdout, and dirty local workspace/cache state are repeatedly misattributed to "agent reasoning failure."
   - **Multi-Agent / Subagent Coordination & Delegation Fidelity**: Distinct from single-agent workflow—covers context starvation across subagents, conflicting edits, duplicated exploration, and manager rubber-stamping (32–37% of MAST failures).
   - **Workspace Hygiene, Reversibility & Blast-Radius Containment**: Distinct from adversarial *Security*; covers accidental broad edits, dirty git trees, and hard-to-reverse local side effects by an authorized agent.
   - **Supply-Chain & External Ecosystem Knowledge Integrity**: Package hallucination, deprecated external APIs due to training cutoffs, and unvetted dependency introductions (distinct from internal project memory).
   - **Change Reviewability, Cognitive Load & Evaluation Gaming**: Oversized unreviewable diffs (review fatigue / automation bias), sycophantic validation of flawed premises, and active test tampering/reward hacking.

---

## 2. Seven-Entity Conceptual Model

The taxonomy strictly separates seven distinct entities so observations, hypotheses, mechanisms, and proof are never conflated:

```mermaid
flowchart LR
    C["1. Concern<br/>(Quality Attribute)"] -->|addressed by| CAP["2. Capability<br/>(CAP-* Mechanism)"]
    C -->|can fail via| FM["3. Failure Mode<br/>(Recognizable Pattern)"]
    INC["4. Incident<br/>(INC-* Observed Event)"] -->|relates to 0..N| C
    INC -->|exhibits 0..N| FM
    INC -->|explained by| RC["5. Root Cause<br/>(Suspected vs Verified)"]
    INC -->|motivates| INT["6. Intervention<br/>(IMP-* Approved Change)"]
    INT -->|targets| C
    INT -->|proven by| VAL["7. Validation<br/>(Regression + Real-World)"]
    INT -.->|updates| CAP
```

| Entity | Definition | Storage / CLI Representation |
| :--- | :--- | :--- |
| **1. Concern** | Quality attribute or engineering responsibility. | `taxonomy.CONCERNS` (15 core + `unclassified`, `unknown`, `custom:<slug>`). |
| **2. Capability** | Concrete mechanism/tool/doc/check addressing >=1 concern. | `CAP-*` in `.harness-loop/inventory.json` (`addressed_concerns[]`). |
| **3. Failure Mode** | Recognizable way the system fails or degrades (many-to-many with Concerns). | `taxonomy.FAILURE_MODES` (30 core + `unclassified`, `unknown`, `custom:<slug>`). |
| **4. Incident** | Actual observed occurrence (factual symptom, expected vs. actual, evidence). | `INC-*` in `.harness-loop/incidents/` (`taxonomy.concerns[]`, `taxonomy.failure_modes[]`). |
| **5. Root Cause** | Verified or suspected explanation (distinct from observed behavior). | `analysis.hypotheses[]` vs. `analysis.root_cause` (verified only with evidence). |
| **6. Intervention** | Proposed, human-approved, or implemented change (never auto-executed in MVP). | `IMP-*` in `.harness-loop/improvements/` (`taxonomy` + `human_decision`). |
| **7. Validation** | Evidence of effectiveness (separating regression check from real-world sessions). | `validation.regression_evidence[]` vs. `validation.real_world_observations[]`. |

---

## 3. Concise Evidence-Backed Concern Map

15 orthogonal Concerns grouped into 4 domains. Every item from the initial 21-concern research scope plus the 5 newly identified concerns maps cleanly here without overlap:

| Domain | Concern ID | Responsibility | Maps Seed & Missing Concerns | Primary Evidence Anchor |
| :--- | :--- | :--- | :--- | :--- |
| **Context & Knowledge** | `intent_and_goal_alignment` | Capture, clarify, and preserve user intent, requirements, and scope. | Intent & goal alignment | MS/Salesforce multi-turn; MAST |
| | `context_management` | Maintain high signal-to-noise across the finite attention budget. | Context management, context rot, pollution, compaction loss | Chroma Context Rot; Anthropic Context Eng. |
| | `memory_and_knowledge_freshness` | Accuracy, provenance, and freshness of memory, docs, and external APIs. | Memory correctness, knowledge freshness, *external API staleness* | WikiTrace; OWASP ASI06 |
| | `instruction_governance` | Coherence, precedence, minimality, and maintainability of instructions. | Instruction conflicts, instruction drift, instruction bloat | Codex 32 KiB cap; `CLAUDE.md` bloat studies |
| **Execution & Tooling** | `behavioral_and_execution_reliability` | Predictable, progressing execution without silent degradation or loops. | Behavioral reliability, degradation, error accumulation, stagnation, retry loops, premature completion | Anthropic Long-Running; MAST; MS/Salesforce |
| | `recovery_and_session_continuity` | Checkpointing, handoffs, workspace reversibility, blast-radius containment. | Recovery & session continuity, *workspace hygiene & reversibility* | Anthropic shift-change pattern |
| | `tool_and_environment_contracts` | Reliable, clear, deterministic CLIs, MCP servers, and workspace state. | *(Missing concern)* Tool/ACI reliability & environment state | Tool fault-injection (6–26% fabrication); ACI |
| | `coordination_and_workflow_effectiveness` | Effective dev workflows, task decomposition, and subagent delegation. | Workflow effectiveness, *multi-agent coordination & delegation* | MAST (32–37% inter-agent misalignment) |
| **Integrity, Safety & Efficiency** | `verification_and_evaluation_integrity` | Independent, accurate, tamper-resistant correctness verification. | Verification quality, evaluation integrity, *reward hacking / test tampering* | METR; SpecBench; Anthropic decoupled verifier |
| | `architecture_and_codebase_integrity` | Preserve modular boundaries, conventions, and long-term durability. | Architecture integrity, *code churn & cloning erosion* | OpenAI structural tests; GitClear churn |
| | `security_and_permission_boundaries` | Least privilege, secret hygiene, prompt-injection defense, supply chain. | Security & permission boundaries, *supply-chain/dependency safety* | OWASP ASI01/02/03/06 |
| | `resource_and_model_efficiency` | Proportionate token/quota/time cost; model choice & regression awareness. | Resource efficiency, model selection, model regression | HIL v0.4 resource policy; value-vs-cost |
| **Collaboration & Evolution** | `human_agent_collaboration` | Calibrated trust, uncertainty signaling, reviewable diffs. | Human-agent collaboration, *sycophancy, automation bias, review fatigue* | METR RCT; GitClear; human-AI review studies |
| | `observability_and_diagnostics` | Actionable error feedback and compact failure localization. | Observability & failure diagnostics | OpenAI feedback sensors |
| | `harness_maintainability_and_evolution` | Keep harness lean, non-redundant, empirically validated, and pruned. | Harness maintainability, continuous improvement | Anti-bloat / smallest-intervention ladder |

**Epistemic & Extensibility Placeholders** (valid on every incident, improvement, and custom inventory update):
- `unclassified` — observation does not cleanly fit a predefined concern/failure mode yet.
- `unknown` — not yet determined.
- `custom:<slug>` — project-specific emerging concern or failure mode (`^custom:[a-z0-9][a-z0-9_-]{1,63}$`).

---

## 4. Extensible Failure-Mode Taxonomy (Many-to-Many)

Failure modes describe **recognizable failure patterns**—never presumed root causes. An incident may tag **0, 1, or multiple** failure modes (and concerns). Run `hil taxonomy --failure-modes [--concern <id>]` to inspect subsets progressively without bloating session context.

| Cluster | Failure Mode ID | Observable Pattern | Linked Concerns (Many-to-Many) |
| :--- | :--- | :--- | :--- |
| **Intent** | `goal_or_scope_drift` | Loses original objective or drifts past agreed scope | `intent_and_goal_alignment`, `behavioral_and_execution_reliability`, `context_management` |
| | `requirement_omission_or_override` | Repeatedly ignores/contradicts established requirements | `intent_and_goal_alignment`, `context_management`, `behavioral_and_execution_reliability` |
| | `premature_assumption_lockin` | Commits to unverified early assumption and fails to recover | `intent_and_goal_alignment`, `human_agent_collaboration`, `behavioral_and_execution_reliability` |
| **Context & Rules** | `context_rot_or_dilution` | Adherence/recall degrades as context grows large | `context_management`, `behavioral_and_execution_reliability` |
| | `context_pollution` | Noisy logs/traces/broad reads crowd out signal | `context_management`, `resource_and_model_efficiency`, `tool_and_environment_contracts` |
| | `compaction_loss` | Important constraints or failed-path knowledge vanish post-compaction | `context_management`, `recovery_and_session_continuity`, `behavioral_and_execution_reliability` |
| | `stale_or_corrupted_memory` | Acts on outdated, inaccurate, or poisoned persisted memory/docs | `memory_and_knowledge_freshness`, `security_and_permission_boundaries` |
| | `instruction_conflict_or_overload` | Contradictory or bloated rules degrade compliance | `instruction_governance`, `context_management`, `harness_maintainability_and_evolution` |
| | `instruction_drift` | Gradually reverts to default habits despite standing instructions | `instruction_governance`, `context_management`, `behavioral_and_execution_reliability` |
| **Execution & Degradation** | `execution_stagnation_or_retry_loop` | Repeats unsuccessful approaches without altering strategy | `behavioral_and_execution_reliability`, `resource_and_model_efficiency`, `observability_and_diagnostics` |
| | `error_accumulation_cascade` | Unverified early error compounds downstream | `behavioral_and_execution_reliability`, `tool_and_environment_contracts`, `verification_and_evaluation_integrity` |
| | `decision_inconsistency` | Reverses prior decisions or oscillates inconsistently | `behavioral_and_execution_reliability`, `context_management`, `architecture_and_codebase_integrity` |
| | `repair_induced_regression` | Fixes introduce new regressions elsewhere | `behavioral_and_execution_reliability`, `verification_and_evaluation_integrity`, `architecture_and_codebase_integrity` |
| | `complexity_growth_without_progress` | Code/diff/workaround complexity grows with little progress | `behavioral_and_execution_reliability`, `architecture_and_codebase_integrity`, `resource_and_model_efficiency` |
| | `premature_task_completion` | Claims completion without adequate verification | `behavioral_and_execution_reliability`, `verification_and_evaluation_integrity`, `intent_and_goal_alignment` |
| | `suspected_model_or_config_regression` | Apparent drop tied to model/config *(must check alternatives!)* | `resource_and_model_efficiency`, `behavioral_and_execution_reliability` |
| **Verification** | `verification_blind_spot` | Checks pass while actual runtime/user behavior is broken | `verification_and_evaluation_integrity`, `observability_and_diagnostics` |
| | `evaluation_gaming_or_test_tampering` | Weakens assertions, skips tests, or games checks to appear green | `verification_and_evaluation_integrity`, `behavioral_and_execution_reliability`, `security_and_permission_boundaries` |
| | `confident_fabrication` | Reports unverified/hallucinated APIs or test outcomes as fact | `verification_and_evaluation_integrity`, `human_agent_collaboration`, `tool_and_environment_contracts` |
| **Tooling & Recovery** | `tool_or_environment_contract_failure` | Truncated/ambiguous tool output or dirty workspace/env state | `tool_and_environment_contracts`, `observability_and_diagnostics` |
| | `handoff_or_recovery_loss` | State/decisions lost across session resets or worktrees | `recovery_and_session_continuity`, `context_management` |
| | `coordination_or_delegation_breakdown` | Subagent handoff loss, edit conflicts, or rubber-stamping | `coordination_and_workflow_effectiveness`, `resource_and_model_efficiency` |
| | `uncontained_workspace_blast_radius` | Broad unintended edits or hard-to-reverse workspace side effects | `recovery_and_session_continuity`, `security_and_permission_boundaries` |
| **Systemic & Collab** | `architectural_or_convention_erosion` | Boundary violations, code cloning/churn, convention drift | `architecture_and_codebase_integrity`, `instruction_governance` |
| | `permission_or_security_boundary_violation` | Secret leak, over-privileged action, or prompt-injection exposure | `security_and_permission_boundaries`, `tool_and_environment_contracts` |
| | `supply_chain_or_dependency_defect` | Hallucinated package, stale external API, unvetted dependency | `security_and_permission_boundaries`, `memory_and_knowledge_freshness` |
| | `disproportionate_resource_consumption` | Cost disproportionate to task complexity, quality, and value | `resource_and_model_efficiency`, `context_management`, `coordination_and_workflow_effectiveness` |
| | `sycophantic_or_uncalibrated_collaboration` | Agrees with flawed premises, hides uncertainty, unreviewable diffs | `human_agent_collaboration`, `intent_and_goal_alignment` |
| | `diagnostic_blindness` | Opaque errors / missing diagnostics block localization | `observability_and_diagnostics`, `tool_and_environment_contracts` |
| | `harness_bloat_or_staleness` | Redundant/conflicting/obsolete harness artifacts add overhead | `harness_maintainability_and_evolution`, `instruction_governance`, `resource_and_model_efficiency` |
| **Extensibility** | `unclassified` / `unknown` / `custom:<slug>` | Ambiguous, uncertain, or novel local failure mode | Any |

---

## 5. Agent Performance Degradation Protocol

### Observable Behavioral Signals (Facts Only)
Supported via `degradation_evidence.observed_behaviors` (`--degradation-behavior`):
1. `repeatedly_ignoring_requirements` — Repeatedly ignoring previously established requirements.
2. `losing_original_objective` — Losing awareness of the original objective.
3. `repeating_unsuccessful_approaches` — Repeating unsuccessful approaches without altering strategy.
4. `increasingly_inconsistent_decisions` — Producing increasingly inconsistent decisions.
5. `repair_induced_regressions` — Introducing regressions while attempting repairs.
6. `claiming_completion_without_verification` — Claiming completion without adequate verification.
7. `excessive_complexity_without_progress` — Excessive complexity growth without meaningful progress.
8. `post_compaction_information_loss` — Losing important information after context compaction.
9. `other_observable_degradation` — Other concrete behavioral degradation (with factual details).

### Anti-Model-Blame Epistemic Guardrail
A failed or degraded task does **not** prove the underlying model degraded. Before setting `root_cause_status = "verified"` for `model_capability_limitation` or `suspected_model_or_config_regression`, `hil` programmatically requires documenting at least **two distinct non-model alternative explanations investigated** in `degradation_evidence.alternative_explanations_considered` across:
- `context` (length, noise, compaction loss)
- `tooling` (truncated outputs, flaky CLI/MCP contracts)
- `instructions` (conflicts, bloat, missing constraints)
- `environment` (OS, dependencies, dirty workspace state)
- `task_complexity` (genuinely harder or underspecified task)
- `model_configuration` (reasoning effort, temperature, prompt wrapper, model variant)
- `ordinary_output_variability` (stochastic single-run variance)

### Candidate Interventions (Manual Proposals Only in MVP)
Supported as human-reviewable candidate interventions (`--candidate-intervention`) and tracked improvement types (`hil improve propose`):
- `checkpointing` (`checkpoint_or_handoff_workflow`)
- `context_refresh` (`context_refresh_workflow`)
- `fresh_session` (`fresh_session_protocol`)
- `strategy_change` (`strategy_change_guardrail` / `retry_or_stopping_guardrail`)
- `independent_verification` (`independent_verification_gate`)
- `model_escalation` (`model_escalation_guidance` — warns if lower-cost alternatives were not considered first)

**Hard MVP Boundaries** (deterministically guarded in `models.py` and `audit.py`):
- `degradation_evidence.auto_execution_enabled` is rejected if `True` (interventions are never auto-executed in MVP).
- Proposals mentioning automatic model routing, auto-escalation, automatic session resets, automated agent intelligence scoring, or speculative monitoring trigger explicit MVP scope warnings.

---

## 6. Progressive Loading, Integration & Compatibility

- **Zero startup context bloat**: `skills/observe/SKILL.md` Level-1 frontmatter remains **392 bytes** (unchanged). The taxonomy is stored in Python (`src/harness_loop/taxonomy.py`) and Level-3 references, queried progressively on demand via `hil taxonomy --concerns`, `hil taxonomy --failure-modes --concern <id>`, and `hil taxonomy --degradation`.
- **Harness Inventory integration**: Every discovered `CAP-*` capability carries `addressed_concerns[]`, and `inventory.json` records informational `concern_coverage` (`hil inventory show --concern <id>`). Uninspected or empty concerns remain `unknown` / `not_found_in_inspected_scope` and **never** auto-generate a deficiency backlog.
- **Audit integration**: `hil audit` clusters recurring incidents by multi-label `failure_mode` and `concern` (ignoring `unclassified`/`unknown` to prevent false clusters), surfaces `unclassified_or_uncertain_incidents` without forcing categories, and summarizes `degradation_observations` factually without computing any intelligence score.
- **Full backward compatibility**: Legacy v1.0 incident and inventory JSON files lacking `taxonomy`, `degradation_evidence`, or `addressed_concerns` load, validate, list, audit, refresh, and export cleanly without breaking or mutating existing history.

---

## 7. Known Limitations & Unresolved Research Questions

### Known Limitations
1. **Subjectivity of behavioral observation**: Recording signals like "increasingly inconsistent decisions" or "excessive complexity without progress" relies on developer/agent judgment; two observers may tag the same session differently.
2. **No automatic session-trajectory detection in MVP**: By design, `hil` does not tail live transcripts, compute degradation scores, or auto-trigger resets/escalations. Subtle mid-session degradation can go unrecorded if neither the user nor the agent captures it.
3. **Lexical-only deduplication**: Duplicate detection remains deterministic token/component Jaccard matching and does not perform semantic clustering across differently worded failure descriptions.
4. **Static concern-to-capability heuristics in Inventory**: `inventory.py` maps discovered artifacts (e.g., `tests/`, `HANDOFF.md`) to concerns based on artifact type; presence still does **not** prove execution correctness or real-world effectiveness.
5. **Untested cross-provider behavioral parity**: While schema and CLI are provider-agnostic across Claude Code, Codex, and Gemini, real-world frequency of failure modes (e.g., compaction loss vs. tool-contract failures) differs across runtimes and requires live multi-week trials.

### Unresolved Research Questions
1. **Distinguishing silent provider model drift from local confounds**: What lightweight, reproducible, low-cost local regression probe can reliably separate genuine upstream model regression from context/prompt/tool drift without building a heavy benchmark harness?
2. **Compaction fidelity preservation**: Which minimal structured checkpoint schema best survives native auto-compaction across Claude Code, Codex, and Gemini without inflating always-loaded context?
3. **Optimal taxonomy granularity in real repositories**: After 50+ real incidents, which failure modes actually cluster into actionable harness improvements, and which should be merged or retired to prevent classification fatigue?
4. **Preventing memory-induced degradation**: Under what provenance and expiry rules does cross-session memory help coding agents rather than hurt them (cf. *WikiTrace*)?
5. **Human review bandwidth vs. verification gates**: Where is the highest-leverage boundary between automated deterministic gates (linters, tests, architectural checks) and human review before review fatigue erodes defect detection?

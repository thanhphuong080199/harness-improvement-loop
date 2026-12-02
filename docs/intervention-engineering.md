# Intervention Engineering, Engineering Judgment & Continuous Capability Improvement

An evidence-backed reference for selecting, implementing, evaluating, and learning from development harness interventions in **Harness Improvement Loop (`hil`)**. Loaded strictly on demand (`hil taxonomy --interventions [--family <id>]`, `hil recall`) with **zero always-loaded context overhead** in ordinary coding sessions.

---

## 1. Evidence-Backed Research Findings & Counterexamples

| Source / Study | Evidence Type | Core Decision-Changing Finding |
| :--- | :--- | :--- |
| **Gloaguen et al. (ETH Zurich SRI Lab, 2026)** — *Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?* (arXiv) | Empirical evaluation across Claude, Codex, Qwen | LLM-generated repository context files (`/init`) **decreased** task success rates vs. no context file while increasing inference costs by **>20%**. Human-written files yielded only marginal gains when minimal. **Mechanism**: agents obey prescriptive prose via *over-enforcement* (broader reads, redundant formatting/test loops—"more work, not better work"). |
| **ACL 2026** — *How Memory Management Impacts LLM Agents: An Empirical Study of Experience-Following Behavior* & **SkillsBench (2026)** | Empirical agent memory studies | Agents exhibit **experience-following bias**: retrieved past memories with subtle flaws cause **error propagation** and **misaligned replay** in different structural contexts. Self-authored agent memory underperforms due to poor deletion/invalidation hygiene; raw transcript search yields ~0 net SWE benefit while reintroducing circular debugging drift. Unpurged stale memory causes up to **100% relapse** after conversational-only fixes. |
| **Vercel (`d0`) Case Study** & **Anthropic "Unharnessing" Guidance** | Production case studies | Removing ~80% of 16 specialized hand-coded micro-tools in favor of minimal filesystem/bash affordances raised success **80% → 100%**, cut latency **3.5x**, tokens **-37%**, and steps **-42%**. Stale scaffolding built for weaker models actively fights frontier reasoning—**"addition by subtraction"** is a first-class intervention. |
| **Yang et al. (Princeton, NeurIPS 2024)** — *SWE-agent: Agent-Computer Interfaces (ACI)* | Primary paper | Purpose-built, token-efficient command surfaces, structured outputs, and immediate syntax/lint feedback reduce reasoning burden far better than longer system prompts. |
| **Ford, Parsons, Kua, Sadalage** — *Building Evolutionary Architectures* & **NIOSH / Google SRE Hierarchy of Controls** | Established SWE & SRE practices | Administrative controls ("add a wiki rule / be more careful") suffer high decay. Prefer **Elimination by Design** (cleaner software architecture) and **Engineering Controls** (automated architectural fitness functions, linters, contract tests) when recurrence or severity warrants maintenance cost—while avoiding false-positive rigidity where human judgment is required. |
| **OpenAI Harness Engineering (Codex)**, **Anthropic Context & Long-Running Harnesses**, **MS/Salesforce Multi-Turn**, **UC Berkeley MAST**, **METR** | Reused from [concern-and-failure-taxonomy.md](concern-and-failure-taxonomy.md) | Attention is a finite budget (`AGENTS.md` 32 KiB cap); multi-turn premature lock-in drops reliability ~39% (fresh session + checkpoint beats polluted threads); decoupled verification mitigates premature completion and reward hacking. |

### Assumptions Challenged by Evidence
1. **More project knowledge / memory automatically compounds capability**: **Refuted.** Uncurated, unverified, or stale memory actively degrades performance via experience-following bias. Institutional memory compounds only when paired with provenance, applicability conditions, freshness checks, and deletion/invalidation.
2. **A small prose instruction is always cheaper than an executable tool**: **Refuted.** Always-loaded instructions incur recurring token and behavioral overhead on *every* turn (>20% cost inflation in ETH Zurich 2026); a compact CLI or linter check has higher upfront effort but ~0 per-turn attention overhead.
3. **Deterministic enforcement is always superior to advisory guidance**: **Refuted.** Rigid hooks/linters on evolving or nuanced rules cause false positives, escape-hatch abuse, and developer friction; advisory docs or human approval remain superior when legitimate exceptions are frequent.
4. **Every repeated defect indicates an AI-harness gap**: **Refuted.** Often the underlying *software architecture* (hidden coupling, ambiguous contracts) is the true root cause, and refactoring the software beats adding agent instructions.

---

## 2. Extensible Intervention Taxonomy (13 Families + `custom:<slug>`)

Query progressively via `hil taxonomy --interventions [--family <id>]`. Every predefined `intervention_type` plus extensible `custom:<slug>` is supported on `IMP-*` records without schema redesign.

| # | Family ID | Enforcement Spectrum | Representative `intervention_type` IDs | When Preferable / When to Avoid |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `context_engineering` | Advisory → Affordance | `improve_context_discovery`, `context_or_skill_pruning`, `context_refresh_workflow` | Prefer when capabilities exist but are missed, or always-loaded context bloats. Avoid magnifying broken tools. |
| 2 | `knowledge_and_memory` | Advisory | `knowledge_or_decision_record`, `stale_knowledge_cleanup`, `improve_documentation` | Prefer for non-inferable rationale with provenance or purging outdated docs. Avoid storing volatile/unverified rules. |
| 3 | `instructions_and_guidance` | Advisory | `remove_conflicting_instructions`, `provider_hook_or_scoped_rule`, `clarify_requirements` | Prefer pruning conflicts or path-scoping over adding always-loaded prose. |
| 4 | `skills_and_workflows` | Workflow | `improve_existing_skill`, `reusable_workflow`, `consolidate_or_simplify_capabilities` | Prefer improving/merging existing on-demand skills (`disable-model-invocation: true` for manual workflows). |
| 5 | `tools_and_environment` | Affordance (ACI) | `project_cli_tool`, `improve_error_messages`, `dev_environment_setup` | Prefer for error-prone multi-step commands or opaque failures. Avoid micro-tool proliferation (Vercel `d0`). |
| 6 | `constraints_and_guardrails` | Deterministic | `executable_architecture_constraint`, `approval_or_permission_boundary`, `provider_hook_or_scoped_rule` | Prefer for recurring boundary violations or high-severity security hazards. Avoid on evolving/high-exception rules. |
| 7 | `verification_and_feedback` | Feedback → Deterministic | `regression_test`, `targeted_verification_workflow`, `independent_verification_gate` | Prefer fast, non-mock-blind checks closing verified gaps. Avoid flaky/slow tests that incentivize skipping. |
| 8 | `agent_health_and_recovery` | Workflow (Manual-Only MVP) | `checkpoint_or_handoff_workflow`, `fresh_session_protocol`, `retry_or_stopping_guardrail`, `strategy_change_guardrail` | Prefer after ruling out deterministic tooling/instruction bugs. Never auto-execute resets/escalations in MVP. |
| 9 | `resource_and_model_management` | Advisory → Workflow | `context_or_skill_pruning`, `targeted_verification_workflow`, `model_or_effort_guidance`, `model_escalation_guidance` | Eliminate waste *before* downgrading effort or escalating model; always preserve correctness verification. |
| 10 | `observability_and_diagnostics` | Affordance → Feedback | `runtime_diagnostic_or_inspection_tool`, `improve_error_messages`, `targeted_investigation` | Prefer when blind guessing or partial-output fabrication occurs. Keep outputs compact/structured. |
| 11 | `software_architecture_and_design` | Elimination by Design | `software_architecture_improvement` | Prefer when codebase structure itself makes correct edits error-prone. Avoid without characterization tests. |
| 12 | `human_collaboration` | Advisory → Workflow | `clarify_requirements`, `approval_or_permission_boundary` | Prefer for recurring requirement ambiguity or high-risk actions. Avoid over-prompting safe routine operations. |
| 13 | `capability_lifecycle` | Governance | `consolidate_or_simplify_capabilities`, `remove_harness_complexity`, `targeted_investigation`, `none` | First-class lifecycle outcomes: consolidate, replace, disable, remove, roll back, investigate, or do nothing. |

**Lifecycle Outcome Types (`--outcome`)**: `fix_defect_only`, `improve_existing_capability`, `add_new_capability`, `replace_capability`, `consolidate_or_simplify`, `remove_ineffective_capability`, `experiment_first`, `gather_more_evidence`, `defer`, `reject`.

---

## 3. Selection Methodology, Existing-Capability-First & Decision Quality

1. **Nature of Failure First**: Separate ordinary defects, expected TDD iteration, unclear requirements, agent slips, software-architecture defects, environment limits, and genuine harness gaps. Do not force every incident into a harness explanation.
2. **Existing Capability First (7-Way Attribution)**: Consult `hil audit` (`inventory_summary` + live `existing_harness`) to classify whether the relevant capability is: *(1) missing, (2) not discovered, (3) not invoked, (4) used incorrectly, (5) ineffective/misleading, (6) conflicting, or (7) unrelated to the harness*.
3. **Consult Historical Experience First (`hil recall`)**: Retrieve matching prior `IMP-*` and `LES-*` records (both effective and unsuccessful/reverted) and inspect `freshness_status`. `hil` deterministically warns if a proposal repeats a previously `ineffective`/`harmful`/`rolled_back` mechanism for the same failure mode/concern without citing it in `--prior-experience`.
4. **Calibrated 8-Question Gate** (codified in `skills/audit/references/audit-policy.md`):
   - *Known vs. assumed?* | *What would disprove the diagnosis?* | *Justified now (recurrence >= 2 or severe security/data-loss containment)?* | *Existing capability attribution?* | *Historical evidence & freshness?* | *Alternatives across families (incl. removal/architecture/no-change)?* | *Total lifecycle cost, conflicts & provider portability?* | *Two-stage validation & reconsideration/removal triggers?*
5. **Time-Horizon Separation (`--time-horizon`)**: Explicitly separate `immediate_remediation` (fix defect / contain hazard / reset session), `preventive_improvement` (stop recurrence), `long_term_capability` (institutional memory / architecture / diagnostics), and `investigation_or_noop`.
6. **Minimal Effective Intervention**: Choose the smallest intervention likely to fix the underlying cause with positive **total lifecycle value** (accounting for per-turn context cost, maintenance burden, developer friction, and reversibility).

---

## 4. Historical Learning & Progressive Knowledge Retrieval (Knowledge Utilization Lifecycle)

Storage alone is not learning. HIL supports the 9-step utilization lifecycle without vector databases or always-loaded history dumps:

```text
Observe (INC-*) -> Audit + Recall (hil audit / hil recall) -> Decide & Propose (IMP-* with --prior-experience)
  -> Human Approval -> Implement -> Stage 1 Technical Verification (regression_verified)
  -> Stage 2 Real-World Observation (observed_effective / partially_effective / ineffective / harmful / adapted / removed)
  -> Freshness Check on Future Retrieval (harness_revision / repo_revision / post_fix_recurrences)
  -> Level D Evaluation (hil metrics / hil impact: experience_utilization)
```

- **Zero normal-session context growth**: History lives in `.harness-loop/` and is retrieved **only on demand** via `hil recall --concern|--failure-mode|--component|--intervention-type|--outcome-group|--query` (and matched automatically for open incidents inside `hil audit`).
- **Anti-staleness guard**: Every recalled record displays `freshness_status` (`current`, `harness_changed_verify_applicability`, `repo_changed_verify_applicability`, `regressed_or_invalidated`, `unsuccessful_or_reverted`, `unverified_in_real_world`) so new agents never blindly replay obsolete conclusions.

---

## 5. Provider-Agnostic Architecture & Compatibility Matrix

Prefer **portable project-level mechanisms** (linters, tests, project CLIs, `AGENTS.md` essentials, canonical `.agents/skills/` / `skills/`) whenever possible. Mark provider-specific interventions with `--provider-scope provider_specific --provider <name> --provider-note "<limitations>"`.

| Capability | Claude Code (Verified CLI `2.1.89` + Docs) | OpenAI Codex (Docs; Live CLI Untested on Host) | Google Gemini CLI (Docs; Live CLI Untested on Host) | Portability Guidance |
| :--- | :--- | :--- | :--- | :--- |
| **Always-Loaded Instructions** | `CLAUDE.md`, `.claude/CLAUDE.md` | `AGENTS.md`, `AGENTS.override.md` (32 KiB cap) | `GEMINI.md` (hierarchical) | Keep minimal (essentials only); never duplicate long rules across all three. |
| **Path-Scoped Rules** | `.claude/rules/*.md` (`paths:` frontmatter) | Subdirectory `AGENTS.md` | Subdirectory `GEMINI.md` | Not 1:1 portable; document gap via `--provider-note`. |
| **Skills (Progressive)** | `.claude/skills/`, Plugin `skills/` (`disable-model-invocation`) | `.agents/skills/` (`$skill-name`) | `.agents/skills/`, `.gemini/skills/` (`activate_skill` + consent) | High portability via open Agent Skills standard (`skills/`). |
| **Deterministic Hooks** | `.claude/settings.json` (`SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`; exit `2` blocks) | `.codex/hooks.json` / `requirements.toml` (`PreToolUse`, `PermissionRequest`, `UserPromptSubmit`; exit `2` blocks) | `.gemini/settings.json` (`SessionStart`, `BeforeTool`, `AfterTool`, `AfterModel`; exit `2` / deny) | Provider-specific config & event names; wrap shared logic in a portable repo script (`bin/` or `scripts/`). |
| **Permissions** | `.claude/settings.json` (`allow`/`ask`/`deny`) | Managed policies / `requirements.toml` / sandbox | Sandbox & tool policy / hook deny | Provider-specific; never assume one config protects all agents. |
| **Native Usage / Context** | `/cost`, `/context`, `/compact`, `/resume`, `effortLevel` | Native CLI compaction/effort controls | `maxSessionTurns`, native CLI stats | Reuse provider-native tools; never build custom billing scrapers or touch auth secrets. |

---

## 6. Evaluation Compatibility & Four-Level Compounding Capability Framework

All metrics reuse existing canonical `.harness-loop/` records (`INC-*`, `IMP-*`, `TSK-*`, `OBS-*`, `inventory.json`)—no separate subsystem, no single arbitrary maturity score, no fabricated ROI/hours saved:

- **Level A — HIL Effectiveness (`hil metrics`)**: Noise/dismissed rate, duplicate rate, auto vs. manual share, spot-check recall/precision, proposal approval rate, no-harness-change discipline, anti-bloat warnings. *(Supports HIL self-dogfooding / Loop 3 via the exact same workflow and approval gates.)*
- **Level B — Development Harness Effectiveness (`hil metrics`, `hil impact`)**: Improvement lifecycle funnel (`proposed` → `approved` → `implemented` → `regression_verified` → `observed_effective` / `partially_effective` / `ineffective` / `harmful` / `adapted` / `removed` / `rolled_back`), post-intervention recurrence with git exposure check, enforcement mix, simplification/removal count, cost trade-off warnings.
- **Level C — Engineering Outcomes (`hil task log`, `hil impact`)**: Task success rate (including abandoned/failed/interrupted in denominator), first-pass success rate, active incidents per logged task, human corrections per task, measured tokens per successful task (strictly separated from estimates/quota), confounder & sample-size guards.
- **Level D — Experience Utilization (`hil metrics`, `hil impact`)**: Count/IDs of improvements referencing prior historical experience (`prior_experience_refs`), unique reused prior `IMP-*`/`LES-*` refs, unsuccessful interventions preserved as negative evidence—with explicit caveat that citation count alone does not prove causal attribution.

---

## 7. Gap Analysis Against Pre-Existing Implementation

| Finding / Capability | Classification | Existing Evidence & Action Taken / Rationale |
| :--- | :--- | :--- |
| Epistemic separation (facts ≠ hypotheses ≠ verified root cause), approval gate, two-stage validation, secret guard, project/worktree isolation | **ALREADY SATISFIED** | Enforced deterministically in `models.py` & `store.py` (62 passing tests). Preserved unchanged. |
| Harness Inventory (`CAP-*`) & 7-way attribution | **ALREADY SATISFIED** | `inventory.py` + `audit.py` already discover 12 categories and cross-link `CAP-*` ↔ `INC-*`. |
| Multi-label concern & failure-mode taxonomy + agent degradation anti-model-blame guards | **ALREADY SATISFIED** | `taxonomy.py` + `models.py` (15 concerns, 30 failure modes, `custom:<slug>`). Preserved unchanged. |
| Evaluation integrity (task denominators, observer bias, period comparison, sanitized export) | **ALREADY SATISFIED** | `metrics.py` + `impact.py` + `export.py`. Preserved and extended compatibly. |
| **Historical intervention surfacing in `hil audit` & repeat-failure guard** | **MISSING AND NECESSARY FOR MVP** | *Gap:* `hil audit` previously hid `ineffective`/`rolled_back`/`removed`/`rejected` records and never warned when repeating failed approaches. **Implemented** in `audit.py` (`historical_experience`, `unsuccessful_or_reverted`, repeat-failure proportion warning). |
| **Selective progressive historical retrieval (`hil recall`) with freshness/staleness flags** | **MISSING AND NECESSARY FOR MVP** | *Gap:* No way for a future coding agent or audit to query relevant past interventions/lessons by concern/failure_mode/component/query without scanning all JSON files, and no staleness detection. **Implemented** (`hil recall` + `_assess_intervention_freshness`). |
| **Foundational `IMP-*` provenance fields (`prior_experience_refs`, `provider_compatibility`, `applicability_conditions`, `diagnosis_confidence`, `time_horizon`) & `partially_effective`/`harmful` verdicts** | **MISSING AND NECESSARY FOR MVP** | *Gap:* Difficult to recover later for Level D evaluation, provider compatibility (Scenario 12), and honest harmful/partial verdicts. **Implemented** as backward-compatible optional fields in `models.py`, `cli.py`, `metrics.py`, `impact.py`. |
| **Extensible intervention taxonomy + progressive mechanism guidance (`hil taxonomy --interventions`)** | **PARTIALLY SATISFIED → COMPLETED FOR MVP** | *Gap:* Flat 25-item tuple lacked software architecture, runtime diagnostic, consolidation, investigation, `custom:<slug>` extensibility, and when-to-avoid guidance. **Implemented** in `taxonomy.py` + `models.py` (0 startup bytes). |
| **Cumulative harness complexity signals in `hil audit`** | **PARTIALLY SATISFIED → COMPLETED FOR MVP** | *Gap:* `hil audit` checked individual proposals but not aggregate instruction bloat / overlapping auto-skills / accumulated failed interventions. **Implemented** lightweight deterministic signals in `audit.py`. |
| Live multi-model comparative benchmark (Current vs. Revised HIL vs. Baseline) | **REQUIRES REAL-WORLD EVIDENCE** | Live interactive LLM sessions across Claude Code / Codex / Gemini are outside deterministic unit tests; must be evaluated during controlled dogfooding (`docs/live-trial-protocol.md`). |
| Semantic/vector retrieval, dedicated Intervention Engine, rule engine, auto-conflict graph, background monitoring, cross-project centralized DB | **PREMATURE / REJECTED WITH JUSTIFICATION** | Disproportionate complexity for tens–low hundreds of project records; zero evidence that deterministic JSON + `hil recall` is insufficient. Deliberately excluded from MVP. |

---

## 8. Known Limitations, Deferred Features & Feature Freeze Recommendation

### Known Limitations
1. **Deterministic verification ≠ live LLM behavioral compliance**: Unit tests validate data contracts, guardrails, recall, freshness flags, and proportion warnings—not that every LLM will reliably invoke `hil recall` or exercise senior-level judgment in open-ended sessions.
2. **Lexical/tag-based recall only**: `hil recall` matches on concerns, failure modes, components, intervention types, and keywords; semantically equivalent issues with completely disjoint vocabulary may be missed until real-world volume justifies richer indexing.
3. **Freshness check is revision-based heuristic**: Detecting `harness_revision` or `repo_revision` drift flags potential staleness for human/agent verification; it does not automatically prove an old intervention is broken.
4. **Live Codex and Gemini CLI parity untested on this host**: Only Claude Code CLI (`2.1.89`) was verified locally; Codex and Gemini support relies on verified official documentation and requires live trials.
5. **No live comparative LLM experiment executed in this task**: All validation results are deterministic & synthetic-fixture checks, not empirical proof of compounding capability yet.

### Deliberately Deferred Until Real-World Evidence Exists
- Semantic/embedding retrieval or clustering (defer until a repo has 50+ incidents where tag/keyword recall demonstrably fails).
- Automated cross-intervention dependency/conflict graph.
- Selective deterministic observation hooks (`Stop` / `PostToolUse`) — defer until dogfooding spot-checks prove auto-observation recall is insufficient.
- Automated incident replay benchmark harness for before/after model/harness comparisons.
- Automated cross-project lesson promotion / Harness Lab ingestion service.

### Feature Freeze & Dogfooding Readiness Decision
**Recommendation: READY FOR FEATURE FREEZE & CONTROLLED DOGFOODING.**
The foundational MVP loop—Observation (`observe`), Inventory (`inventory`), Extensible Concern/Failure-Mode/Intervention Taxonomy (`taxonomy`), Progressive Historical Recall with Freshness (`recall`), Pre-Audit & Decision Quality (`audit`), Controlled Human-Approved Lifecycle (`improve`), and Honest 4-Level Evaluation & Product Impact Reporting (`metrics`, `impact`, `case-study`, `export-lesson`)—is complete, zero-dependency, backward-compatible, and maintains **392 bytes** of auto-eligible Level-1 context overhead. Further features should emerge strictly from real dogfooding incidents, failed interventions, and measured outcomes.

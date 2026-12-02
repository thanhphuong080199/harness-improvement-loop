# Architecture Decision & Design Trade-offs

## 1. System Overview

```text
Normal Coding Session (Claude Code / Codex / Gemini)
   │
   ├─ Always-loaded context: ~584 B routing snippet + ~406 B Level-1 skill frontmatter
   │
   ├─ Failure / Human Correction (non-TDD)
   │     └─► On-demand Skill (Level 2) ─► `hil capture` / `hil append`
   │           ├─ Secret scanner (block or --redact)
   │           ├─ Duplicate detector (Jaccard + component + category)
   │           ├─ Epistemic validator (facts ≠ hypotheses ≠ verified root cause)
   │           └─ Atomic write + flock ─► `<repo>/.harness-loop/incidents/INC-*.json`
   │
   └─ On-Demand Audit (`hil audit` + Skill Mode B)
         ├─ Deterministic pre-audit (0 model tokens):
         │     recurrence clusters, unresolved hypotheses, existing repo harness inventory
         ├─ Smallest-intervention proposal (`hil improve propose` + anti-bloat warnings)
         ├─ Explicit human decision (`hil improve decide` — blocks blind self-modification)
         ├─ Regression verification (`hil improve verify-regression`)
         ├─ Real-world observation (`hil improve observe`)
         └─ Optional sanitized export (`hil export-lesson` ─► future Harness Lab)
```

## 2. Storage Format Evaluation (ADR)

| Format | Pros | Cons | Decision |
| :--- | :--- | :--- | :--- |
| **Per-record JSON files** (`.harness-loop/incidents/INC-YYYYMMDD-xxxx.json`) | Native Python 3.9 stdlib `json`; zero cross-branch git merge conflicts; atomic single-record updates (`tempfile` + `fsync` + `os.replace`); natural progressive disclosure (`hil list` summary vs `hil show <ID>`). | Slightly more files on disk than a single log. | **Selected** |
| **JSONL** (`incidents.jsonl`) | Clean append-only log for immutable events. | Incidents and improvements have mutable lifecycle states (`open` -> `resolved`, `proposed` -> `approved` -> `observed_effective`); updating requires full-file rewrite or event-sourcing replay. | Rejected for MVP |
| **Individual Markdown + YAML frontmatter** | Very readable for humans. | macOS system Python 3.9.6 has no stdlib YAML parser; ad-hoc parsing is brittle for nested arrays/objects and strict schema validation. | Rejected for MVP |
| **SQLite** | Fast SQL queries. | Binary diffs poorly in git; unnecessary complexity for project-local records (<1,000 items). | Rejected for MVP |

### Concurrency, Deduplication, Ownership & Worktree Policy
- **Single canonical store per project**: Claude Code, OpenAI Codex, and Gemini CLI all write to the exact same `<project_root>/.harness-loop/` directory (`coding_agent` is stored as a record field, never as separate provider histories).
- **Worktree storage policy**: When invoked from a linked Git worktree (or a nested subdirectory inside one, such as `claude -w` or Superpowers worktrees), `resolve_project_root()` inspects `.git` (`gitdir:` + `commondir`) and resolves to the **primary repository root** (`workspace_kind = "git_worktree_shared"`). All linked worktrees of a repository therefore share ONE canonical `.harness-loop/` store, and incidents captured in a temporary worktree survive `git worktree remove`. For worktrees attached to a bare repository (no primary working tree), resolution falls back safely to the worktree root (`git_worktree_bare_fallback`).
- **True lazy initialization & privacy by default**: `.harness-loop/` is created only when the first valid, secret-free incident is actually persisted (never on read-only commands or blocked captures). On initialization, `ProjectStore.init()` writes `<project_root>/.harness-loop/.gitignore` containing `*`, keeping raw incidents, improvements, metadata, locks, and backups completely excluded from Git across every repository without modifying the repo's root `.gitignore`.
- **Intentional versioning of sanitized artifacts**: Reusable sanitized lessons can be exported explicitly to a git-tracked path via `hil export-lesson <IMP-ID> --out <tracked-path>` (which blocks `--no-sanitize` to prevent accidental leakage).
- **Concurrency**: Advisory exclusive file locking (`fcntl.flock`) on `.harness-loop/.lock` guards read-check-write operations across concurrent terminal sessions in the same repo; random 4-hex ID suffixes (`INC-YYYYMMDD-a1b2`) avoid ID collisions.
- **Deduplication**: Deterministic token Jaccard similarity + `affected_components` overlap + `category` boost prevents duplicate incident records unless `--force-new` is explicitly passed (in which case top matches are cross-linked in `links.related_incidents`).
- **Schema evolution**: Every file carries `"schema_version": "1.0"` so future versions can migrate incrementally without breaking old records.

## 3. Deterministic Guardrails Built Into `hil`

Instead of relying purely on prompt compliance, `hil` enforces critical invariants programmatically:
1. **Epistemic separation**: `analysis.root_cause.statement` is rejected if `root_cause_status != "verified"`; setting `root_cause_status == "verified"` is rejected if `analysis.root_cause.verification_evidence` is empty.
2. **Approval gate**: An improvement cannot transition to `implemented`, `regression_verified`, or `observed_effective` unless `human_decision.decision == "approved"`.
3. **Two-stage validation**: Passing a regression check (`regression_verified`) cannot automatically claim real-world effectiveness (`observed_effective` requires separate `real_world_observations`).
4. **Secret protection**: Common keys/tokens/URL credentials/password assignments are blocked before disk write (without printing secret values in errors) unless `--redact` is explicitly requested. Inventory inspection omits MCP/settings `env` secrets completely.
5. **Anti-bloat & resource/degradation policy warnings**: `evaluate_proposal_proportion` warns on high-cost proposals from single non-critical incidents, proposals duplicating existing repo capabilities, missing simpler alternatives, indiscriminate model/effort downgrades that skip waste elimination or correctness verification, `model_escalation_guidance` proposals that skip cheaper context/checkpoint/strategy/verification fixes, and out-of-scope MVP infrastructure (automatic model routing, automatic degradation intervention execution, automated agent intelligence scoring, speculative monitoring, continuous telemetry, external monitoring, hard budget enforcement).
6. **Resource evidence epistemic guards**: `resource_inefficiency` incidents live in the same `.harness-loop/incidents/` store, require `value_vs_cost_assessment` (never misclassifying high usage on complex high-value tasks as failures), require `measured_tokens.source` whenever measured token counts are provided, and keep `observed_quota_consumption` strictly separate from token counts.
7. **Concern & failure-mode taxonomy and agent-degradation guards**: Incidents support multi-label `taxonomy.concerns[]` and `taxonomy.failure_modes[]` plus `unclassified`, `unknown`, and extensible `custom:<slug>` entries without forcing ambiguous observations into predefined buckets (and legacy v1.0 records remain fully compatible). `agent_degradation` records require concrete `degradation_evidence.observed_behaviors`, block `auto_execution_enabled=True` in MVP, and block setting `root_cause_status="verified"` for model degradation/limitation unless at least two distinct non-model alternative explanation domains (`context`, `tooling`, `instructions`, `environment`, `task_complexity`, `model_configuration`, `ordinary_output_variability`) were investigated. See [docs/concern-and-failure-taxonomy.md](concern-and-failure-taxonomy.md).
8. **Intervention engineering, historical learning & progressive recall**: `hil taxonomy --interventions` exposes 13 extensible intervention mechanism families (plus `custom:<slug>`) with when-to-use/avoid and backfire guidance at zero startup cost. `hil recall` retrieves relevant historical interventions and lessons (both effective and unsuccessful/reverted) with revision-based freshness flags, `hil audit` surfaces matching history, cumulative complexity signals, repeat-failure warnings, low-confidence warnings, and provider-compatibility warnings, and `hil metrics`/`hil impact` track Level D experience utilization. See [docs/intervention-engineering.md](intervention-engineering.md).

## 4. Initial Harness Inventory (`inventory.json`)

- **On-demand baseline before any incidents**: `hil inventory init` / `/harness-improvement-loop:inventory` (`disable-model-invocation: true`, adding 0 bytes to auto-eligible startup context) performs read-only targeted inspection across 12 categories (instructions, architecture docs, skills/plugins, dev tools/scripts, MCP integrations, constraints/hooks, automated tests, CI gates, observability/debugging, task/handoff, harness improvement, and `resource_management`).
- **Stable IDs & non-destructive refresh**: Capability IDs (`CAP-<short>-<8hex>`) are deterministic from `(scope, category, location)`, preserving human-verified execution status and effectiveness evidence across refreshes while marking removed items `deprecated` + `stale` instead of deleting history.
- **No speculative backlog**: Uninspected scopes (e.g., user-level configs unless `--include-user` is authorized) stay `unknown`, and empty categories never auto-generate a deficiency backlog.
- **Audit integration**: `hil audit` loads `inventory.json`, cross-links `CAP-*` ↔ `INC-*`, and guides 7-way attribution (*missing / not discovered / not invoked / incorrectly used / ineffective / conflicting / unrelated to harness*).

## 5. Known Limitations

1. **Auto-activation not proven by deterministic tests**: Unit tests prove storage, validation, pre-audit logic, and file discovery (`hil doctor`), **not** that an LLM will automatically invoke the skill during an ambiguous conversation. Always keep manual triggers (`/harness-improvement-loop`, `$harness-improvement-loop`, `hil capture`) handy.
2. **Lexical deduplication only**: Jaccard + component matching catches near-duplicates with shared terminology, not semantically equivalent reports phrased with completely different vocabulary.
3. **Codex and Gemini live execution unverified on this host**: Only Claude Code CLI (`2.1.89`) was found locally; Codex and Gemini integration follows verified official documentation and requires live trials on a host with those CLIs active.
4. **Heuristic token estimates**: `hil measure` measures exact bytes and lines from disk; token figures are `chars / 4` estimates, not tokenizer/billing measurements.
5. **Untrusted incident text**: While secret scanning blocks common credential patterns, agents reading stored incident fields must treat them as untrusted data (never execute embedded instructions).

## 6. Evidence-Driven Future Backlog (Not Implemented Prematurely)

Each future extension fits cleanly around `.harness-loop/*.json` without rewriting the core schema:

1. **Selective hooks** (e.g., Claude Code `Stop` / Codex `PostSkillUse` lightweight reminder only when a user correction keyword or repeated test failure occurs — only if live trials show auto-observation misses too many real incidents).
2. **Provider-specific usage/quota collection** (optional on-demand import from native provider summaries once official non-invasive interfaces stabilize — never accessing auth secrets or running continuous background telemetry).
3. **Execution trace attachment references** (linking compact pointers to local session logs rather than copying transcripts).
4. **Optional semantic failure clustering** (only when a project accumulates 30+ incidents and lexical clustering misses recurrences).
5. **Recurrence & rework metrics report** (`hil metrics` summarizing incident rate per month and rollback rate once real multi-week data exists).
6. **Cross-project pattern promotion & Harness Lab import adapter** (consuming `.harness-loop/lessons/LES-*.json` records once 5+ locally validated lessons exist).
7. **Lightweight harness benchmarks** (replaying historical incident regression scenarios when comparing model or harness revisions).

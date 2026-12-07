<div align="center">

<img src="assets/logo.svg" alt="Harness Improvement Loop" width="88" height="88" />

# Harness Improvement Loop

**Stop fixing the same coding-agent failure twice — without bloating your prompts or letting agents self-modify blindly.**

*A lightweight, evidence-driven loop that evolves each repository's AI development harness from real failures, human corrections, resource waste, and observable agent degradation.*

[![Version](https://img.shields.io/badge/version-0.4.0-111827?style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/thanhphuong080199/harness-improvement-loop/actions/workflows/ci.yml/badge.svg)](https://github.com/thanhphuong080199/harness-improvement-loop/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0284c7?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B%20stdlib-2563eb?style=flat-square)](#)
[![Dependencies](https://img.shields.io/badge/dependencies-0-16a34a?style=flat-square)](#)
[![Startup Overhead](https://img.shields.io/badge/startup%20L1-392%20B%20(~98%20tok)-0f766e?style=flat-square)](#measured-context-overhead)
[![Tests](https://img.shields.io/badge/tests-80%2F80%20passing-16a34a?style=flat-square)](#verification)
[![Agents](https://img.shields.io/badge/works%20with-Claude%20Code%20%7C%20Codex%20%7C%20Gemini-7c3aed?style=flat-square)](#installation)

[Installation](#installation) · [Modes](#project-scoped-modes) · [CLI Reference](#cli-command-reference-hil) · [How It Works](#how-it-works) · [Evaluate Effectiveness](#evaluating-effectiveness) · [Taxonomy](#concern--failure-mode-taxonomy) · [Guardrails](#deterministic-guardrails) · [Docs](#documentation)

</div>

---

## Why This Exists

> **Agent = Model + Harness.**  
> Most coding-agent failures are not solved by waiting for a smarter model — or by dumping 500 lines of prose rules into `CLAUDE.md`.

When an agent breaks an implemented feature, repeats rejected fixes after compaction, passes unit tests while production fails, or burns quota on full E2E runs for a 5-line edit, teams usually fall into one of two traps:

1. **Fix the symptom and forget it** — the same failure repeats next week.
2. **Stack ad-hoc prompt rules after every mistake** — bloating always-loaded context until the agent ignores half of it.

**Harness Improvement Loop (`hil`)** takes a disciplined middle path:
- **Capture real failure signals quietly** (never TDD red tests or routine typos).
- **Audit only when you ask**, against what your repository *already* has (`inventory.json`).
- **Climb a smallest-intervention ladder** — prefer fixing the bug, pruning bloat, or adding a deterministic check over stacking new prompts.
- **Require explicit human approval** before any harness change, then validate both regression detection and real-world impact.

```text
$ claude
[harness-improvement-loop] observe: ON (auto) — project: billing-api (toggle: /harness-improvement-loop:observe off|manual|on)
```

---

## Installation

Zero runtime dependencies. Pure Python 3.9+ standard library on **macOS, Linux, and WSL** (uses POSIX `fcntl` advisory file locking) — no databases, no background daemons, no MCP servers, no per-tool hooks.

### Claude Code (Native Plugin — Recommended)

**Option A — Install from GitHub Marketplace** *(run as two commands)*:

```bash
claude plugin marketplace add thanhphuong080199/harness-improvement-loop
claude plugin install harness-improvement-loop@harness-improvement-loop-marketplace --scope user
```

**Option B — Try for a single session** *(zero global config changes)*:

```bash
git clone https://github.com/thanhphuong080199/harness-improvement-loop.git
cd /path/to/your-project
claude --plugin-dir /path/to/harness-improvement-loop
```

> **Default on install:** `observe` starts **ON (`auto`)** for every project without creating `.harness-loop/` until needed. Opening a session immediately displays the active project's observe status via a lightweight read-only `SessionStart` hook.

### OpenAI Codex & Gemini CLI (Project-Local Install)

The exact same canonical `skills/` directory installs cleanly into `.agents/skills/` with dry-run preview and automatic rollback backups:

```bash
# 1. Preview changes (dry-run by default — writes nothing)
./bin/hil install --target /path/to/your-repo --providers codex,gemini

# 2. Apply with automatic backup
./bin/hil install --target /path/to/your-repo --providers codex,gemini --apply

# 3. Verify discovery & overhead
./bin/hil doctor --target /path/to/your-repo
./bin/hil measure --target /path/to/your-repo
```

<details>
<summary><strong>Optional: put <code>hil</code> on your PATH</strong></summary>

```bash
ln -sf /path/to/harness-improvement-loop/bin/hil /opt/homebrew/bin/hil
hil --version
```

</details>

---

## Project-Scoped Modes

Toggle automatic observation per repository right inside chat — inspired by [Ponytail](https://github.com/dietrichgebert/ponytail). Each project keeps its own setting (shared across subdirectories and linked Git worktrees, isolated from other repos).

| Mode | In Chat (Claude Code) | CLI | Behavior |
| :--- | :--- | :--- | :--- |
| **`on` / `auto`** *(default)* | `/harness-improvement-loop:observe on` | `hil mode on` | Auto-eligible observation **ON** + manual capture works. |
| **`manual`** | `/harness-improvement-loop:observe manual` | `hil mode manual` | Auto-eligible **OFF** (auto-captures deterministically blocked); explicit user calls still capture. |
| **`off`** | `/harness-improvement-loop:observe off` | `hil mode off` | Observation **OFF** for this repo; `audit`, `inventory`, and `improve` remain available. |
| **Check status** | `/harness-improvement-loop:observe status` | `hil mode` | Prints active project mode without creating `.harness-loop/`. |

*(On Codex / Gemini, use `$observe off|manual|on|status` or `hil mode ...`.)*

---

## Commands & Skills

Only `observe` is auto-eligible (when project mode is `auto`). Every other skill is strictly **manual-only** (`disable-model-invocation: true`), adding **0 bytes** to auto-activation context.

| Skill | Slash Command | Invocation | Purpose |
| :--- | :--- | :--- | :--- |
| **`observe`** | `/harness-improvement-loop:observe` | Auto-eligible + manual | Capture meaningful failures, human corrections, resource waste, or agent degradation — or toggle `on\|manual\|off\|status`. |
| **`inventory`** | `/harness-improvement-loop:inventory` | Manual only | Read-only baseline discovery of existing repo capabilities across 12 categories & 15 concerns (works with 0 incidents). |
| **`audit`** | `/harness-improvement-loop:audit` | Manual only | Deterministic pre-audit (0 extra LLM calls): cluster recurring patterns, cross-link `inventory.json`, surface usage/tool signals, check if no change is needed. |
| **`improve`** | `/harness-improvement-loop:improve` | Manual only | Propose smallest intervention, enforce human approval, track 2-stage validation, and export sanitized lessons. |

### CLI Command Reference (`hil`)

All `bin/hil` commands run locally in Python 3.9+ stdlib with **0 LLM calls**. Read-only commands never create `.harness-loop/` on uninitialized repositories.

#### Observation & Incident Management
| Command | Purpose |
| :--- | :--- |
| `hil mode [status\|on\|auto\|manual\|off]` | Inspect or set project-scoped observe mode (default: `auto`/`on`). |
| `hil capture ...` | Capture a structured development incident (`INC-*`) with secret scanning, deduplication, epistemic validation, and optional `--from-latest-session` / `--session-id` usage attachment. |
| `hil append <INC-ID> ...` | Append evidence, hypotheses, related incidents, taxonomy tags, or degradation checks to an existing incident. |
| `hil update <INC-ID> ...` | Update an incident's resolution status, classification, suspected gap, taxonomy, or verified root cause. |
| `hil list` | List compact incident summaries (filterable by `--status`, `--category`, `--concern`, `--failure-mode`). |
| `hil show <ID>` | Print the full JSON record for any `INC-*`, `IMP-*`, `TSK-*`, `OBS-*`, `LES-*`, `USG-*`, or `CAP-*` ID. |
| `hil init` | Explicitly initialize `.harness-loop/` in a repository (optional; normally lazy-initialized on first write). |

#### Audit, Inventory, Taxonomy & Historical Recall
| Command | Purpose |
| :--- | :--- |
| `hil inventory <init\|refresh\|show\|inspect\|update>` | Discover, refresh, inspect, or verify existing repo harness capabilities (`CAP-*`) across 12 categories & 15 concerns. |
| `hil audit [--sync-usage] [--no-usage]` | Run the deterministic pre-audit report (recurrence clusters, unresolved hypotheses, inventory baseline, relevant history, complexity & AI usage signals). |
| `hil recall` | Progressively retrieve relevant historical interventions & lessons (both effective and reverted/ineffective) with revision-based freshness flags. |
| `hil taxonomy` | Progressively look up the Concern, Failure-Mode, Degradation, and Intervention Mechanism Taxonomy (`--concerns`, `--failure-modes`, `--degradation`, `--interventions`, `--all`). |

#### Improvement Lifecycle & Lesson Export
| Command | Purpose |
| :--- | :--- |
| `hil improve propose` | Propose a smallest-effective harness improvement (`IMP-*`) linked to motivating incidents, with anti-bloat & repeat-failure warnings. |
| `hil improve decide <IMP-ID>` | Record explicit human decision (`approved`, `deferred`, or `rejected`) before any implementation can proceed. |
| `hil improve mark-implemented <IMP-ID>` | Record that an approved improvement was implemented (stamps repo & harness revisions). |
| `hil improve verify-regression <IMP-ID>` | Record Stage 1 technical/regression verification evidence. |
| `hil improve observe <IMP-ID>` | Record Stage 2 real-world session observations, effectiveness verdict, and observed cost impact. |
| `hil improve rollback <IMP-ID>` | Mark an improvement as rolled back with rationale (preserving negative history). |
| `hil improve list` | List tracked improvements (filterable by `--status`). |
| `hil export-lesson <IMP-ID>` | Export a sanitized Harness Lab-compatible engineering lesson (`LES-*`) to `.harness-loop/lessons/` (`--save`) or a git-tracked path (`--out`). |

#### AI Usage Telemetry, Effectiveness Metrics & Impact Reporting
| Command | Purpose |
| :--- | :--- |
| `hil usage [--days N] [--all-projects] [--sync]` | Parse local **Claude Code** and **Antigravity** session logs on demand to track tokens, cost (when reported), tool calls, error rates, web searches/fetches, MCP calls by server/tool, and invoked skills. `--sync` saves compact counter-only snapshots into `.harness-loop/usage/`. |
| `hil metrics [--days N] [--sync-usage]` | Evaluate repository harness effectiveness (recurrence, Git exposure, enforcement mix, usage telemetry, before/after usage) and HIL self-effectiveness (noise, duplicates, recall). |
| `hil task <log\|list>` | Log lightweight task outcomes (`TSK-*`, denominator for success & incident rates; supports `--from-latest-session`) or list logged tasks. |
| `hil feedback <add\|list>` | Record or list independent observer quality signals (`missed_incident`, `false_positive`, `session_spot_check` -> `OBS-*`). |
| `hil impact` | Generate period-based, single- or multi-repo (`--repos`) Product Impact Reports (`markdown`/`json`/`csv`), `--sanitize` exports, or `--compare-before-after <IMP-ID>` comparisons. |
| `hil case-study <IMP-ID>` | Generate a structured 13-part engineering case study (for both effective and unsuccessful/rolled-back interventions). |

#### Setup, Diagnostics & Hook Handler
| Command | Purpose |
| :--- | :--- |
| `hil install --target <repo>` | Preview (dry-run) or `--apply` safe project-local Codex/Gemini/Claude skill & routing snippet integration with automatic backups. |
| `hil rollback --target <repo> --backup <id>` | Roll back a previous project-local installation using its backup ID. |
| `hil doctor` | Check provider file discovery, workspace safety, and plugin manifest status (honestly flagging unverified runtime layers). |
| `hil measure` | Measure exact bytes/lines and heuristic tokens of always-loaded instructions, hooks, and progressive skill tiers. |
| `hil workspace` | Inspect resolved active workspace (including subdirectory & Git worktree resolution) vs. plugin root and write safety. |
| `hil session-start` | Lightweight read-only `SessionStart` hook handler emitting the project observe-mode status banner. |

---

## How It Works

```text
Normal Coding Session (Claude Code / Codex / Gemini)
   │
   ├─ SessionStart (read-only) ──► Displays project observe status (default: ON / auto)
   │
   ├─ Meaningful Failure / Correction / Degradation (never TDD red tests)
   │     └─► observe ─► `hil capture` / `hil append`
   │           ├─ Observe-mode guard (enforces auto / manual / off)
   │           ├─ Secret scanner (blocks or --redact)
   │           ├─ Duplicate detector (Jaccard + component + category)
   │           ├─ Epistemic validator (facts ≠ hypotheses ≠ verified root cause)
   │           └─ Atomic write + flock ─► <repo>/.harness-loop/incidents/INC-*.json
   │
   └─ On-Demand Audit (`hil audit` + `hil recall` — 0 extra LLM calls)
         ├─ Clusters by failure mode, concern, gap, category, component
         ├─ Cross-checks existing repo capabilities (`inventory.json`)
         ├─ Recalls matching historical interventions & freshness (`hil recall`)
         ├─ Surfaces cumulative complexity & repeat-failure guards
         ├─ Proposes smallest effective intervention (`hil improve propose`)
         ├─ Waits for explicit human approval (`hil improve decide --decision approved`)
         ├─ Stage 1: Regression check (`hil improve verify-regression`)
         ├─ Stage 2: Real-world sessions (`hil improve observe`)
         └─ Optional sanitized export (`hil export-lesson --out ...`)
```

### The Smallest-Intervention Ladder

When an audit finds a recurring pattern (≥ 2 incidents) or a high/critical systemic risk, climb from the top and **stop at the lowest-cost rung that works**:

1. **Do nothing / fix software defect only** — default for isolated one-off bugs.
2. **Prune bloat or remove conflict** — delete conflicting instructions, unused skills, or redundant checks.
3. **Clarify requirements, concise doc, or better error message** — fix unclear contracts at the source.
4. **Strengthen existing verification** — add a targeted regression test or fast scoped test target.
5. **Add a deterministic mechanical check** — linter, type rule, structural test, or small project CLI.
6. **Improve an existing skill or context discovery** — fix what exists before inventing something new.
7. **Add a new workflow or permission boundary** — only after lower-cost options are ruled out, with explicit rollback criteria.

---

## Evaluating Effectiveness

> **Never rely on gut feeling alone.**  
> Measure *both* whether your repository's harness is actually improving **and** whether `hil` itself is helping rather than creating noise.

### 1. Deterministic Metrics (`hil metrics` — 0 Extra LLM Calls)

Run on demand in any repository (read-only; never creates `.harness-loop/` on empty repos):

```bash
hil usage                        # On-demand AI tokens, tool calls, web search & MCP breakdown (Claude Code + Antigravity)
hil usage --sync                 # Also snapshot compact counter-only summaries into .harness-loop/usage/
hil usage --all-projects --days 7
hil metrics                      # Markdown scorecard (supports --days 7|30|90, --since, --until, --sync-usage)
hil metrics --json               # Machine-readable report
hil task log --summary "..." --outcome completed_cleanly --first-pass true --from-latest-session
hil feedback add --type session_spot_check --caught 4 --missed 1 --summary "Weekly check"
hil impact --days 30 --sanitize --format markdown   # Period/multi-repo impact report (md|json|csv)
hil case-study <IMP-ID> --sanitize                  # 13-part engineering case study (effective or rolled back)
```

| Question | Metric Computed by `hil metrics` / `hil impact` | What Good vs. Bad Looks Like |
| :--- | :--- | :--- |
| **Are recurring failures actually dropping?** | **Post-intervention recurrence** (`post_fix_recurrence_count`), **Git exposure** (`unexposed` vs. commits since fix), **post-validation regression**, & **incidents per logged task** | `0` recurrences *after real commits* (`exposed`) and declining incidents/task — not merely `unexposed` (0 commits) or lower task volume. |
| **Are engineering outcomes improving?** | **Task success rate** (keeping `abandoned` & `failed` in the denominator), **first-pass success rate**, & **human corrections/task** (`hil task log`) | Reported with explicit missingness, Git commit coverage sanity check, and confounder checks (model/agent/category shifts). |
| **Mechanical vs. soft rules holding up?** | **`enforcement_kind`** (`mechanical` vs. `soft`), **verdicts** (`effective`, `partially_effective`, `ineffective`, `harmful`, `adapted`, `removed`, `rolled_back`), & **cost trade-off warnings** | Soft rules that recur trigger an escalation hint; improvements with increased overhead and poor/harmful outcomes are flagged for removal. |
| **Is historical experience actually utilized (Level D)?** | **`experience_utilization`** (`--prior-experience` refs, unsuccessful interventions preserved) & **`hil recall` freshness flags** | Surfaces both effective and failed/reverted history with staleness warnings (`harness_changed_verify_applicability`, `regressed_or_invalidated`) instead of blind replay. |
| **Is `observe` creating noise or missing signals?** | **Noise rate** (`dismissed`), **duplicate rate**, **auto vs. manual share**, **independent spot-check recall** (`hil feedback add`), & **`observe_mode_history`** | Rising missed incidents or `observe_mode` downgrades warn against mistaking observer degradation for harness improvement. |
| **Is `audit` resisting bloat?** | **Proposal approval rate** & **no-harness-change share** (`triaged_no_harness_change`) | Approval is tracked separately from real-world effectiveness; healthy loops routinely conclude *"fix defect only"*. |

> **Tip for repo-wide coding conventions** (e.g., *"no unwanted comments"*, *"inherit BaseService"*): tag each distinct rule with a specific `--failure-mode custom:<slug>` (such as `custom:no_extra_comments` and `custom:service_class_pattern`). `hil metrics` automatically matches recurrences by the specific `custom:<slug>` so separate conventions never pollute each other's counts.

*(When sample size is small, coverage is incomplete, or models/task categories shifted between periods, `hil metrics` and `hil impact` print explicit warnings and block unsupported causal claims.)*

### 2. What Automated Metrics Cannot See (Lightweight Human Checks)

Automated metrics can only count what was recorded. Pair `hil metrics` / `hil impact` with two lightweight human checks:

1. **Catch false negatives (missed failures):** Record missed detections or a 10-second weekly spot check via `hil feedback add --type session_spot_check --caught <n> --missed <n> --noisy <n> --summary "..."`. `hil metrics` surfaces recall drops and warns when declining incident counts may reflect observer degradation.
2. **Separate real harness gains from confounders:** Fewer bugs could come from quieter weeks, task mix, or newer models rather than your harness change. Check `hil impact --compare-before-after <IMP-ID>` for confounder warnings, and for major harness edits replay **3–5 real historical `INC-*` tasks** before vs. after.

---

## Concern & Failure-Mode Taxonomy

Progressively loaded on demand via `hil taxonomy` — **never injected into every coding session**.

### 7 Distinct Conceptual Entities
`Concern` (quality attribute) · `Capability` (`CAP-*`) · `Failure Mode` (recognizable pattern) · `Incident` (`INC-*`) · `Root Cause` (suspected vs. verified) · `Intervention` (`IMP-*`) · `Validation` (regression vs. real-world)

### Coverage at a Glance
- **15 Orthogonal Concerns** across 4 domains: *Context & Knowledge*, *Execution & Tooling* (including Tool/Environment Contracts & Multi-Agent Coordination), *Integrity, Safety & Efficiency* (including Evaluation Integrity, Permission Boundaries & AI Resource Efficiency), and *Collaboration & Harness Evolution*.
- **30 Extensible Failure Modes** (many-to-many with Concerns) — plus `unclassified`, `unknown`, and `custom:<slug>` so ambiguous observations are never forced into rigid buckets.
- **8 Observable Agent Performance Degradation Signals**: repeatedly ignoring requirements, losing original objective, repeating unsuccessful approaches, increasingly inconsistent decisions, repair-induced regressions, claiming completion without verification, excessive complexity without progress, and post-compaction information loss.
- **AI Resource Efficiency**: tracks measured tokens (source required), heuristic estimates, and subscription quota observations separately — always guarded by a `value_vs_cost_assessment` so high-value complex work is never mislabeled as waste.

- **13 Extensible Intervention Mechanism Families** (20 cataloged mechanisms with *when-to-use / avoid / backfire-risk* guidance + `custom:<slug>`): from pruning/consolidation and software architecture improvements to ACI tools, deterministic constraints, and manual-only recovery workflows.
- **Selective Progressive Historical Recall (`hil recall`)**: query relevant prior effective and unsuccessful/reverted interventions or exported lessons by concern, failure mode, component, or keyword—paired with revision-based freshness flags so new coding agents never blindly follow obsolete conclusions.

```bash
# Query only the taxonomy slice or historical experience you need
hil taxonomy                                           # 7 entities + 15 concern IDs + 13 intervention families
hil taxonomy --concerns                                # Detailed concern map
hil taxonomy --failure-modes --concern context_management
hil taxonomy --degradation                             # 8 signals + 7 non-model checks + manual interventions
hil taxonomy --interventions [--family <family_id>]    # Mechanism trade-offs, preconditions & backfire risks
hil recall --concern verification_and_evaluation_integrity --outcome-group all
```

See [docs/concern-and-failure-taxonomy.md](docs/concern-and-failure-taxonomy.md) and [docs/intervention-engineering.md](docs/intervention-engineering.md) for primary research citations, counterexamples, selection methodology, known limitations, and open research questions.

---

## Deterministic Guardrails

Instead of relying solely on prompt compliance, `bin/hil` enforces key invariants in code:

| Guardrail | What `hil` Enforces |
| :--- | :--- |
| **Epistemic separation** | Blocks setting `root_cause_status="verified"` without concrete `verification_evidence`; blocks writing `root_cause.statement` while status is `hypothesis`/`unverified`. |
| **No premature model blame** | Blocks verifying `model_capability_limitation` / model regression until ≥ 2 non-model explanations (`context`, `tooling`, `instructions`, `environment`, `task_complexity`, `model_configuration`, `ordinary_output_variability`) are investigated. |
| **Human approval gate** | Blocks moving an improvement to `implemented`, `regression_verified`, or `observed_effective` unless `human_decision.decision == "approved"`. |
| **Two-stage validation** | Passing a regression test (`regression_verified`) cannot automatically claim real-world effectiveness (`observed_effective`). |
| **Value-vs-cost & metric honesty** | `resource_inefficiency` requires `value_vs_cost_assessment`; measured tokens require `measured_tokens.source`; subscription quota stays separate from tokens. |
| **Secret & privacy protection** | Blocks common API keys/tokens/passwords before disk write unless `--redact` is passed; auto-writes `.harness-loop/.gitignore` (`*`); refuses writes inside plugin caches. |
| **Anti-bloat, history & provider guards** | Warns on high-cost proposals from 1-off bugs, unconsidered simpler alternatives, low-confidence permanent additions, repeating previously `ineffective`/`harmful`/`rolled_back` mechanisms without citing them, provider-specific proposals lacking portability notes, indiscriminate model downgrades/escalations, automatic degradation execution, and automated agent intelligence scoring. |

---

## Measured Context Overhead

*Bytes and line counts are measured directly from disk via `./bin/hil measure --target .`; token figures are heuristic estimates (`chars / 4`), not billed API measurements.*

| Context Tier | Measured Size | Heuristic Tokens | When Loaded |
| :--- | ---: | ---: | :--- |
| Auto-eligible Level-1 (`observe` frontmatter) | **392 B** | **~98** | Startup (auto-selection) |
| Claude Code `SessionStart` hook (`additionalContext` / banner) | **515 B** (+ 141 B banner) | **~129** | `startup\|resume\|clear\|compact` *(total Claude plugin startup: ~907 B / ~227 tok)* |
| Manual-only Level-1 (`audit` + `improve` + `inventory`) | 943 B | ~236 | Slash menu only |
| Optional Codex/Gemini routing snippet (`AGENTS.md`) | 603 B (6 lines) | ~151 | Always loaded (Codex/Gemini) |
| Level-2 `SKILL.md` bodies (`observe` / `audit` / `improve` / `inventory`) | 6,131 / 5,752 / 4,727 / 3,342 B | ~1,533 / ~1,438 / ~1,182 / ~836 | Only on invocation |
| Level-3 `references/` (3 files, plus on-demand `hil taxonomy` & `hil recall`) | 28,777 B total | ~7,194 total | Only on demand |
| `.harness-loop/` incident & inventory store | **0 B** | **0** | Never auto-injected |

---

## Project Storage & Privacy

- **One canonical store per project**: Claude Code, Codex, and Gemini all share `<project_root>/.harness-loop/`.
- **Worktree-safe**: Invoking `hil` inside nested subdirectories or linked Git worktrees (`claude -w`, Superpowers worktrees) resolves to the **primary repository root**, so captured incidents survive `git worktree remove`.
- **Private & lazy by default**: `.harness-loop/` is created only when needed (first valid capture, `inventory init`, or explicit `hil mode <val>`) and auto-excluded from Git via `.harness-loop/.gitignore` (`*`).
- **Intentional sanitized export**: Share reusable engineering lessons to a git-tracked path via `hil export-lesson <IMP-ID> --out <tracked-path>` (automatically strips project names, absolute paths, and secrets).

---

## What This MVP Intentionally Does NOT Do

- No per-tool hooks (`PreToolUse` / `PostToolUse`) capturing noisy TDD failures or typos.
- No automatic execution of degradation interventions (auto-reset, auto-escalation, auto-routing).
- No automated "agent intelligence scoring", continuous telemetry daemons, or speculative monitoring.
- No speculative deficiency backlogs generated from empty inventory categories.
- No automatic editing of global `~/.claude`, `~/.codex`, or `~/.gemini` instructions.

---

## Verification

```bash
/usr/bin/python3 -m unittest discover -s tests -v
```

- **80 / 80 tests pass** on macOS built-in Python `3.9.6` (and CI across Python `3.9` and `3.11–3.13`):
  - [`tests/test_harness_loop.py`](tests/test_harness_loop.py) — 16 core incident, deduplication, epistemic, approval, redaction, rollback/export-guard, `show` (`LES`/`CAP`) & ID-safety, and CLI end-to-end tests.
  - [`tests/test_claude_plugin.py`](tests/test_claude_plugin.py) — 8 native plugin packaging, real `claude 2.1.89` lifecycle (`validate`, `marketplace add`, `install`, `disable`, `enable`, `update`, `uninstall`), worktree resolution, lazy init, and coexistence tests.
  - [`tests/test_inventory.py`](tests/test_inventory.py) — 8 Initial Harness Inventory baseline, stable-ID refresh, secret safety, and audit-linking tests.
  - [`tests/test_resource_management.py`](tests/test_resource_management.py) — 5 AI resource discovery, epistemic metric separation, value-vs-cost, and optimization policy tests.
  - [`tests/test_taxonomy_and_degradation.py`](tests/test_taxonomy_and_degradation.py) — 9 multi-label concern/failure-mode, `unclassified`/`custom:*`, 8 degradation signals, anti-model-blame, legacy v1.0 compatibility, and progressive lookup tests.
  - [`tests/test_observe_mode.py`](tests/test_observe_mode.py) — 6 project-scoped observe mode (`on`/`auto`, `manual`, `off`), default-ON lazy init, subdirectory & worktree sharing, deterministic blocking, and `SessionStart` hook banner tests.
  - [`tests/test_metrics.py`](tests/test_metrics.py) — 5 read-only effectiveness metrics, `invocation_source` persistence, `custom:<slug>` convention isolation, Git exposure (`unexposed` vs. `exposed`), mechanical-vs-soft escalation hints, and zero-overhead tests.
  - [`tests/test_evaluation_integrity_and_impact.py`](tests/test_evaluation_integrity_and_impact.py) — 8 synthetic-fixture validation suites covering denominator rates, recall gain vs. observer degradation, abandoned-task denominators, missing data, intervention verdicts & cost trade-offs, confounder detection, historical period reconstruction, worktree-deduplicated multi-repo impact reports, case studies, and sanitized MD/JSON/CSV exports.
  - [`tests/test_intervention_engineering.py`](tests/test_intervention_engineering.py) — 9 deterministic contract & synthetic-fixture suites covering the 13-family extensible intervention taxonomy (`custom:<slug>`), repeat-failure historical guard, provider compatibility & low-confidence guards, `partially_effective`/`harmful` verdicts, cumulative complexity signals, progressive `hil recall` with staleness/regression detection, Level D experience utilization, legacy v1.0 compatibility, and zero startup overhead regression.
  - [`tests/test_usage_tracking.py`](tests/test_usage_tracking.py) — 6 suites covering on-demand Claude Code & Antigravity session parsing, streaming deduplication, tool/web-search/MCP classification, privacy-safe `.harness-loop/usage/` snapshot sync & retention, full loop integration (`capture --from-latest-session`, `task log --from-latest-session`, `audit`, `metrics`, `impact` before/after comparison), and zero startup overhead preservation.
- *Honest boundary:* Live LLM auto-activation and real multi-plugin side-by-side behavior remain **unverified until live session trials** (see [docs/live-trial-protocol.md](docs/live-trial-protocol.md)).

---

## Documentation

| Guide | What's Inside |
| :--- | :--- |
| [docs/claude-code-plugin.md](docs/claude-code-plugin.md) | Native Claude Code plugin guide, all 7 lifecycle commands, `SessionStart` hook & verification matrix. |
| [docs/concern-and-failure-taxonomy.md](docs/concern-and-failure-taxonomy.md) | Research synthesis, critique of existing taxonomies, 15-concern map, 30 failure modes, degradation protocol & open questions. |
| [docs/intervention-engineering.md](docs/intervention-engineering.md) | Evidence-backed Intervention Mechanism Map (13 families), counterexamples, selection methodology, enforcement spectrum, historical recall & Feature Freeze readiness. |
| [docs/architecture.md](docs/architecture.md) | Storage ADR, concurrency/worktree policy, deterministic guardrails, known limitations & future backlog. |
| [docs/installation-and-rollback.md](docs/installation-and-rollback.md) | Project-local installation, dry-run preview, backups, and rollback for Codex, Gemini, and Claude. |
| [docs/research-summary.md](docs/research-summary.md) | Pre-implementation research across Claude Code, Codex, and Gemini CLI + rejected alternatives. |
| [docs/harness-lab-export-boundary.md](docs/harness-lab-export-boundary.md) | Sanitized lesson export schema for future Harness Lab integration. |
| [docs/live-trial-protocol.md](docs/live-trial-protocol.md) | Hands-on protocol for testing auto-activation and side-by-side plugin coexistence. |

---

## Contributing & License

- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, design invariants, and pull request guidelines.
- **Code of Conduct:** Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
- **Security:** Please report vulnerabilities privately following [SECURITY.md](SECURITY.md).
- **License:** Released under the [MIT License](LICENSE).

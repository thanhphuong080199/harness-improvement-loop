# Targeted Research Summary

Focused pre-implementation research conducted to choose the smallest defensible MVP architecture across Claude Code, OpenAI Codex, and Gemini.

## 1. Local Environment Verification (Observed on This macOS Host)

| Tool / Runtime | Observed Status | Evidence |
| :--- | :--- | :--- |
| **Claude Code CLI** | Installed (`2.1.89`) | `/opt/homebrew/bin/claude --version` -> `2.1.89 (Claude Code)`; `~/.claude` exists. CLI `--help` confirms `/skill-name` slash resolution (`--disable-slash-commands`), `--setting-sources (user, project, local)`, and `--plugin-dir`. |
| **OpenAI Codex** | Config directory present (`~/.codex`); CLI binary not in standard `PATH`, `/opt/homebrew/bin`, `/usr/local/bin`, or `nvm` node bins | Likely run via Codex Desktop / IDE extension or custom path; live Codex CLI activation is **not yet tested on this machine**. |
| **Gemini CLI** | Config directory present (`~/.gemini`); `gemini` CLI binary not in standard bin paths | Integration feasibility assessed from official Gemini CLI docs; live activation is **not yet tested on this machine**. |
| **Python 3** | Built-in `/usr/bin/python3` (`3.9.6`) + Homebrew `/opt/homebrew/bin/python3` (`3.14.6`) | Zero-dependency Python 3.9+ stdlib CLI runs out-of-the-box on macOS. |

*(Global user directories `~/.claude`, `~/.codex`, `~/.gemini` were intentionally not read or modified.)*

## 2. Relevant Findings by Capability

### Claude Code (Official Docs + Local CLI v2.1.89)
- **Soft context vs. hard enforcement**: `CLAUDE.md` and **Auto Memory** (`~/.claude/projects/<project>/memory/MEMORY.md`, first ~200 lines / 25 KB loaded at startup) are soft context interpreted by the model; **Hooks** (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`) provide deterministic enforcement.
- **Why Auto Memory alone is insufficient**: Auto Memory captures informal, unstructured notes written by Claude automatically; it does not enforce separation of facts vs. unverified hypotheses, does not cluster recurring harness gaps against existing project capabilities, and does not track approval/regression/real-world validation lifecycles.
- **Agent Skills (`.claude/skills/<name>/SKILL.md`)**: Native progressive disclosure — Level 1 YAML frontmatter (`name`, `description`) loads at startup; Level 2 `SKILL.md` body loads on activation (or manual `/skill-name`); Level 3 `references/` and `scripts/` load on demand.

### OpenAI Codex & Harness Engineering
- **Core thesis (`Agent = Model + Harness`)**: Reliability comes from feedforward guides (repository structure, clear conventions) and feedback sensors (tests, linters, runtime verification), not longer prompts.
- **`AGENTS.md`**: Root-to-leaf discovery with a shared project byte budget (`project_doc_max_bytes`, default 32 KiB) — reinforcing the need to keep always-loaded routing snippets tiny.
- **Agent Skills (`.agents/skills/<name>/SKILL.md`)**: Follows the open Agent Skills standard (`agentskills.io`), with progressive disclosure and explicit manual invocation via `$skill-name`.
- **Hooks Engine (`.codex/hooks.json`, `~/.codex/hooks.json`)**: Supports lifecycle hooks (`PreToolUse`, `PostToolUse`, `PreSkillUse`, `PostSkillUse`) for deterministic guardrails when justified later.

### Gemini CLI (Feasibility Assessment)
- **Feasible via the same canonical skill**: Official Gemini CLI documentation confirms native discovery of `.agents/skills/<name>/SKILL.md` (in addition to `.gemini/skills/`) with `activate_skill` + user consent, plus `GEMINI.md` for always-loaded context and lifecycle hooks (`BeforeAgent`, `AfterAgent`, `BeforeTool`, `AfterTool`).
- **Implication**: Supporting Gemini requires **zero workflow duplication** — it shares `.agents/skills/harness-improvement-loop` with Codex and only needs an optional tiny `GEMINI.md` routing snippet.

## 3. Existing Capabilities Reused

1. **Open Agent Skills standard (`SKILL.md` + `references/`)**: Reuses native progressive disclosure across Claude Code, Codex, and Gemini instead of inventing a custom prompt router or MCP server.
2. **Existing coding agent's own reasoning**: Reuses the active coding session for incident recognition and on-demand audits instead of spawning extra paid model calls per message.
3. **macOS built-in Python 3.9+ stdlib & git**: Reuses `json`, `fcntl`, `argparse`, `re`, `unittest` with zero third-party packages.

## 4. Important Limitations Discovered

1. **Auto-activation is non-deterministic**: Installing a `SKILL.md` guarantees *file discovery* only, not reliable automatic *skill activation* or *behavioral compliance*. Manual fallbacks (`/harness-improvement-loop`, `$harness-improvement-loop`, or direct `hil` CLI) are mandatory.
2. **Context budget sensitivity**: Codex's 32 KiB `AGENTS.md` cap and Claude Code's context dilution warning mean incident histories must **never** be injected into always-loaded files.
3. **Hooks are premature for MVP incident observation**: A `PostToolUse` hook capturing every failed shell command would flood the store with TDD red tests and normal typos. Hooks belong in the future backlog once real failure patterns justify deterministic triggers.

## 5. Recommended Implementation

- **One canonical skill** (`skills/harness-improvement-loop/SKILL.md` + 3 Level-3 reference docs).
- **One zero-dependency Python CLI (`bin/hil`)** handling atomic project-local persistence (`.harness-loop/`), secret scanning/redaction, duplicate detection, epistemic & approval guardrails, deterministic pre-audit clustering + existing harness inventory, Harness Lab lesson export, and safe install/rollback/doctor.
- **Thin provider adapters**: Symlink/copy the canonical skill into `.claude/skills/` and `.agents/skills/` plus a 6-line fenced routing snippet (~584 bytes) in `CLAUDE.md` / `AGENTS.md` (and optionally `GEMINI.md`).

## 6. Alternatives Deliberately Rejected

- **Replacing or wrapping Claude Code Auto Memory**: Auto Memory is provider-specific and unstructured; our loop complements it with project-local, versionable, multi-agent evidence records.
- **Multi-agent architecture (separate Observer / Auditor / Improver agents)**: Unnecessary orchestration and token overhead; logical modes inside one skill + deterministic CLI suffice.
- **MCP server or background daemon**: Adds runtime maintenance, startup overhead, and failure modes with zero MVP benefit over a local CLI + skill.
- **SQLite / vector database**: Overkill for tens to low hundreds of project-local incident files; plain per-record JSON is git-friendly, inspectable, and zero-dependency.
- **Automatic lifecycle hooks in MVP**: High risk of recording noisy TDD failures and disrupting normal development flow.

## 7. Verified References

- Anthropic / Claude Code Docs — `CLAUDE.md`, Auto Memory, Skills, Hooks (`code.claude.com` / `anthropic.com/engineering` on progressive disclosure in Agent Skills).
- Agent Skills Open Standard — `agentskills.io` (`SKILL.md` frontmatter, `references/`, `scripts/`, progressive disclosure tiers).
- OpenAI — *Harness Engineering* (Codex million-line codebase & agent improvement loops) and Codex official docs (`AGENTS.md` hierarchy/32 KiB cap, `.agents/skills/`, `hooks.json`).
- Google Gemini CLI Docs — `GEMINI.md`, `.agents/skills/` / `.gemini/skills/` discovery, lifecycle hooks (`geminicli.com`).
- Local machine verification — `/opt/homebrew/bin/claude --version` (`2.1.89`) and `/opt/homebrew/bin/claude --help`.

# Native Claude Code Plugin Guide

Harness Improvement Loop is packaged as a native Claude Code plugin (`harness-improvement-loop`, v0.4.0) with a self-hosted marketplace manifest (`harness-improvement-loop-marketplace`) while keeping the same canonical skills reusable by OpenAI Codex and Gemini CLI.

## 1. Plugin Layout & Exposed Capabilities

```text
harness-improvement-loop/
├── .claude-plugin/
│   ├── plugin.json               # Plugin manifest (name, version, skills: "./skills")
│   └── marketplace.json          # Marketplace catalog for local or GitHub distribution
├── skills/
│   ├── observe/
│   │   ├── SKILL.md              # /harness-improvement-loop:observe (auto-eligible + manual + on/manual/off toggle)
│   │   └── references/capture-criteria.md
│   ├── audit/
│   │   ├── SKILL.md              # /harness-improvement-loop:audit (manual only)
│   │   └── references/audit-policy.md
│   ├── improve/
│   │   ├── SKILL.md              # /harness-improvement-loop:improve (manual only)
│   │   └── references/cli-reference.md
│   └── inventory/
│       └── SKILL.md              # /harness-improvement-loop:inventory (manual only)
├── hooks/
│   └── hooks.json                # Lightweight read-only SessionStart observe-mode banner (zero per-tool hooks)
├── bin/hil                       # Portable CLI invoked via "${CLAUDE_PLUGIN_ROOT}/bin/hil"
└── src/harness_loop/             # Zero-dependency Python 3.9+ stdlib package
```

### Activation Policy & Project-Scoped Observe Mode (Ponytail-Style)

| Skill | Slash Command | `disable-model-invocation` | `user-invocable` | Activation Policy |
| :--- | :--- | :--- | :--- | :--- |
| `observe` | `/harness-improvement-loop:observe` | `false` (default) | `true` | Auto-eligible when project `observe_mode=auto` (**default on install**). Toggle per project via `/harness-improvement-loop:observe on\|manual\|off\|status` (or `hil mode`). |
| `audit` | `/harness-improvement-loop:audit` | `true` | `true` | **Explicitly user-invoked only.** Never fires automatically when an incident is captured. |
| `improve` | `/harness-improvement-loop:improve` | `true` | `true` | **Explicitly user-invoked only.** Never modifies harness files without user approval. |
| `inventory` | `/harness-improvement-loop:inventory` | `true` | `true` | **Explicitly user-invoked only.** Initializes, shows, refreshes, inspects, or updates the project Harness Inventory baseline (0 auto-activation overhead). |

- **Project-scoped observe modes** (stored in `<project_root>/.harness-loop/project.json`, shared across worktrees, isolated per repo; **default = `auto` / ON** when freshly installed without creating `.harness-loop/`):
  - `on` / `auto` *(default)*: Auto-eligible observation is **ON** + manual capture works.
  - `manual`: Auto-eligible observation is **OFF** (`hil capture --invocation-source auto` is deterministically blocked); explicit user-invoked `/harness-improvement-loop:observe` still works.
  - `off`: Observation is **OFF** for this project (captures blocked unless `--allow-when-off` is passed); `audit`, `inventory`, and `improve` remain available.
- **Read-only `SessionStart` banner (`hooks/hooks.json`)**: On session start/resume/clear/compact, `hil session-start` announces the active project's observe status to the user (`systemMessage`) and passes a concise mode directive (`additionalContext`) to Claude without creating `.harness-loop/`. **Zero per-tool hooks** (`PreToolUse`/`PostToolUse` absent), **zero MCP servers**, **zero extra LLM calls**.

## 2. Exact Commands (Verified Against Claude Code `2.1.89`)

*(None of the persistent commands below have been executed against your real `~/.claude`.)*

### 1. Local Session-Only Testing (Zero Global Config Changes)
Run from any target development repository to load the plugin for one session only:
```bash
cd /path/to/your-project
claude --plugin-dir /path/to/harness-improvement-loop
```
Inside the session, manually test `/harness-improvement-loop:audit` or `/harness-improvement-loop:observe`.

### 2. Persistent Local User-Scope Installation (Across All Repositories)
```bash
claude plugin marketplace add /path/to/harness-improvement-loop
claude plugin install harness-improvement-loop@harness-improvement-loop-marketplace --scope user
claude plugin list
```

### 3. GitHub Marketplace Installation (After Pushing This Repo to GitHub)
Replace `<owner>/<repo>` with your GitHub repository (e.g. `thanhphuong080199/harness-improvement-loop`):
```bash
claude plugin marketplace add <owner>/<repo>
claude plugin install harness-improvement-loop@harness-improvement-loop-marketplace --scope user
```

### 4. Plugin & Marketplace Validation
```bash
claude plugin validate /path/to/harness-improvement-loop
claude plugin validate /path/to/harness-improvement-loop/.claude-plugin/plugin.json
claude plugin validate /path/to/harness-improvement-loop/.claude-plugin/marketplace.json
```

### 5. Updating the Plugin
Bump `"version"` in both `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` before updating (Claude Code caches plugins by version string):
```bash
claude plugin marketplace update harness-improvement-loop-marketplace
claude plugin update harness-improvement-loop@harness-improvement-loop-marketplace --scope user
```
Restart active Claude Code sessions to load the updated cached version.

### 6. Disabling (and Re-Enabling) the Plugin
```bash
claude plugin disable harness-improvement-loop@harness-improvement-loop-marketplace --scope user
# To re-enable later:
claude plugin enable harness-improvement-loop@harness-improvement-loop-marketplace --scope user
```

### 7. Uninstalling the Plugin
```bash
claude plugin uninstall harness-improvement-loop@harness-improvement-loop-marketplace --scope user
# Optional: also remove the marketplace entry
claude plugin marketplace remove harness-improvement-loop-marketplace
```
Project-local `.harness-loop/` directories inside your repositories are **completely unaffected** by plugin updates, disabling, or uninstallation.

## 3. Project Isolation & Worktree Storage Policy

- `bin/hil` resolves the active workspace from `Path.cwd()` (or `--root`), **never** from `${CLAUDE_PLUGIN_ROOT}` or its own script path.
- **Single canonical store per project**: Claude Code, Codex, and Gemini share the same `<project_root>/.harness-loop/` store.
- Supported workspace shapes:
  - **Git repository root & subdirectories**: walks upward to `.git/` (`workspace_kind = "git_repo"`).
  - **Git worktrees & subdirectories**: follows `.git` (`gitdir:` + `commondir`) to the **primary repository root** (`workspace_kind = "git_worktree_shared"`), so all worktrees of the same repo share one canonical `.harness-loop/` and incidents survive `git worktree remove` (e.g. `claude -w`). Bare-repo worktrees fall back safely to the worktree root (`git_worktree_bare_fallback`).
  - **Non-repository directories**: stays in `cwd` (`workspace_kind = "non_git_dir"`).
- **Private & lazy by default**: `.harness-loop/` is created lazily on the first valid incident capture and auto-writes `.harness-loop/.gitignore` (`*`), keeping raw evidence out of `git status` and `git add -A`. Export sanitized reusable lessons intentionally via `hil export-lesson <IMP-ID> --out <tracked-path>`.
- **Plugin cache write guard**: `ProjectStore` deterministically refuses any write targeting paths inside `/.claude/plugins/`, `CLAUDE_PLUGIN_ROOT`, or `CLAUDE_PLUGIN_DATA`. Inspect resolution at any time with `hil workspace`.

## 4. Verification Matrix (Honest Separation of Layers)

| Layer / Check | Status | Method & Scope |
| :--- | :--- | :--- |
| **Plugin & marketplace manifest validity** | **Verified** | Real `claude plugin validate` (`2.1.89`) passed on `.`, `plugin.json`, and `marketplace.json`. (Caught & removed `"$schema"` which `2.1.89` rejects.) |
| **Install, list, disable, enable, update (`0.2.0` -> `0.2.1`), uninstall** | **Verified** | Real `claude 2.1.89` executed in isolated temporary `HOME` (`tests/test_claude_plugin.py`). |
| **Cached plugin cross-repo isolation & data preservation** | **Verified** | Executed cached `~/.claude/plugins/cache/.../bin/hil` against 2 separate repos + git worktree + cache write-block check; verified data survives update & uninstall. |
| **Coexistence with mock `superpowers` & `ponytail` plugins** | **Partially verified (isolated)** | Installed mock `superpowers` + `ponytail` alongside `harness-improvement-loop` via real `claude plugin install` in isolated `HOME`; zero namespace, hook, or MCP conflicts. **Live side-by-side testing with your real installed Superpowers/Ponytail plugins is NOT yet executed** (global `~/.claude` untouched). |
| **Local `--plugin-dir` runtime skill discovery & manual `/harness-improvement-loop:*` invocation** | **Unverified (requires live session)** | Requires interactive Claude Code session with API access (see [live-trial-protocol.md](live-trial-protocol.md)). |
| **Automatic activation of `observe` & behavioral compliance** | **Unverified (requires live session)** | Model-dependent runtime behavior; never proven by deterministic tests alone. |

## 5. Measured Context Overhead (Native Plugin Mode)

*Measured directly via `./bin/hil measure --target .`; tokens are `chars / 4` heuristic estimates, not billed tokens.*

- **Auto-eligible startup frontmatter (`observe` only)**: **392 B** (~98 heuristic tokens).
- **Manual-only skill frontmatter (`audit` + `improve`, `disable-model-invocation: true`)**: 289 B + 298 B = **587 B** (kept out of model auto-selection).
- **Target repo `CLAUDE.md` edits required in plugin mode**: **0 B** (none needed!).
- **Incident history loaded at startup**: **0 B**.
- **Level 2 `SKILL.md` (loaded on demand)**: `observe` 4,034 B (59 lines), `audit` 2,896 B (48 lines), `improve` 3,733 B (68 lines).
- **Level 3 `references/` (loaded only when needed)**: `capture-criteria.md` 3,247 B, `audit-policy.md` 2,637 B, `cli-reference.md` 4,438 B.

## 6. Provider-Specific Limitations

- **Claude Code (`2.1.89`)**:
  - Rejects `"$schema"` in `.claude-plugin/marketplace.json` despite some online examples showing it.
  - Caches installed plugins by version string under `~/.claude/plugins/cache/`; local edits during development do not take effect in cached installs until `"version"` is bumped and `marketplace update` + `plugin update` + session restart are performed (use `claude --plugin-dir` for active development).
- **OpenAI Codex & Gemini CLI**:
  - Neither provider consumes `.claude-plugin/plugin.json` or provides automatic `plugin:skill` slash namespacing. Both reuse the exact same `skills/{observe,audit,improve}` directories via project-local `hil install --target <repo> --providers codex,gemini` (into `.agents/skills/`).
  - Neither provider currently enforces Claude Code's `disable-model-invocation: true` frontmatter programmatically; `audit` and `improve` therefore also state explicit user-invocation-only guardrails in their Markdown body and `AGENTS.md`/`GEMINI.md` routing snippets.

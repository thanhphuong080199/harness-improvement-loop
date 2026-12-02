---
name: inventory
description: Initialize, show, refresh, inspect, or update a project's on-demand Harness Inventory baseline (instructions, docs, skills, scripts, MCP configs, constraints, tests, CI, observability, handoff, harness-loop, and AI resource management). Explicitly user-invoked only.
disable-model-invocation: true
user-invocable: true
---

# Harness Improvement Loop — Project Harness Inventory

Discover and maintain a lightweight baseline of the development harness capabilities already present in the **active repository**, even before any incidents exist.

## Hard Guardrails

1. **Explicitly user-invoked only**: Never auto-scan the repository during ordinary coding sessions.
2. **Read-only discovery**: Never modify discovered configuration files, instructions, skills, or manifests while collecting inventory.
3. **No full-codebase crawling**: Inspect only targeted entry points, directory structure, configs, and manifests via `hil inventory`.
4. **Epistemic accuracy**:
   - **Discovery ≠ execution correctness**: newly discovered capabilities default to `execution_verification_status = unverified`.
   - **Execution ≠ effectiveness**: passing a check does not prove real-world effectiveness without `effectiveness_evidence`.
   - **Uninspected ≠ absent**: keep uninspected scopes (such as user-level configs when `--include-user` is not authorized) as `unknown`, never `not_found`.
5. **No speculative backlog**: Never automatically generate a list of "missing capabilities" from generic best practices. A category without discovered artifacts is NOT automatically a harness deficiency.
6. **No secrets**: Never store tokens, passwords, or MCP `env` values.

## CLI Workflow

Resolve the CLI as `"${CLAUDE_PLUGIN_ROOT}/bin/hil"` in Claude Code plugin sessions (or `hil` on PATH).

1. **Initialize project inventory** (works with 0 incidents; creates private `.harness-loop/inventory.json`):
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory init
   # Only if user explicitly authorizes inspecting user-level/global capabilities:
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory init --include-user
   ```
2. **Show current inventory** (optionally filtered by `--category`, `--concern`, or `--status`):
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory show
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory show --category automated_tests
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory show --concern verification_and_evaluation_integrity
   ```
   *(Inventory also maps each capability's `addressed_concerns` and reports informational `concern_coverage`; empty or `unknown` concerns are NEVER an automatic backlog.)*
3. **Refresh inventory** (preserves stable `CAP-*` IDs, verified execution statuses, and effectiveness evidence; marks removed items `deprecated` + `stale` without deleting):
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory refresh
   ```
4. **Inspect a single capability record**:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory inspect <CAP-ID>
   ```
5. **Record targeted verification or effectiveness updates** (only when actually verified):
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory update <CAP-ID> \
     --exec-status verified_passing \
     --effectiveness "<observed impact>" \
     --limitation "<known constraint>"
   ```

"""On-demand, lightweight, project-local Harness Inventory discovery and persistence."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

from . import SCHEMA_VERSION
from .audit import _extract_frontmatter_bytes
from .models import ValidationError, utc_now_iso
from .redact import redact_object
from .store import ProjectStore, StoreError, _atomic_write_json, _read_json, assert_safe_workspace
from .taxonomy import (
    CAPABILITY_CATEGORY_CONCERNS,
    CONCERN_IDS,
    TAXONOMY_VERSION,
    USER_OR_RUNTIME_SCOPED_CONCERNS,
    is_valid_concern_id,
)

INVENTORY_FILE = "inventory.json"

CAPABILITY_CATEGORIES = (
    "project_instructions",
    "architecture_docs",
    "skills_plugins_workflows",
    "dev_tools_and_scripts",
    "mcp_integrations",
    "architecture_constraints",
    "automated_tests",
    "ci_quality_gates",
    "observability_debugging",
    "task_and_handoff",
    "harness_improvement",
    "resource_management",
)

CAPABILITY_SCOPES = ("global", "shared", "project_specific")

DISCOVERY_STATUSES = (
    "present",
    "partially_available",
    "not_found_in_inspected_scope",
    "unknown",
    "deprecated",
)

EXECUTION_VERIFICATION_STATUSES = (
    "unverified",
    "verified_passing",
    "verified_failing",
    "not_applicable",
)

_CATEGORY_SHORT = {
    "project_instructions": "inst",
    "architecture_docs": "arch",
    "skills_plugins_workflows": "skill",
    "dev_tools_and_scripts": "tool",
    "mcp_integrations": "mcp",
    "architecture_constraints": "guard",
    "automated_tests": "test",
    "ci_quality_gates": "ci",
    "observability_debugging": "obs",
    "task_and_handoff": "task",
    "harness_improvement": "hil",
    "resource_management": "res",
}


def make_capability_id(scope: str, category: str, location_key: str) -> str:
    """Deterministic stable capability ID from (scope, category, normalized location)."""
    short = _CATEGORY_SHORT.get(category, "cap")
    digest = hashlib.sha256(f"{scope}:{category}:{location_key}".encode("utf-8")).hexdigest()[:8]
    return f"CAP-{short}-{digest}"


def _make_record(
    *,
    category: str,
    name: str,
    purpose: str,
    location: str,
    scope: str,
    discovery_mechanism: str,
    invocation_mechanism: str,
    applicable_agents: List[str],
    discovery_status: str = "present",
    known_limitations: Optional[List[str]] = None,
    location_key: Optional[str] = None,
    addressed_concerns: Optional[List[str]] = None,
) -> Dict[str, Any]:
    now = utc_now_iso()
    cap_id = make_capability_id(scope, category, location_key or location)
    concerns = list(addressed_concerns) if addressed_concerns else list(CAPABILITY_CATEGORY_CONCERNS.get(category, ("unclassified",)))
    return {
        "capability_id": cap_id,
        "category": category,
        "addressed_concerns": concerns,
        "name": name,
        "purpose": purpose,
        "location": location,
        "scope": scope,
        "discovery_mechanism": discovery_mechanism,
        "invocation_mechanism": invocation_mechanism,
        "applicable_agents": list(applicable_agents),
        "known_limitations": list(known_limitations or []),
        "discovery_status": discovery_status,
        "execution_verification_status": "unverified",
        "effectiveness_evidence": [],
        "related_incidents": [],
        "related_improvements": [],
        "last_seen_at": now,
        "last_verified_at": None,
        "stale": False,
    }


def _safe_read_json(path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, dict):
            return data, None
        return None, "JSON root is not an object"
    except PermissionError:
        return None, "Permission denied while reading file"
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"Could not parse JSON: {type(exc).__name__}"


def _discover_project_capabilities(project_root: Path) -> List[Dict[str, Any]]:
    """Targeted, read-only discovery across repository structure, manifests, and configs.

    Never scans the entire source tree and never modifies discovered configurations.
    """
    root = project_root.resolve()
    caps: List[Dict[str, Any]] = []

    # 1. Project instructions and knowledge
    instr_specs = [
        ("CLAUDE.md", "Always-loaded project instructions for Claude Code.", ["claude-code"], "Auto-loaded by Claude Code at session start"),
        (".claude/CLAUDE.md", "Project-scoped Claude Code instructions.", ["claude-code"], "Auto-loaded by Claude Code at session start"),
        ("AGENTS.md", "Always-loaded repository guidance for OpenAI Codex and open-standard agents.", ["codex", "claude-code", "gemini"], "Auto-loaded root-to-leaf by Codex"),
        ("AGENTS.override.md", "High-precedence override instructions for OpenAI Codex.", ["codex"], "Auto-loaded with precedence over AGENTS.md"),
        ("GEMINI.md", "Always-loaded project instructions for Gemini CLI.", ["gemini"], "Auto-loaded by Gemini CLI at session start"),
        (".github/copilot-instructions.md", "Repository instructions for GitHub Copilot.", ["other"], "Auto-loaded by Copilot"),
    ]
    for rel, purpose, agents, invoc in instr_specs:
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="project_instructions",
                    name=Path(rel).name,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for standard agent instruction file",
                    invocation_mechanism=invoc,
                    applicable_agents=agents,
                )
            )

    # 2. Architecture documentation and decisions
    arch_files = [
        ("ARCHITECTURE.md", "Top-level architecture overview document."),
        ("docs/architecture.md", "Project architecture decision & design documentation."),
        ("README.md", "Repository overview and developer entry point."),
    ]
    for rel, purpose in arch_files:
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="architecture_docs",
                    name=rel,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for architecture/overview documentation",
                    invocation_mechanism="Read on demand by agents or developers",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )
    for rel_dir, purpose in (
        ("docs/adr", "Architecture Decision Records (ADR) directory."),
        ("ADR", "Architecture Decision Records (ADR) directory."),
        ("docs", "Project documentation directory."),
    ):
        d = root / rel_dir
        if d.is_dir():
            md_count = len(list(d.glob("*.md")))
            caps.append(
                _make_record(
                    category="architecture_docs",
                    name=f"{rel_dir}/",
                    purpose=f"{purpose} ({md_count} top-level Markdown file(s)).",
                    location=rel_dir,
                    scope="project_specific",
                    discovery_mechanism="Targeted directory presence check",
                    invocation_mechanism="Browse/read on demand",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    # 3. Agent skills, plugins, and workflows
    skill_roots = [
        (".claude/skills", ["claude-code"], "Claude Code project skill discovery (/skill-name)"),
        (".agents/skills", ["codex", "gemini"], "Open Agent Skills discovery ($skill-name / activate_skill)"),
        (".gemini/skills", ["gemini"], "Gemini CLI workspace skill discovery (activate_skill)"),
        ("skills", ["claude-code", "codex", "gemini"], "Canonical/plugin skill source directory"),
    ]
    for base, agents, invoc in skill_roots:
        base_dir = root / base
        if not base_dir.is_dir():
            continue
        for skill_md in sorted(base_dir.glob("*/SKILL.md")):
            fm = _extract_frontmatter_bytes(skill_md)
            rel = str(skill_md.relative_to(root))
            mode_note = "manual-only (disable-model-invocation: true)" if fm["disable_model_invocation"] else "auto-eligible + manual"
            caps.append(
                _make_record(
                    category="skills_plugins_workflows",
                    name=f"skill:{fm['name']}",
                    purpose=(fm["description"][:180] if fm["description"] else f"Agent skill at {rel}."),
                    location=rel,
                    scope="shared" if base == "skills" else "project_specific",
                    discovery_mechanism=f"Targeted scan of {base}/*/SKILL.md",
                    invocation_mechanism=f"{invoc} ({mode_note})",
                    applicable_agents=agents,
                )
            )

    if (root / ".claude-plugin" / "plugin.json").is_file():
        pdata, err = _safe_read_json(root / ".claude-plugin" / "plugin.json")
        pname = pdata.get("name", "unknown") if pdata else "unreadable"
        pver = pdata.get("version", "unknown") if pdata else "unknown"
        caps.append(
            _make_record(
                category="skills_plugins_workflows",
                name=f"claude-plugin:{pname}",
                purpose=f"Native Claude Code plugin manifest (version {pver}).",
                location=".claude-plugin/plugin.json",
                scope="shared",
                discovery_mechanism="Targeted check for .claude-plugin/plugin.json",
                invocation_mechanism="Loaded via `claude --plugin-dir` or `claude plugin install`",
                applicable_agents=["claude-code"],
                discovery_status="present" if pdata else "partially_available",
                known_limitations=[err] if err else [],
            )
        )

    if (root / ".claude" / "commands").is_dir():
        cmds = sorted((root / ".claude" / "commands").glob("*.md"))
        if cmds:
            caps.append(
                _make_record(
                    category="skills_plugins_workflows",
                    name=".claude/commands/",
                    purpose=f"Project custom slash commands ({len(cmds)} file(s)).",
                    location=".claude/commands",
                    scope="project_specific",
                    discovery_mechanism="Targeted check for .claude/commands/*.md",
                    invocation_mechanism="Manual slash command in Claude Code",
                    applicable_agents=["claude-code"],
                )
            )

    # 4. Developer tools, CLI commands, and scripts
    for rel, purpose, invoc in (
        ("Makefile", "Task runner targets defined in Makefile.", "Run `make <target>`"),
        ("justfile", "Task runner recipes defined in justfile.", "Run `just <recipe>`"),
        ("Taskfile.yml", "Task runner commands defined in Taskfile.yml.", "Run `task <name>`"),
    ):
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="dev_tools_and_scripts",
                    name=rel,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for build/task runner manifest",
                    invocation_mechanism=invoc,
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    for rel_dir in ("bin", "scripts"):
        d = root / rel_dir
        if d.is_dir():
            entries = sorted(p.name for p in d.iterdir() if not p.name.startswith("."))
            if entries:
                preview = ", ".join(entries[:6]) + ("..." if len(entries) > 6 else "")
                caps.append(
                    _make_record(
                        category="dev_tools_and_scripts",
                        name=f"{rel_dir}/",
                        purpose=f"Project CLI/helper scripts ({len(entries)} item(s): {preview}).",
                        location=rel_dir,
                        scope="project_specific",
                        discovery_mechanism=f"Targeted listing of {rel_dir}/",
                        invocation_mechanism="Direct shell execution",
                        applicable_agents=["claude-code", "codex", "gemini"],
                    )
                )

    pkg_json = root / "package.json"
    if pkg_json.is_file():
        pdata, err = _safe_read_json(pkg_json)
        scripts = list((pdata or {}).get("scripts", {}).keys())
        if scripts:
            preview = ", ".join(scripts[:8]) + ("..." if len(scripts) > 8 else "")
            caps.append(
                _make_record(
                    category="dev_tools_and_scripts",
                    name="package.json#scripts",
                    purpose=f"Node/npm project scripts ({len(scripts)}: {preview}).",
                    location="package.json",
                    location_key="package.json#scripts",
                    scope="project_specific",
                    discovery_mechanism="Targeted manifest key inspection (package.json scripts)",
                    invocation_mechanism="Run `npm run <script>`",
                    applicable_agents=["claude-code", "codex", "gemini"],
                    known_limitations=[err] if err else [],
                )
            )

    # 5. MCP integrations (server names ONLY — NEVER extract env vars or tokens!)
    for rel, agents in (
        (".mcp.json", ["claude-code", "codex", "gemini"]),
        (".claude/settings.json", ["claude-code"]),
    ):
        p = root / rel
        if not p.is_file():
            continue
        data, err = _safe_read_json(p)
        if not data:
            if rel == ".mcp.json":
                caps.append(
                    _make_record(
                        category="mcp_integrations",
                        name=rel,
                        purpose="MCP server configuration file (unreadable/malformed).",
                        location=rel,
                        scope="project_specific",
                        discovery_mechanism="Targeted check for MCP config",
                        invocation_mechanism="Loaded by MCP-capable agent",
                        applicable_agents=agents,
                        discovery_status="partially_available",
                        known_limitations=[err] if err else [],
                    )
                )
            continue
        servers = data.get("mcpServers")
        if isinstance(servers, dict) and servers:
            for srv_name in sorted(servers.keys()):
                caps.append(
                    _make_record(
                        category="mcp_integrations",
                        name=f"mcp:{srv_name}",
                        purpose=f"Configured MCP server '{srv_name}' (credentials/env intentionally omitted).",
                        location=rel,
                        location_key=f"{rel}#mcp:{srv_name}",
                        scope="project_specific",
                        discovery_mechanism=f"Targeted mcpServers key inspection in {rel}",
                        invocation_mechanism="Exposed as MCP tools in supporting agent sessions",
                        applicable_agents=agents,
                        known_limitations=["Discovery checks config declaration only; server reachability/auth is unverified."],
                    )
                )

    # 6. Architecture constraints, linters, typecheckers, and hooks
    guardrail_files = [
        ("ruff.toml", "Ruff Python linter/formatter configuration.", "Run `ruff check`"),
        (".ruff.toml", "Ruff Python linter/formatter configuration.", "Run `ruff check`"),
        (".pre-commit-config.yaml", "Pre-commit deterministic hook checks.", "Runs via `pre-commit`"),
        ("tsconfig.json", "TypeScript compiler static type constraints.", "Run `tsc --noEmit`"),
        ("mypy.ini", "Mypy Python static type constraints.", "Run `mypy`"),
        (".eslintrc.json", "ESLint JavaScript/TypeScript static constraints.", "Run `eslint`"),
        (".eslintrc.js", "ESLint JavaScript/TypeScript static constraints.", "Run `eslint`"),
        ("eslint.config.js", "ESLint flat configuration static constraints.", "Run `eslint`"),
        ("eslint.config.mjs", "ESLint flat configuration static constraints.", "Run `eslint`"),
        (".golangci.yml", "golangci-lint Go static analysis & architecture rules.", "Run `golangci-lint run`"),
    ]
    for rel, purpose, invoc in guardrail_files:
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="architecture_constraints",
                    name=rel,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for linter/typechecker/guardrail config",
                    invocation_mechanism=invoc,
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        raw_py = pyproject.read_text(encoding="utf-8", errors="replace")
        found_tools = [
            t
            for t in ("ruff", "mypy", "pyright", "pytest", "flake8", "black", "importlinter")
            if re.search(rf"\[tool\.{t}\b", raw_py)
        ]
        if found_tools:
            caps.append(
                _make_record(
                    category="architecture_constraints",
                    name="pyproject.toml#tools",
                    purpose=f"Python tool configurations declared in pyproject.toml: {', '.join(found_tools)}.",
                    location="pyproject.toml",
                    location_key="pyproject.toml#tools",
                    scope="project_specific",
                    discovery_mechanism="Targeted [tool.*] section scan in pyproject.toml",
                    invocation_mechanism="Run configured Python check/test CLIs",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    for rel, agents in (
        (".claude/settings.json", ["claude-code"]),
        (".codex/hooks.json", ["codex"]),
        (".gemini/settings.json", ["gemini"]),
    ):
        p = root / rel
        if not p.is_file():
            continue
        data, _ = _safe_read_json(p)
        if data and data.get("hooks"):
            caps.append(
                _make_record(
                    category="architecture_constraints",
                    name=f"hooks:{rel}",
                    purpose=f"Agent lifecycle hooks configured in {rel}.",
                    location=rel,
                    location_key=f"{rel}#hooks",
                    scope="project_specific",
                    discovery_mechanism=f"Targeted hooks key inspection in {rel}",
                    invocation_mechanism="Enforced automatically by agent hook runner",
                    applicable_agents=agents,
                    addressed_concerns=["architecture_and_codebase_integrity", "behavioral_and_execution_reliability", "security_and_permission_boundaries"],
                )
            )
        if data and isinstance(data.get("permissions"), dict) and data["permissions"]:
            perm_keys = sorted(k for k in data["permissions"].keys() if k in ("allow", "deny", "ask", "defaultMode"))
            if perm_keys:
                caps.append(
                    _make_record(
                        category="architecture_constraints",
                        name=f"permissions:{rel}",
                        purpose=f"Agent permission boundary rules configured in {rel} (keys: {', '.join(perm_keys)}).",
                        location=rel,
                        location_key=f"{rel}#permissions",
                        scope="project_specific",
                        discovery_mechanism=f"Targeted permissions key inspection in {rel} (non-secret)",
                        invocation_mechanism="Enforced by agent permission boundary runtime",
                        applicable_agents=agents,
                        addressed_concerns=["security_and_permission_boundaries"],
                    )
                )

    claude_rules_dir = root / ".claude" / "rules"
    if claude_rules_dir.is_dir():
        rule_files = sorted(claude_rules_dir.glob("*.md"))
        if rule_files:
            caps.append(
                _make_record(
                    category="project_instructions",
                    name=".claude/rules/",
                    purpose=f"Scoped Claude Code project rules ({len(rule_files)} Markdown file(s)).",
                    location=".claude/rules",
                    scope="project_specific",
                    discovery_mechanism="Targeted check for .claude/rules/*.md",
                    invocation_mechanism="Conditionally/progressively loaded by Claude Code",
                    applicable_agents=["claude-code"],
                    addressed_concerns=["instruction_governance", "context_management"],
                )
            )

    # 7. Automated tests and verification mechanisms
    for rel_dir in ("tests", "test", "__tests__", "e2e"):
        d = root / rel_dir
        if d.is_dir():
            count = sum(1 for _ in d.glob("test_*")) + sum(1 for _ in d.glob("*_test.*")) + sum(1 for _ in d.glob("*.spec.*"))
            caps.append(
                _make_record(
                    category="automated_tests",
                    name=f"{rel_dir}/",
                    purpose=f"Automated test directory ({count} top-level matching test file(s)).",
                    location=rel_dir,
                    scope="project_specific",
                    discovery_mechanism=f"Targeted directory check for {rel_dir}/",
                    invocation_mechanism="Run project test runner (pytest/unittest/npm test/go test)",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )
    for rel, purpose, invoc in (
        ("pytest.ini", "Pytest runner configuration.", "Run `pytest`"),
        ("vitest.config.ts", "Vitest test suite configuration.", "Run `vitest`"),
        ("jest.config.js", "Jest test suite configuration.", "Run `jest`"),
        ("playwright.config.ts", "Playwright end-to-end verification config.", "Run `npx playwright test`"),
    ):
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="automated_tests",
                    name=rel,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for test runner config",
                    invocation_mechanism=invoc,
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    # 8. CI quality gates
    gh_wf = root / ".github" / "workflows"
    if gh_wf.is_dir():
        wfs = sorted(list(gh_wf.glob("*.yml")) + list(gh_wf.glob("*.yaml")))
        if wfs:
            names = ", ".join(p.name for p in wfs[:6])
            caps.append(
                _make_record(
                    category="ci_quality_gates",
                    name=".github/workflows/",
                    purpose=f"GitHub Actions CI workflows ({len(wfs)}: {names}).",
                    location=".github/workflows",
                    scope="project_specific",
                    discovery_mechanism="Targeted scan of .github/workflows/*.yml",
                    invocation_mechanism="Triggered on push/PR in GitHub Actions",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )
    for rel, purpose in (
        (".gitlab-ci.yml", "GitLab CI pipeline quality gates."),
        (".circleci/config.yml", "CircleCI quality gate configuration."),
    ):
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="ci_quality_gates",
                    name=rel,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for CI config",
                    invocation_mechanism="Triggered by CI pipeline",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    # 9. Logs, metrics, traces, and debugging capabilities
    for rel, purpose in (
        ("docker-compose.yml", "Local multi-service runtime/debugging environment."),
        ("docker-compose.yaml", "Local multi-service runtime/debugging environment."),
        ("compose.yml", "Local multi-service runtime/debugging environment."),
        ("otel-collector-config.yaml", "OpenTelemetry tracing/metrics collector config."),
        ("prometheus.yml", "Prometheus metrics scraping config."),
    ):
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="observability_debugging",
                    name=rel,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for local runtime/observability config",
                    invocation_mechanism="Run locally for runtime verification or inspect logs/metrics",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    # 10. Task tracking, checkpoints, and session handoff
    for rel, purpose in (
        ("TODO.md", "Lightweight project task checklist."),
        ("ROADMAP.md", "Project roadmap and milestones."),
        ("HANDOFF.md", "Session handoff / checkpoint notes."),
        ("PROGRESS.md", "Incremental engineering progress log."),
        (".github/pull_request_template.md", "PR verification & handoff checklist template."),
    ):
        if (root / rel).is_file():
            caps.append(
                _make_record(
                    category="task_and_handoff",
                    name=rel,
                    purpose=purpose,
                    location=rel,
                    scope="project_specific",
                    discovery_mechanism="Targeted check for task/handoff artifacts",
                    invocation_mechanism="Read/update during session transitions or PRs",
                    applicable_agents=["claude-code", "codex", "gemini"],
                )
            )

    # 11. Existing harness improvement mechanisms (always present once inventory is initialized)
    caps.append(
        _make_record(
            category="harness_improvement",
            name=".harness-loop/",
            purpose="Project-local Harness Improvement Loop incident, improvement, and inventory store.",
            location=".harness-loop",
            scope="project_specific",
            discovery_mechanism="Canonical project-local .harness-loop/ store",
            invocation_mechanism="Accessed via `hil` CLI and observe/audit/improve/inventory skills",
            applicable_agents=["claude-code", "codex", "gemini"],
        )
    )

    # 12. Resource management capabilities (context budget, progressive disclosure, model/effort, targeted verification, checkpoint/resume)
    always_loaded_bytes = 0
    always_loaded_files: List[str] = []
    for rel in ("CLAUDE.md", ".claude/CLAUDE.md", "AGENTS.md", "AGENTS.override.md", "GEMINI.md"):
        p = root / rel
        if p.is_file():
            always_loaded_bytes += len(p.read_bytes())
            always_loaded_files.append(rel)
    if always_loaded_files:
        limitations: List[str] = []
        if always_loaded_bytes > 16384:
            limitations.append(
                f"Always-loaded instructions total {always_loaded_bytes} bytes (>16 KiB); "
                f"risk of context dilution or Codex 32 KiB truncation."
            )
        caps.append(
            _make_record(
                category="resource_management",
                name="context-budget:always-loaded-instructions",
                purpose=(
                    f"Always-loaded instruction footprint: {always_loaded_bytes} bytes across "
                    f"{', '.join(always_loaded_files)}."
                ),
                location=always_loaded_files[0],
                location_key="resource:always-loaded-instructions",
                scope="project_specific",
                discovery_mechanism="Targeted byte measurement of always-loaded instruction files",
                invocation_mechanism="Loaded automatically at session start; measure via `hil measure`",
                applicable_agents=["claude-code", "codex", "gemini"],
                known_limitations=limitations,
            )
        )

    # Progressive disclosure & skill activation overhead
    skill_md_files: List[Path] = []
    for base in (".claude/skills", ".agents/skills", ".gemini/skills", "skills"):
        bdir = root / base
        if bdir.is_dir():
            skill_md_files.extend(sorted(bdir.glob("*/SKILL.md")))
    if skill_md_files:
        auto_bytes = 0
        manual_count = 0
        ref_dirs = 0
        seen_real = set()
        for smd in skill_md_files:
            real_p = smd.resolve()
            if real_p in seen_real:
                continue
            seen_real.add(real_p)
            fm = _extract_frontmatter_bytes(smd)
            if fm["disable_model_invocation"]:
                manual_count += 1
            else:
                auto_bytes += fm["frontmatter_bytes"]
            if (smd.parent / "references").is_dir():
                ref_dirs += 1
        caps.append(
            _make_record(
                category="resource_management",
                name="progressive-disclosure:skills",
                purpose=(
                    f"{len(seen_real)} unique skill(s) discovered: auto-eligible Level-1 frontmatter={auto_bytes} B, "
                    f"manual-only={manual_count}, Level-3 references dirs={ref_dirs}."
                ),
                location=str(skill_md_files[0].parent.parent.relative_to(root)),
                location_key="resource:progressive-disclosure-skills",
                scope="shared" if (root / "skills").is_dir() else "project_specific",
                discovery_mechanism="Targeted frontmatter & references/ inspection across skill dirs",
                invocation_mechanism="Progressive disclosure (L1 metadata -> L2 SKILL.md -> L3 references/); measure via `hil measure`",
                applicable_agents=["claude-code", "codex", "gemini"],
            )
        )

    # Model selection & reasoning effort config (non-secret keys ONLY — never auth/tokens!)
    for rel, agents, keys in (
        (".claude/settings.json", ["claude-code"], ("model", "effortLevel", "cleanupPeriodDays")),
        (".claude/settings.local.json", ["claude-code"], ("model", "effortLevel", "cleanupPeriodDays")),
        (".gemini/settings.json", ["gemini"], ("model", "maxSessionTurns")),
    ):
        p = root / rel
        if not p.is_file():
            continue
        data, _ = _safe_read_json(p)
        if not data:
            continue
        found = {k: data[k] for k in keys if k in data and not isinstance(data[k], dict)}
        if found:
            summary = ", ".join(f"{k}={v}" for k, v in sorted(found.items()))
            caps.append(
                _make_record(
                    category="resource_management",
                    name=f"model-config:{rel}",
                    purpose=f"Project agent resource/model settings ({summary}).",
                    location=rel,
                    location_key=f"resource:model-config:{rel}",
                    scope="project_specific",
                    discovery_mechanism=f"Targeted non-secret key inspection in {rel}",
                    invocation_mechanism="Applied automatically by agent runtime",
                    applicable_agents=agents,
                )
            )

    # Targeted verification / fast-subset runners
    targeted_runners = [rel for rel in ("Makefile", "justfile", "pytest.ini", "pyproject.toml", "package.json") if (root / rel).is_file()]
    if targeted_runners:
        caps.append(
            _make_record(
                category="resource_management",
                name="targeted-verification:entry-points",
                purpose=(
                    f"Targeted test/check entry points available via {', '.join(targeted_runners)} "
                    f"(enables scoped verification instead of full-suite runs on every edit)."
                ),
                location=targeted_runners[0],
                location_key="resource:targeted-verification",
                scope="project_specific",
                discovery_mechanism="Targeted manifest check for scoped test/build runners",
                invocation_mechanism="Invoke specific test file/target before running full CI suite",
                applicable_agents=["claude-code", "codex", "gemini"],
                known_limitations=["Presence of test runners does not guarantee fast/scoped targets are documented or used."],
                addressed_concerns=["resource_and_model_efficiency", "verification_and_evaluation_integrity"],
            )
        )

    # Checkpoint and resume artifacts
    checkpoint_files = [rel for rel in ("HANDOFF.md", "PROGRESS.md", "TODO.md") if (root / rel).is_file()]
    if checkpoint_files:
        caps.append(
            _make_record(
                category="resource_management",
                name="checkpoint-resume:project-artifacts",
                purpose=f"Project checkpoint/handoff files present: {', '.join(checkpoint_files)}.",
                location=checkpoint_files[0],
                location_key="resource:checkpoint-resume",
                scope="project_specific",
                discovery_mechanism="Targeted check for session handoff/checkpoint files",
                invocation_mechanism="Read/update at context compaction or session resume boundaries",
                applicable_agents=["claude-code", "codex", "gemini"],
                addressed_concerns=["recovery_and_session_continuity", "context_management", "resource_and_model_efficiency"],
            )
        )

    # Local overhead measurement CLI (`hil measure`)
    caps.append(
        _make_record(
            category="resource_management",
            name="overhead-visibility:hil-measure",
            purpose="Deterministic measurement of always-loaded bytes and skill progressive-disclosure tiers (`hil measure`).",
            location=".harness-loop",
            location_key="resource:hil-measure",
            scope="shared",
            discovery_mechanism="Built-in Harness Improvement Loop CLI capability",
            invocation_mechanism="Run `hil measure` on demand (bytes measured from disk; tokens heuristic only)",
            applicable_agents=["claude-code", "codex", "gemini"],
            known_limitations=[
                "Measures local context/skill bytes only; does not query provider billing/subscription quota APIs. "
                "Use native provider tools (e.g. Claude Code /cost, /context, /compact) for runtime token/quota visibility."
            ],
            addressed_concerns=["resource_and_model_efficiency", "observability_and_diagnostics", "context_management"],
        )
    )

    return caps


def _discover_user_level_capabilities(user_home: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Optional, explicitly authorized read-only inspection of user-level agent capabilities."""
    home = user_home.expanduser().resolve()
    caps: List[Dict[str, Any]] = []
    notes: List[str] = []

    user_instrs = [
        (".claude/CLAUDE.md", "User-level global Claude Code instructions.", ["claude-code"]),
        (".codex/AGENTS.override.md", "User-level high-precedence OpenAI Codex override instructions.", ["codex"]),
        (".codex/AGENTS.md", "User-level global OpenAI Codex instructions.", ["codex"]),
        (".gemini/GEMINI.md", "User-level global Gemini CLI instructions.", ["gemini"]),
    ]
    for rel, purpose, agents in user_instrs:
        p = home / rel
        try:
            if p.is_file():
                caps.append(
                    _make_record(
                        category="project_instructions",
                        name=f"~/{rel}",
                        purpose=purpose,
                        location=f"~/{rel}",
                        scope="global",
                        discovery_mechanism="Authorized user-level config check",
                        invocation_mechanism="Auto-loaded across all projects",
                        applicable_agents=agents,
                    )
                )
        except PermissionError:
            notes.append(f"Permission denied inspecting ~/{rel}; status remains unknown.")
            caps.append(
                _make_record(
                    category="project_instructions",
                    name=f"~/{rel}",
                    purpose=purpose,
                    location=f"~/{rel}",
                    scope="global",
                    discovery_mechanism="Authorized user-level config check",
                    invocation_mechanism="Auto-loaded across all projects",
                    applicable_agents=agents,
                    discovery_status="unknown",
                    known_limitations=["Permission denied during inspection; do not assume absent."],
                )
            )

    user_skill_roots = [
        (".claude/skills", ["claude-code"]),
        (".codex/skills", ["codex"]),
        (".agents/skills", ["codex", "gemini"]),
        (".gemini/skills", ["gemini"]),
    ]
    for rel_base, agents in user_skill_roots:
        base_dir = home / rel_base
        try:
            if not base_dir.is_dir():
                continue
            for skill_md in sorted(base_dir.glob("*/SKILL.md")):
                fm = _extract_frontmatter_bytes(skill_md)
                rel_disp = f"~/{rel_base}/{skill_md.parent.name}/SKILL.md"
                caps.append(
                    _make_record(
                        category="skills_plugins_workflows",
                        name=f"global-skill:{fm['name']}",
                        purpose=(fm["description"][:180] if fm["description"] else f"User-level skill {fm['name']}."),
                        location=rel_disp,
                        scope="global",
                        discovery_mechanism=f"Authorized user-level scan of ~/{rel_base}",
                        invocation_mechanism="Available across user repositories",
                        applicable_agents=agents,
                    )
                )
        except PermissionError:
            notes.append(f"Permission denied inspecting ~/{rel_base}; status remains unknown.")

    # Inspect ~/.claude/settings.json ONLY for enabledPlugins & mcpServers names (never secrets!)
    claude_settings = home / ".claude" / "settings.json"
    try:
        if claude_settings.is_file():
            data, err = _safe_read_json(claude_settings)
            if data:
                enabled_plugins = data.get("enabledPlugins")
                if isinstance(enabled_plugins, dict):
                    for pid, enabled in sorted(enabled_plugins.items()):
                        if enabled:
                            caps.append(
                                _make_record(
                                    category="skills_plugins_workflows",
                                    name=f"global-plugin:{pid}",
                                    purpose=f"Enabled user-scope Claude Code plugin '{pid}'.",
                                    location="~/.claude/settings.json",
                                    location_key=f"~/.claude/settings.json#plugin:{pid}",
                                    scope="global",
                                    discovery_mechanism="Authorized enabledPlugins inspection in ~/.claude/settings.json",
                                    invocation_mechanism="Loaded automatically in Claude Code sessions",
                                    applicable_agents=["claude-code"],
                                )
                            )
            elif err:
                notes.append(f"Could not parse ~/.claude/settings.json: {err}")
    except PermissionError:
        notes.append("Permission denied inspecting ~/.claude/settings.json; user plugins status remains unknown.")

    return caps, notes


def _compute_category_coverage(
    capabilities: List[Dict[str, Any]],
    *,
    include_user: bool,
) -> Dict[str, str]:
    """Summarize discovery status per category without treating uninspected areas as missing."""
    coverage: Dict[str, str] = {}
    for cat in CAPABILITY_CATEGORIES:
        active = [
            c
            for c in capabilities
            if c.get("category") == cat and c.get("discovery_status") != "deprecated"
        ]
        statuses = {c.get("discovery_status") for c in active}
        if "present" in statuses:
            coverage[cat] = "present"
        elif "partially_available" in statuses:
            coverage[cat] = "partially_available"
        elif "unknown" in statuses:
            coverage[cat] = "unknown"
        elif not include_user and cat in (
            "mcp_integrations",
            "skills_plugins_workflows",
            "observability_debugging",
            "resource_management",
        ):
            # Could exist at user/runtime level which was not inspected -> unknown, NOT absent!
            coverage[cat] = "unknown"
        else:
            coverage[cat] = "not_found_in_inspected_scope"
    return coverage


def _compute_concern_coverage(
    capabilities: List[Dict[str, Any]],
    *,
    include_user: bool,
) -> Dict[str, str]:
    """Summarize discovery status per taxonomy Concern without treating uninspected areas as missing."""
    coverage: Dict[str, str] = {}
    for cid in CONCERN_IDS:
        active = [
            c
            for c in capabilities
            if cid in c.get("addressed_concerns", []) and c.get("discovery_status") != "deprecated"
        ]
        statuses = {c.get("discovery_status") for c in active}
        if "present" in statuses:
            coverage[cid] = "present"
        elif "partially_available" in statuses:
            coverage[cid] = "partially_available"
        elif "unknown" in statuses:
            coverage[cid] = "unknown"
        elif not include_user and cid in USER_OR_RUNTIME_SCOPED_CONCERNS:
            coverage[cid] = "unknown"
        else:
            coverage[cid] = "not_found_in_inspected_scope"
    return coverage


def _link_incidents_and_improvements(
    capabilities: List[Dict[str, Any]],
    store: ProjectStore,
) -> None:
    """Attach related incident and improvement IDs by matching capability name/location references."""
    incidents = store.list_incidents()
    improvements = store.list_improvements()
    for cap in capabilities:
        raw_name = cap["name"].lower()
        short_name = raw_name.split(":", 1)[1] if ":" in raw_name else raw_name
        needles = {raw_name, short_name, cap["location"].lower(), Path(cap["location"]).name.lower()}
        needles = {n for n in needles if len(n) >= 3 and n != "skill.md"}

        rel_inc: List[str] = []
        for inc in incidents:
            haystack = " ".join(
                inc.get("facts", {}).get("existing_relevant_harness", [])
                + inc.get("facts", {}).get("affected_components", [])
            ).lower()
            if any(n in haystack for n in needles):
                rel_inc.append(inc["incident_id"])

        rel_imp: List[str] = []
        for imp in improvements:
            haystack = " ".join(imp.get("problem", {}).get("existing_relevant_capabilities", [])).lower()
            if any(n in haystack for n in needles):
                rel_imp.append(imp["improvement_id"])

        cap["related_incidents"] = rel_inc
        cap["related_improvements"] = rel_imp


def inventory_path(store: ProjectStore) -> Path:
    return store.store_dir / INVENTORY_FILE


def load_inventory(store: ProjectStore) -> Optional[Dict[str, Any]]:
    path = inventory_path(store)
    if not path.is_file():
        return None
    return _read_json(path)


def collect_and_save_inventory(
    store: ProjectStore,
    *,
    include_user: bool = False,
    user_home: Optional[Path] = None,
) -> Dict[str, Any]:
    """Initialize or refresh the project's canonical Harness Inventory safely without duplicating IDs."""
    assert_safe_workspace(store.project_root)

    discovered = _discover_project_capabilities(store.project_root)
    inspection_notes: List[str] = []
    if include_user:
        user_caps, user_notes = _discover_user_level_capabilities(user_home or Path.home())
        discovered.extend(user_caps)
        inspection_notes.extend(user_notes)
    else:
        inspection_notes.append(
            "User-level/global capabilities were not inspected (pass --include-user to authorize); "
            "uninspected areas are recorded as 'unknown' rather than absent."
        )

    existing = load_inventory(store)
    existing_by_id: Dict[str, Dict[str, Any]] = {}
    if existing:
        for item in existing.get("capabilities", []):
            existing_by_id[item["capability_id"]] = item

    now = utc_now_iso()
    merged: List[Dict[str, Any]] = []
    seen_ids = set()

    for new_item in discovered:
        cid = new_item["capability_id"]
        if cid in seen_ids:
            continue
        seen_ids.add(cid)
        if cid in existing_by_id:
            prev = existing_by_id[cid]
            # Preserve stable ID, human-verified execution status, effectiveness evidence, and custom limitations
            merged_item = dict(new_item)
            merged_item["execution_verification_status"] = prev.get("execution_verification_status", "unverified")
            merged_item["effectiveness_evidence"] = list(prev.get("effectiveness_evidence", []))
            merged_item["last_verified_at"] = prev.get("last_verified_at")
            for lim in prev.get("known_limitations", []):
                if lim not in merged_item["known_limitations"]:
                    merged_item["known_limitations"].append(lim)
            for c_id in prev.get("addressed_concerns", []):
                if c_id not in merged_item["addressed_concerns"]:
                    merged_item["addressed_concerns"].append(c_id)
            if prev.get("custom_purpose"):
                merged_item["purpose"] = prev["purpose"]
                merged_item["custom_purpose"] = True
            merged_item["stale"] = False
            merged.append(merged_item)
        else:
            merged.append(new_item)

    # Retain previously discovered records that are no longer found (mark deprecated + stale instead of deleting)
    for cid, prev in existing_by_id.items():
        if cid in seen_ids:
            continue
        if prev.get("scope") == "global" and not include_user:
            # Global scope wasn't re-inspected this run -> mark stale/unknown, NOT deprecated!
            kept = dict(prev)
            kept.setdefault(
                "addressed_concerns",
                list(CAPABILITY_CATEGORY_CONCERNS.get(kept.get("category", ""), ("unclassified",))),
            )
            kept["stale"] = True
            merged.append(kept)
        else:
            deprecated = dict(prev)
            deprecated.setdefault(
                "addressed_concerns",
                list(CAPABILITY_CATEGORY_CONCERNS.get(deprecated.get("category", ""), ("unclassified",))),
            )
            deprecated["discovery_status"] = "deprecated"
            deprecated["stale"] = True
            merged.append(deprecated)

    _link_incidents_and_improvements(merged, store)
    merged.sort(key=lambda c: (c["category"], c["scope"], c["name"], c["capability_id"]))

    coverage = _compute_category_coverage(merged, include_user=include_user)
    concern_coverage = _compute_concern_coverage(merged, include_user=include_user)

    doc: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "taxonomy_version": TAXONOMY_VERSION,
        "project_id": store.get_project_id(),
        "created_at": existing.get("created_at", now) if existing else now,
        "refreshed_at": now,
        "inspected_scopes": ["project_specific", "global"] if include_user else ["project_specific"],
        "user_level_inspected": include_user,
        "inspection_notes": inspection_notes,
        "policy_note": (
            "Discovery does not prove execution correctness, and successful execution does not prove "
            "effectiveness. A capability or concern not found in inspected scope is not automatically a harness deficiency."
        ),
        "category_coverage": coverage,
        "concern_coverage": concern_coverage,
        "capabilities": merged,
    }

    sanitized, redaction_notes = redact_object(doc)
    sanitized["redactions_applied"] = redaction_notes

    with store._locked():
        store.init()
        _atomic_write_json(inventory_path(store), sanitized)

    return sanitized


def update_capability(
    store: ProjectStore,
    capability_id: str,
    *,
    purpose: Optional[str] = None,
    discovery_status: Optional[str] = None,
    execution_verification_status: Optional[str] = None,
    add_limitations: Optional[List[str]] = None,
    add_effectiveness: Optional[List[str]] = None,
    add_concerns: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Targeted update of a single capability record (e.g., after verification or approved improvement)."""
    with store._locked():
        inv = load_inventory(store)
        if not inv:
            raise StoreError("Harness inventory is not initialized. Run `hil inventory init` first.")

        target = None
        for item in inv.get("capabilities", []):
            if item.get("capability_id") == capability_id:
                target = item
                break
        if target is None:
            raise StoreError(f"Capability not found: {capability_id}")

        if discovery_status is not None:
            if discovery_status not in DISCOVERY_STATUSES:
                raise ValidationError(
                    f"Invalid discovery_status '{discovery_status}'. Allowed: {', '.join(DISCOVERY_STATUSES)}"
                )
            target["discovery_status"] = discovery_status

        if execution_verification_status is not None:
            if execution_verification_status not in EXECUTION_VERIFICATION_STATUSES:
                raise ValidationError(
                    f"Invalid execution_verification_status '{execution_verification_status}'. "
                    f"Allowed: {', '.join(EXECUTION_VERIFICATION_STATUSES)}"
                )
            target["execution_verification_status"] = execution_verification_status
            if execution_verification_status in ("verified_passing", "verified_failing"):
                target["last_verified_at"] = utc_now_iso()
                target["stale"] = False

        if purpose is not None and purpose.strip():
            target["purpose"] = purpose.strip()
            target["custom_purpose"] = True

        for lim in add_limitations or []:
            s = lim.strip()
            if s and s not in target["known_limitations"]:
                target["known_limitations"].append(s)

        for ev in add_effectiveness or []:
            s = ev.strip()
            if s and s not in target["effectiveness_evidence"]:
                target["effectiveness_evidence"].append(s)

        if add_concerns:
            target.setdefault("addressed_concerns", [])
            for cid in add_concerns:
                s = cid.strip()
                if not is_valid_concern_id(s):
                    raise ValidationError(
                        f"Invalid concern '{s}'. Use a known concern ID, 'unclassified', 'unknown', or 'custom:<slug>'."
                    )
                if s not in target["addressed_concerns"]:
                    target["addressed_concerns"].append(s)

        inv["refreshed_at"] = utc_now_iso()
        inv["category_coverage"] = _compute_category_coverage(
            inv["capabilities"], include_user=bool(inv.get("user_level_inspected"))
        )
        inv["concern_coverage"] = _compute_concern_coverage(
            inv["capabilities"], include_user=bool(inv.get("user_level_inspected"))
        )
        sanitized, notes = redact_object(inv)
        existing_notes = list(sanitized.get("redactions_applied", []))
        for n in notes:
            if n not in existing_notes:
                existing_notes.append(n)
        sanitized["redactions_applied"] = existing_notes
        _atomic_write_json(inventory_path(store), sanitized)

        for item in sanitized["capabilities"]:
            if item["capability_id"] == capability_id:
                return item
        raise StoreError(f"Capability not found after save: {capability_id}")


def format_inventory_markdown(
    inv: Dict[str, Any],
    *,
    category: Optional[str] = None,
    status: Optional[str] = None,
    concern: Optional[str] = None,
) -> str:
    caps = inv.get("capabilities", [])
    if category:
        caps = [c for c in caps if c.get("category") == category]
    if status:
        caps = [c for c in caps if c.get("discovery_status") == status]
    if concern:
        caps = [c for c in caps if concern in c.get("addressed_concerns", [])]

    lines: List[str] = [
        f"# Harness Inventory: `{inv.get('project_id')}`",
        "",
        f"- **Refreshed at:** {inv.get('refreshed_at')}",
        f"- **Inspected scopes:** {', '.join(inv.get('inspected_scopes', []))}",
        f"- **Capabilities shown:** {len(caps)} (total stored: {len(inv.get('capabilities', []))})",
        f"- **Policy:** {inv.get('policy_note')}",
        "",
        "## Category Coverage (Not a Deficiency Backlog)",
    ]
    for cat, cov in inv.get("category_coverage", {}).items():
        lines.append(f"- `{cat}`: `{cov}`")

    if inv.get("concern_coverage"):
        lines.extend(["", "## Concern Coverage (Informational — Not a Deficiency Backlog)"])
        for cid, cov in inv["concern_coverage"].items():
            lines.append(f"- `{cid}`: `{cov}`")

    lines.extend(["", "## Capabilities"])
    if not caps:
        lines.append("- None matching filter.")
    else:
        for c in caps:
            stale_tag = " [STALE]" if c.get("stale") else ""
            concerns_s = ", ".join(c.get("addressed_concerns", []))
            concern_note = f" concerns=[{concerns_s}]" if concerns_s else ""
            lines.append(
                f"- `{c['capability_id']}` | `{c['category']}` | **{c['name']}** "
                f"({c['scope']}, discovery=`{c['discovery_status']}`, exec=`{c['execution_verification_status']}`){stale_tag} "
                f"— `{c['location']}`{concern_note}"
            )
    return "\n".join(lines) + "\n"

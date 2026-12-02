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
) -> Dict[str, Any]:
    now = utc_now_iso()
    cap_id = make_capability_id(scope, category, location_key or location)
    return {
        "capability_id": cap_id,
        "category": category,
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

    return caps


def _discover_user_level_capabilities(user_home: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Optional, explicitly authorized read-only inspection of user-level agent capabilities."""
    home = user_home.expanduser().resolve()
    caps: List[Dict[str, Any]] = []
    notes: List[str] = []

    user_instrs = [
        (".claude/CLAUDE.md", "User-level global Claude Code instructions.", ["claude-code"]),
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
        elif not include_user and cat in ("mcp_integrations", "skills_plugins_workflows", "observability_debugging"):
            # Could exist at user/runtime level which was not inspected -> unknown, NOT absent!
            coverage[cat] = "unknown"
        else:
            coverage[cat] = "not_found_in_inspected_scope"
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
            kept["stale"] = True
            merged.append(kept)
        else:
            deprecated = dict(prev)
            deprecated["discovery_status"] = "deprecated"
            deprecated["stale"] = True
            merged.append(deprecated)

    _link_incidents_and_improvements(merged, store)
    merged.sort(key=lambda c: (c["category"], c["scope"], c["name"], c["capability_id"]))

    coverage = _compute_category_coverage(merged, include_user=include_user)

    doc: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "project_id": store.get_project_id(),
        "created_at": existing.get("created_at", now) if existing else now,
        "refreshed_at": now,
        "inspected_scopes": ["project_specific", "global"] if include_user else ["project_specific"],
        "user_level_inspected": include_user,
        "inspection_notes": inspection_notes,
        "policy_note": (
            "Discovery does not prove execution correctness, and successful execution does not prove "
            "effectiveness. A capability not found in inspected scope is not automatically a harness deficiency."
        ),
        "category_coverage": coverage,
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

        inv["refreshed_at"] = utc_now_iso()
        inv["category_coverage"] = _compute_category_coverage(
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
) -> str:
    caps = inv.get("capabilities", [])
    if category:
        caps = [c for c in caps if c.get("category") == category]
    if status:
        caps = [c for c in caps if c.get("discovery_status") == status]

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

    lines.extend(["", "## Capabilities"])
    if not caps:
        lines.append("- None matching filter.")
    else:
        for c in caps:
            stale_tag = " [STALE]" if c.get("stale") else ""
            lines.append(
                f"- `{c['capability_id']}` | `{c['category']}` | **{c['name']}** "
                f"({c['scope']}, discovery=`{c['discovery_status']}`, exec=`{c['execution_verification_status']}`){stale_tag} "
                f"— `{c['location']}`"
            )
    return "\n".join(lines) + "\n"

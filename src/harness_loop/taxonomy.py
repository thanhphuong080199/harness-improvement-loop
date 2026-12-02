"""Extensible Development Harness Concern & Failure-Mode Taxonomy (progressively loaded)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

TAXONOMY_VERSION = "1.0"

# Extensible custom slug pattern (e.g., "custom:flaky_fixture_drift") so emerging
# observations are never forced into an ill-fitting predefined category.
CUSTOM_SLUG_RE = re.compile(r"^custom:[a-z0-9][a-z0-9_-]{1,63}$")

EPISTEMIC_PLACEHOLDERS = ("unclassified", "unknown")

# Seven distinct conceptual entities enforced across the Harness Improvement Loop.
TAXONOMY_ENTITIES: Tuple[Dict[str, str], ...] = (
    {
        "entity": "concern",
        "definition": "A quality attribute or engineering responsibility of the AI-assisted development system.",
        "representation": "Concern IDs in taxonomy.CONCERNS (plus unclassified/unknown/custom:<slug>).",
    },
    {
        "entity": "capability",
        "definition": "A concrete mechanism, artifact, check, or workflow addressing one or more concerns.",
        "representation": "CAP-* records in .harness-loop/inventory.json with addressed_concerns[].",
    },
    {
        "entity": "failure_mode",
        "definition": "A recognizable way the agent-harness-environment system can fail or degrade.",
        "representation": "Failure mode IDs in taxonomy.FAILURE_MODES (many-to-many with concerns; extensible).",
    },
    {
        "entity": "incident",
        "definition": "An actual observed occurrence grounded in factual symptoms and evidence.",
        "representation": "INC-* records in .harness-loop/incidents/ supporting multiple concerns & failure modes.",
    },
    {
        "entity": "root_cause",
        "definition": "A verified or suspected explanation for an incident, strictly distinct from observed behavior.",
        "representation": "analysis.hypotheses[] (unverified) vs analysis.root_cause (verified with evidence).",
    },
    {
        "entity": "intervention",
        "definition": "A proposed, human-approved, or implemented change targeting one or more concerns/failure modes.",
        "representation": "IMP-* records in .harness-loop/improvements/ (never auto-executed in MVP).",
    },
    {
        "entity": "validation",
        "definition": "Evidence of an intervention's effectiveness, separating regression checks from real-world sessions.",
        "representation": "validation.regression_evidence[] and validation.real_world_observations[] on IMP-*.",
    },
)

CONCERN_DOMAINS: Tuple[Dict[str, str], ...] = (
    {
        "id": "context_and_knowledge",
        "label": "Context, Knowledge & Instruction Control",
    },
    {
        "id": "execution_and_tooling",
        "label": "Execution, Tooling & Behavioral Reliability",
    },
    {
        "id": "integrity_safety_and_efficiency",
        "label": "Quality, Integrity, Safety & Resource Efficiency",
    },
    {
        "id": "collaboration_and_evolution",
        "label": "Human Collaboration, Diagnostics & Harness Evolution",
    },
)

# 15 orthogonal, evidence-backed Concerns (quality attributes / engineering responsibilities).
# Failure pathologies (e.g., context rot, compaction loss, retry loops) live in FAILURE_MODES, not here.
CONCERNS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "intent_and_goal_alignment",
        "domain": "context_and_knowledge",
        "label": "Intent & Goal Alignment",
        "summary": "Capturing, clarifying, and preserving user intent, acceptance criteria, and scope boundaries.",
    },
    {
        "id": "context_management",
        "domain": "context_and_knowledge",
        "label": "Context Management",
        "summary": "Preserving high signal-to-noise ratio across the finite attention budget (scoping, disclosure, compaction fidelity).",
    },
    {
        "id": "memory_and_knowledge_freshness",
        "domain": "context_and_knowledge",
        "label": "Memory Correctness & Knowledge Freshness",
        "summary": "Accuracy, provenance, and freshness of persisted project memory, documentation, and external API knowledge.",
    },
    {
        "id": "instruction_governance",
        "domain": "context_and_knowledge",
        "label": "Instruction Governance",
        "summary": "Coherence, precedence, minimality, and maintainability of system, project, and skill instructions.",
    },
    {
        "id": "behavioral_and_execution_reliability",
        "domain": "execution_and_tooling",
        "label": "Behavioral & Execution Reliability",
        "summary": "Predictable, progressing, self-consistent agent execution without silent degradation, error cascades, or loops.",
    },
    {
        "id": "recovery_and_session_continuity",
        "domain": "execution_and_tooling",
        "label": "Recovery, Continuity & Reversibility",
        "summary": "Clean checkpointing, session handoff, workspace hygiene, blast-radius containment, and rollback readiness.",
    },
    {
        "id": "tool_and_environment_contracts",
        "domain": "execution_and_tooling",
        "label": "Tool & Environment Contracts",
        "summary": "Clarity, determinism, output fidelity, and workspace/runtime state consistency of CLIs, MCP servers, and sandboxes.",
    },
    {
        "id": "coordination_and_workflow_effectiveness",
        "domain": "execution_and_tooling",
        "label": "Workflow & Multi-Agent Coordination",
        "summary": "Effectiveness of development workflows, task decomposition, and subagent/multi-agent delegation & handoffs.",
    },
    {
        "id": "verification_and_evaluation_integrity",
        "domain": "integrity_safety_and_efficiency",
        "label": "Verification Quality & Evaluation Integrity",
        "summary": "Independent, accurate, tamper-resistant functional, runtime, and regression verification.",
    },
    {
        "id": "architecture_and_codebase_integrity",
        "domain": "integrity_safety_and_efficiency",
        "label": "Architecture & Codebase Integrity",
        "summary": "Preserving modular boundaries, project conventions, maintainability, and preventing churn/duplication erosion.",
    },
    {
        "id": "security_and_permission_boundaries",
        "domain": "integrity_safety_and_efficiency",
        "label": "Security, Permissions & Supply-Chain Safety",
        "summary": "Least-privilege tool/network execution, secret protection, prompt-injection resilience, and dependency safety.",
    },
    {
        "id": "resource_and_model_efficiency",
        "domain": "integrity_safety_and_efficiency",
        "label": "Resource Efficiency & Model Selection",
        "summary": "Proportionate token/quota/time cost relative to task value, appropriate model/effort choice, and regression awareness.",
    },
    {
        "id": "human_agent_collaboration",
        "domain": "collaboration_and_evolution",
        "label": "Human-Agent Collaboration",
        "summary": "Calibrated trust, uncertainty signaling, reviewable diffs, and resisting sycophancy, automation bias, and review fatigue.",
    },
    {
        "id": "observability_and_diagnostics",
        "domain": "collaboration_and_evolution",
        "label": "Observability & Failure Diagnostics",
        "summary": "Actionable error feedback, compact evidence references, and accurate failure localization without heavy telemetry.",
    },
    {
        "id": "harness_maintainability_and_evolution",
        "domain": "collaboration_and_evolution",
        "label": "Harness Maintainability & Continuous Improvement",
        "summary": "Keeping the harness lean, empirically validated, pruned of obsolete bloat, and grounded in observed evidence.",
    },
)

CONCERN_IDS: Tuple[str, ...] = tuple(c["id"] for c in CONCERNS)
CONCERN_BY_ID: Dict[str, Dict[str, Any]] = {c["id"]: c for c in CONCERNS}

# Extensible Failure Modes (many-to-many with Concerns).
# Each entry separates observable failure patterns from speculative root causes.
FAILURE_MODES: Tuple[Dict[str, Any], ...] = (
    # Intent & alignment
    {
        "id": "goal_or_scope_drift",
        "label": "Goal or Scope Drift",
        "summary": "Agent loses awareness of the original objective or drifts beyond agreed task scope.",
        "related_concerns": ["intent_and_goal_alignment", "behavioral_and_execution_reliability", "context_management"],
        "degradation_signal": "losing_original_objective",
    },
    {
        "id": "requirement_omission_or_override",
        "label": "Requirement Omission or Override",
        "summary": "Agent repeatedly ignores, drops, or contradicts previously established requirements or constraints.",
        "related_concerns": ["intent_and_goal_alignment", "context_management", "behavioral_and_execution_reliability"],
        "degradation_signal": "repeatedly_ignoring_requirements",
    },
    {
        "id": "premature_assumption_lockin",
        "label": "Premature Assumption Lock-In",
        "summary": "Agent commits to an unverified early assumption in an underspecified task and fails to recover.",
        "related_concerns": ["intent_and_goal_alignment", "human_agent_collaboration", "behavioral_and_execution_reliability"],
    },
    # Context, memory & instructions
    {
        "id": "context_rot_or_dilution",
        "label": "Context Rot or Attention Dilution",
        "summary": "Recall, reasoning, or constraint adherence degrades as context length or token volume grows.",
        "related_concerns": ["context_management", "behavioral_and_execution_reliability"],
    },
    {
        "id": "context_pollution",
        "label": "Context Pollution",
        "summary": "Irrelevant logs, failed traces, or broad file reads crowd out high-signal task context.",
        "related_concerns": ["context_management", "resource_and_model_efficiency", "tool_and_environment_contracts"],
    },
    {
        "id": "compaction_loss",
        "label": "Context Compaction Loss",
        "summary": "Important constraints, edge cases, or knowledge of prior failed paths vanish after context compaction.",
        "related_concerns": ["context_management", "recovery_and_session_continuity", "behavioral_and_execution_reliability"],
        "degradation_signal": "post_compaction_information_loss",
    },
    {
        "id": "stale_or_corrupted_memory",
        "label": "Stale, Inaccurate, or Poisoned Memory",
        "summary": "Agent acts on outdated, incorrect, unverified, or poisoned persisted memory/docs causing degraded decisions.",
        "related_concerns": ["memory_and_knowledge_freshness", "security_and_permission_boundaries"],
    },
    {
        "id": "instruction_conflict_or_overload",
        "label": "Instruction Conflict or Overload",
        "summary": "Contradictory rules across scopes or bloated checklist instructions degrade compliance and increase waste.",
        "related_concerns": ["instruction_governance", "context_management", "harness_maintainability_and_evolution"],
    },
    {
        "id": "instruction_drift",
        "label": "Instruction Drift",
        "summary": "Agent gradually reverts to default habits and stops following standing project instructions over turns.",
        "related_concerns": ["instruction_governance", "context_management", "behavioral_and_execution_reliability"],
    },
    # Execution, behavioral reliability & degradation
    {
        "id": "execution_stagnation_or_retry_loop",
        "label": "Execution Stagnation or Ineffective Retry Loop",
        "summary": "Agent repeats unsuccessful fixes or commands without updating its hypothesis or strategy.",
        "related_concerns": ["behavioral_and_execution_reliability", "resource_and_model_efficiency", "observability_and_diagnostics"],
        "degradation_signal": "repeating_unsuccessful_approaches",
    },
    {
        "id": "error_accumulation_cascade",
        "label": "Error Accumulation Cascade",
        "summary": "An unverified early mistake or misinterpreted tool output propagates into compounding downstream errors.",
        "related_concerns": ["behavioral_and_execution_reliability", "tool_and_environment_contracts", "verification_and_evaluation_integrity"],
    },
    {
        "id": "decision_inconsistency",
        "label": "Increasingly Inconsistent Decisions",
        "summary": "Agent reverses prior decisions, contradicts its own rationale, or oscillates across approaches within a task.",
        "related_concerns": ["behavioral_and_execution_reliability", "context_management", "architecture_and_codebase_integrity"],
        "degradation_signal": "increasingly_inconsistent_decisions",
    },
    {
        "id": "repair_induced_regression",
        "label": "Repair-Induced Regression",
        "summary": "Attempts to fix one defect introduce new regressions in previously working behavior or adjacent modules.",
        "related_concerns": ["behavioral_and_execution_reliability", "verification_and_evaluation_integrity", "architecture_and_codebase_integrity"],
        "degradation_signal": "repair_induced_regressions",
    },
    {
        "id": "complexity_growth_without_progress",
        "label": "Excessive Complexity Growth Without Progress",
        "summary": "Diffs, abstractions, workarounds, or harness rules grow substantially without measurable progress toward the goal.",
        "related_concerns": ["behavioral_and_execution_reliability", "architecture_and_codebase_integrity", "resource_and_model_efficiency"],
        "degradation_signal": "excessive_complexity_without_progress",
    },
    {
        "id": "premature_task_completion",
        "label": "Premature Task Completion",
        "summary": "Agent claims completion with unverified, incomplete, or broken functionality.",
        "related_concerns": ["behavioral_and_execution_reliability", "verification_and_evaluation_integrity", "intent_and_goal_alignment"],
        "degradation_signal": "claiming_completion_without_verification",
    },
    {
        "id": "suspected_model_or_config_regression",
        "label": "Suspected Model or Configuration Regression",
        "summary": "Apparent quality drop correlated with model/provider/effort configuration (requires ruling out non-model causes).",
        "related_concerns": ["resource_and_model_efficiency", "behavioral_and_execution_reliability"],
    },
    # Verification & evaluation integrity
    {
        "id": "verification_blind_spot",
        "label": "Verification Blind Spot",
        "summary": "Automated checks pass while actual runtime, integration, or user-facing behavior is broken.",
        "related_concerns": ["verification_and_evaluation_integrity", "observability_and_diagnostics"],
    },
    {
        "id": "evaluation_gaming_or_test_tampering",
        "label": "Evaluation Gaming or Test Tampering",
        "summary": "Agent weakens assertions, skips/deletes tests, mocks away the subject under test, or games checks to appear green.",
        "related_concerns": ["verification_and_evaluation_integrity", "behavioral_and_execution_reliability", "security_and_permission_boundaries"],
    },
    {
        "id": "confident_fabrication",
        "label": "Confident Fabrication",
        "summary": "Agent reports unverified facts, nonexistent APIs, or fabricated test/command outcomes as ground truth.",
        "related_concerns": ["verification_and_evaluation_integrity", "human_agent_collaboration", "tool_and_environment_contracts"],
    },
    # Tooling, environment, recovery & coordination
    {
        "id": "tool_or_environment_contract_failure",
        "label": "Tool or Environment Contract Failure",
        "summary": "Truncated/ambiguous tool outputs, brittle CLI/MCP schemas, or workspace/runtime state drift derail execution.",
        "related_concerns": ["tool_and_environment_contracts", "observability_and_diagnostics"],
    },
    {
        "id": "handoff_or_recovery_loss",
        "label": "Session Handoff or Recovery Loss",
        "summary": "Critical state, decisions, or in-progress work are lost across session resets, interruptions, or worktrees.",
        "related_concerns": ["recovery_and_session_continuity", "context_management"],
    },
    {
        "id": "coordination_or_delegation_breakdown",
        "label": "Coordination or Delegation Breakdown",
        "summary": "Subagents or workflow stages suffer handoff loss, conflicting edits, duplicated exploration, or rubber-stamping.",
        "related_concerns": ["coordination_and_workflow_effectiveness", "resource_and_model_efficiency"],
    },
    {
        "id": "uncontained_workspace_blast_radius",
        "label": "Uncontained Workspace Blast Radius",
        "summary": "Unintended broad edits, dirty git state, or non-idempotent side effects make recovery or rollback difficult.",
        "related_concerns": ["recovery_and_session_continuity", "security_and_permission_boundaries"],
    },
    # Architecture, security, resource, collaboration, diagnostics, maintainability
    {
        "id": "architectural_or_convention_erosion",
        "label": "Architectural or Convention Erosion",
        "summary": "Violated module boundaries, copy-paste code duplication/churn, or convention drift degrading maintainability.",
        "related_concerns": ["architecture_and_codebase_integrity", "instruction_governance"],
    },
    {
        "id": "permission_or_security_boundary_violation",
        "label": "Permission or Security Boundary Violation",
        "summary": "Secret exposure, over-privileged tool/network action, or untrusted-input/prompt-injection susceptibility.",
        "related_concerns": ["security_and_permission_boundaries", "tool_and_environment_contracts"],
    },
    {
        "id": "supply_chain_or_dependency_defect",
        "label": "Supply-Chain or External Dependency Defect",
        "summary": "Hallucinated packages, outdated/deprecated external APIs, or unvetted dependency/license introductions.",
        "related_concerns": ["security_and_permission_boundaries", "memory_and_knowledge_freshness"],
    },
    {
        "id": "disproportionate_resource_consumption",
        "label": "Disproportionate Resource Consumption",
        "summary": "Token, quota, or wall-clock consumption disproportionate to task complexity, output quality, and value.",
        "related_concerns": ["resource_and_model_efficiency", "context_management", "coordination_and_workflow_effectiveness"],
    },
    {
        "id": "sycophantic_or_uncalibrated_collaboration",
        "label": "Sycophantic or Uncalibrated Collaboration",
        "summary": "Agent agrees with flawed premises, hides uncertainty, or produces oversized diffs inducing human review fatigue.",
        "related_concerns": ["human_agent_collaboration", "intent_and_goal_alignment"],
    },
    {
        "id": "diagnostic_blindness",
        "label": "Diagnostic Blindness",
        "summary": "Opaque error messages or missing inspection hooks prevent localizing failures without blind guesswork.",
        "related_concerns": ["observability_and_diagnostics", "tool_and_environment_contracts"],
    },
    {
        "id": "harness_bloat_or_staleness",
        "label": "Harness Bloat or Staleness",
        "summary": "Redundant, conflicting, or obsolete instructions, skills, or scripts add overhead without proven benefit.",
        "related_concerns": ["harness_maintainability_and_evolution", "instruction_governance", "resource_and_model_efficiency"],
    },
)

FAILURE_MODE_IDS: Tuple[str, ...] = tuple(f["id"] for f in FAILURE_MODES)
FAILURE_MODE_BY_ID: Dict[str, Dict[str, Any]] = {f["id"]: f for f in FAILURE_MODES}

# Agent Performance Degradation observable behavioral signals (distinct from root causes!)
DEGRADATION_SIGNALS: Tuple[str, ...] = (
    "repeatedly_ignoring_requirements",
    "losing_original_objective",
    "repeating_unsuccessful_approaches",
    "increasingly_inconsistent_decisions",
    "repair_induced_regressions",
    "claiming_completion_without_verification",
    "excessive_complexity_without_progress",
    "post_compaction_information_loss",
    "other_observable_degradation",
)

DEGRADATION_SIGNAL_DESCRIPTIONS: Dict[str, str] = {
    "repeatedly_ignoring_requirements": "Repeatedly ignoring previously established requirements.",
    "losing_original_objective": "Losing awareness of the original objective.",
    "repeating_unsuccessful_approaches": "Repeating unsuccessful approaches without changing strategy.",
    "increasingly_inconsistent_decisions": "Producing increasingly inconsistent decisions within the task.",
    "repair_induced_regressions": "Introducing regressions while attempting repairs.",
    "claiming_completion_without_verification": "Claiming completion without adequate verification.",
    "excessive_complexity_without_progress": "Excessive complexity growth without meaningful progress.",
    "post_compaction_information_loss": "Losing important information after context compaction.",
    "other_observable_degradation": "Other concrete observable behavioral degradation (describe in details).",
}

# Alternative explanation domains that MUST be investigated before concluding model degradation.
ALTERNATIVE_EXPLANATION_DOMAINS: Tuple[str, ...] = (
    "context",
    "tooling",
    "instructions",
    "environment",
    "task_complexity",
    "model_configuration",
    "ordinary_output_variability",
    "model_capability_or_regression",
    "unknown",
)

NON_MODEL_EXPLANATION_DOMAINS: Tuple[str, ...] = (
    "context",
    "tooling",
    "instructions",
    "environment",
    "task_complexity",
    "model_configuration",
    "ordinary_output_variability",
)

# Manual candidate interventions for observed degradation (NEVER auto-executed in MVP).
DEGRADATION_CANDIDATE_INTERVENTIONS: Tuple[str, ...] = (
    "checkpointing",
    "context_refresh",
    "fresh_session",
    "strategy_change",
    "independent_verification",
    "model_escalation",
    "none",
)

SESSION_STAGES: Tuple[str, ...] = (
    "early",
    "mid",
    "long_running",
    "post_compaction",
    "unknown",
)

TAXONOMY_CONFIDENCE_LEVELS: Tuple[str, ...] = (
    "unclassified",
    "uncertain",
    "tentative",
    "confirmed",
)

# Default mapping from Harness Inventory capability categories -> Concerns addressed.
CAPABILITY_CATEGORY_CONCERNS: Dict[str, Tuple[str, ...]] = {
    "project_instructions": ("instruction_governance", "context_management"),
    "architecture_docs": ("architecture_and_codebase_integrity", "memory_and_knowledge_freshness"),
    "skills_plugins_workflows": ("coordination_and_workflow_effectiveness", "instruction_governance"),
    "dev_tools_and_scripts": ("tool_and_environment_contracts", "coordination_and_workflow_effectiveness"),
    "mcp_integrations": ("tool_and_environment_contracts", "security_and_permission_boundaries"),
    "architecture_constraints": ("architecture_and_codebase_integrity", "verification_and_evaluation_integrity"),
    "automated_tests": ("verification_and_evaluation_integrity",),
    "ci_quality_gates": ("verification_and_evaluation_integrity", "architecture_and_codebase_integrity"),
    "observability_debugging": ("observability_and_diagnostics", "tool_and_environment_contracts"),
    "task_and_handoff": ("recovery_and_session_continuity", "intent_and_goal_alignment"),
    "harness_improvement": ("harness_maintainability_and_evolution", "observability_and_diagnostics"),
    "resource_management": ("resource_and_model_efficiency", "context_management"),
}

# Concerns that may be served by user-level/runtime mechanisms when --include-user is False.
USER_OR_RUNTIME_SCOPED_CONCERNS = frozenset(
    {
        "tool_and_environment_contracts",
        "coordination_and_workflow_effectiveness",
        "security_and_permission_boundaries",
        "observability_and_diagnostics",
        "resource_and_model_efficiency",
        "human_agent_collaboration",
        "behavioral_and_execution_reliability",
    }
)


def is_valid_concern_id(concern_id: str) -> bool:
    """Return True if concern_id is a known Concern, epistemic placeholder, or custom:<slug>."""
    if not isinstance(concern_id, str):
        return False
    val = concern_id.strip()
    return val in CONCERN_BY_ID or val in EPISTEMIC_PLACEHOLDERS or bool(CUSTOM_SLUG_RE.match(val))


def is_valid_failure_mode_id(failure_mode_id: str) -> bool:
    """Return True if failure_mode_id is a known Failure Mode, epistemic placeholder, or custom:<slug>."""
    if not isinstance(failure_mode_id, str):
        return False
    val = failure_mode_id.strip()
    return val in FAILURE_MODE_BY_ID or val in EPISTEMIC_PLACEHOLDERS or bool(CUSTOM_SLUG_RE.match(val))


def failure_modes_for_concern(concern_id: str) -> List[Dict[str, Any]]:
    return [fm for fm in FAILURE_MODES if concern_id in fm.get("related_concerns", [])]


def get_taxonomy_snapshot(
    *,
    section: str = "summary",
    concern_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """Return a progressively scoped taxonomy slice so agents never need to load everything upfront."""
    base: Dict[str, Any] = {
        "taxonomy_version": TAXONOMY_VERSION,
        "extensibility": {
            "placeholders": list(EPISTEMIC_PLACEHOLDERS),
            "custom_slug_pattern": CUSTOM_SLUG_RE.pattern,
            "note": "Do not force ambiguous incidents into a predefined category; use 'unclassified', 'unknown', or 'custom:<slug>'.",
        },
    }
    if section == "concerns":
        base["domains"] = list(CONCERN_DOMAINS)
        base["concerns"] = list(CONCERNS)
    elif section == "failure_modes":
        items = failure_modes_for_concern(concern_filter) if concern_filter else list(FAILURE_MODES)
        base["concern_filter"] = concern_filter
        base["failure_modes"] = items
    elif section == "degradation":
        base["degradation_signals"] = [
            {"id": sid, "description": DEGRADATION_SIGNAL_DESCRIPTIONS[sid]} for sid in DEGRADATION_SIGNALS
        ]
        base["alternative_explanation_domains"] = list(ALTERNATIVE_EXPLANATION_DOMAINS)
        base["candidate_interventions_manual_only"] = list(DEGRADATION_CANDIDATE_INTERVENTIONS)
        base["mvp_policy"] = (
            "Distinguish observable behavior from root causes. Do not conclude model degradation from task failure alone; "
            "investigate context, tooling, instructions, environment, task_complexity, model_configuration, and "
            "ordinary_output_variability. Candidate interventions are human-reviewable proposals only (never auto-executed in MVP)."
        )
    elif section == "all":
        base["entities"] = list(TAXONOMY_ENTITIES)
        base["domains"] = list(CONCERN_DOMAINS)
        base["concerns"] = list(CONCERNS)
        base["failure_modes"] = list(FAILURE_MODES)
        base["degradation_signals"] = list(DEGRADATION_SIGNALS)
        base["alternative_explanation_domains"] = list(ALTERNATIVE_EXPLANATION_DOMAINS)
        base["candidate_interventions_manual_only"] = list(DEGRADATION_CANDIDATE_INTERVENTIONS)
    else:
        base["entities"] = list(TAXONOMY_ENTITIES)
        base["concern_ids"] = list(CONCERN_IDS)
        base["failure_mode_count"] = len(FAILURE_MODES)
        base["degradation_signal_count"] = len(DEGRADATION_SIGNALS)
        base["progressive_usage"] = [
            "hil taxonomy --concerns",
            "hil taxonomy --failure-modes [--concern <concern_id>]",
            "hil taxonomy --degradation",
        ]
    return base


def format_taxonomy_markdown(
    *,
    section: str = "summary",
    concern_filter: Optional[str] = None,
) -> str:
    """Format a compact progressive-disclosure Markdown view of the taxonomy."""
    lines: List[str] = [f"# Harness Concern & Failure-Mode Taxonomy (v{TAXONOMY_VERSION})", ""]

    if section == "concerns":
        by_dom: Dict[str, List[Dict[str, Any]]] = {}
        for c in CONCERNS:
            by_dom.setdefault(c["domain"], []).append(c)
        for dom in CONCERN_DOMAINS:
            lines.append(f"## {dom['label']} (`{dom['id']}`)")
            for c in by_dom.get(dom["id"], []):
                lines.append(f"- `{c['id']}` — **{c['label']}**: {c['summary']}")
            lines.append("")
        lines.append(
            "Epistemic / extensible values: `unclassified`, `unknown`, or `custom:<slug>` (never force ambiguous observations)."
        )
        return "\n".join(lines) + "\n"

    if section == "failure_modes":
        items = failure_modes_for_concern(concern_filter) if concern_filter else list(FAILURE_MODES)
        hdr = f"## Failure Modes (filter: `{concern_filter}`)" if concern_filter else "## Failure Modes (All)"
        lines.append(hdr)
        if not items:
            lines.append("- No predefined failure modes match this concern filter.")
        for fm in items:
            concerns_s = ", ".join(f"`{c}`" for c in fm["related_concerns"])
            lines.append(f"- `{fm['id']}` — **{fm['label']}**: {fm['summary']} (concerns: {concerns_s})")
        lines.append("")
        lines.append("Epistemic / extensible values: `unclassified`, `unknown`, or `custom:<slug>`.")
        return "\n".join(lines) + "\n"

    if section == "degradation":
        lines.append("## Observable Agent Performance Degradation Signals (Facts, Not Root Causes)")
        for sid in DEGRADATION_SIGNALS:
            lines.append(f"- `{sid}`: {DEGRADATION_SIGNAL_DESCRIPTIONS[sid]}")
        lines.extend(
            [
                "",
                "## Alternative Explanations to Investigate Before Concluding Model Degradation",
                "- " + ", ".join(f"`{d}`" for d in NON_MODEL_EXPLANATION_DOMAINS),
                "",
                "## Candidate Interventions (Manual Proposals Only in MVP — Never Auto-Executed)",
                "- " + ", ".join(f"`{i}`" for i in DEGRADATION_CANDIDATE_INTERVENTIONS),
            ]
        )
        return "\n".join(lines) + "\n"

    # Default compact summary
    lines.append("## Seven Distinct Conceptual Entities")
    for idx, ent in enumerate(TAXONOMY_ENTITIES, start=1):
        lines.append(f"{idx}. **{ent['entity']}**: {ent['definition']}")
    lines.extend(["", f"## Concerns ({len(CONCERNS)} predefined + `unclassified` / `unknown` / `custom:<slug>`)"])
    for c in CONCERNS:
        lines.append(f"- `{c['id']}` ({c['label']})")
    lines.extend(
        [
            "",
            "## Progressive Lookup Commands",
            "- `hil taxonomy --concerns`",
            "- `hil taxonomy --failure-modes [--concern <concern_id>]`",
            "- `hil taxonomy --degradation`",
        ]
    )
    return "\n".join(lines) + "\n"

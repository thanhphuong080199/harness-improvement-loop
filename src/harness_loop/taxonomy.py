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

# Extensible Intervention Mechanism Families (13 orthogonal families + custom:<slug> support).
# Progressively loaded via `hil taxonomy --interventions [--family <id>]` (zero startup overhead).
INTERVENTION_FAMILIES: Tuple[Dict[str, Any], ...] = (
    {
        "id": "context_engineering",
        "label": "Context Engineering",
        "summary": "Improve attention signal-to-noise via context reduction, progressive disclosure, discovery routing, and pruning.",
        "enforcement_level": "advisory_to_affordance",
        "typical_types": ["improve_context_discovery", "context_or_skill_pruning", "context_refresh_workflow"],
    },
    {
        "id": "knowledge_and_memory",
        "label": "Knowledge & Institutional Memory",
        "summary": "Preserve inspectable, provenance-backed project decisions and remove stale or poisoned knowledge.",
        "enforcement_level": "advisory",
        "typical_types": ["knowledge_or_decision_record", "stale_knowledge_cleanup", "improve_documentation"],
    },
    {
        "id": "instructions_and_guidance",
        "label": "Instructions & Behavioral Guidance",
        "summary": "Minimal, scoped, conflict-free behavioral guidance; prefer pruning or scoping over always-loaded prose inflation.",
        "enforcement_level": "advisory",
        "typical_types": ["remove_conflicting_instructions", "provider_hook_or_scoped_rule", "clarify_requirements"],
    },
    {
        "id": "skills_and_workflows",
        "label": "Skills & Workflow Engineering",
        "summary": "Improve, consolidate, simplify, or introduce on-demand task workflows with explicit activation discipline.",
        "enforcement_level": "workflow",
        "typical_types": ["improve_existing_skill", "reusable_workflow", "consolidate_or_simplify_capabilities"],
    },
    {
        "id": "tools_and_environment",
        "label": "Tools, ACI & Environment Engineering",
        "summary": "Provide deterministic CLIs, fixtures, machine-readable outputs, and actionable error messages reducing reasoning burden.",
        "enforcement_level": "affordance",
        "typical_types": ["project_cli_tool", "improve_error_messages", "dev_environment_setup"],
    },
    {
        "id": "constraints_and_guardrails",
        "label": "Constraints & Deterministic Guardrails",
        "summary": "Enforce critical invariants mechanically via linters, type/schema checks, architecture fitness tests, permissions, or hooks.",
        "enforcement_level": "deterministic",
        "typical_types": ["executable_architecture_constraint", "approval_or_permission_boundary", "provider_hook_or_scoped_rule"],
    },
    {
        "id": "verification_and_feedback",
        "label": "Verification & Feedback Engineering",
        "summary": "Close verification blind spots with targeted, fast, tamper-resistant tests and independent checks.",
        "enforcement_level": "feedback_to_deterministic",
        "typical_types": ["regression_test", "targeted_verification_workflow", "independent_verification_gate"],
    },
    {
        "id": "agent_health_and_recovery",
        "label": "Agent Health & Session Recovery",
        "summary": "Recover from observable behavioral degradation via checkpoints, handoffs, fresh sessions, and stopping rules (manual-only in MVP).",
        "enforcement_level": "workflow",
        "typical_types": ["checkpoint_or_handoff_workflow", "fresh_session_protocol", "retry_or_stopping_guardrail", "strategy_change_guardrail"],
    },
    {
        "id": "resource_and_model_management",
        "label": "Resource & Model Management",
        "summary": "Eliminate waste first (context/skill pruning, targeted checks) before adjusting model or reasoning effort.",
        "enforcement_level": "advisory_to_workflow",
        "typical_types": ["context_or_skill_pruning", "targeted_verification_workflow", "model_or_effort_guidance", "model_escalation_guidance"],
    },
    {
        "id": "observability_and_diagnostics",
        "label": "Observability & Diagnostics",
        "summary": "Provide compact runtime inspection, reproduction scripts, and structured error diagnostics to eliminate blind guesswork.",
        "enforcement_level": "affordance_to_feedback",
        "typical_types": ["runtime_diagnostic_or_inspection_tool", "improve_error_messages", "targeted_investigation"],
    },
    {
        "id": "software_architecture_and_design",
        "label": "Software Architecture & Codebase Design",
        "summary": "Refactor ambiguous boundaries, interfaces, or coupling in the software itself when architecture is the root cause.",
        "enforcement_level": "elimination_by_design",
        "typical_types": ["software_architecture_improvement"],
    },
    {
        "id": "human_collaboration",
        "label": "Human Collaboration & Specifications",
        "summary": "Clarify acceptance criteria, approval boundaries, escalation policies, and reviewability without unnecessary interruptions.",
        "enforcement_level": "advisory_to_workflow",
        "typical_types": ["clarify_requirements", "approval_or_permission_boundary"],
    },
    {
        "id": "capability_lifecycle",
        "label": "Capability Lifecycle & Simplification",
        "summary": "Consolidate, simplify, disable, remove, roll back, investigate further, or deliberately make no change.",
        "enforcement_level": "governance",
        "typical_types": ["consolidate_or_simplify_capabilities", "remove_harness_complexity", "targeted_investigation", "none"],
    },
)

INTERVENTION_FAMILY_IDS: Tuple[str, ...] = tuple(f["id"] for f in INTERVENTION_FAMILIES)
INTERVENTION_FAMILY_BY_ID: Dict[str, Dict[str, Any]] = {f["id"]: f for f in INTERVENTION_FAMILIES}

# Compact, decision-oriented Intervention Mechanism Knowledge Catalog (when to use vs when to avoid).
INTERVENTION_MECHANISMS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "improve_context_discovery",
        "family": "context_engineering",
        "enforcement": "affordance",
        "evidence_basis": "production_and_empirical",
        "use_when": "Existing tests, tools, or docs work well but agents repeatedly fail to find or invoke them.",
        "avoid_when": "The underlying tool is broken or produces misleading signals; fixing discovery will amplify bad feedback.",
        "backfire_risk": "Turning discovery pointers into a long prose manual inflates always-loaded context (>20% cost overhead; ETH Zurich 2026).",
        "cost_profile": "low_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "context_or_skill_pruning",
        "family": "context_engineering",
        "enforcement": "governance",
        "evidence_basis": "empirical_and_case_study",
        "use_when": "Always-loaded instructions, overlapping skills, or verbose tool schemas dilute attention or inflate usage (cf. Vercel d0, ETH Zurich 2026).",
        "avoid_when": "Removing a critical non-inferable invariant without an automated check replacing it.",
        "backfire_risk": "Over-pruning mandatory build/test entry points can increase exploratory reads.",
        "cost_profile": "low_impl_negative_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "knowledge_or_decision_record",
        "family": "knowledge_and_memory",
        "enforcement": "advisory",
        "evidence_basis": "established_swe",
        "use_when": "Non-inferable architectural rationale or trade-offs must survive across agents and sessions with provenance.",
        "avoid_when": "Rules are volatile or unverified; stale memory causes experience-following error propagation (ACL 2026).",
        "backfire_risk": "Accumulating unpruned records without freshness checks degrades decisions.",
        "cost_profile": "low_impl_medium_maintenance",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "stale_knowledge_cleanup",
        "family": "knowledge_and_memory",
        "enforcement": "governance",
        "evidence_basis": "empirical_and_case_study",
        "use_when": "Outdated docs, memory entries, or deprecated examples repeatedly mislead coding agents (100% relapse if unpurged).",
        "avoid_when": "Unclear whether a record is still relied upon by another subsystem—verify references first.",
        "backfire_risk": "Low if git-versioned; verify no active scripts reference removed docs.",
        "cost_profile": "low_impl_negative_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "remove_conflicting_instructions",
        "family": "instructions_and_guidance",
        "enforcement": "governance",
        "evidence_basis": "empirical_and_production",
        "use_when": "Rules across CLAUDE.md, AGENTS.md, GEMINI.md, or skills contradict each other or cause procedural over-exploration.",
        "avoid_when": "The apparent conflict is actually an unresolved product requirement—clarify requirements first.",
        "backfire_risk": "Resolving a conflict by stacking a third meta-rule makes compliance worse.",
        "cost_profile": "low_impl_negative_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "provider_hook_or_scoped_rule",
        "family": "constraints_and_guardrails",
        "enforcement": "deterministic_or_scoped",
        "evidence_basis": "provider_docs_and_production",
        "use_when": "Path-scoped rules (e.g. Claude `.claude/rules/`) or lifecycle hooks (Claude/Codex/Gemini) are justified for recurring localized or high-risk violations.",
        "avoid_when": "A portable linter/test/CLI can enforce the invariant across ALL agents, or when per-tool hooks would block normal TDD iteration.",
        "backfire_risk": "Provider lock-in (other agents miss the rule unless documented) and high developer friction from noisy hooks.",
        "cost_profile": "medium_impl_medium_maintenance",
        "reversibility": "high",
        "provider_compatibility": "provider_specific",
    },
    {
        "id": "improve_existing_skill",
        "family": "skills_and_workflows",
        "enforcement": "workflow",
        "evidence_basis": "production",
        "use_when": "An existing skill already targets the workflow but misses a check, invokes the wrong command, or triggers at the wrong time.",
        "avoid_when": "The skill is fundamentally redundant (consolidate/remove instead) or a deterministic check is strictly better.",
        "backfire_risk": "Bloating SKILL.md Level-2 instructions or auto-eligible Level-1 frontmatter.",
        "cost_profile": "low_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable_via_agentskills",
    },
    {
        "id": "consolidate_or_simplify_capabilities",
        "family": "capability_lifecycle",
        "enforcement": "governance",
        "evidence_basis": "case_study_and_production",
        "use_when": "Multiple individually reasonable skills, rules, or tools overlap, confuse selection, or inflate maintenance/usage.",
        "avoid_when": "Capabilities serve genuinely orthogonal lifecycles where merging creates tight coupling.",
        "backfire_risk": "Breaking callers or habits if old entry points are removed without updating discovery pointers.",
        "cost_profile": "medium_impl_negative_ongoing",
        "reversibility": "medium",
        "provider_compatibility": "portable",
    },
    {
        "id": "project_cli_tool",
        "family": "tools_and_environment",
        "enforcement": "affordance",
        "evidence_basis": "empirical_aci",
        "use_when": "Agents repeatedly perform error-prone multi-step shell sequences that a compact, deterministic CLI with clear output eliminates (SWE-agent ACI).",
        "avoid_when": "Standard unix/repo commands already work cleanly (avoid Vercel 16-micro-tool bloat).",
        "backfire_risk": "Tool maintenance drift if the wrapper hides real errors or duplicates package scripts.",
        "cost_profile": "medium_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "runtime_diagnostic_or_inspection_tool",
        "family": "observability_and_diagnostics",
        "enforcement": "affordance",
        "evidence_basis": "empirical_and_swe",
        "use_when": "Agents guess blindly at runtime state because logs/state are opaque or uninspectable (prevents 6-26% confident fabrication on partial outputs).",
        "avoid_when": "Existing logs or test assertions already expose the failing state clearly.",
        "backfire_risk": "Verbose unfiltered dumps pollute context; outputs must be compact and machine-readable.",
        "cost_profile": "medium_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "executable_architecture_constraint",
        "family": "constraints_and_guardrails",
        "enforcement": "deterministic",
        "evidence_basis": "established_swe_and_production",
        "use_when": "Architectural or dependency boundaries are repeatedly violated despite instructions (Architectural Fitness Functions; OpenAI structural tests).",
        "avoid_when": "The boundary is still evolving/ambiguous or requires nuanced human trade-offs (high false-positive friction).",
        "backfire_risk": "Overly rigid rules block legitimate refactoring or encourage workarounds/escape-hatch abuse.",
        "cost_profile": "medium_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "approval_or_permission_boundary",
        "family": "constraints_and_guardrails",
        "enforcement": "deterministic",
        "evidence_basis": "security_and_provider_docs",
        "use_when": "High-impact security, secret, or destructive operations require immediate containment even after a single incident (Hierarchy of Controls).",
        "avoid_when": "Applied broadly to safe read/test actions, inducing approval fatigue and rubber-stamping.",
        "backfire_risk": "Excessive permission prompts train developers to auto-approve everything.",
        "cost_profile": "low_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "provider_specific_configs",
    },
    {
        "id": "regression_test",
        "family": "verification_and_feedback",
        "enforcement": "deterministic_feedback",
        "evidence_basis": "established_swe",
        "use_when": "A recurring or high-impact defect slipped past existing checks due to a concrete verification blind spot.",
        "avoid_when": "Existing tests already cover the path (fix discovery/execution instead) or the test only asserts mocks/implementation details.",
        "backfire_risk": "Flaky or mock-heavy tests give false green signals and slow every future session.",
        "cost_profile": "low_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "targeted_verification_workflow",
        "family": "verification_and_feedback",
        "enforcement": "workflow",
        "evidence_basis": "production",
        "use_when": "Agents either skip slow tests or burn quota re-running full suites on minor edits.",
        "avoid_when": "The full test suite already runs in a few seconds.",
        "backfire_risk": "Relying solely on narrow tests without a final integration/CI gate can miss cross-module regressions.",
        "cost_profile": "low_impl_negative_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "independent_verification_gate",
        "family": "verification_and_feedback",
        "enforcement": "feedback_to_deterministic",
        "evidence_basis": "empirical_metr_anthropic",
        "use_when": "Agents exhibit premature completion, test tampering, or reward hacking against self-written checks.",
        "avoid_when": "Low-risk trivial edits where decoupled review adds pure latency.",
        "backfire_risk": "Rubber-stamp subagent reviewers add token cost without real defect detection.",
        "cost_profile": "medium_impl_medium_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "checkpoint_or_handoff_workflow",
        "family": "agent_health_and_recovery",
        "enforcement": "workflow",
        "evidence_basis": "production_anthropic",
        "use_when": "Long-running or post-compaction sessions repeatedly drop constraints, progress, or prior failed-path knowledge.",
        "avoid_when": "Short single-turn tasks where maintaining handoff files is pure ceremony.",
        "backfire_risk": "Unpruned checkpoint files become stale memory in future unrelated tasks.",
        "cost_profile": "low_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "fresh_session_protocol",
        "family": "agent_health_and_recovery",
        "enforcement": "workflow",
        "evidence_basis": "empirical_ms_salesforce",
        "use_when": "Multi-turn sessions lock into wrong early assumptions or polluted context (~39% multi-turn reliability drop; resetting beats continuing).",
        "avoid_when": "The failure is a deterministic missing tool or broken test that persists identically in a fresh session.",
        "backfire_risk": "Resetting without a compact verified checkpoint loses hard-won codebase understanding.",
        "cost_profile": "low_impl_low_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "software_architecture_improvement",
        "family": "software_architecture_and_design",
        "enforcement": "elimination_by_design",
        "evidence_basis": "established_swe",
        "use_when": "Ambiguous interfaces, hidden coupling, or tangled modules make correct edits inherently error-prone for both humans and agents.",
        "avoid_when": "Scope/blast radius exceeds the problem's severity or diagnosis is still unverified.",
        "backfire_risk": "High upfront implementation cost and regression risk if performed without strong characterization tests.",
        "cost_profile": "high_impl_negative_ongoing",
        "reversibility": "low_to_medium",
        "provider_compatibility": "portable",
    },
    {
        "id": "targeted_investigation",
        "family": "capability_lifecycle",
        "enforcement": "governance",
        "evidence_basis": "established_swe",
        "use_when": "Multiple plausible explanations exist, diagnosis confidence is low, or insufficient evidence prevents proportionate intervention selection.",
        "avoid_when": "A high-severity security/data-loss risk requires immediate containment first.",
        "backfire_risk": "Open-ended research without a disconfirming hypothesis wastes time and tokens.",
        "cost_profile": "low_impl_zero_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
    {
        "id": "remove_harness_complexity",
        "family": "capability_lifecycle",
        "enforcement": "governance",
        "evidence_basis": "case_study_vercel_anthropic",
        "use_when": "An existing rule, skill, hook, or tool creates maintenance/usage overhead without demonstrated real-world benefit.",
        "avoid_when": "The capability protects against a rare high-severity hazard whose absence of incidents reflects prevention rather than irrelevance.",
        "backfire_risk": "Re-exposing a previously solved failure mode if removed without monitoring for recurrence.",
        "cost_profile": "low_impl_negative_ongoing",
        "reversibility": "high",
        "provider_compatibility": "portable",
    },
)

INTERVENTION_MECHANISM_BY_ID: Dict[str, Dict[str, Any]] = {m["id"]: m for m in INTERVENTION_MECHANISMS}


def mechanisms_for_family(family_id: str) -> List[Dict[str, Any]]:
    return [m for m in INTERVENTION_MECHANISMS if m.get("family") == family_id]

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


def is_valid_custom_slug(value: str) -> bool:
    """Return True if value matches extensible `custom:<slug>`."""
    if not isinstance(value, str):
        return False
    return bool(CUSTOM_SLUG_RE.match(value.strip()))


def failure_modes_for_concern(concern_id: str) -> List[Dict[str, Any]]:
    return [fm for fm in FAILURE_MODES if concern_id in fm.get("related_concerns", [])]


def get_taxonomy_snapshot(
    *,
    section: str = "summary",
    concern_filter: Optional[str] = None,
    family_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """Return a progressively scoped taxonomy slice so agents never need to load everything upfront."""
    base: Dict[str, Any] = {
        "taxonomy_version": TAXONOMY_VERSION,
        "extensibility": {
            "placeholders": list(EPISTEMIC_PLACEHOLDERS),
            "custom_slug_pattern": CUSTOM_SLUG_RE.pattern,
            "note": "Do not force ambiguous incidents or novel interventions into a predefined category; use 'unclassified', 'unknown', or 'custom:<slug>'.",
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
    elif section == "interventions":
        fams = [INTERVENTION_FAMILY_BY_ID[family_filter]] if (family_filter and family_filter in INTERVENTION_FAMILY_BY_ID) else list(INTERVENTION_FAMILIES)
        mechs = mechanisms_for_family(family_filter) if family_filter else list(INTERVENTION_MECHANISMS)
        base["family_filter"] = family_filter
        base["intervention_families"] = fams
        base["intervention_mechanisms"] = mechs
    elif section == "all":
        base["entities"] = list(TAXONOMY_ENTITIES)
        base["domains"] = list(CONCERN_DOMAINS)
        base["concerns"] = list(CONCERNS)
        base["failure_modes"] = list(FAILURE_MODES)
        base["degradation_signals"] = list(DEGRADATION_SIGNALS)
        base["alternative_explanation_domains"] = list(ALTERNATIVE_EXPLANATION_DOMAINS)
        base["candidate_interventions_manual_only"] = list(DEGRADATION_CANDIDATE_INTERVENTIONS)
        base["intervention_families"] = list(INTERVENTION_FAMILIES)
        base["intervention_mechanisms"] = list(INTERVENTION_MECHANISMS)
    else:
        base["entities"] = list(TAXONOMY_ENTITIES)
        base["concern_ids"] = list(CONCERN_IDS)
        base["failure_mode_count"] = len(FAILURE_MODES)
        base["degradation_signal_count"] = len(DEGRADATION_SIGNALS)
        base["intervention_family_count"] = len(INTERVENTION_FAMILIES)
        base["intervention_mechanism_count"] = len(INTERVENTION_MECHANISMS)
        base["progressive_usage"] = [
            "hil taxonomy --concerns",
            "hil taxonomy --failure-modes [--concern <concern_id>]",
            "hil taxonomy --degradation",
            "hil taxonomy --interventions [--family <family_id>]",
        ]
    return base


def format_taxonomy_markdown(
    *,
    section: str = "summary",
    concern_filter: Optional[str] = None,
    family_filter: Optional[str] = None,
) -> str:
    """Format a compact progressive-disclosure Markdown view of the taxonomy."""
    lines: List[str] = [f"# Harness Concern, Failure-Mode & Intervention Taxonomy (v{TAXONOMY_VERSION})", ""]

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

    if section == "interventions":
        hdr = f"## Intervention Mechanism Families & Decision Guidance (family: `{family_filter}`)" if family_filter else "## Intervention Mechanism Families (13 Extensible Families)"
        lines.append(hdr)
        fams = [INTERVENTION_FAMILY_BY_ID[family_filter]] if (family_filter and family_filter in INTERVENTION_FAMILY_BY_ID) else list(INTERVENTION_FAMILIES)
        for fam in fams:
            lines.append(f"- `{fam['id']}` — **{fam['label']}** (`{fam['enforcement_level']}`): {fam['summary']}")
        lines.extend(["", "## Decision-Oriented Mechanism Guidance (When to Use vs. Avoid)"])
        mechs = mechanisms_for_family(family_filter) if family_filter else list(INTERVENTION_MECHANISMS)
        if not mechs:
            lines.append("- No predefined mechanisms match this family filter.")
        for m in mechs:
            lines.append(
                f"- `{m['id']}` [{m['family']} | `{m['enforcement']}` | `{m['provider_compatibility']}` | reversibility=`{m['reversibility']}`]"
            )
            lines.append(f"  - *Use when:* {m['use_when']}")
            lines.append(f"  - *Avoid when:* {m['avoid_when']}")
            lines.append(f"  - *Backfire risk:* {m['backfire_risk']}")
        lines.extend(["", "Extensible custom intervention types supported via `custom:<slug>`."])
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
            f"## Intervention Families ({len(INTERVENTION_FAMILIES)} families, {len(INTERVENTION_MECHANISMS)} cataloged mechanisms + `custom:<slug>`)",
            "- Run `hil taxonomy --interventions [--family <family_id>]` to inspect when to use vs. avoid each mechanism.",
            "",
            "## Progressive Lookup Commands",
            "- `hil taxonomy --concerns`",
            "- `hil taxonomy --failure-modes [--concern <concern_id>]`",
            "- `hil taxonomy --degradation`",
            "- `hil taxonomy --interventions [--family <family_id>]`",
        ]
    )
    return "\n".join(lines) + "\n"

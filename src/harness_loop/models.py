"""Data models, enums, and deterministic epistemic/lifecycle validators."""

from __future__ import annotations

from datetime import datetime, timezone
import re
import secrets
from typing import Any, Dict, List, Optional

from . import SCHEMA_VERSION


class ValidationError(ValueError):
    """Raised when an incident, improvement, or lesson violates schema or epistemic rules."""


INCIDENT_CATEGORIES = (
    "runtime_bug",
    "architectural_correction",
    "requirement_misunderstanding",
    "significant_rework",
    "verification_gap",
    "convention_violation",
    "missing_tool_or_inspection",
    "recurring_env_issue",
    "repeated_knowledge",
    "context_loss",
    "excessive_complexity_or_cost",
    "resource_inefficiency",
    "other",
)

INCIDENT_CLASSIFICATIONS = (
    "ordinary_software_defect",
    "coding_agent_mistake",
    "missing_harness_capability",
    "deficient_existing_harness",
    "environmental_limitation",
    "model_capability_limitation",
    "unclear_or_changing_requirement",
    "unverified_hypothesis",
)

SUSPECTED_HARNESS_GAPS = (
    "none",
    "missing_project_knowledge",
    "poor_context_discovery",
    "missing_developer_tool",
    "missing_architectural_constraint",
    "insufficient_test_coverage",
    "inadequate_runtime_verification",
    "poor_error_feedback",
    "ineffective_skill",
    "missing_checkpoint_or_handoff",
    "excessive_context_consumption",
    "conflicting_instructions",
    "inappropriate_model_selection",
    "redundant_context_or_research",
    "unnecessary_skill_activation",
    "excessive_subagent_usage",
    "unbounded_retry_loop",
    "expensive_verification_workflow",
    "missing_resource_visibility",
    "unknown",
)

ROOT_CAUSE_STATUSES = (
    "unverified",
    "hypothesis",
    "verified",
    "inconclusive",
)

SEVERITIES = ("low", "medium", "high", "critical")

INCIDENT_RESOLUTION_STATUSES = (
    "open",
    "triaged_no_harness_change",
    "linked_to_improvement",
    "resolved",
    "duplicate",
    "dismissed",
)

IMPROVEMENT_OUTCOME_TYPES = (
    "fix_defect_only",
    "improve_existing_capability",
    "add_new_capability",
    "remove_ineffective_capability",
    "experiment_first",
    "defer",
    "reject",
)

IMPROVEMENT_INTERVENTION_TYPES = (
    "clarify_requirements",
    "improve_documentation",
    "regression_test",
    "project_cli_tool",
    "improve_error_messages",
    "executable_architecture_constraint",
    "improve_existing_skill",
    "remove_conflicting_instructions",
    "improve_context_discovery",
    "reusable_workflow",
    "approval_or_permission_boundary",
    "dev_environment_setup",
    "remove_harness_complexity",
    "targeted_verification_workflow",
    "context_or_skill_pruning",
    "retry_or_stopping_guardrail",
    "checkpoint_or_handoff_workflow",
    "model_or_effort_guidance",
    "none",
    "other",
)

TASK_OUTCOMES = (
    "completed_cleanly",
    "completed_with_rework",
    "interrupted_by_resource_limit",
    "abandoned",
    "failed",
    "unknown",
)

TASK_COMPLEXITIES = ("low", "medium", "high", "unknown")

IMPROVEMENT_STATUSES = (
    "proposed",
    "approved",
    "implemented",
    "regression_verified",
    "observed_effective",
    "deferred",
    "rejected",
    "rolled_back",
)

HUMAN_DECISIONS = ("pending", "approved", "deferred", "rejected")

COST_LEVELS = ("low", "medium", "high")
PRIORITY_LEVELS = ("low", "medium", "high")

INCIDENT_ID_RE = re.compile(r"^INC-\d{8}-[a-f0-9]{4,}$")
IMPROVEMENT_ID_RE = re.compile(r"^IMP-\d{8}-[a-f0-9]{4,}$")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_id(prefix: str) -> str:
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(2)
    return f"{prefix}-{day}-{suffix}"


def _clean_str_list(values: Optional[List[str]]) -> List[str]:
    if not values:
        return []
    out: List[str] = []
    for v in values:
        s = str(v).strip()
        if s and s not in out:
            out.append(s)
    return out


def build_resource_evidence(
    *,
    model: str = "",
    reasoning_effort: str = "",
    task_type: str = "",
    task_complexity: str = "unknown",
    task_outcome: str = "unknown",
    measured_input_tokens: Optional[int] = None,
    measured_output_tokens: Optional[int] = None,
    measured_total_tokens: Optional[int] = None,
    measured_source: str = "",
    estimated_total_tokens: Optional[int] = None,
    estimated_basis: str = "",
    observed_quota_consumption: str = "",
    execution_duration_seconds: Optional[float] = None,
    activated_skills: Optional[List[str]] = None,
    rework_and_interventions: str = "",
    suspected_overhead_sources: Optional[List[str]] = None,
    value_vs_cost_assessment: str = "",
) -> Dict[str, Any]:
    """Construct a structured resource_evidence block separating measured, observed, estimated, and hypothesized data."""
    return {
        "model": model.strip(),
        "reasoning_effort": reasoning_effort.strip(),
        "task_type": task_type.strip(),
        "task_complexity": task_complexity.strip() or "unknown",
        "task_outcome": task_outcome.strip() or "unknown",
        "measured_tokens": {
            "input": measured_input_tokens,
            "output": measured_output_tokens,
            "total": measured_total_tokens,
            "source": measured_source.strip(),
        },
        "estimated_tokens": {
            "total": estimated_total_tokens,
            "basis": estimated_basis.strip(),
        },
        "observed_quota_consumption": observed_quota_consumption.strip(),
        "execution_duration_seconds": execution_duration_seconds,
        "activated_skills": _clean_str_list(activated_skills),
        "rework_and_interventions": rework_and_interventions.strip(),
        "suspected_overhead_sources": _clean_str_list(suspected_overhead_sources),
        "value_vs_cost_assessment": value_vs_cost_assessment.strip(),
    }


def validate_resource_evidence(
    evidence: Dict[str, Any],
    *,
    require_value_assessment: bool = False,
) -> None:
    """Enforce epistemic rules on resource evidence: never invent measured tokens or conflate high usage with failure."""
    if not isinstance(evidence, dict):
        raise ValidationError("'resource_evidence' must be a JSON object when provided.")

    complexity = evidence.get("task_complexity", "unknown")
    if complexity not in TASK_COMPLEXITIES:
        raise ValidationError(
            f"Invalid resource_evidence.task_complexity '{complexity}'. Allowed: {', '.join(TASK_COMPLEXITIES)}"
        )

    outcome = evidence.get("task_outcome", "unknown")
    if outcome not in TASK_OUTCOMES:
        raise ValidationError(
            f"Invalid resource_evidence.task_outcome '{outcome}'. Allowed: {', '.join(TASK_OUTCOMES)}"
        )

    measured = evidence.get("measured_tokens") or {}
    if not isinstance(measured, dict):
        raise ValidationError("resource_evidence.measured_tokens must be an object.")
    has_measured_num = any(
        measured.get(k) is not None for k in ("input", "output", "total")
    )
    for k in ("input", "output", "total"):
        val = measured.get(k)
        if val is not None and (not isinstance(val, int) or isinstance(val, bool) or val < 0):
            raise ValidationError(f"resource_evidence.measured_tokens.{k} must be a non-negative integer.")
    if has_measured_num and not str(measured.get("source", "")).strip():
        raise ValidationError(
            "Epistemic guard: measured token counts require a non-empty 'measured_tokens.source' "
            "(e.g. 'claude /cost output'). Do not invent unattributed measured metrics; use 'estimated_tokens' for estimates."
        )

    estimated = evidence.get("estimated_tokens") or {}
    if not isinstance(estimated, dict):
        raise ValidationError("resource_evidence.estimated_tokens must be an object.")
    est_total = estimated.get("total")
    if est_total is not None:
        if not isinstance(est_total, int) or isinstance(est_total, bool) or est_total < 0:
            raise ValidationError("resource_evidence.estimated_tokens.total must be a non-negative integer.")
        if not str(estimated.get("basis", "")).strip():
            raise ValidationError(
                "Epistemic guard: estimated_tokens.total requires 'estimated_tokens.basis' explaining how it was estimated."
            )

    dur = evidence.get("execution_duration_seconds")
    if dur is not None and (not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur < 0):
        raise ValidationError("resource_evidence.execution_duration_seconds must be a non-negative number.")

    if require_value_assessment:
        if not str(evidence.get("value_vs_cost_assessment", "")).strip():
            raise ValidationError(
                "Value-vs-cost guard: resource_inefficiency incidents require 'resource_evidence.value_vs_cost_assessment' "
                "explaining why consumption was disproportionate to task complexity, output quality, and engineering value."
            )


def new_incident(
    *,
    project_id: str,
    coding_agent: str,
    trigger: str,
    category: str,
    user_reported_symptom: str,
    expected_behavior: str,
    actual_behavior: str,
    classification: str = "unverified_hypothesis",
    severity: str = "medium",
    affected_components: Optional[List[str]] = None,
    evidence_refs: Optional[List[str]] = None,
    existing_relevant_harness: Optional[List[str]] = None,
    hypotheses: Optional[List[str]] = None,
    suspected_harness_gap: str = "unknown",
    root_cause_status: str = "unverified",
    root_cause_statement: str = "",
    root_cause_verification_evidence: Optional[List[str]] = None,
    related_incidents: Optional[List[str]] = None,
    harness_engineering_concepts: Optional[List[str]] = None,
    resource_evidence: Optional[Dict[str, Any]] = None,
    incident_id: Optional[str] = None,
) -> Dict[str, Any]:
    now = utc_now_iso()
    record: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "incident_id": incident_id or generate_id("INC"),
        "timestamp": now,
        "updated_at": now,
        "project_id": project_id.strip(),
        "coding_agent": coding_agent.strip(),
        "trigger": trigger.strip(),
        "category": category.strip(),
        "classification": classification.strip(),
        "severity": severity.strip(),
        "resolution_status": "open",
        "facts": {
            "user_reported_symptom": user_reported_symptom.strip(),
            "expected_behavior": expected_behavior.strip(),
            "actual_behavior": actual_behavior.strip(),
            "affected_components": _clean_str_list(affected_components),
            "evidence_refs": _clean_str_list(evidence_refs),
            "existing_relevant_harness": _clean_str_list(existing_relevant_harness),
        },
        "analysis": {
            "root_cause_status": root_cause_status.strip(),
            "root_cause": {
                "statement": root_cause_statement.strip(),
                "verification_evidence": _clean_str_list(root_cause_verification_evidence),
            },
            "hypotheses": _clean_str_list(hypotheses),
            "suspected_harness_gap": suspected_harness_gap.strip(),
            "harness_engineering_concepts": _clean_str_list(harness_engineering_concepts),
        },
        "links": {
            "related_incidents": _clean_str_list(related_incidents),
            "proposed_improvement_id": None,
        },
        "validation_evidence": [],
        "redactions_applied": [],
    }
    if resource_evidence is not None:
        record["resource_evidence"] = resource_evidence
    validate_incident(record)
    return record


def validate_incident(record: Dict[str, Any]) -> None:
    """Validate incident schema and enforce epistemic separation of facts vs hypotheses."""
    if not isinstance(record, dict):
        raise ValidationError("Incident record must be a JSON object.")

    for req in ("schema_version", "incident_id", "timestamp", "project_id", "coding_agent", "trigger"):
        val = record.get(req)
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(f"Missing or empty required field: '{req}'.")

    if not INCIDENT_ID_RE.match(record["incident_id"]):
        raise ValidationError(f"Invalid incident_id format: '{record['incident_id']}'.")

    if record.get("category") not in INCIDENT_CATEGORIES:
        raise ValidationError(
            f"Invalid category '{record.get('category')}'. Allowed: {', '.join(INCIDENT_CATEGORIES)}"
        )
    if record.get("classification") not in INCIDENT_CLASSIFICATIONS:
        raise ValidationError(
            f"Invalid classification '{record.get('classification')}'. "
            f"Allowed: {', '.join(INCIDENT_CLASSIFICATIONS)}"
        )
    if record.get("severity") not in SEVERITIES:
        raise ValidationError(
            f"Invalid severity '{record.get('severity')}'. Allowed: {', '.join(SEVERITIES)}"
        )
    if record.get("resolution_status") not in INCIDENT_RESOLUTION_STATUSES:
        raise ValidationError(
            f"Invalid resolution_status '{record.get('resolution_status')}'. "
            f"Allowed: {', '.join(INCIDENT_RESOLUTION_STATUSES)}"
        )

    facts = record.get("facts")
    if not isinstance(facts, dict):
        raise ValidationError("Missing 'facts' object.")
    for fact_req in ("user_reported_symptom", "expected_behavior", "actual_behavior"):
        if not isinstance(facts.get(fact_req), str) or not facts[fact_req].strip():
            raise ValidationError(f"Missing or empty observed fact: 'facts.{fact_req}'.")

    analysis = record.get("analysis")
    if not isinstance(analysis, dict):
        raise ValidationError("Missing 'analysis' object.")

    rc_status = analysis.get("root_cause_status")
    if rc_status not in ROOT_CAUSE_STATUSES:
        raise ValidationError(
            f"Invalid analysis.root_cause_status '{rc_status}'. "
            f"Allowed: {', '.join(ROOT_CAUSE_STATUSES)}"
        )

    if analysis.get("suspected_harness_gap") not in SUSPECTED_HARNESS_GAPS:
        raise ValidationError(
            f"Invalid analysis.suspected_harness_gap '{analysis.get('suspected_harness_gap')}'. "
            f"Allowed: {', '.join(SUSPECTED_HARNESS_GAPS)}"
        )

    rc = analysis.get("root_cause")
    if not isinstance(rc, dict):
        raise ValidationError("Missing 'analysis.root_cause' object.")
    statement = str(rc.get("statement", "")).strip()
    ver_ev = _clean_str_list(rc.get("verification_evidence"))

    # Core epistemic guardrail: never allow unverified hypotheses to be recorded as verified root cause.
    if rc_status == "verified":
        if not statement:
            raise ValidationError(
                "root_cause_status is 'verified' but 'analysis.root_cause.statement' is empty."
            )
        if not ver_ev:
            raise ValidationError(
                "Epistemic guard: cannot set root_cause_status='verified' without at least one "
                "concrete item in 'analysis.root_cause.verification_evidence'. "
                "Keep it as 'hypothesis' or 'unverified' until verified."
            )
    else:
        if statement:
            raise ValidationError(
                f"Epistemic guard: 'analysis.root_cause.statement' must remain empty while "
                f"root_cause_status='{rc_status}'. Record suspected explanations in "
                f"'analysis.hypotheses' instead."
            )

    if record.get("category") == "resource_inefficiency":
        res_ev = record.get("resource_evidence")
        if res_ev is None:
            raise ValidationError(
                "Value-vs-cost guard: category='resource_inefficiency' requires a 'resource_evidence' "
                "object with 'value_vs_cost_assessment' so high usage is not misclassified as a failure "
                "without considering task complexity, output quality, and engineering value."
            )
        validate_resource_evidence(res_ev, require_value_assessment=True)
    elif record.get("resource_evidence") is not None:
        validate_resource_evidence(record["resource_evidence"], require_value_assessment=False)


def new_improvement(
    *,
    project_id: str,
    motivating_incidents: List[str],
    outcome_type: str,
    intervention_type: str,
    original_problem: str,
    baseline_evidence: List[str],
    intervention: str,
    expected_outcome: str,
    verification_procedure: str,
    rollback_criteria: str,
    existing_relevant_capabilities: Optional[List[str]] = None,
    simpler_alternatives: Optional[List[str]] = None,
    why_not_do_nothing: str = "",
    estimated_cost: str = "low",
    priority: str = "medium",
    remaining_uncertainty: str = "",
    harness_engineering_concepts: Optional[List[str]] = None,
    improvement_id: Optional[str] = None,
) -> Dict[str, Any]:
    now = utc_now_iso()
    record: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "improvement_id": improvement_id or generate_id("IMP"),
        "created_at": now,
        "updated_at": now,
        "project_id": project_id.strip(),
        "motivating_incidents": _clean_str_list(motivating_incidents),
        "outcome_type": outcome_type.strip(),
        "intervention_type": intervention_type.strip(),
        "status": "proposed",
        "human_decision": {
            "decision": "pending",
            "decided_at": None,
            "rationale": "",
        },
        "problem": {
            "original_problem": original_problem.strip(),
            "baseline_evidence": _clean_str_list(baseline_evidence),
            "existing_relevant_capabilities": _clean_str_list(existing_relevant_capabilities),
            "simpler_alternatives": _clean_str_list(simpler_alternatives),
            "why_not_do_nothing": why_not_do_nothing.strip(),
        },
        "proposal": {
            "intervention": intervention.strip(),
            "expected_outcome": expected_outcome.strip(),
            "estimated_cost": estimated_cost.strip(),
            "priority": priority.strip(),
            "verification_procedure": verification_procedure.strip(),
            "rollback_criteria": rollback_criteria.strip(),
            "remaining_uncertainty": remaining_uncertainty.strip(),
        },
        "validation": {
            "regression_verified_at": None,
            "regression_evidence": [],
            "actual_results": "",
            "real_world_observed_at": None,
            "real_world_observations": [],
            "remaining_limitations": "",
        },
        "harness_engineering_concepts": _clean_str_list(harness_engineering_concepts),
        "redactions_applied": [],
    }
    validate_improvement(record)
    return record


def validate_improvement(record: Dict[str, Any]) -> None:
    """Validate improvement schema and enforce approval + verification lifecycle rules."""
    if not isinstance(record, dict):
        raise ValidationError("Improvement record must be a JSON object.")

    for req in ("schema_version", "improvement_id", "created_at", "project_id"):
        val = record.get(req)
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(f"Missing or empty required field: '{req}'.")

    if not IMPROVEMENT_ID_RE.match(record["improvement_id"]):
        raise ValidationError(f"Invalid improvement_id format: '{record['improvement_id']}'.")

    if not _clean_str_list(record.get("motivating_incidents")):
        raise ValidationError("An improvement must reference at least one motivating incident ID.")

    if record.get("outcome_type") not in IMPROVEMENT_OUTCOME_TYPES:
        raise ValidationError(
            f"Invalid outcome_type '{record.get('outcome_type')}'. "
            f"Allowed: {', '.join(IMPROVEMENT_OUTCOME_TYPES)}"
        )
    if record.get("intervention_type") not in IMPROVEMENT_INTERVENTION_TYPES:
        raise ValidationError(
            f"Invalid intervention_type '{record.get('intervention_type')}'. "
            f"Allowed: {', '.join(IMPROVEMENT_INTERVENTION_TYPES)}"
        )
    status = record.get("status")
    if status not in IMPROVEMENT_STATUSES:
        raise ValidationError(
            f"Invalid status '{status}'. Allowed: {', '.join(IMPROVEMENT_STATUSES)}"
        )

    hd = record.get("human_decision")
    if not isinstance(hd, dict) or hd.get("decision") not in HUMAN_DECISIONS:
        raise ValidationError("Invalid or missing 'human_decision.decision'.")

    prob = record.get("problem")
    if not isinstance(prob, dict) or not str(prob.get("original_problem", "")).strip():
        raise ValidationError("Missing 'problem.original_problem'.")
    if not _clean_str_list(prob.get("baseline_evidence")):
        raise ValidationError("Missing 'problem.baseline_evidence' (at least one item required).")

    prop = record.get("proposal")
    if not isinstance(prop, dict):
        raise ValidationError("Missing 'proposal' object.")
    for f in ("intervention", "expected_outcome", "verification_procedure", "rollback_criteria"):
        if not str(prop.get(f, "")).strip():
            raise ValidationError(f"Missing required field: 'proposal.{f}'.")
    if prop.get("estimated_cost") not in COST_LEVELS:
        raise ValidationError(f"Invalid proposal.estimated_cost '{prop.get('estimated_cost')}'.")
    if prop.get("priority") not in PRIORITY_LEVELS:
        raise ValidationError(f"Invalid proposal.priority '{prop.get('priority')}'.")

    val = record.get("validation")
    if not isinstance(val, dict):
        raise ValidationError("Missing 'validation' object.")

    # Lifecycle guardrails: no blind self-modification, and separate regression vs real-world proof.
    if status in ("implemented", "regression_verified", "observed_effective"):
        if hd.get("decision") != "approved":
            raise ValidationError(
                f"Approval guard: cannot move improvement to '{status}' without "
                f"human_decision.decision='approved' (current: '{hd.get('decision')}')."
            )

    if status in ("regression_verified", "observed_effective"):
        if not _clean_str_list(val.get("regression_evidence")) or not str(val.get("actual_results", "")).strip():
            raise ValidationError(
                f"Validation guard: status '{status}' requires non-empty "
                f"'validation.regression_evidence' and 'validation.actual_results'."
            )

    if status == "observed_effective":
        if not _clean_str_list(val.get("real_world_observations")):
            raise ValidationError(
                "Validation guard: passing a regression test alone does not prove real-world "
                "effectiveness. Status 'observed_effective' requires at least one entry in "
                "'validation.real_world_observations'."
            )

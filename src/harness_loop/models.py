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
    "none",
    "other",
)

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

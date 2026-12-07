"""Data models, enums, and deterministic epistemic/lifecycle validators."""

from __future__ import annotations

from datetime import datetime, timezone
import re
import secrets
from typing import Any, Dict, List, Optional

from . import SCHEMA_VERSION, __version__
from .taxonomy import (
    ALTERNATIVE_EXPLANATION_DOMAINS,
    DEGRADATION_CANDIDATE_INTERVENTIONS,
    DEGRADATION_SIGNALS,
    EPISTEMIC_PLACEHOLDERS,
    NON_MODEL_EXPLANATION_DOMAINS,
    SESSION_STAGES,
    TAXONOMY_CONFIDENCE_LEVELS,
    TAXONOMY_VERSION,
    is_valid_concern_id,
    is_valid_custom_slug,
    is_valid_failure_mode_id,
)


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
    "agent_degradation",
    "unclassified",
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
    "unclassified",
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
    "compaction_or_context_rot",
    "tool_or_env_contract_gap",
    "evaluation_integrity_gap",
    "coordination_gap",
    "security_or_permission_gap",
    "stale_or_poisoned_memory",
    "unclassified",
    "unknown",
)

ROOT_CAUSE_STATUSES = (
    "unverified",
    "hypothesis",
    "verified",
    "inconclusive",
)

SEVERITIES = ("low", "medium", "high", "critical")

INCIDENT_INVOCATION_SOURCES = ("auto", "manual", "unknown")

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
    "replace_capability",
    "consolidate_or_simplify",
    "remove_ineffective_capability",
    "experiment_first",
    "gather_more_evidence",
    "defer",
    "reject",
)

IMPROVEMENT_INTERVENTION_TYPES = (
    "clarify_requirements",
    "improve_documentation",
    "knowledge_or_decision_record",
    "stale_knowledge_cleanup",
    "regression_test",
    "project_cli_tool",
    "runtime_diagnostic_or_inspection_tool",
    "improve_error_messages",
    "executable_architecture_constraint",
    "provider_hook_or_scoped_rule",
    "software_architecture_improvement",
    "improve_existing_skill",
    "consolidate_or_simplify_capabilities",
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
    "context_refresh_workflow",
    "fresh_session_protocol",
    "strategy_change_guardrail",
    "independent_verification_gate",
    "model_escalation_guidance",
    "model_or_effort_guidance",
    "targeted_investigation",
    "none",
    "other",
)

DIAGNOSIS_CONFIDENCE_LEVELS = ("low", "medium", "high", "unknown")

TIME_HORIZONS = (
    "immediate_remediation",
    "preventive_improvement",
    "long_term_capability",
    "investigation_or_noop",
    "unknown",
)

PROVIDER_SCOPES = ("portable", "provider_specific", "unknown")


def is_valid_intervention_type(value: str) -> bool:
    """Return True for a predefined intervention_type or extensible `custom:<slug>`."""
    if not isinstance(value, str):
        return False
    val = value.strip()
    return val in IMPROVEMENT_INTERVENTION_TYPES or is_valid_custom_slug(val)

TASK_OUTCOMES = (
    "completed_cleanly",
    "completed_with_rework",
    "interrupted_by_resource_limit",
    "abandoned",
    "failed",
    "unknown",
)

TASK_COMPLEXITIES = ("low", "medium", "high", "unknown")

TASK_CATEGORIES = (
    "feature",
    "bugfix",
    "refactor",
    "test",
    "docs",
    "ops",
    "investigation",
    "harness",
    "other",
    "unknown",
)

TASK_SAMPLING_MODES = ("routine", "sampled", "incident_linked", "unknown")

OBSERVER_FEEDBACK_TYPES = ("missed_incident", "false_positive", "session_spot_check")

IMPROVEMENT_STATUSES = (
    "proposed",
    "approved",
    "implemented",
    "regression_verified",
    "observed_effective",
    "partially_effective",
    "ineffective",
    "harmful",
    "adapted",
    "removed",
    "deferred",
    "rejected",
    "rolled_back",
)

EFFECTIVENESS_VERDICTS = (
    "pending",
    "effective",
    "partially_effective",
    "ineffective",
    "harmful",
    "continue_observing",
    "insufficient_evidence",
    "adapted",
    "removed",
    "rolled_back",
)

COST_IMPACTS = ("decreased", "neutral", "increased", "unknown")

HUMAN_DECISIONS = ("pending", "approved", "deferred", "rejected")

COST_LEVELS = ("low", "medium", "high")
PRIORITY_LEVELS = ("low", "medium", "high")

INCIDENT_ID_RE = re.compile(r"^INC-\d{8}-[a-f0-9]{4,}$")
IMPROVEMENT_ID_RE = re.compile(r"^IMP-\d{8}-[a-f0-9]{4,}$")
TASK_ID_RE = re.compile(r"^TSK-\d{8}-[a-f0-9]{4,}$")
FEEDBACK_ID_RE = re.compile(r"^OBS-\d{8}-[a-f0-9]{4,}$")
USAGE_ID_RE = re.compile(r"^USG-[a-z0-9-]+-[a-f0-9]{8,}$")


def append_status_history(
    record: Dict[str, Any],
    status: str,
    *,
    note: str = "",
    timestamp: Optional[str] = None,
) -> None:
    """Append an immutable lifecycle transition entry without duplicating identical consecutive transitions."""
    ts = (timestamp or utc_now_iso()).strip()
    history = record.setdefault("status_history", [])
    if not isinstance(history, list):
        history = []
        record["status_history"] = history
    entry: Dict[str, Any] = {"timestamp": ts, "status": status}
    if note.strip():
        entry["note"] = note.strip()
    history.append(entry)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_id(prefix: str) -> str:
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(4)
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
    measured_cache_read_tokens: Optional[int] = None,
    measured_cache_creation_tokens: Optional[int] = None,
    measured_cost_usd: Optional[float] = None,
    measured_source: str = "",
    estimated_total_tokens: Optional[int] = None,
    estimated_basis: str = "",
    observed_quota_consumption: str = "",
    execution_duration_seconds: Optional[float] = None,
    activated_skills: Optional[List[str]] = None,
    rework_and_interventions: str = "",
    suspected_overhead_sources: Optional[List[str]] = None,
    value_vs_cost_assessment: str = "",
    session_id: str = "",
    tool_usage: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Construct a structured resource_evidence block separating measured, observed, estimated, and hypothesized data."""
    measured_tokens: Dict[str, Any] = {
        "input": measured_input_tokens,
        "output": measured_output_tokens,
        "total": measured_total_tokens,
        "source": measured_source.strip(),
    }
    if measured_cache_read_tokens is not None:
        measured_tokens["cache_read"] = measured_cache_read_tokens
    if measured_cache_creation_tokens is not None:
        measured_tokens["cache_creation"] = measured_cache_creation_tokens
    if measured_cost_usd is not None:
        measured_tokens["cost_usd"] = round(float(measured_cost_usd), 6)

    block: Dict[str, Any] = {
        "model": model.strip(),
        "reasoning_effort": reasoning_effort.strip(),
        "task_type": task_type.strip(),
        "task_complexity": task_complexity.strip() or "unknown",
        "task_outcome": task_outcome.strip() or "unknown",
        "measured_tokens": measured_tokens,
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
    if session_id.strip():
        block["session_id"] = session_id.strip()
    if tool_usage is not None:
        block["tool_usage"] = tool_usage
    return block


def _validate_non_negative_int_map(mapping: Any, field_name: str) -> None:
    if not isinstance(mapping, dict):
        raise ValidationError(f"'{field_name}' must be an object mapping strings to non-negative integers.")
    for k, v in mapping.items():
        if not isinstance(k, str) or not k.strip():
            raise ValidationError(f"'{field_name}' keys must be non-empty strings.")
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            raise ValidationError(f"'{field_name}.{k}' must be a non-negative integer.")


def validate_tool_usage(tool_usage: Dict[str, Any]) -> None:
    """Validate optional structured tool/web-search/MCP usage counters."""
    if not isinstance(tool_usage, dict):
        raise ValidationError("'resource_evidence.tool_usage' must be a JSON object when provided.")
    for fld in (
        "tool_calls_total",
        "tool_calls_failed",
        "web_search_requests",
        "web_fetch_requests",
        "mcp_calls_total",
        "subagent_calls_total",
    ):
        val = tool_usage.get(fld)
        if val is not None and (not isinstance(val, int) or isinstance(val, bool) or val < 0):
            raise ValidationError(f"resource_evidence.tool_usage.{fld} must be a non-negative integer.")
    for map_fld in ("by_category", "by_tool", "by_mcp_server", "by_mcp_tool"):
        if tool_usage.get(map_fld) is not None:
            _validate_non_negative_int_map(tool_usage[map_fld], f"resource_evidence.tool_usage.{map_fld}")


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
        measured.get(k) is not None
        for k in ("input", "output", "total", "cache_read", "cache_creation")
    )
    for k in ("input", "output", "total", "cache_read", "cache_creation"):
        val = measured.get(k)
        if val is not None and (not isinstance(val, int) or isinstance(val, bool) or val < 0):
            raise ValidationError(f"resource_evidence.measured_tokens.{k} must be a non-negative integer.")
    cost_usd = measured.get("cost_usd")
    if cost_usd is not None:
        if not isinstance(cost_usd, (int, float)) or isinstance(cost_usd, bool) or cost_usd < 0:
            raise ValidationError("resource_evidence.measured_tokens.cost_usd must be a non-negative number.")
        has_measured_num = True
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

    if evidence.get("tool_usage") is not None:
        validate_tool_usage(evidence["tool_usage"])

    if require_value_assessment:
        if not str(evidence.get("value_vs_cost_assessment", "")).strip():
            raise ValidationError(
                "Value-vs-cost guard: resource_inefficiency incidents require 'resource_evidence.value_vs_cost_assessment' "
                "explaining why consumption was disproportionate to task complexity, output quality, and engineering value."
            )


def build_taxonomy_tags(
    *,
    concerns: Optional[List[str]] = None,
    failure_modes: Optional[List[str]] = None,
    classification_confidence: Optional[str] = None,
    notes: str = "",
) -> Dict[str, Any]:
    """Construct a multi-label, extensible taxonomy block supporting unclassified/unknown observations."""
    clean_concerns = _clean_str_list(concerns) or ["unclassified"]
    clean_modes = _clean_str_list(failure_modes) or ["unclassified"]

    if classification_confidence is None:
        all_placeholder = all(c in EPISTEMIC_PLACEHOLDERS for c in clean_concerns) and all(
            m in EPISTEMIC_PLACEHOLDERS for m in clean_modes
        )
        conf = "unclassified" if all_placeholder else "tentative"
    else:
        conf = classification_confidence.strip()

    return {
        "taxonomy_version": TAXONOMY_VERSION,
        "concerns": clean_concerns,
        "failure_modes": clean_modes,
        "classification_confidence": conf,
        "notes": notes.strip(),
    }


def validate_taxonomy_tags(taxonomy: Dict[str, Any]) -> None:
    """Validate multi-label concerns and failure modes while allowing unclassified, unknown, and custom:<slug>."""
    if not isinstance(taxonomy, dict):
        raise ValidationError("'taxonomy' must be a JSON object when provided.")

    concerns = taxonomy.get("concerns")
    if not isinstance(concerns, list):
        raise ValidationError("'taxonomy.concerns' must be a list.")
    for cid in concerns:
        if not is_valid_concern_id(cid):
            raise ValidationError(
                f"Invalid taxonomy concern '{cid}'. Use a known concern ID, 'unclassified', 'unknown', "
                f"or extensible 'custom:<slug>' (lowercase alphanumeric/underscore/hyphen)."
            )

    modes = taxonomy.get("failure_modes")
    if not isinstance(modes, list):
        raise ValidationError("'taxonomy.failure_modes' must be a list.")
    for fmid in modes:
        if not is_valid_failure_mode_id(fmid):
            raise ValidationError(
                f"Invalid taxonomy failure_mode '{fmid}'. Use a known failure mode ID, 'unclassified', "
                f"'unknown', or extensible 'custom:<slug>' (lowercase alphanumeric/underscore/hyphen)."
            )

    conf = taxonomy.get("classification_confidence", "unclassified")
    if conf not in TAXONOMY_CONFIDENCE_LEVELS:
        raise ValidationError(
            f"Invalid taxonomy.classification_confidence '{conf}'. "
            f"Allowed: {', '.join(TAXONOMY_CONFIDENCE_LEVELS)}"
        )


def build_degradation_evidence(
    *,
    observed_behaviors: Optional[List[str]] = None,
    observable_details: str = "",
    session_stage: str = "unknown",
    compaction_occurred: Optional[bool] = None,
    alternative_explanations_considered: Optional[List[Dict[str, str]]] = None,
    candidate_interventions: Optional[List[str]] = None,
    auto_execution_enabled: bool = False,
) -> Dict[str, Any]:
    """Construct observable agent-performance-degradation evidence strictly separate from root causes."""
    alts: List[Dict[str, str]] = []
    for item in alternative_explanations_considered or []:
        if isinstance(item, dict):
            dom = str(item.get("domain", "")).strip()
            note = str(item.get("note", "")).strip()
            if dom:
                alts.append({"domain": dom, "note": note})

    return {
        "observed_behaviors": _clean_str_list(observed_behaviors),
        "observable_details": observable_details.strip(),
        "session_stage": session_stage.strip() or "unknown",
        "compaction_occurred": compaction_occurred,
        "alternative_explanations_considered": alts,
        "candidate_interventions": _clean_str_list(candidate_interventions),
        "auto_execution_enabled": auto_execution_enabled,
    }


def validate_degradation_evidence(
    evidence: Dict[str, Any],
    *,
    require_observed_behaviors: bool = True,
) -> None:
    """Validate observable degradation evidence, anti-speculation rules, and MVP no-auto-execution guard."""
    if not isinstance(evidence, dict):
        raise ValidationError("'degradation_evidence' must be a JSON object when provided.")

    if evidence.get("auto_execution_enabled") is True:
        raise ValidationError(
            "MVP guardrail: degradation candidate interventions must NOT be automatically executed "
            "('degradation_evidence.auto_execution_enabled' must be false)."
        )

    behaviors = evidence.get("observed_behaviors")
    if not isinstance(behaviors, list):
        raise ValidationError("'degradation_evidence.observed_behaviors' must be a list.")
    clean_behaviors = _clean_str_list(behaviors)
    if require_observed_behaviors and not clean_behaviors:
        raise ValidationError(
            "Epistemic guard: degradation_evidence requires at least one concrete observable behavior in "
            "'observed_behaviors'. Distinguish observable behavior from speculative root causes."
        )
    for b in clean_behaviors:
        if b not in DEGRADATION_SIGNALS:
            raise ValidationError(
                f"Invalid degradation_evidence.observed_behaviors entry '{b}'. "
                f"Allowed: {', '.join(DEGRADATION_SIGNALS)}"
            )

    stage = evidence.get("session_stage", "unknown")
    if stage not in SESSION_STAGES:
        raise ValidationError(
            f"Invalid degradation_evidence.session_stage '{stage}'. Allowed: {', '.join(SESSION_STAGES)}"
        )

    compaction = evidence.get("compaction_occurred")
    if compaction is not None and not isinstance(compaction, bool):
        raise ValidationError("'degradation_evidence.compaction_occurred' must be boolean or null.")

    alts = evidence.get("alternative_explanations_considered", [])
    if not isinstance(alts, list):
        raise ValidationError("'degradation_evidence.alternative_explanations_considered' must be a list.")
    for item in alts:
        if not isinstance(item, dict):
            raise ValidationError(
                "Each entry in 'degradation_evidence.alternative_explanations_considered' must be an object "
                "with 'domain' and 'note'."
            )
        dom = str(item.get("domain", "")).strip()
        if dom not in ALTERNATIVE_EXPLANATION_DOMAINS:
            raise ValidationError(
                f"Invalid alternative explanation domain '{dom}'. "
                f"Allowed: {', '.join(ALTERNATIVE_EXPLANATION_DOMAINS)}"
            )
        if not str(item.get("note", "")).strip():
            raise ValidationError(
                f"Alternative explanation domain '{dom}' requires a non-empty 'note' explaining what was checked."
            )

    interventions = evidence.get("candidate_interventions", [])
    if not isinstance(interventions, list):
        raise ValidationError("'degradation_evidence.candidate_interventions' must be a list.")
    for inv in _clean_str_list(interventions):
        if inv not in DEGRADATION_CANDIDATE_INTERVENTIONS:
            raise ValidationError(
                f"Invalid degradation_evidence.candidate_interventions entry '{inv}'. "
                f"Allowed: {', '.join(DEGRADATION_CANDIDATE_INTERVENTIONS)}"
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
    concerns: Optional[List[str]] = None,
    failure_modes: Optional[List[str]] = None,
    taxonomy_confidence: Optional[str] = None,
    taxonomy_notes: str = "",
    degradation_evidence: Optional[Dict[str, Any]] = None,
    invocation_source: str = "manual",
    incident_id: Optional[str] = None,
    task_id: Optional[str] = None,
    hil_version: Optional[str] = None,
    repo_revision: Optional[str] = None,
    harness_revision: Optional[str] = None,
) -> Dict[str, Any]:
    now = utc_now_iso()
    record: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "hil_version": (hil_version or __version__).strip(),
        "repo_revision": repo_revision.strip() if isinstance(repo_revision, str) and repo_revision.strip() else None,
        "harness_revision": harness_revision.strip() if isinstance(harness_revision, str) and harness_revision.strip() else None,
        "incident_id": incident_id or generate_id("INC"),
        "timestamp": now,
        "updated_at": now,
        "project_id": project_id.strip(),
        "coding_agent": coding_agent.strip(),
        "trigger": trigger.strip(),
        "invocation_source": invocation_source.strip() or "unknown",
        "category": category.strip(),
        "classification": classification.strip(),
        "severity": severity.strip(),
        "resolution_status": "open",
        "status_history": [{"timestamp": now, "status": "open"}],
        "taxonomy": build_taxonomy_tags(
            concerns=concerns,
            failure_modes=failure_modes,
            classification_confidence=taxonomy_confidence,
            notes=taxonomy_notes,
        ),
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
            "task_id": task_id.strip() if isinstance(task_id, str) and task_id.strip() else None,
        },
        "validation_evidence": [],
        "redactions_applied": [],
    }
    if resource_evidence is not None:
        record["resource_evidence"] = resource_evidence
    if degradation_evidence is not None:
        record["degradation_evidence"] = degradation_evidence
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
    if "invocation_source" in record and record["invocation_source"] not in INCIDENT_INVOCATION_SOURCES:
        raise ValidationError(
            f"Invalid invocation_source '{record['invocation_source']}'. "
            f"Allowed: {', '.join(INCIDENT_INVOCATION_SOURCES)}"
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

    # Multi-label taxonomy validation (optional on legacy v1.0 records for full backward compatibility).
    taxonomy = record.get("taxonomy")
    if taxonomy is not None:
        validate_taxonomy_tags(taxonomy)

    # Agent performance degradation validation (strictly separates observable behaviors from root causes).
    deg_ev = record.get("degradation_evidence")
    if record.get("category") == "agent_degradation":
        if deg_ev is None:
            raise ValidationError(
                "Degradation evidence guard: category='agent_degradation' requires a 'degradation_evidence' "
                "object with concrete 'observed_behaviors' to separate observed behavior from speculative root causes."
            )
        validate_degradation_evidence(deg_ev, require_observed_behaviors=True)
    elif deg_ev is not None:
        validate_degradation_evidence(deg_ev, require_observed_behaviors=True)

    # Anti-premature-model-blame guardrail: do not verify model degradation from task failure alone.
    failure_modes = (taxonomy or {}).get("failure_modes", []) if isinstance(taxonomy, dict) else []
    claims_model_degradation = (
        record.get("classification") == "model_capability_limitation"
        or "suspected_model_or_config_regression" in failure_modes
        or (
            deg_ev is not None
            and any(p in statement.lower() for p in ("model degraded", "model degradation", "model regression"))
        )
    )
    if rc_status == "verified" and claims_model_degradation:
        alts = (deg_ev or {}).get("alternative_explanations_considered", []) if isinstance(deg_ev, dict) else []
        checked_non_model = {
            str(a.get("domain", "")).strip()
            for a in alts
            if isinstance(a, dict) and str(a.get("domain", "")).strip() in NON_MODEL_EXPLANATION_DOMAINS
        }
        if len(checked_non_model) < 2:
            raise ValidationError(
                "Epistemic guard: do not conclude verified model degradation merely because a task failed. "
                "Before setting root_cause_status='verified' for model degradation/limitation, record at least "
                "two distinct non-model alternative explanations investigated in "
                "'degradation_evidence.alternative_explanations_considered' "
                f"(domains: {', '.join(NON_MODEL_EXPLANATION_DOMAINS)})."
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
    target_concerns: Optional[List[str]] = None,
    target_failure_modes: Optional[List[str]] = None,
    improvement_id: Optional[str] = None,
    success_criteria: str = "",
    prior_experience_refs: Optional[List[str]] = None,
    diagnosis_confidence: Optional[str] = None,
    time_horizon: Optional[str] = None,
    provider_scope: Optional[str] = None,
    applicable_providers: Optional[List[str]] = None,
    provider_compatibility_note: str = "",
    applicability_conditions: Optional[List[str]] = None,
    hil_version: Optional[str] = None,
    repo_revision: Optional[str] = None,
    harness_revision: Optional[str] = None,
) -> Dict[str, Any]:
    now = utc_now_iso()
    problem_block: Dict[str, Any] = {
        "original_problem": original_problem.strip(),
        "baseline_evidence": _clean_str_list(baseline_evidence),
        "existing_relevant_capabilities": _clean_str_list(existing_relevant_capabilities),
        "simpler_alternatives": _clean_str_list(simpler_alternatives),
        "why_not_do_nothing": why_not_do_nothing.strip(),
    }
    clean_prior_refs = _clean_str_list(prior_experience_refs)
    if clean_prior_refs:
        problem_block["prior_experience_refs"] = clean_prior_refs
    if diagnosis_confidence is not None:
        problem_block["diagnosis_confidence"] = diagnosis_confidence.strip()

    proposal_block: Dict[str, Any] = {
        "intervention": intervention.strip(),
        "expected_outcome": expected_outcome.strip(),
        "success_criteria": success_criteria.strip(),
        "estimated_cost": estimated_cost.strip(),
        "priority": priority.strip(),
        "verification_procedure": verification_procedure.strip(),
        "rollback_criteria": rollback_criteria.strip(),
        "remaining_uncertainty": remaining_uncertainty.strip(),
    }
    if time_horizon is not None:
        proposal_block["time_horizon"] = time_horizon.strip()
    clean_applicability = _clean_str_list(applicability_conditions)
    if clean_applicability:
        proposal_block["applicability_conditions"] = clean_applicability
    if provider_scope is not None or applicable_providers or provider_compatibility_note.strip():
        proposal_block["provider_compatibility"] = {
            "scope": (provider_scope or "unknown").strip(),
            "applicable_providers": _clean_str_list(applicable_providers),
            "note": provider_compatibility_note.strip(),
        }

    record: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "hil_version": (hil_version or __version__).strip(),
        "repo_revision": repo_revision.strip() if isinstance(repo_revision, str) and repo_revision.strip() else None,
        "harness_revision": harness_revision.strip() if isinstance(harness_revision, str) and harness_revision.strip() else None,
        "improvement_id": improvement_id or generate_id("IMP"),
        "created_at": now,
        "updated_at": now,
        "implemented_at": None,
        "rolled_back_at": None,
        "removed_at": None,
        "project_id": project_id.strip(),
        "motivating_incidents": _clean_str_list(motivating_incidents),
        "outcome_type": outcome_type.strip(),
        "intervention_type": intervention_type.strip(),
        "status": "proposed",
        "status_history": [{"timestamp": now, "status": "proposed"}],
        "human_decision": {
            "decision": "pending",
            "decided_at": None,
            "rationale": "",
        },
        "problem": problem_block,
        "proposal": proposal_block,
        "validation": {
            "regression_verified_at": None,
            "regression_evidence": [],
            "actual_results": "",
            "real_world_observed_at": None,
            "real_world_observations": [],
            "effectiveness_verdict": "pending",
            "observed_cost_impact": "unknown",
            "cost_impact_note": "",
            "remaining_limitations": "",
        },
        "harness_engineering_concepts": _clean_str_list(harness_engineering_concepts),
        "redactions_applied": [],
    }
    if target_concerns is not None or target_failure_modes is not None:
        record["taxonomy"] = build_taxonomy_tags(
            concerns=target_concerns,
            failure_modes=target_failure_modes,
        )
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
    if not is_valid_intervention_type(record.get("intervention_type", "")):
        raise ValidationError(
            f"Invalid intervention_type '{record.get('intervention_type')}'. "
            f"Use a predefined type or extensible 'custom:<slug>'."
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
    if "diagnosis_confidence" in prob and prob["diagnosis_confidence"] not in DIAGNOSIS_CONFIDENCE_LEVELS:
        raise ValidationError(
            f"Invalid problem.diagnosis_confidence '{prob['diagnosis_confidence']}'. "
            f"Allowed: {', '.join(DIAGNOSIS_CONFIDENCE_LEVELS)}"
        )
    if "prior_experience_refs" in prob and not isinstance(prob["prior_experience_refs"], list):
        raise ValidationError("'problem.prior_experience_refs' must be a list when provided.")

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
    if "time_horizon" in prop and prop["time_horizon"] not in TIME_HORIZONS:
        raise ValidationError(
            f"Invalid proposal.time_horizon '{prop['time_horizon']}'. Allowed: {', '.join(TIME_HORIZONS)}"
        )
    if "applicability_conditions" in prop and not isinstance(prop["applicability_conditions"], list):
        raise ValidationError("'proposal.applicability_conditions' must be a list when provided.")
    if "provider_compatibility" in prop:
        pc = prop["provider_compatibility"]
        if not isinstance(pc, dict):
            raise ValidationError("'proposal.provider_compatibility' must be a JSON object when provided.")
        if pc.get("scope", "unknown") not in PROVIDER_SCOPES:
            raise ValidationError(
                f"Invalid proposal.provider_compatibility.scope '{pc.get('scope')}'. "
                f"Allowed: {', '.join(PROVIDER_SCOPES)}"
            )

    val = record.get("validation")
    if not isinstance(val, dict):
        raise ValidationError("Missing 'validation' object.")

    # Lifecycle guardrails: no blind self-modification, and separate regression vs real-world proof.
    if status in (
        "implemented",
        "regression_verified",
        "observed_effective",
        "partially_effective",
        "ineffective",
        "harmful",
        "adapted",
        "removed",
    ):
        if hd.get("decision") != "approved":
            raise ValidationError(
                f"Approval guard: cannot move improvement to '{status}' without "
                f"human_decision.decision='approved' (current: '{hd.get('decision')}')."
            )

    if status in ("regression_verified", "observed_effective", "partially_effective"):
        if not _clean_str_list(val.get("regression_evidence")) or not str(val.get("actual_results", "")).strip():
            raise ValidationError(
                f"Validation guard: status '{status}' requires non-empty "
                f"'validation.regression_evidence' and 'validation.actual_results'."
            )

    if status in ("observed_effective", "partially_effective"):
        if not _clean_str_list(val.get("real_world_observations")):
            raise ValidationError(
                f"Validation guard: passing a regression test alone does not prove real-world "
                f"effectiveness. Status '{status}' requires at least one entry in "
                f"'validation.real_world_observations'."
            )

    verdict = val.get("effectiveness_verdict")
    if verdict is not None and verdict not in EFFECTIVENESS_VERDICTS:
        raise ValidationError(
            f"Invalid validation.effectiveness_verdict '{verdict}'. Allowed: {', '.join(EFFECTIVENESS_VERDICTS)}"
        )

    cost_impact = val.get("observed_cost_impact")
    if cost_impact is not None and cost_impact not in COST_IMPACTS:
        raise ValidationError(
            f"Invalid validation.observed_cost_impact '{cost_impact}'. Allowed: {', '.join(COST_IMPACTS)}"
        )

    if record.get("taxonomy") is not None:
        validate_taxonomy_tags(record["taxonomy"])


def new_task(
    *,
    project_id: str,
    summary: str,
    outcome: str = "unknown",
    coding_agent: str = "unknown",
    task_category: str = "unknown",
    task_complexity: str = "unknown",
    model: str = "",
    reasoning_effort: str = "",
    first_pass_success: Optional[bool] = None,
    human_corrections: Optional[int] = None,
    related_incidents: Optional[List[str]] = None,
    verification_evidence: Optional[List[str]] = None,
    resource_evidence: Optional[Dict[str, Any]] = None,
    sampling_mode: str = "routine",
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    hil_version: Optional[str] = None,
    repo_revision: Optional[str] = None,
    harness_revision: Optional[str] = None,
    task_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Construct a lightweight task outcome record (denominator for rate metrics)."""
    now = utc_now_iso()
    record: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "hil_version": (hil_version or __version__).strip(),
        "repo_revision": repo_revision.strip() if isinstance(repo_revision, str) and repo_revision.strip() else None,
        "harness_revision": harness_revision.strip() if isinstance(harness_revision, str) and harness_revision.strip() else None,
        "task_id": task_id or generate_id("TSK"),
        "timestamp": (completed_at or now).strip(),
        "started_at": started_at.strip() if isinstance(started_at, str) and started_at.strip() else None,
        "completed_at": completed_at.strip() if isinstance(completed_at, str) and completed_at.strip() else (
            now if outcome != "unknown" else None
        ),
        "project_id": project_id.strip(),
        "summary": summary.strip(),
        "task_category": task_category.strip() or "unknown",
        "task_complexity": task_complexity.strip() or "unknown",
        "coding_agent": coding_agent.strip() or "unknown",
        "model": model.strip(),
        "reasoning_effort": reasoning_effort.strip(),
        "outcome": outcome.strip() or "unknown",
        "first_pass_success": first_pass_success,
        "human_corrections": human_corrections,
        "related_incidents": _clean_str_list(related_incidents),
        "verification_evidence": _clean_str_list(verification_evidence),
        "sampling_mode": sampling_mode.strip() or "unknown",
        "redactions_applied": [],
    }
    if resource_evidence is not None:
        record["resource_evidence"] = resource_evidence
    validate_task(record)
    return record


def validate_task(record: Dict[str, Any]) -> None:
    """Validate lightweight task outcome records without fabricating missing information."""
    if not isinstance(record, dict):
        raise ValidationError("Task record must be a JSON object.")

    for req in ("schema_version", "task_id", "timestamp", "project_id", "summary"):
        val = record.get(req)
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(f"Missing or empty required field: '{req}'.")

    if not TASK_ID_RE.match(record["task_id"]):
        raise ValidationError(f"Invalid task_id format: '{record['task_id']}'.")

    if record.get("task_category", "unknown") not in TASK_CATEGORIES:
        raise ValidationError(
            f"Invalid task_category '{record.get('task_category')}'. Allowed: {', '.join(TASK_CATEGORIES)}"
        )
    if record.get("task_complexity", "unknown") not in TASK_COMPLEXITIES:
        raise ValidationError(
            f"Invalid task_complexity '{record.get('task_complexity')}'. Allowed: {', '.join(TASK_COMPLEXITIES)}"
        )
    outcome = record.get("outcome", "unknown")
    if outcome not in TASK_OUTCOMES:
        raise ValidationError(
            f"Invalid outcome '{outcome}'. Allowed: {', '.join(TASK_OUTCOMES)}"
        )
    if record.get("sampling_mode", "unknown") not in TASK_SAMPLING_MODES:
        raise ValidationError(
            f"Invalid sampling_mode '{record.get('sampling_mode')}'. Allowed: {', '.join(TASK_SAMPLING_MODES)}"
        )

    fp = record.get("first_pass_success")
    if fp is not None and not isinstance(fp, bool):
        raise ValidationError("'first_pass_success' must be boolean or null.")
    if fp is True and outcome in ("completed_with_rework", "failed", "abandoned", "interrupted_by_resource_limit"):
        raise ValidationError(
            f"Epistemic guard: task with outcome='{outcome}' cannot have first_pass_success=true."
        )

    hc = record.get("human_corrections")
    if hc is not None and (not isinstance(hc, int) or isinstance(hc, bool) or hc < 0):
        raise ValidationError("'human_corrections' must be a non-negative integer or null.")

    if record.get("resource_evidence") is not None:
        validate_resource_evidence(record["resource_evidence"], require_value_assessment=False)


def new_observer_feedback(
    *,
    project_id: str,
    feedback_type: str,
    summary: str,
    coding_agent: str = "unknown",
    observe_mode: str = "unknown",
    related_incident_id: Optional[str] = None,
    related_task_id: Optional[str] = None,
    caught_count: Optional[int] = None,
    missed_count: Optional[int] = None,
    noisy_count: Optional[int] = None,
    hil_version: Optional[str] = None,
    feedback_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Construct an independent observer quality signal (missed incident, false positive, or spot check)."""
    now = utc_now_iso()
    if feedback_type == "missed_incident" and missed_count is None:
        missed_count = 1
    if feedback_type == "false_positive" and noisy_count is None:
        noisy_count = 1
    record: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "hil_version": (hil_version or __version__).strip(),
        "feedback_id": feedback_id or generate_id("OBS"),
        "timestamp": now,
        "project_id": project_id.strip(),
        "feedback_type": feedback_type.strip(),
        "coding_agent": coding_agent.strip() or "unknown",
        "observe_mode": observe_mode.strip() or "unknown",
        "summary": summary.strip(),
        "related_incident_id": related_incident_id.strip() if isinstance(related_incident_id, str) and related_incident_id.strip() else None,
        "related_task_id": related_task_id.strip() if isinstance(related_task_id, str) and related_task_id.strip() else None,
        "caught_count": caught_count,
        "missed_count": missed_count,
        "noisy_count": noisy_count,
        "redactions_applied": [],
    }
    validate_observer_feedback(record)
    return record


def validate_observer_feedback(record: Dict[str, Any]) -> None:
    """Validate observer feedback records used to detect selection bias and observer degradation."""
    if not isinstance(record, dict):
        raise ValidationError("Observer feedback record must be a JSON object.")

    for req in ("schema_version", "feedback_id", "timestamp", "project_id", "summary"):
        val = record.get(req)
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(f"Missing or empty required field: '{req}'.")

    if not FEEDBACK_ID_RE.match(record["feedback_id"]):
        raise ValidationError(f"Invalid feedback_id format: '{record['feedback_id']}'.")

    ftype = record.get("feedback_type")
    if ftype not in OBSERVER_FEEDBACK_TYPES:
        raise ValidationError(
            f"Invalid feedback_type '{ftype}'. Allowed: {', '.join(OBSERVER_FEEDBACK_TYPES)}"
        )

    for fld in ("caught_count", "missed_count", "noisy_count"):
        val = record.get(fld)
        if val is not None and (not isinstance(val, int) or isinstance(val, bool) or val < 0):
            raise ValidationError(f"'{fld}' must be a non-negative integer or null.")

    if ftype == "session_spot_check":
        if all(record.get(fld) is None for fld in ("caught_count", "missed_count", "noisy_count")):
            raise ValidationError(
                "session_spot_check requires at least one of caught_count, missed_count, or noisy_count."
            )


def validate_usage_snapshot(record: Dict[str, Any]) -> None:
    """Validate a compact, privacy-safe AI session usage snapshot (metadata & counters only)."""
    if not isinstance(record, dict):
        raise ValidationError("Usage snapshot record must be a JSON object.")

    for req in ("schema_version", "usage_id", "session_id", "coding_agent", "project_id"):
        val = record.get(req)
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(f"Missing or empty required usage snapshot field: '{req}'.")

    if not USAGE_ID_RE.match(record["usage_id"]):
        raise ValidationError(f"Invalid usage_id format: '{record['usage_id']}'.")

    # Privacy guard: snapshots must never persist raw conversation transcripts or prompt text.
    forbidden_raw_fields = ("messages", "prompts", "transcript", "raw_content", "thinking")
    for bad in forbidden_raw_fields:
        if bad in record:
            raise ValidationError(
                f"Privacy guard: usage snapshots must store counters/metadata only (forbidden key '{bad}')."
            )

    tokens = record.get("tokens")
    if not isinstance(tokens, dict):
        raise ValidationError("Usage snapshot missing 'tokens' object.")
    has_tok = False
    for k in ("input", "output", "cache_read", "cache_creation", "thinking", "total"):
        val = tokens.get(k)
        if val is not None:
            if not isinstance(val, int) or isinstance(val, bool) or val < 0:
                raise ValidationError(f"usage.tokens.{k} must be a non-negative integer or null.")
            has_tok = True
    if has_tok and not str(tokens.get("source", "")).strip():
        raise ValidationError("Epistemic guard: usage snapshot tokens require a non-empty 'tokens.source'.")

    cost = record.get("cost_usd")
    if cost is not None and (not isinstance(cost, (int, float)) or isinstance(cost, bool) or cost < 0):
        raise ValidationError("usage.cost_usd must be a non-negative number or null.")

    for fld in (
        "turns",
        "user_turns",
        "tool_calls_total",
        "tool_calls_failed",
        "api_errors_count",
        "web_search_requests",
        "web_fetch_requests",
        "subagent_sessions_count",
    ):
        val = record.get(fld)
        if val is not None and (not isinstance(val, int) or isinstance(val, bool) or val < 0):
            raise ValidationError(f"usage.{fld} must be a non-negative integer.")

    for map_fld in (
        "models",
        "by_category",
        "by_tool",
        "by_mcp_server",
        "by_mcp_tool",
        "failed_by_tool",
        "failed_by_mcp_server",
    ):
        if record.get(map_fld) is not None:
            _validate_non_negative_int_map(record[map_fld], f"usage.{map_fld}")

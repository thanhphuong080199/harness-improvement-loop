"""Export boundary for future Harness Lab compatibility (no direct Harness Lab coupling)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from . import SCHEMA_VERSION
from .audit import _count_post_fix_recurrences_for_imp
from .models import ValidationError, generate_id, utc_now_iso
from .redact import redact_object
from .store import ProjectStore

_ABS_PATH_RE = re.compile(
    r"/(?:Users|home|var|tmp|opt|etc|Volumes|private|Library|Applications)/[^\s\"',;)]+"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def _project_id_pattern(project_id: str) -> Optional[re.Pattern]:
    if not project_id or len(project_id) < 3:
        return None
    parts = [re.escape(part) for part in re.split(r"[-_]+", project_id) if part]
    if not parts:
        return None
    return re.compile(r"[-_]".join(parts), flags=re.IGNORECASE)


def _sanitize_paths(obj: Any, project_id: str) -> Any:
    proj_re = _project_id_pattern(project_id)

    def _walk(val: Any) -> Any:
        if isinstance(val, str):
            s = _ABS_PATH_RE.sub("<REDACTED_PATH>", val)
            s = _EMAIL_RE.sub("<REDACTED_EMAIL>", s)
            if proj_re is not None:
                s = proj_re.sub("<PROJECT>", s)
            return s
        if isinstance(val, dict):
            return {k: _walk(v) for k, v in val.items()}
        if isinstance(val, list):
            return [_walk(i) for i in val]
        return val

    return _walk(obj)


def determine_validation_scope(
    improvement: Dict[str, Any],
    *,
    post_fix_recurrence_count: int = 0,
) -> str:
    """Deterministically classify validation level without overclaiming."""
    status = improvement.get("status")
    val = improvement.get("validation", {})
    if post_fix_recurrence_count > 0:
        return "regressed_observation"
    if status == "observed_effective" and val.get("real_world_observations"):
        return "locally_validated"
    if status == "regression_verified" and val.get("regression_evidence"):
        return "regression_checked"
    return "unvalidated_observation"


def determine_confidence(validation_scope: str, incident_count: int) -> str:
    if validation_scope == "locally_validated" and incident_count >= 2:
        return "high"
    if validation_scope == "locally_validated":
        return "medium"
    if validation_scope == "regression_checked":
        return "low_to_medium"
    return "low"


def build_engineering_lesson(
    store: ProjectStore,
    improvement_id: str,
    *,
    applicability_conditions: Optional[List[str]] = None,
    project_context_summary: str = "",
    sanitize: bool = True,
) -> Dict[str, Any]:
    """Generate a Harness Lab-compatible engineering lesson record from a tracked improvement."""
    imp = store.get_improvement(improvement_id)
    incidents: List[Dict[str, Any]] = []
    for inc_id in imp.get("motivating_incidents", []):
        incidents.append(store.get_incident(inc_id))

    if not incidents:
        raise ValidationError(f"Improvement {improvement_id} has no resolvable motivating incidents.")

    all_incidents = store.list_incidents()
    active_incidents = [
        i for i in all_incidents if i.get("resolution_status") not in ("duplicate", "dismissed")
    ]
    incidents_by_id = {i["incident_id"]: i for i in all_incidents if i.get("incident_id")}
    post_fix_recurrence_count = _count_post_fix_recurrences_for_imp(imp, active_incidents, incidents_by_id)

    validation_scope = determine_validation_scope(
        imp,
        post_fix_recurrence_count=post_fix_recurrence_count,
    )
    confidence = determine_confidence(validation_scope, len(incidents))

    # Gather original hypotheses, concepts, and taxonomy concerns/failure modes
    hypotheses: List[str] = []
    concepts: List[str] = list(imp.get("harness_engineering_concepts", []))
    concerns: List[str] = []
    failure_modes: List[str] = []
    imp_tax = imp.get("taxonomy") if isinstance(imp.get("taxonomy"), dict) else {}
    for cid in imp_tax.get("concerns", []):
        if cid not in concerns:
            concerns.append(cid)
    for fmid in imp_tax.get("failure_modes", []):
        if fmid not in failure_modes:
            failure_modes.append(fmid)
    for inc in incidents:
        for h in inc.get("analysis", {}).get("hypotheses", []):
            if h not in hypotheses:
                hypotheses.append(h)
        for c in inc.get("analysis", {}).get("harness_engineering_concepts", []):
            if c not in concepts:
                concepts.append(c)
        inc_tax = inc.get("taxonomy") if isinstance(inc.get("taxonomy"), dict) else {}
        for cid in inc_tax.get("concerns", []):
            if cid not in concerns:
                concerns.append(cid)
        for fmid in inc_tax.get("failure_modes", []):
            if fmid not in failure_modes:
                failure_modes.append(fmid)

    val = imp.get("validation", {})
    verification_evidence: List[str] = []
    verification_evidence.extend(val.get("regression_evidence", []))
    verification_evidence.extend(val.get("real_world_observations", []))

    actual_outcome_parts: List[str] = []
    if val.get("actual_results"):
        actual_outcome_parts.append(f"Regression check: {val['actual_results']}")
    if val.get("real_world_observations"):
        actual_outcome_parts.append(
            "Real-world observations: " + "; ".join(val["real_world_observations"])
        )
    if not actual_outcome_parts:
        actual_outcome_parts.append(f"Not yet validated (current improvement status: {imp.get('status')}).")

    limitations = val.get("remaining_limitations") or imp.get("proposal", {}).get(
        "remaining_uncertainty", ""
    )
    if post_fix_recurrence_count > 0:
        caveat = (
            f"Post-implementation recurrence detected ({post_fix_recurrence_count} matching incident(s) "
            f"after implementation); downgraded to project-specific observation."
        )
        limitations = f"{limitations} {caveat}".strip() if limitations else caveat
    elif validation_scope != "locally_validated":
        caveat = (
            "Not yet locally validated across subsequent real-world coding sessions; "
            "treat as a project-specific observation rather than a generalized engineering lesson."
        )
        limitations = f"{limitations} {caveat}".strip() if limitations else caveat

    project_id = imp.get("project_id", store.get_project_id())
    lesson: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "export_target": "harness-lab",
        "lesson_id": generate_id("LES"),
        "exported_at": utc_now_iso(),
        "lesson_scope": (
            "generalizable_candidate"
            if validation_scope == "locally_validated"
            else "project_specific_observation"
        ),
        "validation_scope": validation_scope,
        "competency_inference_disallowed": True,
        "engineering_problem": imp["problem"]["original_problem"],
        "harness_engineering_concepts": concepts,
        "taxonomy": {
            "concerns": concerns or ["unclassified"],
            "failure_modes": failure_modes or ["unclassified"],
        },
        "original_hypothesis": "; ".join(hypotheses) if hypotheses else "Not explicitly recorded.",
        "project_context": project_context_summary.strip()
        or f"Project '{project_id}' ({len(incidents)} motivating incident(s)).",
        "alternatives_considered": imp["problem"].get("simpler_alternatives", []),
        "intervention": {
            "outcome_type": imp["outcome_type"],
            "intervention_type": imp["intervention_type"],
            "description": imp["proposal"]["intervention"],
            "rollback_criteria": imp["proposal"]["rollback_criteria"],
        },
        "verification_evidence": verification_evidence,
        "actual_outcome": " ".join(actual_outcome_parts),
        "applicability_conditions": applicability_conditions
        or ["Applicable when similar coding-agent workflow and verification gap exist."],
        "limitations": limitations,
        "confidence": confidence,
        "provenance": {
            "source_project_id": "<REDACTED_PROJECT>" if sanitize else project_id,
            "source_incident_ids": list(imp["motivating_incidents"]),
            "source_improvement_id": imp["improvement_id"],
            "sanitized": sanitize,
        },
        "redactions_applied": [],
    }

    if sanitize:
        lesson = _sanitize_paths(lesson, project_id)
        lesson, redaction_notes = redact_object(lesson)
        lesson["redactions_applied"] = redaction_notes
    else:
        lesson, redaction_notes = redact_object(lesson)
        lesson["redactions_applied"] = redaction_notes

    return lesson

"""Deterministic Period-Based Product Impact, Baseline Comparison, Case Study & Sanitized Export (0 LLM calls)."""

from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .export import _sanitize_paths
from .metrics import (
    METRIC_DEFINITION_VERSION,
    _has_reached_status,
    _improvement_cutoff_timestamp,
    _in_period,
    _incident_signals,
    _safe_rate,
    build_metrics_report,
    classify_enforcement_kind,
    compute_task_outcomes_summary,
    normalize_period_bounds,
)
from .models import ValidationError
from .redact import redact_object
from .store import ProjectStore, resolve_project_root
from .taxonomy import EPISTEMIC_PLACEHOLDERS

_TRANSITION_MILESTONES = (
    "approved",
    "implemented",
    "regression_verified",
    "observed_effective",
    "partially_effective",
    "ineffective",
    "harmful",
    "adapted",
    "removed",
    "rolled_back",
)


def resolve_unique_stores(repo_paths: List[Path]) -> List[ProjectStore]:
    """Resolve user-authorized repo paths to unique canonical ProjectStores (deduplicating Git worktrees)."""
    seen: Set[Path] = set()
    stores: List[ProjectStore] = []
    for raw in repo_paths:
        canonical = resolve_project_root(str(raw)).resolve()
        if canonical not in seen:
            seen.add(canonical)
            stores.append(ProjectStore(canonical))
    return stores


def resolve_days_window(days: Optional[int], since: Optional[str], until: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """Compute ISO-8601 UTC period bounds from optional --days, --since, --until."""
    norm_since, norm_until = normalize_period_bounds(since, until)
    if days is not None:
        if days <= 0:
            raise ValidationError("--days must be a positive integer.")
        now = datetime.now(timezone.utc)
        if norm_until is None:
            norm_until = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        if norm_since is None:
            start_dt = now - timedelta(days=days)
            norm_since = start_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return norm_since, norm_until


def _milestone_timestamp(imp: Dict[str, Any], milestone: str) -> Optional[str]:
    """Return earliest verified timestamp when an improvement reached `milestone` (preserving history)."""
    candidates: List[str] = []

    for entry in imp.get("status_history") or []:
        if isinstance(entry, dict) and entry.get("status") == milestone:
            ts = str(entry.get("timestamp", "")).strip()
            if ts:
                candidates.append(ts)

    val = imp.get("validation") or {}
    hd = imp.get("human_decision") or {}
    if milestone == "approved" and hd.get("decision") == "approved" and hd.get("decided_at"):
        candidates.append(str(hd["decided_at"]).strip())
    elif milestone == "implemented" and imp.get("implemented_at"):
        candidates.append(str(imp["implemented_at"]).strip())
    elif milestone == "regression_verified" and val.get("regression_verified_at"):
        candidates.append(str(val["regression_verified_at"]).strip())
    elif milestone == "observed_effective" and imp.get("status") == "observed_effective" and val.get("real_world_observed_at"):
        candidates.append(str(val["real_world_observed_at"]).strip())
    elif milestone == "rolled_back" and imp.get("rolled_back_at"):
        candidates.append(str(imp["rolled_back_at"]).strip())
    elif milestone == "removed" and imp.get("removed_at"):
        candidates.append(str(imp["removed_at"]).strip())

    # Legacy fallback when only final status + updated_at exist
    if not candidates and imp.get("status") == milestone:
        fallback = imp.get("updated_at") or imp.get("created_at")
        if isinstance(fallback, str) and fallback.strip():
            candidates.append(fallback.strip())

    return min(candidates) if candidates else None


def _collect_repo_records(store: ProjectStore) -> Dict[str, Any]:
    return {
        "store": store,
        "project_id": store.get_project_id(),
        "project_root": str(store.project_root),
        "meta": store.get_project_meta() or {},
        "observe_mode": store.get_observe_mode()["mode"],
        "incidents": store.list_incidents(),
        "improvements": store.list_improvements(),
        "tasks": store.list_tasks(),
        "feedback": store.list_observer_feedback(),
    }


def _collect_distinct_days(timestamps: List[str]) -> List[str]:
    days = {ts[:10] for ts in timestamps if isinstance(ts, str) and len(ts) >= 10}
    return sorted(days)


def _compute_funnel_and_evolution(
    improvements: List[Dict[str, Any]],
    *,
    since: Optional[str],
    until: Optional[str],
) -> Dict[str, Any]:
    """Compute period-created, period-transitioned, and cumulative-as-of-period-end funnel without double counting."""
    created_in_period = [
        imp for imp in improvements if _in_period(imp.get("created_at"), since, until)
    ]
    cumulative_up_to_end = [
        imp for imp in improvements if _in_period(imp.get("created_at"), None, until)
    ]

    transitions_in_period: Dict[str, List[str]] = {m: [] for m in _TRANSITION_MILESTONES}
    cumulative_reached: Dict[str, List[str]] = {m: [] for m in _TRANSITION_MILESTONES}

    for imp in improvements:
        imp_id = imp["improvement_id"]
        for m in _TRANSITION_MILESTONES:
            m_ts = _milestone_timestamp(imp, m)
            if m_ts and _in_period(m_ts, since, until):
                if imp_id not in transitions_in_period[m]:
                    transitions_in_period[m].append(imp_id)
            if m_ts and _in_period(m_ts, None, until):
                if imp_id not in cumulative_reached[m]:
                    cumulative_reached[m].append(imp_id)
            elif m_ts is None and _has_reached_status(imp, m) and _in_period(imp.get("created_at"), None, until):
                if imp_id not in cumulative_reached[m]:
                    cumulative_reached[m].append(imp_id)

    # Evolution breakdown for improvements implemented within or up to period end
    impl_ids_cum = set(cumulative_reached["implemented"])
    impl_imps_cum = [imp for imp in improvements if imp["improvement_id"] in impl_ids_cum]
    by_outcome_type: Counter = Counter()
    by_intervention_type: Counter = Counter()
    by_enforcement: Counter = Counter()
    for imp in impl_imps_cum:
        by_outcome_type[str(imp.get("outcome_type", "unknown"))] += 1
        itype = str(imp.get("intervention_type", "other"))
        by_intervention_type[itype] += 1
        by_enforcement[classify_enforcement_kind(itype)] += 1

    # Current retained vs ineffective/removed/rolled_back among cumulative implemented
    retained_ids: List[str] = []
    ineffective_or_removed_ids: List[str] = []
    unverified_real_world_ids: List[str] = []
    for imp in impl_imps_cum:
        st = imp.get("status")
        iid = imp["improvement_id"]
        if st in ("rolled_back", "removed", "ineffective", "harmful"):
            ineffective_or_removed_ids.append(iid)
        elif st in ("observed_effective", "partially_effective", "adapted"):
            retained_ids.append(iid)
        else:
            unverified_real_world_ids.append(iid)

    prior_ref_imps = [
        imp["improvement_id"]
        for imp in cumulative_up_to_end
        if (imp.get("problem") or {}).get("prior_experience_refs")
    ]
    unique_prior_refs = sorted(
        {
            ref
            for imp in cumulative_up_to_end
            for ref in ((imp.get("problem") or {}).get("prior_experience_refs") or [])
            if ref
        }
    )

    return {
        "created_in_period": {
            "proposed_count": len(created_in_period),
            "improvement_ids": [i["improvement_id"] for i in created_in_period],
        },
        "reached_milestone_in_period": {
            m: {"count": len(ids), "improvement_ids": ids}
            for m, ids in transitions_in_period.items()
        },
        "cumulative_as_of_period_end": {
            "proposed": len(cumulative_up_to_end),
            **{m: len(ids) for m, ids in cumulative_reached.items()},
            "retained_effective_or_adapted": len(retained_ids),
            "unverified_real_world": len(unverified_real_world_ids),
            "ineffective_removed_or_rolled_back": len(ineffective_or_removed_ids),
            "retained_ids": retained_ids,
            "unverified_real_world_ids": unverified_real_world_ids,
            "ineffective_or_removed_ids": ineffective_or_removed_ids,
        },
        "harness_evolution_implemented": {
            "by_outcome_type": dict(sorted(by_outcome_type.items())),
            "by_intervention_type": dict(sorted(by_intervention_type.items())),
            "by_enforcement_kind": dict(sorted(by_enforcement.items())),
        },
        "experience_utilization": {
            "improvements_referencing_prior_experience": len(prior_ref_imps),
            "referencing_improvement_ids": prior_ref_imps,
            "unique_prior_experience_refs": unique_prior_refs,
            "note": "Counts improvements explicitly referencing prior IMP-*/LES-* records; does not prove causal attribution alone.",
        },
    }


def _generate_evidence_backed_claims(
    *,
    period_label: str,
    repo_count: int,
    active_incidents: List[Dict[str, Any]],
    dismissed_incidents: List[Dict[str, Any]],
    duplicate_incidents: List[Dict[str, Any]],
    distinct_failure_modes: List[str],
    funnel: Dict[str, Any],
    eng_outcomes: Dict[str, Any],
    reported_missed: int,
    confounders: List[str],
) -> List[Dict[str, Any]]:
    """Build strictly grounded, non-causal product impact claims with full provenance & uncertainty."""
    claims: List[Dict[str, Any]] = []
    cum = funnel["cumulative_as_of_period_end"]
    inc_ids = [i["incident_id"] for i in active_incidents]

    if active_incidents:
        claims.append(
            {
                "metric_name": "active_incidents_captured",
                "claim_text": (
                    f"HIL recorded {len(active_incidents)} active development incident(s) "
                    f"across {repo_count} project(s) during {period_label} "
                    f"(excluding {len(dismissed_incidents)} dismissed and {len(duplicate_incidents)} duplicate record(s); "
                    f"{reported_missed} missed incident(s) independently reported)."
                ),
                "definition": "Count of project-local INC-* records created in period whose resolution_status is neither dismissed nor duplicate.",
                "period": period_label,
                "numerator": len(active_incidents),
                "denominator": len(active_incidents) + len(dismissed_incidents) + len(duplicate_incidents),
                "sample_size": len(active_incidents),
                "data_coverage": eng_outcomes["coverage"]["coverage_status"],
                "supporting_record_ids": inc_ids,
                "evidence_quality": "measured_fact",
                "causal_claim_allowed": False,
                "confounding_variables": list(confounders),
                "uncertainty_note": (
                    "Incident count reflects observed & captured failures only; uncaptured failures are absent unless reported via `hil feedback add`."
                ),
            }
        )

    if distinct_failure_modes:
        claims.append(
            {
                "metric_name": "distinct_failure_modes_discovered",
                "claim_text": (
                    f"{len(distinct_failure_modes)} distinct non-placeholder failure mode(s) were tagged "
                    f"across {len(active_incidents)} active incident(s) during {period_label}."
                ),
                "definition": "Distinct taxonomy.failure_modes values (excluding unclassified/unknown) across active incidents in period.",
                "period": period_label,
                "numerator": len(distinct_failure_modes),
                "denominator": None,
                "sample_size": len(active_incidents),
                "data_coverage": eng_outcomes["coverage"]["coverage_status"],
                "supporting_record_ids": inc_ids,
                "evidence_quality": "measured_fact",
                "causal_claim_allowed": False,
                "confounding_variables": list(confounders),
                "uncertainty_note": "Taxonomy tags reflect human/agent classification at capture or audit time.",
            }
        )

    if cum["implemented"] > 0:
        claims.append(
            {
                "metric_name": "improvement_lifecycle_funnel",
                "claim_text": (
                    f"As of period end ({period_label}), {cum['implemented']} harness improvement(s) were implemented "
                    f"(out of {cum['proposed']} proposed): {cum['regression_verified']} passed technical verification, "
                    f"{cum['observed_effective']} demonstrated observed real-world benefit, "
                    f"{cum['unverified_real_world']} remain unverified in real-world usage, and "
                    f"{cum['ineffective_removed_or_rolled_back']} were marked ineffective, removed, or rolled back."
                ),
                "definition": "Unique IMP-* lifecycle counts as of period end; each improvement counted at most once per milestone.",
                "period": period_label,
                "numerator": cum["observed_effective"],
                "denominator": cum["implemented"],
                "sample_size": cum["implemented"],
                "data_coverage": eng_outcomes["coverage"]["coverage_status"],
                "supporting_record_ids": sorted(
                    set(
                        cum["retained_ids"]
                        + cum["unverified_real_world_ids"]
                        + cum["ineffective_or_removed_ids"]
                    )
                ),
                "evidence_quality": "measured_fact" if cum["observed_effective"] == 0 else "user_reported_observation",
                "causal_claim_allowed": False,
                "confounding_variables": list(confounders),
                "uncertainty_note": (
                    "Implementation and technical verification are directly recorded; real-world effectiveness relies on subsequent session observations and does not prove sole causation."
                ),
            }
        )

    if eng_outcomes["known_outcome_count"] >= 5:
        rate = eng_outcomes["task_success_rate"]
        fp_rate = eng_outcomes["first_pass_success_rate"]
        claims.append(
            {
                "metric_name": "observed_task_outcomes",
                "claim_text": (
                    f"Across {eng_outcomes['known_outcome_count']} logged task(s) with known outcomes during {period_label} "
                    f"(including {eng_outcomes['abandoned_included_in_denominator']} abandoned and "
                    f"{eng_outcomes['failed_or_interrupted_count']} failed/interrupted task(s) in the denominator), "
                    f"observed task success was {rate * 100:.1f}% ({eng_outcomes['task_success_numerator']}/{eng_outcomes['task_success_denominator']})"
                    + (
                        f" and first-pass success was {fp_rate * 100:.1f}% ({eng_outcomes['first_pass_numerator']}/{eng_outcomes['first_pass_denominator']})."
                        if fp_rate is not None
                        else "."
                    )
                ),
                "definition": "(completed_cleanly + completed_with_rework) / all tasks with non-unknown outcome (abandoned/failed/interrupted included).",
                "period": period_label,
                "numerator": eng_outcomes["task_success_numerator"],
                "denominator": eng_outcomes["task_success_denominator"],
                "sample_size": eng_outcomes["known_outcome_count"],
                "data_coverage": eng_outcomes["coverage"]["coverage_status"],
                "supporting_record_ids": [],
                "evidence_quality": "observed_correlation",
                "causal_claim_allowed": False,
                "confounding_variables": list(confounders),
                "uncertainty_note": (
                    f"Coverage status is '{eng_outcomes['coverage']['coverage_status']}'; "
                    f"{eng_outcomes['unknown_outcome_count']} task(s) had unknown outcome. Do not generalize beyond the observed task sample or claim HIL alone caused this rate."
                ),
            }
        )
    elif eng_outcomes["total_logged"] > 0:
        claims.append(
            {
                "metric_name": "observed_task_outcomes",
                "claim_text": (
                    f"Insufficient task sample ({eng_outcomes['known_outcome_count']} task(s) with known outcomes < 5 minimum) "
                    f"to publish a headline task success rate claim for {period_label}."
                ),
                "definition": "Minimum 5 known-outcome tasks required before generating a quantitative task-rate claim.",
                "period": period_label,
                "numerator": eng_outcomes["task_success_numerator"],
                "denominator": eng_outcomes["task_success_denominator"],
                "sample_size": eng_outcomes["known_outcome_count"],
                "data_coverage": eng_outcomes["coverage"]["coverage_status"],
                "supporting_record_ids": [],
                "evidence_quality": "insufficient_evidence",
                "causal_claim_allowed": False,
                "confounding_variables": list(confounders),
                "uncertainty_note": "Collect more routine task outcomes (`hil task log`) before citing rates.",
            }
        )

    return claims


def sanitize_export_payload(
    payload: Any,
    *,
    project_ids: List[str],
    redact_repo_names: bool = False,
) -> Tuple[Any, List[str]]:
    """Sanitize an impact or case-study payload: redact secrets, local paths, and optionally repo names."""
    cleaned = payload
    if redact_repo_names:
        mapping = {pid: f"<REPO_{idx + 1}>" for idx, pid in enumerate(sorted(set(project_ids)))}

        def _replace_names(obj: Any) -> Any:
            if isinstance(obj, str):
                out = obj
                for orig, alias in mapping.items():
                    if orig and len(orig) >= 2:
                        out = out.replace(orig, alias)
                return out
            if isinstance(obj, dict):
                return {k: _replace_names(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [_replace_names(x) for x in obj]
            return obj

        cleaned = _replace_names(cleaned)

    # Always strip absolute local paths without clobbering project names unless requested
    cleaned = _sanitize_paths(cleaned, "" if not redact_repo_names else "")
    cleaned, notes = redact_object(cleaned)
    return cleaned, notes


def build_impact_report(
    stores: List[ProjectStore],
    *,
    since: Optional[str] = None,
    until: Optional[str] = None,
    days: Optional[int] = None,
    sanitize: bool = False,
    redact_repo_names: bool = False,
) -> Dict[str, Any]:
    """Build a canonical, period-based, single- or multi-repo read-only Product Impact Report."""
    if not stores:
        raise ValidationError("At least one project store is required for an impact report.")

    # Deduplicate by resolved canonical project root (prevents worktree double-counting)
    unique_stores: List[ProjectStore] = []
    seen_roots: Set[Path] = set()
    for s in stores:
        r = s.project_root.resolve()
        if r not in seen_roots:
            seen_roots.add(r)
            unique_stores.append(s)

    norm_since, norm_until = resolve_days_window(days, since, until)
    period_label = (
        f"{norm_since[:10] if norm_since else 'first_use'}..{norm_until[:10] if norm_until else 'now'}"
        if (norm_since or norm_until)
        else "since_first_use"
    )

    repo_bundles = [_collect_repo_records(s) for s in unique_stores]

    all_incidents: List[Dict[str, Any]] = []
    all_improvements: List[Dict[str, Any]] = []
    all_tasks: List[Dict[str, Any]] = []
    all_feedback: List[Dict[str, Any]] = []
    all_usage_sessions_period: List[Dict[str, Any]] = []

    from .usage import aggregate_usage_sessions, collect_project_usage_sessions

    project_ids: List[str] = []
    hil_versions: Set[str] = set()
    agents_used: Set[str] = set()
    init_timestamps: List[str] = []
    activity_timestamps_all: List[str] = []
    activity_timestamps_period: List[str] = []
    per_repo_summaries: List[Dict[str, Any]] = []

    for b in repo_bundles:
        pid = b["project_id"]
        project_ids.append(pid)
        meta = b["meta"]
        if meta.get("created_at"):
            init_timestamps.append(str(meta["created_at"]))
        for v in meta.get("hil_versions_seen", []):
            hil_versions.add(str(v))
        if meta.get("hil_version"):
            hil_versions.add(str(meta["hil_version"]))

        incs = b["incidents"]
        imps = b["improvements"]
        tsks = b["tasks"]
        fbs = b["feedback"]

        all_incidents.extend(incs)
        all_improvements.extend(imps)
        all_tasks.extend(tsks)
        all_feedback.extend(fbs)

        for r in incs:
            if r.get("hil_version"):
                hil_versions.add(str(r["hil_version"]))
            if r.get("coding_agent"):
                agents_used.add(str(r["coding_agent"]))
            if r.get("timestamp"):
                activity_timestamps_all.append(str(r["timestamp"]))
                if _in_period(r.get("timestamp"), norm_since, norm_until):
                    activity_timestamps_period.append(str(r["timestamp"]))
        for r in tsks:
            if r.get("hil_version"):
                hil_versions.add(str(r["hil_version"]))
            if r.get("coding_agent") and r.get("coding_agent") != "unknown":
                agents_used.add(str(r["coding_agent"]))
            if r.get("timestamp"):
                activity_timestamps_all.append(str(r["timestamp"]))
                if _in_period(r.get("timestamp"), norm_since, norm_until):
                    activity_timestamps_period.append(str(r["timestamp"]))
        for r in imps:
            if r.get("hil_version"):
                hil_versions.add(str(r["hil_version"]))
            if r.get("created_at"):
                activity_timestamps_all.append(str(r["created_at"]))
                if _in_period(r.get("created_at"), norm_since, norm_until):
                    activity_timestamps_period.append(str(r["created_at"]))

        repo_met = build_metrics_report(b["store"], since=norm_since, until=norm_until)
        repo_usage_sessions, _, _ = collect_project_usage_sessions(
            b["store"], since=norm_since, until=norm_until
        )
        all_usage_sessions_period.extend(repo_usage_sessions)
        for us in repo_usage_sessions:
            if us.get("coding_agent"):
                agents_used.add(str(us["coding_agent"]))
        per_repo_summaries.append(
            {
                "project_id": pid,
                "project_root": "<REDACTED_PATH>" if sanitize else b["project_root"],
                "store_initialized": b["store"].is_initialized(),
                "observe_mode": b["observe_mode"],
                "active_incidents_in_period": repo_met["repo_harness_effectiveness"]["incident_counts"]["active"],
                "tasks_logged_in_period": repo_met["engineering_outcomes"]["total_logged"],
                "usage_sessions_in_period": len(repo_usage_sessions),
                "improvements_implemented_in_period": repo_met["repo_harness_effectiveness"]["improvement_outcomes"]["implemented_or_beyond"],
                "observed_effective_in_period": repo_met["repo_harness_effectiveness"]["improvement_outcomes"]["observed_effective"],
            }
        )

    period_incidents = [i for i in all_incidents if _in_period(i.get("timestamp"), norm_since, norm_until)]
    period_tasks = [t for t in all_tasks if _in_period(t.get("timestamp"), norm_since, norm_until)]
    period_feedback = [f for f in all_feedback if _in_period(f.get("timestamp"), norm_since, norm_until)]

    active_inc = [i for i in period_incidents if i.get("resolution_status") not in ("dismissed", "duplicate")]
    dismissed_inc = [i for i in period_incidents if i.get("resolution_status") == "dismissed"]
    duplicate_inc = [i for i in period_incidents if i.get("resolution_status") == "duplicate"]

    fm_counts: Counter = Counter()
    concern_counts: Counter = Counter()
    gap_counts: Counter = Counter()
    for inc in active_inc:
        sigs = _incident_signals(inc)
        for fm in sigs["failure_modes"]:
            fm_counts[fm] += 1
        for c in sigs["concerns"]:
            concern_counts[c] += 1
        for g in sigs["gaps"]:
            gap_counts[g] += 1

    recurring_fm = {fm: cnt for fm, cnt in fm_counts.items() if cnt >= 2}
    reported_missed = sum(
        int(f.get("missed_count") or (1 if f.get("feedback_type") == "missed_incident" else 0))
        for f in period_feedback
    )

    funnel = _compute_funnel_and_evolution(all_improvements, since=norm_since, until=norm_until)
    eng_outcomes = compute_task_outcomes_summary(
        period_tasks,
        len(active_inc),
        project_root=unique_stores[0].project_root if len(unique_stores) == 1 else None,
        since=norm_since,
        until=norm_until,
    )

    # Identify confounders transparently
    confounders: List[str] = []
    if len(eng_outcomes["comparability_profile"]["models"]) > 1:
        confounders.append(
            "Multiple models used during period: "
            + ", ".join(sorted(eng_outcomes["comparability_profile"]["models"].keys()))
        )
    if len(agents_used) > 1:
        confounders.append("Multiple coding agents used: " + ", ".join(sorted(agents_used)))
    if len(hil_versions) > 1:
        confounders.append("Multiple HIL versions active during period: " + ", ".join(sorted(hil_versions)))
    confounders.append(
        "Dogfooding / self-observation caveat: creator usage may exhibit observer (Hawthorne) effects and is not a controlled multi-team experiment."
    )

    claims = _generate_evidence_backed_claims(
        period_label=period_label,
        repo_count=len(unique_stores),
        active_incidents=active_inc,
        dismissed_incidents=dismissed_inc,
        duplicate_incidents=duplicate_inc,
        distinct_failure_modes=sorted(fm_counts.keys()),
        funnel=funnel,
        eng_outcomes=eng_outcomes,
        reported_missed=reported_missed,
        confounders=confounders,
    )

    active_days_all = _collect_distinct_days(activity_timestamps_all)
    active_days_period = _collect_distinct_days(activity_timestamps_period)
    ai_usage_agg = aggregate_usage_sessions(all_usage_sessions_period)

    report: Dict[str, Any] = {
        "metric_definition_version": METRIC_DEFINITION_VERSION,
        "scope": "multi_repo_read_only_aggregation" if len(unique_stores) > 1 else "single_repo",
        "sanitized": sanitize,
        "measurement_period": {
            "label": period_label,
            "since": norm_since,
            "until": norm_until,
        },
        "adoption_and_usage": {
            "participating_repositories_count": len(unique_stores),
            "repositories_with_activity_count": sum(
                1 for r in per_repo_summaries if r["active_incidents_in_period"] > 0 or r["tasks_logged_in_period"] > 0
            ),
            "first_store_initialized_at": min(init_timestamps) if init_timestamps else None,
            "first_recorded_activity_at": min(activity_timestamps_all) if activity_timestamps_all else None,
            "latest_recorded_activity_at": max(activity_timestamps_all) if activity_timestamps_all else None,
            "active_days_in_period": len(active_days_period),
            "active_days_all_time": len(active_days_all),
            "observed_tasks_in_period": len(period_tasks),
            "coding_agents_used": sorted(agents_used),
            "hil_versions_used": sorted(hil_versions),
            "ai_usage_summary": {
                "sessions_count": ai_usage_agg["sessions_count"],
                "tokens": ai_usage_agg["tokens"],
                "cost_usd_known_total": ai_usage_agg["cost_usd_known_total"],
                "tool_calls_total": ai_usage_agg["tool_calls_total"],
                "tool_calls_failed": ai_usage_agg["tool_calls_failed"],
                "web_search_requests": ai_usage_agg["web_search_requests"],
                "web_fetch_requests": ai_usage_agg["web_fetch_requests"],
                "mcp_calls_total": ai_usage_agg["mcp_calls_total"],
                "by_mcp_server": ai_usage_agg["by_mcp_server"][:10],
            },
            "repositories": per_repo_summaries,
        },
        "observation_and_discovery": {
            "incidents_captured_total": len(period_incidents),
            "active_incidents": len(active_inc),
            "dismissed_incidents": len(dismissed_inc),
            "duplicate_incidents": len(duplicate_inc),
            "missed_incidents_reported": reported_missed,
            "distinct_failure_modes_count": len(fm_counts),
            "recurring_failure_modes_count": len(recurring_fm),
            "recurring_failure_modes": recurring_fm,
            "harness_gaps_discovered": dict(gap_counts.most_common(10)),
            "concern_distribution": dict(concern_counts.most_common(15)),
        },
        "improvement_funnel_and_evolution": funnel,
        "engineering_outcomes": eng_outcomes,
        "evidence_backed_claims": claims,
        "confounding_variables": confounders,
        "limitations": [
            "All product metrics come directly from canonical project-local `.harness-loop/` files (no separate marketing store).",
            "Before-and-after differences represent observed correlations, not proof of sole causation by HIL.",
            "Prevented incidents, hours saved, and monetary ROI are intentionally NOT estimated without a controlled baseline.",
        ],
    }

    if sanitize:
        report, redaction_notes = sanitize_export_payload(
            report,
            project_ids=project_ids,
            redact_repo_names=redact_repo_names,
        )
        report["redactions_applied"] = redaction_notes

    return report


def compare_periods(
    store: ProjectStore,
    *,
    period_a_since: Optional[str],
    period_a_until: Optional[str],
    period_b_since: Optional[str],
    period_b_until: Optional[str],
    label_a: str = "Period A (Baseline)",
    label_b: str = "Period B (Comparison)",
) -> Dict[str, Any]:
    """Compare two periods with denominator-backed rates, observer-shift checks, and confounder detection."""
    rep_a = build_metrics_report(store, since=period_a_since, until=period_a_until)
    rep_b = build_metrics_report(store, since=period_b_since, until=period_b_until)

    inc_a = rep_a["repo_harness_effectiveness"]["incident_counts"]["active"]
    inc_b = rep_b["repo_harness_effectiveness"]["incident_counts"]["active"]
    eng_a = rep_a["engineering_outcomes"]
    eng_b = rep_b["engineering_outcomes"]
    obs_a = rep_a["hil_self_effectiveness"]["observer_quality"]
    obs_b = rep_b["hil_self_effectiveness"]["observer_quality"]

    rate_a = eng_a["incidents_per_task"]
    rate_b = eng_b["incidents_per_task"]

    # Detect confounding variables between Period A and Period B
    confounders: List[str] = []
    models_a = set(eng_a["comparability_profile"]["models"].keys()) - {"unknown"}
    models_b = set(eng_b["comparability_profile"]["models"].keys()) - {"unknown"}
    if models_a and models_b and models_a != models_b:
        confounders.append(
            f"Model shift between periods: {sorted(models_a)} -> {sorted(models_b)} (results may not be directly comparable)."
        )

    cats_a = set(eng_a["comparability_profile"]["task_categories"].keys()) - {"unknown"}
    cats_b = set(eng_b["comparability_profile"]["task_categories"].keys()) - {"unknown"}
    if cats_a and cats_b and not (cats_a & cats_b):
        confounders.append(
            f"Disjoint task categories between periods: {sorted(cats_a)} vs {sorted(cats_b)} (tasks are not comparable)."
        )

    agents_a = set(eng_a["comparability_profile"]["coding_agents"].keys()) - {"unknown"}
    agents_b = set(eng_b["comparability_profile"]["coding_agents"].keys()) - {"unknown"}
    if agents_a and agents_b and agents_a != agents_b:
        confounders.append(
            f"Coding agent shift between periods: {sorted(agents_a)} -> {sorted(agents_b)}."
        )

    interpretation_notes: List[str] = []

    # Scenario 1: More absolute incidents, fewer incidents per task
    if rate_a is not None and rate_b is not None:
        if inc_b > inc_a and rate_b < rate_a:
            interpretation_notes.append(
                f"Denominator effect detected: absolute active incidents rose ({inc_a} -> {inc_b}), "
                f"but incidents per logged task DECREASED ({rate_a:.3f} -> {rate_b:.3f}) due to higher task volume ({eng_a['total_logged']} -> {eng_b['total_logged']})."
            )
        elif inc_b < inc_a and rate_b > rate_a:
            interpretation_notes.append(
                f"Denominator warning: absolute active incidents fell ({inc_a} -> {inc_b}), "
                f"but incidents per logged task INCREASED ({rate_a:.3f} -> {rate_b:.3f})."
            )

    # Scenario 2 & 3: Observation recall improvement vs observer degradation
    rec_a = obs_a["reviewed_spot_check_recall"]
    rec_b = obs_b["reviewed_spot_check_recall"]
    if rec_a is not None and rec_b is not None:
        if rec_b > rec_a and inc_b > inc_a:
            interpretation_notes.append(
                f"Observability gain confound: reviewed recall improved ({rec_a:.2f} -> {rec_b:.2f}) alongside higher recorded incidents ({inc_a} -> {inc_b}); "
                "more recorded incidents likely reflect improved detection rather than worse engineering quality."
            )
        elif rec_b < rec_a and inc_b < inc_a:
            interpretation_notes.append(
                f"Observer degradation warning: reviewed recall dropped ({rec_a:.2f} -> {rec_b:.2f}) while recorded incidents fell ({inc_a} -> {inc_b}); "
                "declining incident count may reflect observer degradation rather than harness improvement."
            )
    elif obs_b["reported_missed_incidents"] > obs_a["reported_missed_incidents"] and inc_b < inc_a:
        interpretation_notes.append(
            f"Observer degradation warning: reported missed incidents rose ({obs_a['reported_missed_incidents']} -> {obs_b['reported_missed_incidents']}) "
            f"while recorded incidents fell ({inc_a} -> {inc_b})."
        )

    min_tasks = min(eng_a["total_logged"], eng_b["total_logged"])
    if min_tasks < 5:
        comparability_status = "insufficient_sample"
        interpretation_notes.append(
            f"Small sample size (Period A tasks={eng_a['total_logged']}, Period B tasks={eng_b['total_logged']}); "
            "do not draw strong conclusions."
        )
    elif confounders:
        comparability_status = "incomparable_confounders_detected"
    else:
        comparability_status = "comparable_with_caveats"

    def _compact_usage(rep: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        u = (rep.get("ai_usage_telemetry") or {}).get("summary")
        if not isinstance(u, dict) or u.get("sessions_count", 0) == 0:
            return None
        avg = u["averages_per_session"]
        return {
            "sessions": u["sessions_count"],
            "avg_tokens_io_per_session": avg["tokens_io"],
            "avg_tool_calls_per_session": avg["tool_calls"],
            "avg_web_search_per_session": avg["web_search_requests"],
            "avg_mcp_calls_per_session": avg["mcp_calls"],
            "avg_cost_usd_per_session": avg["cost_usd"],
            "tool_failure_rate": u["tool_failure_rate"],
        }

    return {
        "metric_definition_version": METRIC_DEFINITION_VERSION,
        "project_id": store.get_project_id(),
        "comparability_status": comparability_status,
        "causal_attribution_allowed": False,
        "period_a": {
            "label": label_a,
            "bounds": rep_a["measurement_period"],
            "active_incidents": inc_a,
            "logged_tasks": eng_a["total_logged"],
            "incidents_per_task": rate_a,
            "task_success_rate": eng_a["task_success_rate"],
            "first_pass_success_rate": eng_a["first_pass_success_rate"],
            "human_corrections_per_task": eng_a["human_corrections_per_task"],
            "reviewed_spot_check_recall": rec_a,
            "reported_missed_incidents": obs_a["reported_missed_incidents"],
            "measured_tokens_per_successful_task_avg": eng_a["usage_coverage"]["measured_tokens_per_successful_task_avg"],
            "usage_telemetry": _compact_usage(rep_a),
            "comparability_profile": eng_a["comparability_profile"],
        },
        "period_b": {
            "label": label_b,
            "bounds": rep_b["measurement_period"],
            "active_incidents": inc_b,
            "logged_tasks": eng_b["total_logged"],
            "incidents_per_task": rate_b,
            "task_success_rate": eng_b["task_success_rate"],
            "first_pass_success_rate": eng_b["first_pass_success_rate"],
            "human_corrections_per_task": eng_b["human_corrections_per_task"],
            "reviewed_spot_check_recall": rec_b,
            "reported_missed_incidents": obs_b["reported_missed_incidents"],
            "measured_tokens_per_successful_task_avg": eng_b["usage_coverage"]["measured_tokens_per_successful_task_avg"],
            "usage_telemetry": _compact_usage(rep_b),
            "comparability_profile": eng_b["comparability_profile"],
        },
        "confounding_variables": confounders,
        "interpretation_notes": interpretation_notes,
    }


def compare_before_after_improvement(store: ProjectStore, improvement_id: str) -> Dict[str, Any]:
    """Compare repository metrics strictly before vs after an improvement's implementation cutoff."""
    imp = store.get_improvement(improvement_id)
    cutoff = _improvement_cutoff_timestamp(imp)
    if not cutoff:
        raise ValidationError(f"Improvement {improvement_id} has no implementation or decision timestamp for before/after comparison.")
    return compare_periods(
        store,
        period_a_since=None,
        period_a_until=cutoff,
        period_b_since=cutoff,
        period_b_until=None,
        label_a=f"Before {improvement_id} (<= {cutoff})",
        label_b=f"After {improvement_id} (>= {cutoff})",
    )


def build_case_study(
    store: ProjectStore,
    improvement_id: str,
    *,
    sanitize: bool = True,
    redact_repo_names: bool = False,
) -> Dict[str, Any]:
    """Generate a structured, honest 13-part engineering case study (supporting both effective and unsuccessful interventions)."""
    imp = store.get_improvement(improvement_id)
    incidents: List[Dict[str, Any]] = []
    for inc_id in imp.get("motivating_incidents", []):
        try:
            incidents.append(store.get_incident(inc_id))
        except Exception:
            continue

    metrics_rep = build_metrics_report(store)
    rec_rows = {
        r["improvement_id"]: r
        for r in metrics_rep["repo_harness_effectiveness"]["post_intervention_recurrence"]
    }
    rec_row = rec_rows.get(improvement_id)

    before_after: Optional[Dict[str, Any]] = None
    if _improvement_cutoff_timestamp(imp):
        try:
            before_after = compare_before_after_improvement(store, improvement_id)
        except Exception:
            before_after = None

    val = imp.get("validation") or {}
    hypotheses: List[str] = []
    verified_rcs: List[str] = []
    gaps: List[str] = []
    for inc in incidents:
        an = inc.get("analysis") or {}
        if an.get("root_cause_status") == "verified" and an.get("root_cause", {}).get("statement"):
            verified_rcs.append(an["root_cause"]["statement"])
        for h in an.get("hypotheses", []):
            if h not in hypotheses:
                hypotheses.append(h)
        g = an.get("suspected_harness_gap")
        if g and g not in ("none", "unknown", "unclassified") and g not in gaps:
            gaps.append(g)

    status = imp.get("status", "proposed")
    outcome_classification = (
        "unsuccessful_or_reverted"
        if status in ("ineffective", "rolled_back", "removed", "rejected")
        else ("observed_effective" if status == "observed_effective" else "in_progress_or_unverified")
    )

    case_study: Dict[str, Any] = {
        "metric_definition_version": METRIC_DEFINITION_VERSION,
        "improvement_id": improvement_id,
        "project_id": store.get_project_id(),
        "status": status,
        "outcome_classification": outcome_classification,
        "effectiveness_verdict": val.get("effectiveness_verdict", "pending"),
        "sanitized": sanitize,
        "sections": {
            "1_original_problem": imp["problem"]["original_problem"],
            "2_supporting_incident_evidence": [
                {
                    "incident_id": inc["incident_id"],
                    "timestamp": inc.get("timestamp"),
                    "category": inc.get("category"),
                    "symptom": inc.get("facts", {}).get("user_reported_symptom", ""),
                    "evidence_refs": inc.get("facts", {}).get("evidence_refs", []),
                }
                for inc in incidents
            ],
            "3_relevant_harness_deficiency": {
                "suspected_gaps": gaps,
                "existing_relevant_capabilities": imp["problem"].get("existing_relevant_capabilities", []),
                "taxonomy": imp.get("taxonomy", {}),
            },
            "4_root_cause_or_hypothesis": {
                "verified_root_causes": verified_rcs,
                "hypotheses": hypotheses,
            },
            "5_alternatives_considered": imp["problem"].get("simpler_alternatives", []),
            "6_selected_intervention": {
                "outcome_type": imp.get("outcome_type"),
                "intervention_type": imp.get("intervention_type"),
                "enforcement_kind": classify_enforcement_kind(str(imp.get("intervention_type", "other"))),
                "description": imp["proposal"]["intervention"],
                "expected_outcome": imp["proposal"]["expected_outcome"],
                "success_criteria": imp["proposal"].get("success_criteria", ""),
                "rollback_criteria": imp["proposal"]["rollback_criteria"],
            },
            "7_implementation": {
                "implemented_at": imp.get("implemented_at"),
                "hil_version": imp.get("hil_version"),
                "repo_revision": imp.get("implemented_repo_revision") or imp.get("repo_revision"),
                "harness_revision": imp.get("implemented_harness_revision") or imp.get("harness_revision"),
                "status_history": imp.get("status_history", []),
            },
            "8_technical_verification": {
                "regression_verified_at": val.get("regression_verified_at"),
                "regression_evidence": val.get("regression_evidence", []),
                "actual_results": val.get("actual_results", ""),
            },
            "9_subsequent_real_world_observations": {
                "real_world_observed_at": val.get("real_world_observed_at"),
                "real_world_observations": val.get("real_world_observations", []),
                "post_fix_recurrence_count": rec_row["post_fix_recurrence_count"] if rec_row else None,
                "post_fix_incident_ids": rec_row["post_fix_incident_ids"] if rec_row else [],
                "exposure": rec_row["exposure"] if rec_row else None,
                "regressed_after_validation": rec_row["regressed_after_validation"] if rec_row else False,
            },
            "10_quantitative_outcomes": {
                "before_after_comparison": before_after,
                "causal_attribution_allowed": False,
            },
            "11_costs_and_tradeoffs": {
                "estimated_cost": imp["proposal"].get("estimated_cost"),
                "observed_cost_impact": val.get("observed_cost_impact", "unknown"),
                "cost_impact_note": val.get("cost_impact_note", ""),
                "cost_tradeoff_warning": rec_row.get("cost_tradeoff_warning") if rec_row else None,
                "rolled_back_at": imp.get("rolled_back_at"),
                "rollback_reason": val.get("rollback_reason", ""),
            },
            "12_remaining_limitations": val.get("remaining_limitations") or imp["proposal"].get("remaining_uncertainty", ""),
            "13_generalizable_engineering_lessons": (
                "Unsuccessful/reverted intervention: document why it failed or why overhead exceeded benefit so future sessions avoid repeating it."
                if outcome_classification == "unsuccessful_or_reverted"
                else (
                    "Locally observed effective; validate across additional repos/agents before generalizing."
                    if outcome_classification == "observed_effective"
                    else "Not yet validated in real-world sessions; treat as a work-in-progress observation."
                )
            ),
        },
    }

    if sanitize:
        case_study, redactions = sanitize_export_payload(
            case_study,
            project_ids=[store.get_project_id()],
            redact_repo_names=redact_repo_names,
        )
        case_study["redactions_applied"] = redactions

    return case_study


def format_impact_markdown(report: Dict[str, Any]) -> str:
    ad = report["adoption_and_usage"]
    od = report["observation_and_discovery"]
    fn = report["improvement_funnel_and_evolution"]
    cum = fn["cumulative_as_of_period_end"]
    per = fn["reached_milestone_in_period"]
    eng = report["engineering_outcomes"]
    period = report["measurement_period"]

    tsr_str = (
        f"{eng['task_success_rate'] * 100:.1f}% ({eng['task_success_numerator']}/{eng['task_success_denominator']})"
        if eng["task_success_rate"] is not None
        else "n/a"
    )
    fpsr_str = (
        f"{eng['first_pass_success_rate'] * 100:.1f}% ({eng['first_pass_numerator']}/{eng['first_pass_denominator']})"
        if eng["first_pass_success_rate"] is not None
        else "n/a"
    )

    lines: List[str] = [
        f"# HIL Product Impact Report (`{period['label']}`)",
        "",
        f"- **Scope:** `{report['scope']}` ({ad['participating_repositories_count']} repo(s)) | "
        f"**Sanitized:** `{report['sanitized']}` | **Metric def:** `v{report['metric_definition_version']}`",
        f"- **Active days in period:** {ad['active_days_in_period']} (all-time: {ad['active_days_all_time']}) | "
        f"**First activity:** `{ad['first_recorded_activity_at'] or 'none'}`",
        f"- **Agents used:** {', '.join(ad['coding_agents_used']) or 'none'} | "
        f"**HIL versions:** {', '.join(ad['hil_versions_used']) or 'unknown'}",
        "",
        "## 1. Observation & Discovery",
        f"- **Incidents in period:** active={od['active_incidents']}, dismissed={od['dismissed_incidents']}, "
        f"duplicate={od['duplicate_incidents']}, independently reported missed={od['missed_incidents_reported']}",
        f"- **Failure patterns:** distinct={od['distinct_failure_modes_count']}, recurring (>=2)={od['recurring_failure_modes_count']}",
        "",
        "## 2. Improvement Funnel (Unique `IMP-*` Counts)",
        f"- **Created in period:** {fn['created_in_period']['proposed_count']}",
        f"- **Milestones reached IN period:** approved={per['approved']['count']}, implemented={per['implemented']['count']}, "
        f"regression_verified={per['regression_verified']['count']}, observed_effective={per['observed_effective']['count']}, "
        f"ineffective={per['ineffective']['count']}, adapted={per['adapted']['count']}, "
        f"removed={per['removed']['count']}, rolled_back={per['rolled_back']['count']}",
        f"- **Cumulative as of period end:** proposed={cum['proposed']}, implemented={cum['implemented']}, "
        f"regression_verified={cum['regression_verified']}, observed_effective={cum['observed_effective']}, "
        f"unverified_real_world={cum['unverified_real_world']}, ineffective/removed/rolled_back={cum['ineffective_removed_or_rolled_back']}",
        "",
        "## 3. Engineering Outcomes (Denominator-Backed)",
        f"- **Logged tasks:** {eng['total_logged']} (known outcomes={eng['known_outcome_count']}, unknown={eng['unknown_outcome_count']}, "
        f"abandoned={eng['abandoned_included_in_denominator']}, failed/interrupted={eng['failed_or_interrupted_count']})",
        f"- **Task success rate:** {tsr_str}",
        f"- **First-pass success rate:** {fpsr_str}",
        f"- **Active incidents per logged task:** {eng['incidents_per_task'] if eng['incidents_per_task'] is not None else 'n/a'}",
        f"- **Data coverage:** `{eng['coverage']['coverage_status']}`",
    ]
    ai_u = ad.get("ai_usage_summary")
    if isinstance(ai_u, dict) and ai_u.get("sessions_count", 0) > 0:
        toks = ai_u["tokens"]
        cost_p = f" | cost=${ai_u['cost_usd_known_total']:.4f}" if ai_u.get("cost_usd_known_total") is not None else ""
        lines.append(
            f"- **AI session telemetry:** sessions={ai_u['sessions_count']}, tokens_io={toks.get('total', 0):,}, "
            f"tools={ai_u['tool_calls_total']:,} (failed={ai_u['tool_calls_failed']}), "
            f"web_search={ai_u['web_search_requests']}, mcp={ai_u['mcp_calls_total']}{cost_p}"
        )
    lines.extend(["", "## 4. Evidence-Backed Claims (Non-Causal)"])
    if report["evidence_backed_claims"]:
        for c in report["evidence_backed_claims"]:
            lines.append(f"- **[{c['evidence_quality']}]** {c['claim_text']}")
            lines.append(f"  - *Definition:* {c['definition']} | *Uncertainty:* {c['uncertainty_note']}")
    else:
        lines.append("- No quantitative claims supported by current data.")

    lines.extend(["", "## 5. Confounding Variables & Limitations"])
    for cf in report["confounding_variables"]:
        lines.append(f"- **Confounder:** {cf}")
    for lim in report["limitations"]:
        lines.append(f"- **Limitation:** {lim}")

    return "\n".join(lines) + "\n"


def format_impact_csv(report: Dict[str, Any]) -> str:
    """Export flat, reproducible CSV summary table (metric_name, value, numerator, denominator, coverage, evidence_quality, period)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "metric_name",
            "value",
            "numerator",
            "denominator",
            "period",
            "data_coverage",
            "evidence_quality",
            "metric_definition_version",
        ]
    )
    period = report["measurement_period"]["label"]
    ver = report["metric_definition_version"]
    cov = report["engineering_outcomes"]["coverage"]["coverage_status"]
    od = report["observation_and_discovery"]
    cum = report["improvement_funnel_and_evolution"]["cumulative_as_of_period_end"]
    eng = report["engineering_outcomes"]

    rows = [
        ("participating_repositories", report["adoption_and_usage"]["participating_repositories_count"], "", "", period, cov, "measured_fact", ver),
        ("active_days_in_period", report["adoption_and_usage"]["active_days_in_period"], "", "", period, cov, "measured_fact", ver),
        ("active_incidents", od["active_incidents"], od["active_incidents"], od["incidents_captured_total"], period, cov, "measured_fact", ver),
        ("dismissed_incidents", od["dismissed_incidents"], od["dismissed_incidents"], od["incidents_captured_total"], period, cov, "measured_fact", ver),
        ("missed_incidents_reported", od["missed_incidents_reported"], "", "", period, cov, "user_reported_observation", ver),
        ("improvements_implemented_cumulative", cum["implemented"], cum["implemented"], cum["proposed"], period, cov, "measured_fact", ver),
        ("improvements_regression_verified_cumulative", cum["regression_verified"], cum["regression_verified"], cum["implemented"], period, cov, "measured_fact", ver),
        ("improvements_observed_effective_cumulative", cum["observed_effective"], cum["observed_effective"], cum["implemented"], period, cov, "user_reported_observation", ver),
        ("improvements_ineffective_removed_or_rolled_back_cumulative", cum["ineffective_removed_or_rolled_back"], cum["ineffective_removed_or_rolled_back"], cum["implemented"], period, cov, "measured_fact", ver),
        ("tasks_logged", eng["total_logged"], "", "", period, cov, "measured_fact", ver),
        ("task_success_rate", eng["task_success_rate"] if eng["task_success_rate"] is not None else "", eng["task_success_numerator"], eng["task_success_denominator"], period, cov, "observed_correlation", ver),
        ("first_pass_success_rate", eng["first_pass_success_rate"] if eng["first_pass_success_rate"] is not None else "", eng["first_pass_numerator"], eng["first_pass_denominator"], period, cov, "observed_correlation", ver),
        ("incidents_per_task", eng["incidents_per_task"] if eng["incidents_per_task"] is not None else "", od["active_incidents"], eng["total_logged"], period, cov, "observed_correlation", ver),
    ]
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def format_case_study_markdown(cs: Dict[str, Any]) -> str:
    sec = cs["sections"]
    lines: List[str] = [
        f"# Engineering Case Study: `{cs['improvement_id']}` ({cs['outcome_classification']})",
        "",
        f"- **Project:** `{cs['project_id']}` | **Status:** `{cs['status']}` | "
        f"**Verdict:** `{cs['effectiveness_verdict']}` | **Sanitized:** `{cs['sanitized']}`",
        "",
        "## 1. Original Problem",
        sec["1_original_problem"],
        "",
        "## 2. Supporting Incident Evidence",
    ]
    for inc in sec["2_supporting_incident_evidence"]:
        lines.append(f"- `{inc['incident_id']}` ({inc.get('timestamp', 'unknown')}): {inc['symptom']}")
    lines.extend(
        [
            "",
            "## 3. Relevant Harness Deficiency",
            f"- **Suspected gaps:** {', '.join(sec['3_relevant_harness_deficiency']['suspected_gaps']) or 'none'}",
            f"- **Existing capabilities:** {', '.join(sec['3_relevant_harness_deficiency']['existing_relevant_capabilities']) or 'none'}",
            "",
            "## 4. Root Cause or Hypothesis",
            f"- **Verified root causes:** {'; '.join(sec['4_root_cause_or_hypothesis']['verified_root_causes']) or 'none verified'}",
            f"- **Hypotheses:** {'; '.join(sec['4_root_cause_or_hypothesis']['hypotheses']) or 'none'}",
            "",
            "## 5. Alternatives Considered",
            *(
                [f"- {a}" for a in sec["5_alternatives_considered"]]
                if sec["5_alternatives_considered"]
                else ["- None documented."]
            ),
            "",
            "## 6. Selected Intervention",
            f"- **Type:** `{sec['6_selected_intervention']['outcome_type']}` / `{sec['6_selected_intervention']['intervention_type']}` (`{sec['6_selected_intervention']['enforcement_kind']}`)",
            f"- **Intervention:** {sec['6_selected_intervention']['description']}",
            f"- **Expected outcome:** {sec['6_selected_intervention']['expected_outcome']}",
            f"- **Rollback criteria:** {sec['6_selected_intervention']['rollback_criteria']}",
            "",
            "## 7. Implementation & Provenance",
            f"- **Implemented at:** `{sec['7_implementation']['implemented_at'] or 'not implemented'}` | "
            f"**HIL:** `{sec['7_implementation']['hil_version'] or 'unknown'}` | "
            f"**Repo rev:** `{sec['7_implementation']['repo_revision'] or 'unknown'}` | "
            f"**Harness rev:** `{sec['7_implementation']['harness_revision'] or 'unknown'}`",
            "",
            "## 8. Technical Verification",
            f"- **Verified at:** `{sec['8_technical_verification']['regression_verified_at'] or 'unverified'}`",
            f"- **Actual results:** {sec['8_technical_verification']['actual_results'] or 'none'}",
            "",
            "## 9. Subsequent Real-World Observations",
            f"- **Observed at:** `{sec['9_subsequent_real_world_observations']['real_world_observed_at'] or 'none'}`",
            f"- **Post-fix recurrences:** {sec['9_subsequent_real_world_observations']['post_fix_recurrence_count']} "
            f"(regressed after validation: `{sec['9_subsequent_real_world_observations']['regressed_after_validation']}`)",
            *(
                [f"- {o}" for o in sec["9_subsequent_real_world_observations"]["real_world_observations"]]
                if sec["9_subsequent_real_world_observations"]["real_world_observations"]
                else ["- No real-world observations recorded yet."]
            ),
            "",
            "## 10. Costs & Trade-offs",
            f"- **Estimated cost:** `{sec['11_costs_and_tradeoffs']['estimated_cost']}` | "
            f"**Observed cost impact:** `{sec['11_costs_and_tradeoffs']['observed_cost_impact']}`",
            f"- **Cost note:** {sec['11_costs_and_tradeoffs']['cost_impact_note'] or 'none'}",
            f"- **Rollback reason:** {sec['11_costs_and_tradeoffs']['rollback_reason'] or 'n/a'}",
            "",
            "## 11. Remaining Limitations & Lessons",
            f"- **Limitations:** {sec['12_remaining_limitations'] or 'none recorded'}",
            f"- **Lesson:** {sec['13_generalizable_engineering_lessons']}",
        ]
    )
    return "\n".join(lines) + "\n"

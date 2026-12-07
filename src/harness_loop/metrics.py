"""Deterministic effectiveness metrics for both the repository harness and HIL itself (0 LLM calls)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import subprocess
from typing import Any, Dict, List, Optional, Set, Tuple

from .audit import evaluate_proposal_proportion
from .models import TASK_OUTCOMES
from .store import ProjectStore
from .taxonomy import EPISTEMIC_PLACEHOLDERS

METRIC_DEFINITION_VERSION = "1.1"

_IMPLEMENTED_OR_BEYOND = frozenset(
    {
        "implemented",
        "regression_verified",
        "observed_effective",
        "partially_effective",
        "ineffective",
        "harmful",
        "adapted",
        "removed",
        "rolled_back",
    }
)

MECHANICAL_INTERVENTION_TYPES = frozenset(
    {
        "regression_test",
        "executable_architecture_constraint",
        "project_cli_tool",
        "runtime_diagnostic_or_inspection_tool",
        "software_architecture_improvement",
        "provider_hook_or_scoped_rule",
        "approval_or_permission_boundary",
        "targeted_verification_workflow",
        "independent_verification_gate",
        "dev_environment_setup",
    }
)

SOFT_INTERVENTION_TYPES = frozenset(
    {
        "clarify_requirements",
        "improve_documentation",
        "knowledge_or_decision_record",
        "stale_knowledge_cleanup",
        "improve_error_messages",
        "improve_existing_skill",
        "consolidate_or_simplify_capabilities",
        "remove_conflicting_instructions",
        "improve_context_discovery",
        "reusable_workflow",
        "remove_harness_complexity",
        "context_or_skill_pruning",
        "retry_or_stopping_guardrail",
        "checkpoint_or_handoff_workflow",
        "context_refresh_workflow",
        "fresh_session_protocol",
        "strategy_change_guardrail",
        "model_escalation_guidance",
        "model_or_effort_guidance",
        "targeted_investigation",
    }
)


def classify_enforcement_kind(intervention_type: str) -> str:
    """Distinguish machine-enforced mechanical checks from soft prose/workflow rules."""
    if intervention_type in MECHANICAL_INTERVENTION_TYPES:
        return "mechanical"
    if intervention_type in SOFT_INTERVENTION_TYPES:
        return "soft"
    return "other"


def _safe_rate(numerator: int, denominator: int) -> Optional[float]:
    if denominator <= 0:
        return None
    return round(numerator / float(denominator), 3)


def _fmt_pct(rate: Optional[float], numerator: int, denominator: int) -> str:
    if rate is None:
        return f"n/a ({numerator}/{denominator})"
    return f"{rate * 100:.1f}% ({numerator}/{denominator})"


def _improvement_cutoff_timestamp(imp: Dict[str, Any]) -> str:
    """Return best-available implementation timestamp for post-intervention recurrence comparison."""
    val = imp.get("validation") or {}
    for candidate in (
        imp.get("implemented_at"),
        val.get("regression_verified_at"),
        (imp.get("human_decision") or {}).get("decided_at"),
        imp.get("updated_at"),
        imp.get("created_at"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return ""


def _incident_signals(inc: Dict[str, Any]) -> Dict[str, Set[str]]:
    tax = inc.get("taxonomy") if isinstance(inc.get("taxonomy"), dict) else {}
    failure_modes = {
        m for m in tax.get("failure_modes", []) if m and m not in EPISTEMIC_PLACEHOLDERS
    }
    concerns = {
        c for c in tax.get("concerns", []) if c and c not in EPISTEMIC_PLACEHOLDERS
    }
    gap = str(inc.get("analysis", {}).get("suspected_harness_gap", "")).strip()
    gaps = {gap} if gap and gap not in ("none", "unknown", "unclassified") else set()
    return {"failure_modes": failure_modes, "concerns": concerns, "gaps": gaps}


def _select_recurrence_match_targets(
    imp: Dict[str, Any],
    motivating_incidents: List[Dict[str, Any]],
) -> Tuple[str, Set[str], Set[str]]:
    """Choose the most specific tracking signals to prevent cross-convention false recurrences.

    Precedence:
    1. Specific `custom:<slug>` failure modes (on improvement or motivating incidents) so distinct
       conventions (e.g. custom:no_extra_comments vs custom:class_structure_pattern) never collide
       even if both also carry generic `instruction_drift`.
    2. Explicit non-placeholder `taxonomy.failure_modes` declared on the improvement itself.
    3. Fallback to motivating incidents' failure modes and suspected_harness_gap.
    """
    imp_tax = imp.get("taxonomy") if isinstance(imp.get("taxonomy"), dict) else {}
    imp_fms = {
        m for m in imp_tax.get("failure_modes", []) if m and m not in EPISTEMIC_PLACEHOLDERS
    }
    imp_custom = {m for m in imp_fms if m.startswith("custom:")}

    inc_fms: Set[str] = set()
    inc_gaps: Set[str] = set()
    for inc in motivating_incidents:
        sigs = _incident_signals(inc)
        inc_fms.update(sigs["failure_modes"])
        inc_gaps.update(sigs["gaps"])
    inc_custom = {m for m in inc_fms if m.startswith("custom:")}

    if imp_custom:
        return "specific_custom_failure_mode", imp_custom, set()
    if inc_custom:
        return "specific_custom_failure_mode", inc_custom, set()
    if imp_fms:
        return "explicit_target_failure_mode", imp_fms, set()
    return "motivating_incident_signals", inc_fms, inc_gaps


def _run_git_count(project_root: Path, args: List[str]) -> Optional[int]:
    try:
        res = subprocess.run(
            ["git", *args],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if res.returncode != 0:
        return None
    raw = res.stdout.strip()
    if not raw.isdigit():
        return None
    return int(raw)


def _compute_git_exposure(
    project_root: Path,
    since_iso: str,
    affected_components: List[str],
) -> Dict[str, Any]:
    """Read-only git exposure check distinguishing 'unexposed' from 'actually exercised'."""
    if not since_iso or not (project_root / ".git").exists():
        return {
            "git_available": False,
            "repo_commits_since_fix": None,
            "component_commits_since_fix": None,
            "tracked_components": list(affected_components),
            "exposure_status": "unknown_non_git",
        }

    repo_commits = _run_git_count(
        project_root, ["rev-list", "--count", f"--since={since_iso}", "HEAD"]
    )
    if repo_commits is None:
        return {
            "git_available": False,
            "repo_commits_since_fix": None,
            "component_commits_since_fix": None,
            "tracked_components": list(affected_components),
            "exposure_status": "unknown_non_git",
        }

    # Filter component strings that look like clean relative paths (no flags/spaces)
    clean_paths = [
        c for c in affected_components if c and not c.startswith("-") and " " not in c
    ]
    comp_commits: Optional[int] = None
    if clean_paths:
        comp_commits = _run_git_count(
            project_root,
            ["rev-list", "--count", f"--since={since_iso}", "HEAD", "--", *clean_paths],
        )

    if repo_commits == 0:
        status = "unexposed"
    elif clean_paths and comp_commits == 0:
        status = "repo_wide_exposed_component_unexposed"
    else:
        status = "exposed"

    return {
        "git_available": True,
        "repo_commits_since_fix": repo_commits,
        "component_commits_since_fix": comp_commits,
        "tracked_components": clean_paths,
        "exposure_status": status,
    }


def normalize_period_bounds(
    since: Optional[str] = None,
    until: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Normalize optional YYYY-MM-DD or ISO-8601 UTC bounds into comparable ISO-8601 strings."""
    s = since.strip() if isinstance(since, str) and since.strip() else None
    u = until.strip() if isinstance(until, str) and until.strip() else None
    if s and len(s) == 10 and s[4] == "-" and s[7] == "-":
        s = f"{s}T00:00:00Z"
    if u and len(u) == 10 and u[4] == "-" and u[7] == "-":
        u = f"{u}T23:59:59Z"
    return s, u


def _in_period(ts: Optional[str], since: Optional[str], until: Optional[str]) -> bool:
    if not ts:
        return since is None and until is None
    t = str(ts).strip()
    if since and t < since:
        return False
    if until and t > until:
        return False
    return True


def _has_reached_status(imp: Dict[str, Any], target_status: str) -> bool:
    """True if an improvement currently holds OR historically passed through target_status."""
    if imp.get("status") == target_status:
        return True
    val = imp.get("validation") or {}
    if target_status == "regression_verified":
        if imp.get("status") in ("regression_verified", "observed_effective"):
            return True
        if val.get("regression_verified_at"):
            return True
    if target_status == "implemented":
        if imp.get("status") in _IMPLEMENTED_OR_BEYOND or imp.get("implemented_at"):
            return True
    if target_status == "observed_effective":
        if val.get("effectiveness_verdict") == "effective":
            return True
    for entry in imp.get("status_history") or []:
        if isinstance(entry, dict) and entry.get("status") == target_status:
            return True
    return False


def _compute_git_commits_in_period(
    project_root: Path,
    since: Optional[str],
    until: Optional[str],
) -> Optional[int]:
    if not (project_root / ".git").exists():
        return None
    args = ["rev-list", "--count"]
    if since:
        args.append(f"--since={since}")
    if until:
        args.append(f"--until={until}")
    args.append("HEAD")
    return _run_git_count(project_root, args)


def compute_task_outcomes_summary(
    tasks: List[Dict[str, Any]],
    active_incidents_count: int,
    *,
    project_root: Optional[Path] = None,
    since: Optional[str] = None,
    until: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute denominator-backed engineering outcome rates without dropping abandoned tasks or fabricating missing data."""
    by_outcome: Dict[str, int] = {k: 0 for k in TASK_OUTCOMES}
    sampling_modes: Counter = Counter()
    agents: Counter = Counter()
    models: Counter = Counter()
    categories: Counter = Counter()
    complexities: Counter = Counter()
    hil_versions: Counter = Counter()
    harness_revs: Counter = Counter()

    fp_true = 0
    fp_false = 0
    fp_unknown = 0

    hc_values: List[int] = []
    hc_missing = 0

    measured_tok_tasks = 0
    estimated_tok_tasks = 0
    quota_obs_tasks = 0
    duration_tasks = 0
    missing_usage_tasks = 0
    measured_total_tokens_sum = 0
    measured_successful_tokens: List[int] = []

    for t in tasks:
        out = str(t.get("outcome", "unknown"))
        if out not in by_outcome:
            out = "unknown"
        by_outcome[out] += 1

        sampling_modes[str(t.get("sampling_mode", "unknown"))] += 1
        agents[str(t.get("coding_agent", "unknown"))] += 1
        mdl = str(t.get("model", "")).strip() or "unknown"
        models[mdl] += 1
        categories[str(t.get("task_category", "unknown"))] += 1
        complexities[str(t.get("task_complexity", "unknown"))] += 1
        if t.get("hil_version"):
            hil_versions[str(t["hil_version"])] += 1
        if t.get("harness_revision"):
            harness_revs[str(t["harness_revision"])] += 1

        fp = t.get("first_pass_success")
        if fp is True:
            fp_true += 1
        elif fp is False or out in (
            "completed_with_rework",
            "failed",
            "abandoned",
            "interrupted_by_resource_limit",
        ):
            fp_false += 1
        else:
            fp_unknown += 1

        hc = t.get("human_corrections")
        if isinstance(hc, int) and not isinstance(hc, bool):
            hc_values.append(hc)
        else:
            hc_missing += 1

        res = t.get("resource_evidence") if isinstance(t.get("resource_evidence"), dict) else None
        has_any_usage = False
        if res:
            mt = res.get("measured_tokens") or {}
            mt_total = mt.get("total")
            if mt_total is None and mt.get("input") is not None and mt.get("output") is not None:
                mt_total = int(mt["input"]) + int(mt["output"])
            if mt_total is not None:
                measured_tok_tasks += 1
                measured_total_tokens_sum += int(mt_total)
                if out in ("completed_cleanly", "completed_with_rework"):
                    measured_successful_tokens.append(int(mt_total))
                has_any_usage = True
            et = res.get("estimated_tokens") or {}
            if et.get("total") is not None:
                estimated_tok_tasks += 1
                has_any_usage = True
            if str(res.get("observed_quota_consumption", "")).strip():
                quota_obs_tasks += 1
                has_any_usage = True
            if res.get("execution_duration_seconds") is not None:
                duration_tasks += 1
                has_any_usage = True
        if not has_any_usage:
            missing_usage_tasks += 1

    total_logged = len(tasks)
    unknown_outcome = by_outcome["unknown"]
    known_outcome = total_logged - unknown_outcome
    succeeded = by_outcome["completed_cleanly"] + by_outcome["completed_with_rework"]
    abandoned_count = by_outcome["abandoned"]
    failed_or_interrupted = by_outcome["failed"] + by_outcome["interrupted_by_resource_limit"]
    known_fp = fp_true + fp_false

    avg_hc: Optional[float] = (
        round(sum(hc_values) / float(len(hc_values)), 3) if hc_values else None
    )
    avg_measured_tokens_per_successful_task: Optional[float] = (
        round(sum(measured_successful_tokens) / float(len(measured_successful_tokens)), 1)
        if measured_successful_tokens
        else None
    )

    git_commits = (
        _compute_git_commits_in_period(project_root, since, until)
        if project_root is not None
        else None
    )
    if total_logged == 0:
        coverage_status = "no_tasks_logged"
    elif git_commits is None:
        coverage_status = "unknown_non_git"
    elif git_commits > 0 and total_logged < max(3, git_commits // 4):
        coverage_status = "sparse_or_partial"
    else:
        coverage_status = "observed_sample"

    return {
        "total_logged": total_logged,
        "known_outcome_count": known_outcome,
        "unknown_outcome_count": unknown_outcome,
        "by_outcome": by_outcome,
        "task_success_rate": _safe_rate(succeeded, known_outcome),
        "task_success_numerator": succeeded,
        "task_success_denominator": known_outcome,
        "abandoned_included_in_denominator": abandoned_count,
        "failed_or_interrupted_count": failed_or_interrupted,
        "first_pass_success_rate": _safe_rate(fp_true, known_fp),
        "first_pass_numerator": fp_true,
        "first_pass_denominator": known_fp,
        "first_pass_unknown_count": fp_unknown,
        "incidents_per_task": _safe_rate(active_incidents_count, total_logged),
        "human_corrections_per_task": avg_hc,
        "human_corrections_sample_size": len(hc_values),
        "human_corrections_missing_count": hc_missing,
        "usage_coverage": {
            "measured_token_tasks": measured_tok_tasks,
            "estimated_token_tasks": estimated_tok_tasks,
            "quota_observation_tasks": quota_obs_tasks,
            "duration_recorded_tasks": duration_tasks,
            "missing_usage_tasks": missing_usage_tasks,
            "measured_tokens_per_successful_task_avg": avg_measured_tokens_per_successful_task,
            "measured_successful_task_sample_size": len(measured_successful_tokens),
            "note": "Measured tokens, estimated tokens, quota observations, and duration are never combined into one metric.",
        },
        "coverage": {
            "coverage_status": coverage_status,
            "git_commits_in_period": git_commits,
            "logged_tasks_to_git_commits_ratio": (
                round(total_logged / float(git_commits), 3)
                if git_commits and git_commits > 0
                else None
            ),
            "sampling_mode_breakdown": dict(sorted(sampling_modes.items())),
        },
        "comparability_profile": {
            "coding_agents": dict(sorted(agents.items())),
            "models": dict(sorted(models.items())),
            "task_categories": dict(sorted(categories.items())),
            "task_complexities": dict(sorted(complexities.items())),
            "hil_versions": dict(sorted(hil_versions.items())),
            "harness_revisions": dict(sorted(harness_revs.items())),
        },
    }


def build_metrics_report(
    store: ProjectStore,
    *,
    since: Optional[str] = None,
    until: Optional[str] = None,
    include_usage: bool = True,
    sync_usage: bool = False,
    claude_projects_dir: Optional[Path] = None,
    antigravity_brain_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute read-only repo harness & HIL self-evaluation metrics without creating `.harness-loop/`."""
    from .usage import (
        aggregate_usage_sessions,
        collect_project_usage_sessions,
        compare_usage_before_after,
        detect_usage_signals,
        sync_usage_snapshots,
    )

    norm_since, norm_until = normalize_period_bounds(since, until)

    usage_sync_result: Optional[Dict[str, Any]] = None
    all_usage_sessions: List[Dict[str, Any]] = []
    period_usage_sessions: List[Dict[str, Any]] = []
    usage_warnings: List[str] = []
    usage_source_counts: Dict[str, int] = {"live_discovered": 0, "snapshots_loaded": 0, "merged_in_period": 0}
    if include_usage:
        if sync_usage:
            usage_sync_result = sync_usage_snapshots(
                store,
                claude_projects_dir=claude_projects_dir,
                antigravity_brain_dir=antigravity_brain_dir,
            )
        all_usage_sessions, usage_warnings, all_src = collect_project_usage_sessions(
            store,
            claude_projects_dir=claude_projects_dir,
            antigravity_brain_dir=antigravity_brain_dir,
        )
        period_usage_sessions = [
            s
            for s in all_usage_sessions
            if _in_period(s.get("ended_at") or s.get("started_at"), norm_since, norm_until)
        ]
        usage_source_counts = {
            "live_discovered": all_src["live_discovered"],
            "snapshots_loaded": all_src["snapshots_loaded"],
            "merged_in_period": len(period_usage_sessions),
        }

    all_incidents = store.list_incidents()
    all_improvements = store.list_improvements()
    all_tasks = store.list_tasks()
    all_feedback = store.list_observer_feedback()

    incidents = [
        i for i in all_incidents if _in_period(i.get("timestamp"), norm_since, norm_until)
    ]
    improvements = [
        imp for imp in all_improvements if _in_period(imp.get("created_at"), norm_since, norm_until)
    ]
    tasks = [t for t in all_tasks if _in_period(t.get("timestamp"), norm_since, norm_until)]
    feedback = [f for f in all_feedback if _in_period(f.get("timestamp"), norm_since, norm_until)]

    incidents_by_id = {inc["incident_id"]: inc for inc in all_incidents}
    meta = store.get_project_meta() or {}
    observe_mode_info = store.get_observe_mode()
    observe_mode = observe_mode_info["mode"]
    mode_history = [
        h
        for h in meta.get("observe_mode_history", [])
        if isinstance(h, dict) and _in_period(h.get("timestamp"), norm_since, norm_until)
    ]

    total_incidents = len(incidents)
    dismissed = [i for i in incidents if i.get("resolution_status") == "dismissed"]
    duplicates = [i for i in incidents if i.get("resolution_status") == "duplicate"]
    active = [i for i in incidents if i.get("resolution_status") not in ("dismissed", "duplicate")]
    open_incs = [i for i in active if i.get("resolution_status") == "open"]
    resolved_incs = [i for i in active if i.get("resolution_status") == "resolved"]
    no_change_incs = [i for i in active if i.get("resolution_status") == "triaged_no_harness_change"]

    # Monthly trend (active incidents)
    monthly: Counter = Counter()
    fm_counts: Counter = Counter()
    concern_counts: Counter = Counter()
    unclassified_count = 0

    inv_auto = 0
    inv_manual = 0
    inv_unknown = 0
    open_unverified_rc = 0

    for inc in incidents:
        src = inc.get("invocation_source")
        if src == "auto":
            inv_auto += 1
        elif src == "manual":
            inv_manual += 1
        else:
            inv_unknown += 1

    for inc in active:
        ts = str(inc.get("timestamp", ""))
        if len(ts) >= 7:
            monthly[ts[:7]] += 1

        sigs = _incident_signals(inc)
        if not sigs["failure_modes"] and not sigs["concerns"]:
            unclassified_count += 1
        for fm in sigs["failure_modes"]:
            fm_counts[fm] += 1
        for c in sigs["concerns"]:
            concern_counts[c] += 1

        if inc.get("resolution_status") in ("open", "linked_to_improvement"):
            rc_status = inc.get("analysis", {}).get("root_cause_status")
            if rc_status in ("unverified", "hypothesis"):
                open_unverified_rc += 1

    # Improvement lifecycle metrics (fixes funnel loss when a verified improvement is later rolled back)
    total_proposed = len(improvements)
    decided = [
        imp
        for imp in improvements
        if (imp.get("human_decision") or {}).get("decision") in ("approved", "rejected", "deferred")
    ]
    approved = [
        imp
        for imp in improvements
        if (imp.get("human_decision") or {}).get("decision") == "approved"
    ]
    rejected = [
        imp
        for imp in improvements
        if (imp.get("human_decision") or {}).get("decision") == "rejected"
    ]
    deferred = [
        imp
        for imp in improvements
        if (imp.get("human_decision") or {}).get("decision") == "deferred"
    ]
    implemented_or_beyond = [
        imp for imp in improvements if _has_reached_status(imp, "implemented")
    ]
    regression_verified = [
        imp for imp in improvements if _has_reached_status(imp, "regression_verified")
    ]
    observed_effective = [
        imp for imp in improvements if imp.get("status") == "observed_effective"
    ]
    partially_effective = [
        imp for imp in improvements if imp.get("status") == "partially_effective"
    ]
    ineffective_imps = [imp for imp in improvements if imp.get("status") == "ineffective"]
    harmful_imps = [imp for imp in improvements if imp.get("status") == "harmful"]
    adapted_imps = [imp for imp in improvements if imp.get("status") == "adapted"]
    removed_imps = [imp for imp in improvements if imp.get("status") == "removed"]
    rolled_back = [imp for imp in improvements if imp.get("status") == "rolled_back"]

    # Level D — Experience Utilization (read-only from canonical IMP-* records)
    imps_reusing_history = [
        imp["improvement_id"]
        for imp in improvements
        if (imp.get("problem") or {}).get("prior_experience_refs")
    ]
    unique_prior_refs = sorted(
        {
            ref
            for imp in improvements
            for ref in ((imp.get("problem") or {}).get("prior_experience_refs") or [])
            if ref
        }
    )
    simplification_or_removal_imps = [
        imp["improvement_id"]
        for imp in implemented_or_beyond
        if imp.get("outcome_type") in ("remove_ineffective_capability", "consolidate_or_simplify")
        or imp.get("intervention_type")
        in (
            "remove_harness_complexity",
            "remove_conflicting_instructions",
            "context_or_skill_pruning",
            "consolidate_or_simplify_capabilities",
            "stale_knowledge_cleanup",
        )
    ]

    anti_bloat_warned_ids = [
        imp["improvement_id"]
        for imp in improvements
        if evaluate_proposal_proportion(imp, all_incidents, historical_improvements=all_improvements)
    ]

    # Post-intervention recurrence, enforcement strength, cost tradeoffs & git exposure tracking
    post_intervention_recurrence: List[Dict[str, Any]] = []
    enforcement_counts: Counter = Counter()
    overhead_removal_candidates: List[str] = []

    for imp in implemented_or_beyond:
        if imp.get("status") in ("rolled_back", "removed"):
            continue
        cutoff = _improvement_cutoff_timestamp(imp)
        motivating_ids = list(imp.get("motivating_incidents", []))
        motivating_id_set = set(motivating_ids)
        motivating_records = [
            incidents_by_id[mid] for mid in motivating_ids if mid in incidents_by_id
        ]

        strategy, target_fms, target_gaps = _select_recurrence_match_targets(
            imp, motivating_records
        )

        # Collect affected components from motivating incidents for localized exposure check
        affected_comps: List[str] = []
        for mrec in motivating_records:
            for comp in mrec.get("facts", {}).get("affected_components", []):
                if comp and comp not in affected_comps:
                    affected_comps.append(comp)

        post_matches: List[str] = []
        post_match_by_agent: Counter = Counter()
        post_validation_recurrences: List[str] = []
        val = imp.get("validation") or {}
        rw_obs_at = str(val.get("real_world_observed_at") or "").strip()

        if cutoff and (target_fms or target_gaps):
            for inc in active:
                iid = inc["incident_id"]
                if iid in motivating_id_set:
                    continue
                inc_ts = str(inc.get("timestamp", ""))
                if not inc_ts or inc_ts <= cutoff:
                    continue
                sigs = _incident_signals(inc)
                if (target_fms and (sigs["failure_modes"] & target_fms)) or (
                    target_gaps and (sigs["gaps"] & target_gaps)
                ):
                    post_matches.append(iid)
                    post_match_by_agent[str(inc.get("coding_agent", "unknown"))] += 1
                    if imp.get("status") == "observed_effective" and rw_obs_at and inc_ts > rw_obs_at:
                        post_validation_recurrences.append(iid)

        int_type = str(imp.get("intervention_type", "other"))
        enforcement_kind = classify_enforcement_kind(int_type)
        enforcement_counts[enforcement_kind] += 1

        exposure = _compute_git_exposure(store.project_root, cutoff, affected_comps)
        cost_impact = str(val.get("observed_cost_impact", "unknown"))
        cost_note = str(val.get("cost_impact_note", "")).strip()
        verdict = str(val.get("effectiveness_verdict", "pending"))

        escalation_hint: Optional[str] = None
        if enforcement_kind == "soft" and post_matches:
            escalation_hint = (
                "Soft rule recurred after implementation; consider upgrading to a mechanical check "
                "(linter, structural test, or project CLI gate) instead of adding more prose rules."
            )

        cost_tradeoff_warning: Optional[str] = None
        if cost_impact == "increased":
            if imp.get("status") in ("ineffective", "harmful") or verdict in ("ineffective", "harmful") or post_matches:
                cost_tradeoff_warning = (
                    "Overhead exceeds demonstrated benefit (cost increased and failure recurred or verdict is ineffective/harmful); "
                    "consider rolling back or removing this intervention."
                )
                overhead_removal_candidates.append(imp["improvement_id"])
            else:
                cost_tradeoff_warning = (
                    "Correctness/verification benefit observed alongside increased resource/maintenance cost; "
                    "review whether the ongoing overhead is justified."
                )

        usage_ba: Optional[Dict[str, Any]] = None
        if cutoff and all_usage_sessions:
            ba = compare_usage_before_after(all_usage_sessions, cutoff)
            if ba["before"]["sessions"] > 0 or ba["after"]["sessions"] > 0:
                usage_ba = ba

        post_intervention_recurrence.append(
            {
                "improvement_id": imp["improvement_id"],
                "status": imp["status"],
                "effectiveness_verdict": verdict,
                "intervention_type": int_type,
                "enforcement_kind": enforcement_kind,
                "implemented_at": cutoff or None,
                "baseline_incident_count": len(motivating_id_set),
                "matching_strategy": strategy,
                "tracked_failure_modes": sorted(target_fms),
                "tracked_gaps": sorted(target_gaps),
                "post_fix_recurrence_count": len(post_matches),
                "post_fix_incident_ids": post_matches,
                "post_fix_recurrence_by_agent": dict(sorted(post_match_by_agent.items())),
                "regressed_after_validation": bool(post_validation_recurrences),
                "post_validation_recurrence_ids": post_validation_recurrences,
                "observed_cost_impact": cost_impact,
                "cost_impact_note": cost_note,
                "cost_tradeoff_warning": cost_tradeoff_warning,
                "exposure": exposure,
                "usage_before_after": usage_ba,
                "escalation_hint": escalation_hint,
            }
        )

    # Task denominator & engineering outcomes
    task_summary = compute_task_outcomes_summary(
        tasks,
        len(active),
        project_root=store.project_root,
        since=norm_since,
        until=norm_until,
    )

    # Independent observer quality signals (missed incidents, spot checks, mode transitions)
    standalone_missed = sum(
        int(f.get("missed_count") or 1)
        for f in feedback
        if f.get("feedback_type") == "missed_incident"
    )
    standalone_fp = sum(
        int(f.get("noisy_count") or 1)
        for f in feedback
        if f.get("feedback_type") == "false_positive"
    )
    spot_caught = sum(
        int(f.get("caught_count") or 0)
        for f in feedback
        if f.get("feedback_type") == "session_spot_check"
    )
    spot_missed = sum(
        int(f.get("missed_count") or 0)
        for f in feedback
        if f.get("feedback_type") == "session_spot_check"
    )
    spot_noisy = sum(
        int(f.get("noisy_count") or 0)
        for f in feedback
        if f.get("feedback_type") == "session_spot_check"
    )
    total_missed_reported = standalone_missed + spot_missed
    spot_check_recall = _safe_rate(spot_caught, spot_caught + spot_missed)
    spot_check_precision = _safe_rate(spot_caught, spot_caught + spot_noisy)

    observer_health_warnings: List[str] = []
    if observe_mode != "auto":
        observer_health_warnings.append(
            f"Project observe_mode is '{observe_mode}' (auto-observation disabled); "
            "low or declining incident counts may reflect reduced observation coverage rather than harness improvement."
        )
    if total_incidents == 0 and (
        task_summary["coverage"]["coverage_status"] != "observed_sample" or observe_mode != "auto"
    ):
        observer_health_warnings.append(
            "Zero incidents recorded with incomplete or unverified observation coverage; "
            "do not interpret 0 incidents as proof of zero failures."
        )
    if total_missed_reported > 0:
        if spot_check_recall is not None and spot_check_recall < 0.5:
            observer_health_warnings.append(
                f"Low observer recall on reviewed spot checks ({spot_caught}/{spot_caught + spot_missed}); "
                "fewer recorded incidents may be caused by observer degradation."
            )
        elif total_missed_reported >= max(2, inv_auto):
            observer_health_warnings.append(
                f"{total_missed_reported} missed incident(s) reported vs {inv_auto} auto-captured incident(s); "
                "possible observer degradation or coverage gap."
            )
    if any(h.get("to_mode") in ("manual", "off") for h in mode_history):
        observer_health_warnings.append(
            "Observe mode was downgraded to 'manual' or 'off' during this period; "
            "compare incident counts carefully and check whether observer friction caused the change."
        )

    known_invocations = inv_auto + inv_manual
    triaged_or_resolved = len(resolved_incs) + len(no_change_incs)

    sample_warnings: List[str] = []
    if len(active) < 5:
        sample_warnings.append(
            f"Only {len(active)} active incident(s) recorded (<5); treat repo trends as an early baseline, not statistical proof."
        )
    if len(implemented_or_beyond) < 2:
        sample_warnings.append(
            f"Only {len(implemented_or_beyond)} implemented improvement(s) (<2); effective/rollback rates need more completed cycles."
        )

    integrity_warnings: List[str] = list(observer_health_warnings)
    if task_summary["total_logged"] == 0 and len(active) > 0:
        integrity_warnings.append(
            "No task outcome denominator logged (`hil task log`); raw incident counts cannot separate volume changes from quality changes."
        )
    if task_summary["coverage"]["coverage_status"] == "sparse_or_partial":
        integrity_warnings.append(
            f"Sparse task coverage ({task_summary['total_logged']} logged task(s) vs "
            f"{task_summary['coverage']['git_commits_in_period']} git commit(s)); "
            "do not treat logged tasks as representative of all repository development."
        )
    if task_summary["unknown_outcome_count"] > 0:
        integrity_warnings.append(
            f"{task_summary['unknown_outcome_count']} task(s) have outcome='unknown' and are excluded from success-rate denominator (reported explicitly as missingness)."
        )
    if overhead_removal_candidates:
        integrity_warnings.append(
            "Improvement(s) flagged for review/removal because overhead increased without clear benefit: "
            + ", ".join(overhead_removal_candidates)
        )

    usage_agg = aggregate_usage_sessions(period_usage_sessions) if include_usage else None
    usage_sigs = detect_usage_signals(usage_agg, period_usage_sessions) if usage_agg else []

    return {
        "metric_definition_version": METRIC_DEFINITION_VERSION,
        "measurement_period": {"since": norm_since, "until": norm_until},
        "project_id": store.get_project_id(),
        "project_root": str(store.project_root),
        "store_initialized": store.is_initialized(),
        "observe_mode": observe_mode,
        "repo_harness_effectiveness": {
            "incident_counts": {
                "total": total_incidents,
                "active": len(active),
                "open": len(open_incs),
                "resolved": len(resolved_incs),
                "triaged_no_harness_change": len(no_change_incs),
                "dismissed": len(dismissed),
                "duplicate": len(duplicates),
                "unclassified_active": unclassified_count,
            },
            "monthly_active_incidents": dict(sorted(monthly.items())),
            "top_failure_modes": [
                {"failure_mode": k, "count": v} for k, v in fm_counts.most_common(8)
            ],
            "top_concerns": [
                {"concern": k, "count": v} for k, v in concern_counts.most_common(8)
            ],
            "improvement_outcomes": {
                "proposed": total_proposed,
                "decided": len(decided),
                "approved": len(approved),
                "rejected": len(rejected),
                "deferred": len(deferred),
                "implemented_or_beyond": len(implemented_or_beyond),
                "regression_verified": len(regression_verified),
                "observed_effective": len(observed_effective),
                "partially_effective": len(partially_effective),
                "ineffective": len(ineffective_imps),
                "harmful": len(harmful_imps),
                "adapted": len(adapted_imps),
                "removed": len(removed_imps),
                "rolled_back": len(rolled_back),
                "overhead_removal_candidates": overhead_removal_candidates,
                "enforcement_mix_active": {
                    "mechanical": enforcement_counts["mechanical"],
                    "soft": enforcement_counts["soft"],
                    "other": enforcement_counts["other"],
                },
                "observed_effective_rate": _safe_rate(
                    len(observed_effective), len(implemented_or_beyond)
                ),
                "rollback_rate": _safe_rate(len(rolled_back), len(implemented_or_beyond)),
                "ineffective_or_removed_rate": _safe_rate(
                    len(ineffective_imps) + len(harmful_imps) + len(removed_imps) + len(rolled_back),
                    len(implemented_or_beyond),
                ),
                "simplification_or_removal_implemented": len(simplification_or_removal_imps),
            },
            "experience_utilization": {
                "improvements_referencing_prior_experience": len(imps_reusing_history),
                "referencing_improvement_ids": imps_reusing_history,
                "unique_prior_experience_refs": unique_prior_refs,
                "unsuccessful_interventions_preserved": (
                    len(ineffective_imps) + len(harmful_imps) + len(rolled_back) + len(removed_imps)
                ),
                "note": "Referencing historical interventions tracks experience utilization (Level D); it does not by itself prove causal effectiveness.",
            },
            "post_intervention_recurrence": post_intervention_recurrence,
        },
        "engineering_outcomes": task_summary,
        "ai_usage_telemetry": (
            {
                "sources": usage_source_counts,
                "sync_result": usage_sync_result,
                "summary": usage_agg,
                "signals": usage_sigs,
                "warnings": usage_warnings,
            }
            if usage_agg is not None
            else None
        ),
        "hil_self_effectiveness": {
            "noise_rate_dismissed": _safe_rate(len(dismissed), total_incidents),
            "duplicate_rate": _safe_rate(len(duplicates), total_incidents),
            "invocation_source_breakdown": {
                "auto": inv_auto,
                "manual": inv_manual,
                "unknown_legacy": inv_unknown,
                "auto_capture_share": _safe_rate(inv_auto, known_invocations),
            },
            "proposal_approval_rate": _safe_rate(len(approved), len(decided)),
            "no_harness_change_share": _safe_rate(len(no_change_incs), triaged_or_resolved),
            "open_unverified_root_cause_count": open_unverified_rc,
            "anti_bloat_warned_improvements": anti_bloat_warned_ids,
            "observer_quality": {
                "feedback_records_count": len(feedback),
                "reported_missed_incidents": total_missed_reported,
                "reported_false_positives": standalone_fp + spot_noisy,
                "spot_check_caught": spot_caught,
                "spot_check_missed": spot_missed,
                "spot_check_noisy": spot_noisy,
                "reviewed_spot_check_recall": spot_check_recall,
                "reviewed_spot_check_precision": spot_check_precision,
                "recall_scope_note": "Recall/precision estimates apply ONLY to explicitly reviewed spot checks and user-reported feedback, never full unreviewed development activity.",
                "observe_mode_transitions": mode_history,
                "observer_health_warnings": observer_health_warnings,
            },
        },
        "evidence_sufficiency": {
            "sample_size_warnings": sample_warnings,
            "integrity_and_coverage_warnings": integrity_warnings,
            "blind_spots": [
                "False negatives (missed failures): automated metrics cannot count failures that were never captured. Record missed detections or periodic spot checks via `hil feedback add`.",
                "External confounders: fewer incidents can reflect task mix, developer familiarity, or upstream model changes. Validate major harness edits by replaying 3-5 real past incidents before vs. after.",
                "Convention specificity: tag distinct recurring conventions with `custom:<slug>` failure modes (e.g. `custom:no_extra_comments`) so separate rules do not cross-contaminate recurrence counts.",
            ],
        },
    }


def _format_exposure_summary(exp: Dict[str, Any]) -> str:
    st = exp.get("exposure_status", "unknown_non_git")
    rc = exp.get("repo_commits_since_fix")
    cc = exp.get("component_commits_since_fix")
    if st == "unexposed":
        return "exposure=`unexposed` (0 commits since fix — not yet exercised)"
    if st == "repo_wide_exposed_component_unexposed":
        return f"exposure=`repo_wide_only` ({rc} repo commit(s), 0 touching old component)"
    if st == "exposed":
        if cc is not None:
            return f"exposure=`exposed` ({rc} repo commit(s), {cc} touching affected component(s))"
        return f"exposure=`exposed` ({rc} repo commit(s) since fix)"
    return "exposure=`unknown` (non-git workspace)"


def format_metrics_markdown(report: Dict[str, Any]) -> str:
    repo_eff = report["repo_harness_effectiveness"]
    inc_c = repo_eff["incident_counts"]
    imp_o = repo_eff["improvement_outcomes"]
    enf_m = imp_o["enforcement_mix_active"]
    eng_o = report.get("engineering_outcomes", {})
    hil_eff = report["hil_self_effectiveness"]
    inv_b = hil_eff["invocation_source_breakdown"]
    obs_q = hil_eff.get("observer_quality", {})
    suff = report["evidence_sufficiency"]
    period = report.get("measurement_period", {})
    period_str = (
        f"{period.get('since') or 'start'} .. {period.get('until') or 'now'}"
        if (period.get("since") or period.get("until"))
        else "all-time"
    )

    lines: List[str] = [
        f"# Harness Effectiveness Metrics: `{report['project_id']}`",
        "",
        f"- **Store initialized:** `{report['store_initialized']}` | **Project observe mode:** `{report['observe_mode']}` | **Period:** `{period_str}` | **Metric def:** `v{report.get('metric_definition_version', '1.0')}`",
        "",
        "## 1. Is This Repository's Harness Improving?",
        f"- **Incidents:** total={inc_c['total']}, active={inc_c['active']}, open={inc_c['open']}, "
        f"resolved={inc_c['resolved']}, no_harness_change={inc_c['triaged_no_harness_change']}, "
        f"unclassified={inc_c['unclassified_active']}",
        f"- **Improvements:** proposed={imp_o['proposed']}, implemented={imp_o['implemented_or_beyond']}, "
        f"regression_verified={imp_o['regression_verified']}, observed_effective={imp_o['observed_effective']}, "
        f"partially_effective={imp_o.get('partially_effective', 0)}, ineffective={imp_o.get('ineffective', 0)}, "
        f"harmful={imp_o.get('harmful', 0)}, adapted={imp_o.get('adapted', 0)}, "
        f"removed={imp_o.get('removed', 0)}, rolled_back={imp_o['rolled_back']} "
        f"(active mix: mechanical={enf_m['mechanical']}, soft={enf_m['soft']})",
        f"- **Experience utilization (Level D):** {repo_eff.get('experience_utilization', {}).get('improvements_referencing_prior_experience', 0)} "
        f"improvement(s) referenced prior history ({len(repo_eff.get('experience_utilization', {}).get('unique_prior_experience_refs', []))} unique prior ref(s)); "
        f"simplification/removal implemented={imp_o.get('simplification_or_removal_implemented', 0)}",
        f"- **Observed effective rate:** {_fmt_pct(imp_o['observed_effective_rate'], imp_o['observed_effective'], imp_o['implemented_or_beyond'])}",
        f"- **Rollback rate:** {_fmt_pct(imp_o['rollback_rate'], imp_o['rolled_back'], imp_o['implemented_or_beyond'])}",
    ]

    if repo_eff["monthly_active_incidents"]:
        trend = ", ".join(
            f"`{m}`={cnt}" for m, cnt in repo_eff["monthly_active_incidents"].items()
        )
        lines.append(f"- **Monthly active incident trend:** {trend}")

    if repo_eff["top_failure_modes"]:
        top_fm = ", ".join(
            f"`{x['failure_mode']}` ({x['count']})" for x in repo_eff["top_failure_modes"][:5]
        )
        lines.append(f"- **Top failure modes:** {top_fm}")

    lines.extend(["", "### Post-Intervention Recurrence & Exposure"])
    recur = repo_eff["post_intervention_recurrence"]
    if recur:
        for row in recur:
            sigs = ", ".join(row["tracked_failure_modes"] + row["tracked_gaps"]) or "untagged"
            rec_ids = (
                f" ({', '.join(row['post_fix_incident_ids'])})"
                if row["post_fix_incident_ids"]
                else ""
            )
            exp_txt = _format_exposure_summary(row["exposure"])
            cost_txt = f" | cost=`{row['observed_cost_impact']}`" if row.get("observed_cost_impact") not in (None, "unknown") else ""
            reg_txt = " [REGRESSED AFTER VALIDATION]" if row.get("regressed_after_validation") else ""
            lines.append(
                f"- `{row['improvement_id']}` [{row['status']} | enforcement=`{row['enforcement_kind']}` / `{row['intervention_type']}`{cost_txt}] "
                f"signals=[{sigs}] | {exp_txt} -> post-fix recurrences: **{row['post_fix_recurrence_count']}**{rec_ids}{reg_txt}"
            )
            if row.get("escalation_hint"):
                lines.append(f"  - *Hint:* {row['escalation_hint']}")
            if row.get("cost_tradeoff_warning"):
                lines.append(f"  - *Cost trade-off:* {row['cost_tradeoff_warning']}")
    else:
        lines.append("- No implemented improvements to evaluate yet.")

    if eng_o:
        cov = eng_o.get("coverage", {})
        usage_c = eng_o.get("usage_coverage", {})
        lines.extend(
            [
                "",
                "## 2. Engineering Outcomes & Task Denominator",
                f"- **Logged tasks:** {eng_o['total_logged']} (known outcomes={eng_o['known_outcome_count']}, unknown={eng_o['unknown_outcome_count']}, abandoned={eng_o['abandoned_included_in_denominator']}, failed/interrupted={eng_o['failed_or_interrupted_count']})",
                f"- **Task success rate (abandoned/failed included in denominator):** {_fmt_pct(eng_o['task_success_rate'], eng_o['task_success_numerator'], eng_o['task_success_denominator'])}",
                f"- **First-pass success rate:** {_fmt_pct(eng_o['first_pass_success_rate'], eng_o['first_pass_numerator'], eng_o['first_pass_denominator'])} (unknown={eng_o['first_pass_unknown_count']})",
                f"- **Active incidents per logged task:** {eng_o['incidents_per_task'] if eng_o['incidents_per_task'] is not None else 'n/a (0 tasks logged)'}",
                f"- **Human corrections per task:** {eng_o['human_corrections_per_task'] if eng_o['human_corrections_per_task'] is not None else 'n/a'} (n={eng_o['human_corrections_sample_size']}, missing={eng_o['human_corrections_missing_count']})",
                f"- **Coverage:** `{cov.get('coverage_status', 'unknown')}` (git commits in period={cov.get('git_commits_in_period')}, usage recorded on {eng_o['total_logged'] - usage_c.get('missing_usage_tasks', 0)}/{eng_o['total_logged']} task(s))",
            ]
        )

    ai_u = report.get("ai_usage_telemetry")
    if isinstance(ai_u, dict) and isinstance(ai_u.get("summary"), dict):
        us = ai_u["summary"]
        if us.get("sessions_count", 0) > 0:
            toks = us["tokens"]
            avg = us["averages_per_session"]
            cost_s = (
                f"${us['cost_usd_known_total']:.4f}"
                if us.get("cost_usd_known_total") is not None
                else "n/a"
            )
            lines.extend(
                [
                    "",
                    "### AI Usage, Tool, Web Search & MCP Telemetry (Provider Logs + Snapshots)",
                    f"- **Sessions:** {us['sessions_count']} (turns={us['turns_total']}, avg tools/session={avg['tool_calls']})",
                    f"- **Measured tokens:** total_io={toks['total']:,} (input={toks['input']:,}, output={toks['output']:,}, cache_read={toks['cache_read']:,}) | **Cost (USD):** {cost_s}",
                    f"- **Tool / Web / MCP calls:** tools={us['tool_calls_total']:,} (failed={us['tool_calls_failed']}), "
                    f"web_search={us['web_search_requests']}, web_fetch={us['web_fetch_requests']}, "
                    f"mcp={us['mcp_calls_total']}, subagents={us['subagent_sessions_total']}",
                ]
            )
            if us.get("by_mcp_server"):
                mcp_s = ", ".join(f"`{m['server']}`={m['calls']}" for m in us["by_mcp_server"][:6])
                lines.append(f"- **MCP servers:** {mcp_s}")

    lines.extend(
        [
            "",
            "## 3. Is `hil` Itself Helping or Creating Noise?",
            f"- **Noise rate (dismissed):** {_fmt_pct(hil_eff['noise_rate_dismissed'], inc_c['dismissed'], inc_c['total'])}",
            f"- **Duplicate rate:** {_fmt_pct(hil_eff['duplicate_rate'], inc_c['duplicate'], inc_c['total'])}",
            f"- **Auto vs. Manual capture share:** {_fmt_pct(inv_b['auto_capture_share'], inv_b['auto'], inv_b['auto'] + inv_b['manual'])} "
            f"(auto={inv_b['auto']}, manual={inv_b['manual']}, legacy_unknown={inv_b['unknown_legacy']})",
            f"- **Observer feedback (independent signals):** reported_missed={obs_q.get('reported_missed_incidents', 0)}, "
            f"spot_check_recall={_fmt_pct(obs_q.get('reviewed_spot_check_recall'), obs_q.get('spot_check_caught', 0), obs_q.get('spot_check_caught', 0) + obs_q.get('spot_check_missed', 0))}",
            f"- **Proposal approval rate:** {_fmt_pct(hil_eff['proposal_approval_rate'], imp_o['approved'], imp_o['decided'])}",
            f"- **No-harness-change discipline:** {_fmt_pct(hil_eff['no_harness_change_share'], inc_c['triaged_no_harness_change'], inc_c['resolved'] + inc_c['triaged_no_harness_change'])}",
            f"- **Open unverified hypotheses:** {hil_eff['open_unverified_root_cause_count']}",
            f"- **Proposals with anti-bloat warnings:** {len(hil_eff['anti_bloat_warned_improvements'])}",
        ]
    )

    lines.extend(["", "## 4. Evidence Sufficiency, Coverage & Blind Spots"])
    for w in suff["sample_size_warnings"]:
        lines.append(f"- **Sample-size note:** {w}")
    for w in suff.get("integrity_and_coverage_warnings", []):
        lines.append(f"- **Integrity/coverage note:** {w}")
    for b in suff["blind_spots"]:
        lines.append(f"- **Blind spot:** {b}")

    return "\n".join(lines) + "\n"

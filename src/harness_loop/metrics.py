"""Deterministic effectiveness metrics for both the repository harness and HIL itself (0 LLM calls)."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional, Set

from .audit import evaluate_proposal_proportion
from .store import ProjectStore
from .taxonomy import EPISTEMIC_PLACEHOLDERS

_IMPLEMENTED_OR_BEYOND = frozenset(
    {"implemented", "regression_verified", "observed_effective", "rolled_back"}
)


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


def build_metrics_report(store: ProjectStore) -> Dict[str, Any]:
    """Compute read-only repo harness & HIL self-evaluation metrics without creating `.harness-loop/`."""
    incidents = store.list_incidents()
    improvements = store.list_improvements()
    incidents_by_id = {inc["incident_id"]: inc for inc in incidents}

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

    # Improvement lifecycle metrics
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
        imp for imp in improvements if imp.get("status") in _IMPLEMENTED_OR_BEYOND
    ]
    regression_verified = [
        imp
        for imp in improvements
        if imp.get("status") in ("regression_verified", "observed_effective")
    ]
    observed_effective = [
        imp for imp in improvements if imp.get("status") == "observed_effective"
    ]
    rolled_back = [imp for imp in improvements if imp.get("status") == "rolled_back"]

    anti_bloat_warned_ids = [
        imp["improvement_id"]
        for imp in improvements
        if evaluate_proposal_proportion(imp, incidents)
    ]

    # Post-intervention recurrence tracking
    post_intervention_recurrence: List[Dict[str, Any]] = []
    for imp in implemented_or_beyond:
        if imp.get("status") == "rolled_back":
            continue
        cutoff = _improvement_cutoff_timestamp(imp)
        motivating_ids = set(imp.get("motivating_incidents", []))

        target_fms: Set[str] = set()
        target_gaps: Set[str] = set()
        imp_tax = imp.get("taxonomy") if isinstance(imp.get("taxonomy"), dict) else {}
        for fm in imp_tax.get("failure_modes", []):
            if fm and fm not in EPISTEMIC_PLACEHOLDERS:
                target_fms.add(fm)

        for inc_id in motivating_ids:
            src_inc = incidents_by_id.get(inc_id)
            if src_inc:
                sigs = _incident_signals(src_inc)
                target_fms.update(sigs["failure_modes"])
                target_gaps.update(sigs["gaps"])

        post_matches: List[str] = []
        if cutoff and (target_fms or target_gaps):
            for inc in active:
                iid = inc["incident_id"]
                if iid in motivating_ids:
                    continue
                inc_ts = str(inc.get("timestamp", ""))
                if not inc_ts or inc_ts <= cutoff:
                    continue
                sigs = _incident_signals(inc)
                if (target_fms and (sigs["failure_modes"] & target_fms)) or (
                    target_gaps and (sigs["gaps"] & target_gaps)
                ):
                    post_matches.append(iid)

        post_intervention_recurrence.append(
            {
                "improvement_id": imp["improvement_id"],
                "status": imp["status"],
                "intervention_type": imp.get("intervention_type"),
                "implemented_at": cutoff or None,
                "baseline_incident_count": len(motivating_ids),
                "tracked_failure_modes": sorted(target_fms),
                "tracked_gaps": sorted(target_gaps),
                "post_fix_recurrence_count": len(post_matches),
                "post_fix_incident_ids": post_matches,
            }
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

    return {
        "project_id": store.get_project_id(),
        "project_root": str(store.project_root),
        "store_initialized": store.is_initialized(),
        "observe_mode": store.get_observe_mode()["mode"],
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
                "rolled_back": len(rolled_back),
                "observed_effective_rate": _safe_rate(
                    len(observed_effective), len(implemented_or_beyond)
                ),
                "rollback_rate": _safe_rate(len(rolled_back), len(implemented_or_beyond)),
            },
            "post_intervention_recurrence": post_intervention_recurrence,
        },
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
        },
        "evidence_sufficiency": {
            "sample_size_warnings": sample_warnings,
            "blind_spots": [
                "False negatives (missed failures): automated metrics cannot count failures that were never captured. Track a lightweight daily tally (caught / missed / noisy) during live trials.",
                "External confounders: fewer incidents can reflect task mix, developer familiarity, or upstream model changes. Validate major harness edits by replaying 3-5 real past incidents before vs. after.",
            ],
        },
    }


def format_metrics_markdown(report: Dict[str, Any]) -> str:
    repo_eff = report["repo_harness_effectiveness"]
    inc_c = repo_eff["incident_counts"]
    imp_o = repo_eff["improvement_outcomes"]
    hil_eff = report["hil_self_effectiveness"]
    inv_b = hil_eff["invocation_source_breakdown"]
    suff = report["evidence_sufficiency"]

    lines: List[str] = [
        f"# Harness Effectiveness Metrics: `{report['project_id']}`",
        "",
        f"- **Store initialized:** `{report['store_initialized']}` | **Project observe mode:** `{report['observe_mode']}`",
        "",
        "## 1. Is This Repository's Harness Improving?",
        f"- **Incidents:** total={inc_c['total']}, active={inc_c['active']}, open={inc_c['open']}, "
        f"resolved={inc_c['resolved']}, no_harness_change={inc_c['triaged_no_harness_change']}, "
        f"unclassified={inc_c['unclassified_active']}",
        f"- **Improvements:** proposed={imp_o['proposed']}, implemented={imp_o['implemented_or_beyond']}, "
        f"regression_verified={imp_o['regression_verified']}, observed_effective={imp_o['observed_effective']}, "
        f"rolled_back={imp_o['rolled_back']}",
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

    lines.extend(["", "### Post-Intervention Recurrence"])
    recur = repo_eff["post_intervention_recurrence"]
    if recur:
        for row in recur:
            sigs = ", ".join(row["tracked_failure_modes"] + row["tracked_gaps"]) or "untagged"
            rec_ids = (
                f" ({', '.join(row['post_fix_incident_ids'])})"
                if row["post_fix_incident_ids"]
                else ""
            )
            lines.append(
                f"- `{row['improvement_id']}` [{row['status']} / {row['intervention_type']}] "
                f"signals=[{sigs}] -> post-fix recurrences: **{row['post_fix_recurrence_count']}**{rec_ids}"
            )
    else:
        lines.append("- No implemented improvements to evaluate yet.")

    lines.extend(
        [
            "",
            "## 2. Is `hil` Itself Helping or Creating Noise?",
            f"- **Noise rate (dismissed):** {_fmt_pct(hil_eff['noise_rate_dismissed'], inc_c['dismissed'], inc_c['total'])}",
            f"- **Duplicate rate:** {_fmt_pct(hil_eff['duplicate_rate'], inc_c['duplicate'], inc_c['total'])}",
            f"- **Auto vs. Manual capture share:** {_fmt_pct(inv_b['auto_capture_share'], inv_b['auto'], inv_b['auto'] + inv_b['manual'])} "
            f"(auto={inv_b['auto']}, manual={inv_b['manual']}, legacy_unknown={inv_b['unknown_legacy']})",
            f"- **Proposal approval rate:** {_fmt_pct(hil_eff['proposal_approval_rate'], imp_o['approved'], imp_o['decided'])}",
            f"- **No-harness-change discipline:** {_fmt_pct(hil_eff['no_harness_change_share'], inc_c['triaged_no_harness_change'], inc_c['resolved'] + inc_c['triaged_no_harness_change'])}",
            f"- **Open unverified hypotheses:** {hil_eff['open_unverified_root_cause_count']}",
            f"- **Proposals with anti-bloat warnings:** {len(hil_eff['anti_bloat_warned_improvements'])}",
        ]
    )

    lines.extend(["", "## 3. Evidence Sufficiency & Blind Spots"])
    for w in suff["sample_size_warnings"]:
        lines.append(f"- **Sample-size note:** {w}")
    for b in suff["blind_spots"]:
        lines.append(f"- **Blind spot:** {b}")

    return "\n".join(lines) + "\n"

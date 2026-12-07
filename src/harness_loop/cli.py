"""Command-line interface for the Harness Improvement Loop (`hil`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from . import __version__
from .audit import (
    build_historical_recall,
    build_pre_audit_report,
    evaluate_proposal_proportion,
    format_historical_recall_markdown,
    format_pre_audit_markdown,
    measure_overhead,
)
from .export import build_engineering_lesson
from .impact import (
    build_case_study,
    build_impact_report,
    compare_before_after_improvement,
    format_case_study_markdown,
    format_impact_csv,
    format_impact_markdown,
    resolve_days_window,
    resolve_unique_stores,
)
from .install import (
    SUPPORTED_PROVIDERS,
    canonical_skills_root,
    install_into_project,
    rollback_installation,
    run_doctor,
)
from .inventory import (
    CAPABILITY_CATEGORIES,
    DISCOVERY_STATUSES,
    EXECUTION_VERIFICATION_STATUSES,
    collect_and_save_inventory,
    format_inventory_markdown,
    load_inventory,
    update_capability,
)
from .metrics import build_metrics_report, format_metrics_markdown
from .models import (
    COST_IMPACTS,
    COST_LEVELS,
    DIAGNOSIS_CONFIDENCE_LEVELS,
    EFFECTIVENESS_VERDICTS,
    HUMAN_DECISIONS,
    IMPROVEMENT_INTERVENTION_TYPES,
    IMPROVEMENT_OUTCOME_TYPES,
    INCIDENT_CATEGORIES,
    INCIDENT_CLASSIFICATIONS,
    INCIDENT_RESOLUTION_STATUSES,
    OBSERVER_FEEDBACK_TYPES,
    PRIORITY_LEVELS,
    PROVIDER_SCOPES,
    ROOT_CAUSE_STATUSES,
    SEVERITIES,
    SUSPECTED_HARNESS_GAPS,
    TASK_CATEGORIES,
    TASK_COMPLEXITIES,
    TASK_OUTCOMES,
    TASK_SAMPLING_MODES,
    TIME_HORIZONS,
    ValidationError,
    append_status_history,
    build_degradation_evidence,
    build_resource_evidence,
    build_taxonomy_tags,
    new_improvement,
    new_incident,
    new_observer_feedback,
    new_task,
    utc_now_iso,
)
from .store import (
    INVOCATION_SOURCES,
    DuplicateIncidentError,
    ObserveModeBlockedError,
    ProjectStore,
    SensitiveDataError,
    StoreError,
    _atomic_write_json,
    get_harness_revision,
    get_repo_revision,
    inspect_workspace,
    resolve_project_root,
)
from .taxonomy import (
    DEGRADATION_CANDIDATE_INTERVENTIONS,
    DEGRADATION_SIGNALS,
    SESSION_STAGES,
    TAXONOMY_CONFIDENCE_LEVELS,
    format_taxonomy_markdown,
    get_taxonomy_snapshot,
)
from .usage import (
    build_resource_evidence_from_session,
    build_usage_report,
    collect_project_usage_sessions,
    format_usage_markdown,
    select_session_for_attachment,
)


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _store_from_args(args: argparse.Namespace) -> ProjectStore:
    root = resolve_project_root(getattr(args, "root", None))
    return ProjectStore(root)


def _cmd_init(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    meta = store.init(project_id=args.project_id)
    if args.json:
        _print_json({"store_dir": str(store.store_dir), "meta": meta})
    else:
        print(f"Initialized Harness Improvement Loop store at {store.store_dir} (project_id={meta['project_id']})")
    return 0


def _parse_alt_explanations(raw_items: Optional[List[str]]) -> List[dict]:
    parsed: List[dict] = []
    for item in raw_items or []:
        if ":" not in item:
            raise ValidationError(
                f"Invalid --alt-explanation '{item}'. Expected format '<domain>:<note>', "
                f"e.g. 'context:180k tokens with stale logs'."
            )
        domain, note = item.split(":", 1)
        parsed.append({"domain": domain.strip(), "note": note.strip()})
    return parsed


def _parse_optional_bool(val: Optional[str]) -> Optional[bool]:
    if val is None:
        return None
    low = val.strip().lower()
    if low == "true":
        return True
    if low == "false":
        return False
    raise ValidationError(f"Invalid boolean '{val}'. Expected 'true' or 'false'.")


def _cmd_capture(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    project_id = args.project_id or store.get_project_id()

    attached_session: Optional[dict] = None
    if getattr(args, "from_latest_session", False) or getattr(args, "session_id", None):
        usage_agent_filter: Optional[str] = None
        if args.agent and args.agent.strip().lower() in ("claude", "claude-code", "claude_code", "antigravity", "agy"):
            usage_agent_filter = args.agent
        sessions, _, _ = collect_project_usage_sessions(store)
        attached_session = select_session_for_attachment(
            sessions,
            session_id=getattr(args, "session_id", None),
            agent=usage_agent_filter,
        )

    has_res = any(
        [
            attached_session is not None,
            args.model,
            args.reasoning_effort,
            args.task_type,
            args.task_complexity,
            args.task_outcome,
            args.measured_input_tokens is not None,
            args.measured_output_tokens is not None,
            args.measured_total_tokens is not None,
            args.measured_source,
            args.estimated_total_tokens is not None,
            args.estimated_basis,
            args.observed_quota,
            args.duration_seconds is not None,
            args.activated_skill,
            args.rework,
            args.overhead_source,
            args.value_vs_cost,
        ]
    )
    if attached_session is not None:
        resource_evidence = build_resource_evidence_from_session(
            attached_session,
            model=args.model or "",
            reasoning_effort=args.reasoning_effort or "",
            task_type=args.task_type or "",
            task_complexity=args.task_complexity or "unknown",
            task_outcome=args.task_outcome or "unknown",
            measured_input_tokens=args.measured_input_tokens,
            measured_output_tokens=args.measured_output_tokens,
            measured_total_tokens=args.measured_total_tokens,
            measured_source=args.measured_source or "",
            estimated_total_tokens=args.estimated_total_tokens,
            estimated_basis=args.estimated_basis or "",
            observed_quota_consumption=args.observed_quota or "",
            duration_seconds=args.duration_seconds,
            activated_skills=args.activated_skill,
            rework_and_interventions=args.rework or "",
            suspected_overhead_sources=args.overhead_source,
            value_vs_cost_assessment=args.value_vs_cost or "",
        )
    else:
        resource_evidence = (
            build_resource_evidence(
                model=args.model or "",
                reasoning_effort=args.reasoning_effort or "",
                task_type=args.task_type or "",
                task_complexity=args.task_complexity or "unknown",
                task_outcome=args.task_outcome or "unknown",
                measured_input_tokens=args.measured_input_tokens,
                measured_output_tokens=args.measured_output_tokens,
                measured_total_tokens=args.measured_total_tokens,
                measured_source=args.measured_source or "",
                estimated_total_tokens=args.estimated_total_tokens,
                estimated_basis=args.estimated_basis or "",
                observed_quota_consumption=args.observed_quota or "",
                execution_duration_seconds=args.duration_seconds,
                activated_skills=args.activated_skill,
                rework_and_interventions=args.rework or "",
                suspected_overhead_sources=args.overhead_source,
                value_vs_cost_assessment=args.value_vs_cost or "",
            )
            if has_res
            else None
        )

    has_deg = any(
        [
            args.degradation_behavior,
            args.degradation_details,
            args.session_stage,
            args.compaction_occurred is not None,
            args.alt_explanation,
            args.candidate_intervention,
        ]
    )
    degradation_evidence = (
        build_degradation_evidence(
            observed_behaviors=args.degradation_behavior,
            observable_details=args.degradation_details or "",
            session_stage=args.session_stage or "unknown",
            compaction_occurred=_parse_optional_bool(args.compaction_occurred),
            alternative_explanations_considered=_parse_alt_explanations(args.alt_explanation),
            candidate_interventions=args.candidate_intervention,
        )
        if has_deg
        else None
    )

    rec = new_incident(
        project_id=project_id,
        coding_agent=args.agent,
        trigger=args.trigger,
        category=args.category,
        classification=args.classification,
        severity=args.severity,
        user_reported_symptom=args.symptom,
        expected_behavior=args.expected,
        actual_behavior=args.actual,
        affected_components=args.component,
        evidence_refs=args.evidence,
        existing_relevant_harness=args.existing_harness,
        hypotheses=args.hypothesis,
        suspected_harness_gap=args.gap,
        root_cause_status=args.root_cause_status,
        root_cause_statement=args.root_cause or "",
        root_cause_verification_evidence=args.root_cause_evidence,
        related_incidents=args.related,
        harness_engineering_concepts=args.concept,
        resource_evidence=resource_evidence,
        concerns=args.concern,
        failure_modes=args.failure_mode,
        taxonomy_confidence=args.taxonomy_confidence,
        taxonomy_notes=args.taxonomy_note or "",
        degradation_evidence=degradation_evidence,
        invocation_source=args.invocation_source,
        task_id=args.task_id,
    )
    saved, similar = store.save_incident(
        rec,
        redact=args.redact,
        force_new=args.force_new,
        invocation_source=args.invocation_source,
        allow_when_off=args.allow_when_off,
    )
    if attached_session is not None:
        store.save_usage_snapshot(attached_session, redact=True)
    if args.json:
        _print_json({"saved": saved, "related_candidates": similar})
    else:
        print(f"Captured incident {saved['incident_id']} [{saved['category']} / {saved['severity']}]")
        if saved["redactions_applied"]:
            print(f"  Redactions applied: {', '.join(saved['redactions_applied'])}")
        if similar:
            print("  Linked similar incidents: " + ", ".join(m["incident_id"] for m in similar[:3]))
    return 0


def _merge_taxonomy_updates(
    rec: dict,
    *,
    concerns: Optional[List[str]] = None,
    failure_modes: Optional[List[str]] = None,
    confidence: Optional[str] = None,
    notes: Optional[str] = None,
) -> None:
    if not any([concerns, failure_modes, confidence, notes is not None]):
        return
    existing = rec.get("taxonomy") if isinstance(rec.get("taxonomy"), dict) else build_taxonomy_tags()
    cur_concerns = [c for c in existing.get("concerns", []) if c not in ("unclassified", "unknown")] if concerns else list(existing.get("concerns", []))
    for cid in concerns or []:
        s = cid.strip()
        if s and s not in cur_concerns:
            cur_concerns.append(s)
    cur_modes = [m for m in existing.get("failure_modes", []) if m not in ("unclassified", "unknown")] if failure_modes else list(existing.get("failure_modes", []))
    for fmid in failure_modes or []:
        s = fmid.strip()
        if s and s not in cur_modes:
            cur_modes.append(s)
    rec["taxonomy"] = build_taxonomy_tags(
        concerns=cur_concerns,
        failure_modes=cur_modes,
        classification_confidence=confidence or existing.get("classification_confidence"),
        notes=notes if notes is not None else existing.get("notes", ""),
    )


def _merge_degradation_updates(
    rec: dict,
    *,
    alt_explanations: Optional[List[str]] = None,
    candidate_interventions: Optional[List[str]] = None,
) -> None:
    if not alt_explanations and not candidate_interventions:
        return
    deg = rec.get("degradation_evidence")
    if not isinstance(deg, dict):
        raise ValidationError(
            "Cannot append degradation explanations/interventions to an incident without existing "
            "'degradation_evidence'. Capture concrete observed behaviors first."
        )
    parsed_alts = _parse_alt_explanations(alt_explanations)
    deg.setdefault("alternative_explanations_considered", []).extend(parsed_alts)
    deg.setdefault("candidate_interventions", [])
    for inv in candidate_interventions or []:
        s = inv.strip()
        if s and s not in deg["candidate_interventions"]:
            deg["candidate_interventions"].append(s)


def _cmd_append(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        for ev in args.evidence or []:
            if ev not in rec["facts"]["evidence_refs"]:
                rec["facts"]["evidence_refs"].append(ev)
        for h in args.hypothesis or []:
            if h not in rec["analysis"]["hypotheses"]:
                rec["analysis"]["hypotheses"].append(h)
        for cap in args.existing_harness or []:
            if cap not in rec["facts"]["existing_relevant_harness"]:
                rec["facts"]["existing_relevant_harness"].append(cap)
        for rel in args.related or []:
            if rel not in rec["links"]["related_incidents"]:
                rec["links"]["related_incidents"].append(rel)
        _merge_taxonomy_updates(rec, concerns=args.concern, failure_modes=args.failure_mode)
        _merge_degradation_updates(
            rec,
            alt_explanations=args.alt_explanation,
            candidate_interventions=args.candidate_intervention,
        )

    updated = store.update_incident(args.incident_id, _mutate, redact=args.redact)
    if args.json:
        _print_json(updated)
    else:
        print(f"Updated incident {updated['incident_id']} (evidence={len(updated['facts']['evidence_refs'])})")
    return 0


def _cmd_update(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        if args.status:
            rec["resolution_status"] = args.status
        if args.classification:
            rec["classification"] = args.classification
        if args.gap:
            rec["analysis"]["suspected_harness_gap"] = args.gap
        if args.root_cause_status:
            rec["analysis"]["root_cause_status"] = args.root_cause_status
        if args.root_cause is not None:
            rec["analysis"]["root_cause"]["statement"] = args.root_cause
        if args.root_cause_evidence:
            for item in args.root_cause_evidence:
                if item not in rec["analysis"]["root_cause"]["verification_evidence"]:
                    rec["analysis"]["root_cause"]["verification_evidence"].append(item)
        if args.hypothesis:
            for h in args.hypothesis:
                if h not in rec["analysis"]["hypotheses"]:
                    rec["analysis"]["hypotheses"].append(h)
        _merge_taxonomy_updates(
            rec,
            concerns=args.concern,
            failure_modes=args.failure_mode,
            confidence=args.taxonomy_confidence,
            notes=args.taxonomy_note,
        )
        _merge_degradation_updates(
            rec,
            alt_explanations=args.alt_explanation,
            candidate_interventions=args.candidate_intervention,
        )

    updated = store.update_incident(args.incident_id, _mutate, redact=args.redact)
    if args.json:
        _print_json(updated)
    else:
        print(
            f"Updated {updated['incident_id']}: status={updated['resolution_status']}, "
            f"root_cause_status={updated['analysis']['root_cause_status']}"
        )
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    items = store.list_incidents(
        status=args.status,
        category=args.category,
        concern=args.concern,
        failure_mode=args.failure_mode,
    )
    compact = [
        {
            "incident_id": i["incident_id"],
            "timestamp": i["timestamp"],
            "status": i["resolution_status"],
            "severity": i["severity"],
            "category": i["category"],
            "classification": i["classification"],
            "concerns": (i.get("taxonomy") or {}).get("concerns", ["unclassified"]),
            "failure_modes": (i.get("taxonomy") or {}).get("failure_modes", ["unclassified"]),
            "gap": i["analysis"]["suspected_harness_gap"],
            "root_cause_status": i["analysis"]["root_cause_status"],
            "symptom": i["facts"]["user_reported_symptom"],
        }
        for i in items
    ]
    if args.json:
        _print_json(compact)
    else:
        if not compact:
            print("No incidents found.")
            return 0
        for row in compact:
            print(
                f"{row['incident_id']} | {row['status']} | {row['severity']} | "
                f"{row['category']} | rc={row['root_cause_status']} | {row['symptom']}"
            )
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    if args.record_id.startswith("INC-"):
        _print_json(store.get_incident(args.record_id))
    elif args.record_id.startswith("IMP-"):
        _print_json(store.get_improvement(args.record_id))
    elif args.record_id.startswith("TSK-"):
        _print_json(store.get_task(args.record_id))
    elif args.record_id.startswith("OBS-"):
        _print_json(store.get_observer_feedback(args.record_id))
    elif args.record_id.startswith("LES-"):
        _print_json(store.get_lesson(args.record_id))
    elif args.record_id.startswith("USG-"):
        _print_json(store.get_usage_snapshot(args.record_id))
    elif args.record_id.startswith("CAP-"):
        inv = load_inventory(store)
        if inv is None:
            raise StoreError("No Harness Inventory found. Run `hil inventory init` first.")
        for cap in inv.get("capabilities", []):
            if cap.get("capability_id") == args.record_id:
                _print_json(cap)
                return 0
        raise StoreError(f"Capability not found: {args.record_id}")
    else:
        raise StoreError(
            f"Unrecognized ID prefix: {args.record_id} "
            f"(expected INC-..., IMP-..., TSK-..., OBS-..., LES-..., USG-..., or CAP-...)"
        )
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    report = build_pre_audit_report(
        store,
        include_usage=not getattr(args, "no_usage", False),
        sync_usage=getattr(args, "sync_usage", False),
    )
    if args.json:
        _print_json(report)
    else:
        print(format_pre_audit_markdown(report), end="")
    return 0


def _cmd_metrics(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    since, until = resolve_days_window(args.days, args.since, args.until)
    report = build_metrics_report(
        store,
        since=since,
        until=until,
        include_usage=not getattr(args, "no_usage", False),
        sync_usage=getattr(args, "sync_usage", False),
    )
    if args.json:
        _print_json(report)
    else:
        print(format_metrics_markdown(report), end="")
    return 0


def _cmd_usage(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    if args.snapshots_only and args.live_only:
        raise ValidationError("Cannot combine --snapshots-only and --live-only.")
    report = build_usage_report(
        store,
        since=args.since,
        until=args.until,
        days=args.days,
        agents=args.agent,
        all_projects=args.all_projects,
        include_live=not args.snapshots_only,
        include_snapshots=not args.live_only,
        sync=args.sync,
        claude_projects_dir=Path(args.claude_dir).expanduser() if args.claude_dir else None,
        antigravity_brain_dir=Path(args.antigravity_dir).expanduser() if args.antigravity_dir else None,
    )
    if args.json:
        _print_json(report)
    else:
        print(format_usage_markdown(report), end="")
    return 0


def _cmd_task_log(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    project_id = store.get_project_id()

    attached_session: Optional[dict] = None
    if getattr(args, "from_latest_session", False) or getattr(args, "session_id", None):
        usage_agent_filter: Optional[str] = None
        if args.agent and args.agent.strip().lower() in ("claude", "claude-code", "claude_code", "antigravity", "agy"):
            usage_agent_filter = args.agent
        sessions, _, _ = collect_project_usage_sessions(store)
        attached_session = select_session_for_attachment(
            sessions,
            session_id=getattr(args, "session_id", None),
            agent=usage_agent_filter,
        )

    has_res = any(
        [
            attached_session is not None,
            args.measured_input_tokens is not None,
            args.measured_output_tokens is not None,
            args.measured_total_tokens is not None,
            args.measured_source,
            args.estimated_total_tokens is not None,
            args.estimated_basis,
            args.observed_quota,
            args.duration_seconds is not None,
        ]
    )
    if attached_session is not None:
        resource_evidence = build_resource_evidence_from_session(
            attached_session,
            model=args.model or "",
            reasoning_effort=args.reasoning_effort or "",
            task_type=args.category or "",
            task_complexity=args.complexity or "unknown",
            task_outcome=args.outcome or "unknown",
            measured_input_tokens=args.measured_input_tokens,
            measured_output_tokens=args.measured_output_tokens,
            measured_total_tokens=args.measured_total_tokens,
            measured_source=args.measured_source or "",
            estimated_total_tokens=args.estimated_total_tokens,
            estimated_basis=args.estimated_basis or "",
            observed_quota_consumption=args.observed_quota or "",
            duration_seconds=args.duration_seconds,
        )
    else:
        resource_evidence = (
            build_resource_evidence(
                model=args.model or "",
                reasoning_effort=args.reasoning_effort or "",
                task_type=args.category or "",
                task_complexity=args.complexity or "unknown",
                task_outcome=args.outcome or "unknown",
                measured_input_tokens=args.measured_input_tokens,
                measured_output_tokens=args.measured_output_tokens,
                measured_total_tokens=args.measured_total_tokens,
                measured_source=args.measured_source or "",
                estimated_total_tokens=args.estimated_total_tokens,
                estimated_basis=args.estimated_basis or "",
                observed_quota_consumption=args.observed_quota or "",
                execution_duration_seconds=args.duration_seconds,
            )
            if has_res
            else None
        )

    effective_agent = args.agent
    if (not effective_agent or effective_agent == "unknown") and attached_session is not None:
        effective_agent = str(attached_session.get("coding_agent") or "unknown")
    effective_model = args.model or (resource_evidence.get("model", "") if resource_evidence else "")

    rec = new_task(
        project_id=project_id,
        summary=args.summary,
        outcome=args.outcome,
        coding_agent=effective_agent,
        task_category=args.category,
        task_complexity=args.complexity,
        model=effective_model,
        reasoning_effort=args.reasoning_effort or "",
        first_pass_success=_parse_optional_bool(args.first_pass),
        human_corrections=args.human_corrections,
        related_incidents=args.incident,
        verification_evidence=args.evidence,
        resource_evidence=resource_evidence,
        sampling_mode=args.sampling_mode,
    )
    saved = store.save_task(rec, redact=args.redact)
    if attached_session is not None:
        store.save_usage_snapshot(attached_session, redact=True)
    if args.json:
        _print_json(saved)
    else:
        print(f"Logged task {saved['task_id']} [{saved['outcome']} / {saved['task_category']}]")
    return 0


def _cmd_task_list(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    items = store.list_tasks(outcome=args.outcome, task_category=args.category)
    compact = [
        {
            "task_id": t["task_id"],
            "timestamp": t["timestamp"],
            "outcome": t["outcome"],
            "first_pass_success": t.get("first_pass_success"),
            "human_corrections": t.get("human_corrections"),
            "task_category": t.get("task_category"),
            "coding_agent": t.get("coding_agent"),
            "model": t.get("model"),
            "summary": t.get("summary"),
        }
        for t in items
    ]
    if args.json:
        _print_json(compact)
    else:
        if not compact:
            print("No tasks logged.")
            return 0
        for row in compact:
            print(
                f"{row['task_id']} | {row['outcome']} | fp={row['first_pass_success']} | "
                f"corr={row['human_corrections']} | {row['task_category']} | {row['summary']}"
            )
    return 0


def _cmd_feedback_add(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    rec = new_observer_feedback(
        project_id=store.get_project_id(),
        feedback_type=args.type,
        summary=args.summary,
        coding_agent=args.agent or "unknown",
        observe_mode=store.get_observe_mode()["mode"],
        related_incident_id=args.incident_id,
        related_task_id=args.task_id,
        caught_count=args.caught,
        missed_count=args.missed,
        noisy_count=args.noisy,
    )
    saved = store.save_observer_feedback(rec, redact=args.redact)
    if args.json:
        _print_json(saved)
    else:
        print(f"Recorded observer feedback {saved['feedback_id']} [{saved['feedback_type']}]")
    return 0


def _cmd_feedback_list(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    items = store.list_observer_feedback(feedback_type=args.type)
    if args.json:
        _print_json(items)
    else:
        if not items:
            print("No observer feedback recorded.")
            return 0
        for row in items:
            print(
                f"{row['feedback_id']} | {row['feedback_type']} | "
                f"caught={row.get('caught_count')} missed={row.get('missed_count')} noisy={row.get('noisy_count')} | {row['summary']}"
            )
    return 0


def _cmd_impact(args: argparse.Namespace) -> int:
    if args.compare_before_after:
        store = _store_from_args(args)
        comp = compare_before_after_improvement(store, args.compare_before_after)
        _print_json(comp)
        return 0

    if args.repos:
        stores = resolve_unique_stores([Path(p) for p in args.repos])
    else:
        stores = [_store_from_args(args)]

    if args.out and not args.sanitize and not args.allow_unsanitized_out:
        raise ValidationError(
            "Refusing to write an unsanitized impact report to --out. "
            "Pass --sanitize (recommended) or --allow-unsanitized-out explicitly."
        )

    report = build_impact_report(
        stores,
        since=args.since,
        until=args.until,
        days=args.days,
        sanitize=args.sanitize,
        redact_repo_names=args.redact_repo_names,
    )

    fmt = args.format
    if fmt == "json":
        text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    elif fmt == "csv":
        text = format_impact_csv(report)
    else:
        text = format_impact_markdown(report)

    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Exported {fmt} impact report -> {out_path}")
    else:
        print(text, end="")
    return 0


def _cmd_case_study(args: argparse.Namespace) -> int:
    if args.out and args.no_sanitize:
        raise ValidationError(
            "Refusing to write an unsanitized case study to --out. Omit --no-sanitize when exporting to a file."
        )
    store = _store_from_args(args)
    cs = build_case_study(
        store,
        args.improvement_id,
        sanitize=not args.no_sanitize,
        redact_repo_names=args.redact_repo_names,
    )
    if args.format == "json":
        text = json.dumps(cs, indent=2, ensure_ascii=False) + "\n"
    else:
        text = format_case_study_markdown(cs)

    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Exported {args.format} case study for {args.improvement_id} -> {out_path}")
    else:
        print(text, end="")
    return 0


def _cmd_improve_propose(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    project_id = store.get_project_id()
    rec = new_improvement(
        project_id=project_id,
        motivating_incidents=args.incidents,
        outcome_type=args.outcome,
        intervention_type=args.intervention_type,
        original_problem=args.problem,
        baseline_evidence=args.baseline,
        intervention=args.intervention,
        expected_outcome=args.expected_outcome,
        success_criteria=args.success_criteria or "",
        verification_procedure=args.verify,
        rollback_criteria=args.rollback,
        existing_relevant_capabilities=args.existing_capability,
        simpler_alternatives=args.simpler_alt,
        why_not_do_nothing=args.why_not_noop or "",
        estimated_cost=args.cost,
        priority=args.priority,
        remaining_uncertainty=args.uncertainty or "",
        harness_engineering_concepts=args.concept,
        target_concerns=args.concern,
        target_failure_modes=args.failure_mode,
        prior_experience_refs=args.prior_experience,
        diagnosis_confidence=args.diagnosis_confidence,
        time_horizon=args.time_horizon,
        provider_scope=args.provider_scope,
        applicable_providers=args.provider,
        provider_compatibility_note=args.provider_note or "",
        applicability_conditions=args.applicability,
    )
    existing_improvements = store.list_improvements()
    saved = store.save_improvement(rec, redact=args.redact)
    warnings = evaluate_proposal_proportion(
        saved, store.list_incidents(), historical_improvements=existing_improvements
    )
    if args.json:
        _print_json({"saved": saved, "proportion_warnings": warnings})
    else:
        print(f"Proposed improvement {saved['improvement_id']} [{saved['outcome_type']} / {saved['intervention_type']}]")
        for w in warnings:
            print(f"  WARNING: {w}")
    return 0


def _cmd_improve_decide(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        now = utc_now_iso()
        rec["human_decision"]["decision"] = args.decision
        rec["human_decision"]["decided_at"] = now
        rec["human_decision"]["rationale"] = (args.rationale or "").strip()
        if args.decision == "approved":
            rec["status"] = "approved"
        elif args.decision == "deferred":
            rec["status"] = "deferred"
        elif args.decision == "rejected":
            rec["status"] = "rejected"
        append_status_history(rec, rec["status"], note=rec["human_decision"]["rationale"], timestamp=now)

    updated = store.update_improvement(args.improvement_id, _mutate)
    if args.json:
        _print_json(updated)
    else:
        print(f"Recorded human decision for {updated['improvement_id']}: {updated['status']}")
    return 0


def _cmd_improve_implemented(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        now = utc_now_iso()
        rec["status"] = "implemented"
        rec["implemented_at"] = now
        rec["implemented_repo_revision"] = get_repo_revision(store.project_root)
        rec["implemented_harness_revision"] = get_harness_revision(store.project_root)
        if args.note:
            rec["implementation_note"] = args.note.strip()
        append_status_history(rec, "implemented", note=(args.note or "").strip(), timestamp=now)

    updated = store.update_improvement(args.improvement_id, _mutate)
    if args.json:
        _print_json(updated)
    else:
        print(f"Marked {updated['improvement_id']} as implemented (awaiting regression verification).")
    return 0


def _cmd_improve_verify_regression(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        now = utc_now_iso()
        rec["status"] = "regression_verified"
        rec["validation"]["regression_verified_at"] = now
        for ev in args.evidence:
            if ev not in rec["validation"]["regression_evidence"]:
                rec["validation"]["regression_evidence"].append(ev)
        rec["validation"]["actual_results"] = args.results.strip()
        if args.limitations:
            rec["validation"]["remaining_limitations"] = args.limitations.strip()
        append_status_history(rec, "regression_verified", note=args.results.strip(), timestamp=now)

    updated = store.update_improvement(args.improvement_id, _mutate, redact=args.redact)
    if args.json:
        _print_json(updated)
    else:
        print(
            f"Recorded regression verification for {updated['improvement_id']}. "
            f"Note: real-world effectiveness remains unverified until observed in future sessions."
        )
    return 0


def _cmd_improve_observe(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    verdict = args.verdict

    def _mutate(rec: dict) -> None:
        now = utc_now_iso()
        rec["validation"]["real_world_observed_at"] = now
        rec["validation"]["effectiveness_verdict"] = verdict
        for obs in args.observation:
            if obs not in rec["validation"]["real_world_observations"]:
                rec["validation"]["real_world_observations"].append(obs)
        if args.cost_impact:
            rec["validation"]["observed_cost_impact"] = args.cost_impact
        if args.cost_note:
            rec["validation"]["cost_impact_note"] = args.cost_note.strip()
        if args.limitations:
            rec["validation"]["remaining_limitations"] = args.limitations.strip()

        if verdict == "effective":
            rec["status"] = "observed_effective"
            append_status_history(rec, "observed_effective", note=args.observation[0], timestamp=now)
        elif verdict == "partially_effective":
            rec["status"] = "partially_effective"
            append_status_history(rec, "partially_effective", note=args.observation[0], timestamp=now)
        elif verdict == "ineffective":
            rec["status"] = "ineffective"
            append_status_history(rec, "ineffective", note=args.observation[0], timestamp=now)
        elif verdict == "harmful":
            rec["status"] = "harmful"
            append_status_history(rec, "harmful", note=args.observation[0], timestamp=now)
        elif verdict == "adapted":
            rec["status"] = "adapted"
            append_status_history(rec, "adapted", note=args.observation[0], timestamp=now)
        elif verdict == "removed":
            rec["status"] = "removed"
            rec["removed_at"] = now
            append_status_history(rec, "removed", note=args.observation[0], timestamp=now)
        # continue_observing / insufficient_evidence intentionally preserves current status without premature promotion

    updated = store.update_improvement(args.improvement_id, _mutate, redact=args.redact)
    if args.json:
        _print_json(updated)
    else:
        print(
            f"Recorded real-world observation for {updated['improvement_id']} "
            f"(verdict={verdict}, status={updated['status']})."
        )
    return 0


def _cmd_improve_rollback(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        now = utc_now_iso()
        reason = args.reason.strip()
        rec["status"] = "rolled_back"
        rec["rolled_back_at"] = now
        rec["validation"]["effectiveness_verdict"] = "rolled_back"
        rec["validation"]["rollback_reason"] = reason
        prev_lim = str(rec["validation"].get("remaining_limitations", "")).strip()
        rb_note = f"Rolled back: {reason}"
        rec["validation"]["remaining_limitations"] = f"{prev_lim} | {rb_note}".strip(" |") if prev_lim else rb_note
        append_status_history(rec, "rolled_back", note=reason, timestamp=now)

    updated = store.update_improvement(args.improvement_id, _mutate)
    if args.json:
        _print_json(updated)
    else:
        print(f"Marked {updated['improvement_id']} as rolled_back.")
    return 0


def _cmd_improve_list(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    items = store.list_improvements(status=args.status)
    compact = [
        {
            "improvement_id": i["improvement_id"],
            "status": i["status"],
            "decision": i["human_decision"]["decision"],
            "outcome_type": i["outcome_type"],
            "intervention_type": i["intervention_type"],
            "motivating_incidents": i["motivating_incidents"],
            "problem": i["problem"]["original_problem"],
        }
        for i in items
    ]
    if args.json:
        _print_json(compact)
    else:
        if not compact:
            print("No improvements found.")
            return 0
        for row in compact:
            print(
                f"{row['improvement_id']} | {row['status']} | decision={row['decision']} | "
                f"{row['outcome_type']} | incidents={','.join(row['motivating_incidents'])} | {row['problem']}"
            )
    return 0


def _cmd_export_lesson(args: argparse.Namespace) -> int:
    if args.out and args.no_sanitize:
        raise ValidationError(
            "Refusing to write an unsanitized lesson to --out (potentially version-controlled). "
            "Omit --no-sanitize when exporting to a tracked path."
        )
    store = _store_from_args(args)
    lesson = build_engineering_lesson(
        store,
        args.improvement_id,
        applicability_conditions=args.applicability,
        project_context_summary=args.context or "",
        sanitize=not args.no_sanitize,
    )
    saved_path: Optional[Path] = None
    if args.save:
        saved_path = store.save_lesson(lesson, redact=True)
    out_path: Optional[Path] = None
    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        _atomic_write_json(out_path, lesson)
    if args.json or (not args.save and not args.out):
        _print_json(lesson)
    else:
        dests = [str(p) for p in (saved_path, out_path) if p is not None]
        print(
            f"Exported lesson {lesson['lesson_id']} (scope={lesson['validation_scope']}, "
            f"confidence={lesson['confidence']}) -> {', '.join(dests)}"
        )
    return 0


def _cmd_install(args: argparse.Namespace) -> int:
    providers = [p.strip().lower() for p in args.providers.split(",") if p.strip()]
    target = Path(args.target).expanduser().resolve()
    home = Path.home().resolve()
    if target == home or str(target).startswith(str(home / ".claude")) or str(target).startswith(
        str(home / ".codex")
    ) or str(target).startswith(str(home / ".gemini")):
        raise StoreError(
            "Refusing to modify global home/agent directories automatically. "
            "Use project-local installation (`--target <repo>`) or review docs/installation-and-rollback.md."
        )
    result = install_into_project(
        target,
        providers,
        mode=args.mode,
        preview=not args.apply,
        hil_cmd=args.hil_cmd,
    )
    _print_json(result)
    return 0


def _cmd_rollback(args: argparse.Namespace) -> int:
    result = rollback_installation(Path(args.target), args.backup)
    _print_json(result)
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    target = resolve_project_root(args.target)
    report = run_doctor(target)
    if args.json:
        _print_json(report)
    else:
        pkg = report["claude_plugin_package"]
        print(f"Doctor report for {report['target_root']}")
        print(
            f"  Workspace: kind={report['workspace']['workspace_kind']} "
            f"safe={report['workspace']['workspace_safe_for_writes']}"
        )
        print(f"  Store initialized: {report['store_initialized']}")
        print(f"  hil binary executable: {report['hil_binary_executable']} ({report['hil_binary']})")
        print(
            f"  [claude-plugin] plugin_discovery={pkg['plugin_discovery']['status']} "
            f"skill_discovery={pkg['skill_discovery']['status']} "
            f"(version={pkg['plugin_discovery']['plugin_version']}, hooks={pkg['plugin_discovery']['has_hooks']}) | "
            f"auto_activation={pkg['automatic_activation']['status']}"
        )
        for prov, info in report["providers"].items():
            fd = info["file_discovery"]
            note = f" | note: {fd['native_plugin_note']}" if fd.get("native_plugin_note") else ""
            print(
                f"  [{prov}] file_discovery={fd['status']} "
                f"(skills={fd['skills_valid']}, routing={fd['routing_snippet_present']}) | "
                f"activation={info['automatic_activation']['status']} "
                f"(fallback: {info['automatic_activation']['manual_fallback']}){note}"
            )
    return 0


def _cmd_measure(args: argparse.Namespace) -> int:
    target = resolve_project_root(args.target)
    report = measure_overhead(target, skills_root=canonical_skills_root())
    _print_json(report)
    return 0


def _cmd_workspace(args: argparse.Namespace) -> int:
    info = inspect_workspace(args.root)
    if args.json:
        _print_json(info)
    else:
        if info["invoked_cwd"] != info["active_workspace"]:
            print(f"Invoked from:     {info['invoked_cwd']}")
        print(f"Active workspace: {info['active_workspace']} ({info['workspace_kind']})")
        print(f"Store directory:  {info['store_dir']}")
        print(f"Plugin code root: {info['plugin_code_root']}")
        print(f"Safe for writes:  {info['workspace_safe_for_writes']}")
        if info["safety_error"]:
            print(f"Safety error:     {info['safety_error']}")
    return 0


def _cmd_inventory_init_or_refresh(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    user_home = Path(args.user_home).expanduser() if args.user_home else None
    inv = collect_and_save_inventory(
        store,
        include_user=args.include_user,
        user_home=user_home,
    )
    if args.json:
        _print_json(inv)
    else:
        print(format_inventory_markdown(inv), end="")
    return 0


def _cmd_inventory_show(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    inv = load_inventory(store)
    if not inv:
        raise StoreError("Harness inventory not initialized yet. Run `hil inventory init` first.")
    if args.json:
        caps = inv.get("capabilities", [])
        if args.category:
            caps = [c for c in caps if c.get("category") == args.category]
        if args.status:
            caps = [c for c in caps if c.get("discovery_status") == args.status]
        if args.concern:
            caps = [c for c in caps if args.concern in c.get("addressed_concerns", [])]
        out = dict(inv)
        out["capabilities"] = caps
        _print_json(out)
    else:
        print(
            format_inventory_markdown(inv, category=args.category, status=args.status, concern=args.concern),
            end="",
        )
    return 0


def _cmd_inventory_inspect(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    inv = load_inventory(store)
    if not inv:
        raise StoreError("Harness inventory not initialized yet. Run `hil inventory init` first.")
    for cap in inv.get("capabilities", []):
        if cap.get("capability_id") == args.capability_id:
            _print_json(cap)
            return 0
    raise StoreError(f"Capability not found: {args.capability_id}")


def _cmd_inventory_update(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    updated = update_capability(
        store,
        args.capability_id,
        purpose=args.purpose,
        discovery_status=args.discovery_status,
        execution_verification_status=args.exec_status,
        add_limitations=args.limitation,
        add_effectiveness=args.effectiveness,
        add_concerns=args.add_concern,
    )
    if args.json:
        _print_json(updated)
    else:
        print(
            f"Updated {updated['capability_id']}: discovery={updated['discovery_status']}, "
            f"exec={updated['execution_verification_status']}"
        )
    return 0


def _cmd_taxonomy(args: argparse.Namespace) -> int:
    if args.all:
        section = "all"
    elif args.concerns:
        section = "concerns"
    elif args.failure_modes:
        section = "failure_modes"
    elif args.degradation:
        section = "degradation"
    elif args.interventions:
        section = "interventions"
    else:
        section = "summary"

    if args.json:
        _print_json(
            get_taxonomy_snapshot(
                section=section,
                concern_filter=args.concern,
                family_filter=args.family,
            )
        )
    else:
        print(
            format_taxonomy_markdown(
                section=section,
                concern_filter=args.concern,
                family_filter=args.family,
            ),
            end="",
        )
    return 0


def _cmd_recall(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    recall = build_historical_recall(
        store,
        concern=args.concern,
        failure_mode=args.failure_mode,
        component=args.component,
        intervention_type=args.intervention_type,
        outcome_group=args.outcome_group,
        query=args.query,
        limit=args.limit,
    )
    if args.json:
        _print_json(recall)
    else:
        print(format_historical_recall_markdown(recall), end="")
    return 0


def _format_observe_status_line(info: dict) -> str:
    mode = info["mode"]
    pid = info["project_id"]
    if mode == "auto":
        return (
            f"[harness-improvement-loop] observe: ON (auto) — project: {pid} "
            f"(toggle: /harness-improvement-loop:observe off|manual|on)"
        )
    if mode == "manual":
        return (
            f"[harness-improvement-loop] observe: MANUAL-ONLY (auto off) — project: {pid} "
            f"(toggle: /harness-improvement-loop:observe on|off)"
        )
    return (
        f"[harness-improvement-loop] observe: OFF — project: {pid} "
        f"(enable: /harness-improvement-loop:observe on)"
    )


def _format_observe_additional_context(info: dict) -> str:
    mode = info["mode"]
    pid = info["project_id"]
    if mode == "auto":
        return (
            f"Harness Improvement Loop project observe_mode=auto (ON) for '{pid}'. "
            f"Auto-eligible observation is enabled ONLY for coding-agent development workflow "
            f"failures, human corrections, verification gaps, resource inefficiency, or observable "
            f"agent degradation (never ordinary TDD red tests, routine typos, product AI agent "
            f"runtime/design/evaluation decisions, urgent incidents, or read-only reviews). "
            f"When auto-capturing without an explicit user request, pass `--invocation-source auto` to `hil capture`."
        )
    if mode == "manual":
        return (
            f"Harness Improvement Loop project observe_mode=manual (AUTO OFF) for '{pid}'. "
            f"Do NOT auto-invoke observe or auto-capture incidents during coding; "
            f"capture ONLY when the user explicitly invokes `/harness-improvement-loop:observe` or asks to record an incident."
        )
    return (
        f"Harness Improvement Loop project observe_mode=off (OFF) for '{pid}'. "
        f"Do NOT auto-invoke observe or capture incidents in this project unless the user re-enables observe "
        f"(`/harness-improvement-loop:observe on` or `hil mode on`)."
    )


def _cmd_mode(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    target = (args.value or "status").strip().lower()
    if target == "status":
        info = store.get_observe_mode()
    else:
        info = store.set_observe_mode(target)
    if args.json:
        _print_json(info)
    else:
        print(_format_observe_status_line(info))
    return 0


def _read_hook_stdin_cwd() -> Optional[str]:
    if sys.stdin is None or sys.stdin.isatty():
        return None
    try:
        raw = sys.stdin.read()
    except OSError:
        return None
    if not raw or not raw.strip():
        return None
    try:
        payload = json.loads(raw)
        if isinstance(payload, dict) and isinstance(payload.get("cwd"), str) and payload["cwd"].strip():
            return payload["cwd"].strip()
    except json.JSONDecodeError:
        return None
    return None


def _cmd_session_start(args: argparse.Namespace) -> int:
    """Lightweight read-only SessionStart hook handler: announces project observe status without creating `.harness-loop/`."""
    explicit_root = args.root or _read_hook_stdin_cwd()
    ws = inspect_workspace(explicit_root)
    if not ws["workspace_safe_for_writes"]:
        # Never block or crash session startup if invoked inside a plugin cache directory.
        msg = "[harness-improvement-loop] observe: INACTIVE (non-project plugin directory)"
        if args.plain:
            print(msg)
        else:
            _print_json({"systemMessage": msg})
        return 0

    store = ProjectStore(Path(ws["active_workspace"]))
    info = store.get_observe_mode()
    banner = _format_observe_status_line(info)
    if args.plain:
        print(banner)
        return 0

    hook_output = {
        "systemMessage": banner,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": _format_observe_additional_context(info),
        },
    }
    _print_json(hook_output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hil",
        description="Harness Improvement Loop — lightweight project-local incident & improvement CLI.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    # init
    sp_init = sub.add_parser("init", help="Initialize .harness-loop/ in a repository")
    sp_init.add_argument("--root", help="Project root directory")
    sp_init.add_argument("--project-id", help="Explicit project identifier")
    sp_init.add_argument("--json", action="store_true")
    sp_init.set_defaults(func=_cmd_init)

    # capture
    sp_cap = sub.add_parser("capture", help="Capture a structured development incident")
    sp_cap.add_argument("--root", help="Project root directory")
    sp_cap.add_argument("--project-id", help="Override project identifier")
    sp_cap.add_argument("--agent", required=True, help="Coding agent/provider (e.g. claude-code, codex, gemini)")
    sp_cap.add_argument("--trigger", required=True, help="What triggered capture (e.g. user_reported_bug, manual)")
    sp_cap.add_argument("--category", required=True, choices=INCIDENT_CATEGORIES)
    sp_cap.add_argument("--classification", default="unverified_hypothesis", choices=INCIDENT_CLASSIFICATIONS)
    sp_cap.add_argument("--severity", default="medium", choices=SEVERITIES)
    sp_cap.add_argument("--symptom", required=True, help="User-reported symptom or observed failure")
    sp_cap.add_argument("--expected", required=True, help="Expected behavior")
    sp_cap.add_argument("--actual", required=True, help="Actual observed behavior")
    sp_cap.add_argument("--component", action="append", help="Affected file/module/component (repeatable)")
    sp_cap.add_argument("--evidence", action="append", help="Compact evidence reference (repeatable)")
    sp_cap.add_argument("--existing-harness", action="append", help="Existing relevant harness capability (repeatable)")
    sp_cap.add_argument("--hypothesis", action="append", help="Unverified root-cause hypothesis (repeatable)")
    sp_cap.add_argument("--gap", default="unknown", choices=SUSPECTED_HARNESS_GAPS)
    sp_cap.add_argument("--root-cause-status", default="unverified", choices=ROOT_CAUSE_STATUSES)
    sp_cap.add_argument("--root-cause", help="Verified root cause statement (ONLY when --root-cause-status=verified)")
    sp_cap.add_argument("--root-cause-evidence", action="append", help="Verification evidence for confirmed root cause")
    sp_cap.add_argument("--related", action="append", help="Related incident ID (repeatable)")
    sp_cap.add_argument("--task-id", help="Optional linked task ID (TSK-...)")
    sp_cap.add_argument("--concept", action="append", help="Relevant Harness Engineering concept (repeatable)")
    # Optional AI Resource Management evidence flags
    sp_cap.add_argument("--model", help="Model used (e.g. claude-sonnet-4-6, gpt-5)")
    sp_cap.add_argument("--reasoning-effort", help="Reasoning effort level (e.g. low, medium, high)")
    sp_cap.add_argument("--task-type", help="Task type (e.g. bugfix, refactor, research)")
    sp_cap.add_argument("--task-complexity", choices=TASK_COMPLEXITIES)
    sp_cap.add_argument("--task-outcome", choices=TASK_OUTCOMES)
    sp_cap.add_argument("--measured-input-tokens", type=int)
    sp_cap.add_argument("--measured-output-tokens", type=int)
    sp_cap.add_argument("--measured-total-tokens", type=int)
    sp_cap.add_argument("--measured-source", help="Source of measured tokens (required if measured tokens given)")
    sp_cap.add_argument("--estimated-total-tokens", type=int)
    sp_cap.add_argument("--estimated-basis", help="Basis for estimated token figure")
    sp_cap.add_argument("--observed-quota", help="User-reported subscription quota observation (distinct from tokens)")
    sp_cap.add_argument("--duration-seconds", type=float, help="Observed execution duration in seconds")
    sp_cap.add_argument("--activated-skill", action="append", help="Activated skill name (repeatable)")
    sp_cap.add_argument("--rework", help="Summary of rework and human interventions")
    sp_cap.add_argument("--overhead-source", action="append", help="Suspected source of resource overhead (repeatable)")
    sp_cap.add_argument(
        "--value-vs-cost",
        help="Why resource consumption was disproportionate to task complexity, quality, and value",
    )
    sp_cap.add_argument(
        "--from-latest-session",
        action="store_true",
        help="Auto-populate measured tokens, duration, and tool/web/MCP usage from the latest local session log (and snapshot it)",
    )
    sp_cap.add_argument(
        "--session-id",
        help="Auto-populate measured usage from a specific session ID or USG-* snapshot ID",
    )
    # Optional multi-label taxonomy flags (supports multiple concerns/failure modes + unclassified/unknown/custom:<slug>)
    sp_cap.add_argument("--concern", action="append", help="Related concern ID (repeatable; supports unclassified/unknown/custom:<slug>)")
    sp_cap.add_argument("--failure-mode", action="append", help="Observed failure mode ID (repeatable; supports unclassified/unknown/custom:<slug>)")
    sp_cap.add_argument("--taxonomy-confidence", choices=TAXONOMY_CONFIDENCE_LEVELS)
    sp_cap.add_argument("--taxonomy-note", help="Optional note explaining classification uncertainty or ambiguity")
    # Optional Agent Performance Degradation evidence flags (facts separate from root causes; manual proposals only)
    sp_cap.add_argument("--degradation-behavior", action="append", choices=DEGRADATION_SIGNALS, help="Observable degradation signal (repeatable)")
    sp_cap.add_argument("--degradation-details", help="Factual details of observed degradation behavior")
    sp_cap.add_argument("--session-stage", choices=SESSION_STAGES, help="Session stage when degradation was observed")
    sp_cap.add_argument("--compaction-occurred", choices=("true", "false"), help="Whether context compaction occurred before degradation")
    sp_cap.add_argument("--alt-explanation", action="append", help="Alternative explanation investigated, formatted '<domain>:<note>' (repeatable)")
    sp_cap.add_argument("--candidate-intervention", action="append", choices=DEGRADATION_CANDIDATE_INTERVENTIONS, help="Human-reviewable candidate intervention (manual-only in MVP; repeatable)")
    sp_cap.add_argument(
        "--invocation-source",
        default="manual",
        choices=INVOCATION_SOURCES,
        help="Whether capture was auto-triggered by the agent ('auto') or explicitly requested by the user ('manual')",
    )
    sp_cap.add_argument(
        "--allow-when-off",
        action="store_true",
        help="Explicitly allow a one-off manual capture even if project observe_mode is 'off'",
    )
    sp_cap.add_argument("--redact", action="store_true", help="Automatically redact detected secrets")
    sp_cap.add_argument("--force-new", action="store_true", help="Create new incident even if similar exists")
    sp_cap.add_argument("--json", action="store_true")
    sp_cap.set_defaults(func=_cmd_capture)

    # append
    sp_app = sub.add_parser("append", help="Append evidence or hypotheses to an existing incident")
    sp_app.add_argument("incident_id")
    sp_app.add_argument("--root")
    sp_app.add_argument("--evidence", action="append")
    sp_app.add_argument("--hypothesis", action="append")
    sp_app.add_argument("--existing-harness", action="append")
    sp_app.add_argument("--related", action="append")
    sp_app.add_argument("--concern", action="append")
    sp_app.add_argument("--failure-mode", action="append")
    sp_app.add_argument("--alt-explanation", action="append")
    sp_app.add_argument("--candidate-intervention", action="append", choices=DEGRADATION_CANDIDATE_INTERVENTIONS)
    sp_app.add_argument("--redact", action="store_true")
    sp_app.add_argument("--json", action="store_true")
    sp_app.set_defaults(func=_cmd_append)

    # update
    sp_upd = sub.add_parser("update", help="Update incident status, classification, or verified root cause")
    sp_upd.add_argument("incident_id")
    sp_upd.add_argument("--root")
    sp_upd.add_argument("--status", choices=INCIDENT_RESOLUTION_STATUSES)
    sp_upd.add_argument("--classification", choices=INCIDENT_CLASSIFICATIONS)
    sp_upd.add_argument("--gap", choices=SUSPECTED_HARNESS_GAPS)
    sp_upd.add_argument("--root-cause-status", choices=ROOT_CAUSE_STATUSES)
    sp_upd.add_argument("--root-cause")
    sp_upd.add_argument("--root-cause-evidence", action="append")
    sp_upd.add_argument("--hypothesis", action="append")
    sp_upd.add_argument("--concern", action="append")
    sp_upd.add_argument("--failure-mode", action="append")
    sp_upd.add_argument("--taxonomy-confidence", choices=TAXONOMY_CONFIDENCE_LEVELS)
    sp_upd.add_argument("--taxonomy-note")
    sp_upd.add_argument("--alt-explanation", action="append")
    sp_upd.add_argument("--candidate-intervention", action="append", choices=DEGRADATION_CANDIDATE_INTERVENTIONS)
    sp_upd.add_argument("--redact", action="store_true")
    sp_upd.add_argument("--json", action="store_true")
    sp_upd.set_defaults(func=_cmd_update)

    # list
    sp_list = sub.add_parser("list", help="List compact incident summaries")
    sp_list.add_argument("--root")
    sp_list.add_argument("--status", choices=INCIDENT_RESOLUTION_STATUSES)
    sp_list.add_argument("--category", choices=INCIDENT_CATEGORIES)
    sp_list.add_argument("--concern", help="Filter incidents by taxonomy concern ID")
    sp_list.add_argument("--failure-mode", help="Filter incidents by taxonomy failure mode ID")
    sp_list.add_argument("--json", action="store_true")
    sp_list.set_defaults(func=_cmd_list)

    # show
    sp_show = sub.add_parser(
        "show",
        help="Show full JSON record for an INC/IMP/TSK/OBS/LES/USG/CAP ID",
    )
    sp_show.add_argument("record_id")
    sp_show.add_argument("--root")
    sp_show.set_defaults(func=_cmd_show)

    # audit
    sp_aud = sub.add_parser("audit", help="Run deterministic pre-audit report")
    sp_aud.add_argument("--root")
    sp_aud.add_argument(
        "--sync-usage",
        action="store_true",
        help="Persist compact session usage snapshots into .harness-loop/usage/ before auditing",
    )
    sp_aud.add_argument(
        "--no-usage",
        action="store_true",
        help="Skip provider session usage telemetry scan",
    )
    sp_aud.add_argument("--json", action="store_true")
    sp_aud.set_defaults(func=_cmd_audit)

    # improve subcommands
    sp_imp = sub.add_parser("improve", help="Manage tracked harness improvements")
    imp_sub = sp_imp.add_subparsers(dest="improve_cmd", required=True)

    sp_ip = imp_sub.add_parser("propose", help="Propose a harness improvement linked to incidents")
    sp_ip.add_argument("--root")
    sp_ip.add_argument("--incidents", nargs="+", required=True, help="Motivating incident IDs")
    sp_ip.add_argument("--outcome", required=True, choices=IMPROVEMENT_OUTCOME_TYPES)
    sp_ip.add_argument(
        "--intervention-type",
        required=True,
        help="Intervention mechanism ID (predefined or extensible 'custom:<slug>'; see `hil taxonomy --interventions`)",
    )
    sp_ip.add_argument("--problem", required=True)
    sp_ip.add_argument("--baseline", action="append", required=True)
    sp_ip.add_argument("--intervention", required=True)
    sp_ip.add_argument("--expected-outcome", required=True)
    sp_ip.add_argument("--success-criteria", help="Pre-implementation success criteria for real-world evaluation")
    sp_ip.add_argument("--verify", required=True, help="Verification procedure")
    sp_ip.add_argument("--rollback", required=True, help="Rollback or removal criteria")
    sp_ip.add_argument("--existing-capability", action="append")
    sp_ip.add_argument("--simpler-alt", action="append")
    sp_ip.add_argument("--why-not-noop")
    sp_ip.add_argument("--cost", default="low", choices=COST_LEVELS)
    sp_ip.add_argument("--priority", default="medium", choices=PRIORITY_LEVELS)
    sp_ip.add_argument("--uncertainty")
    sp_ip.add_argument("--concept", action="append")
    sp_ip.add_argument("--concern", action="append", help="Target taxonomy concern ID (repeatable)")
    sp_ip.add_argument("--failure-mode", action="append", help="Target taxonomy failure mode ID (repeatable)")
    sp_ip.add_argument(
        "--prior-experience",
        action="append",
        help="Referenced historical IMP-*/LES-* ID considered or reused (repeatable; supports Level D learning)",
    )
    sp_ip.add_argument(
        "--diagnosis-confidence",
        choices=DIAGNOSIS_CONFIDENCE_LEVELS,
        help="Confidence level in the current root-cause diagnosis (low/medium/high/unknown)",
    )
    sp_ip.add_argument(
        "--time-horizon",
        choices=TIME_HORIZONS,
        help="Intervention horizon (immediate_remediation/preventive_improvement/long_term_capability/investigation_or_noop)",
    )
    sp_ip.add_argument(
        "--provider-scope",
        choices=PROVIDER_SCOPES,
        help="Whether the intervention is portable across agents or provider_specific",
    )
    sp_ip.add_argument("--provider", action="append", help="Applicable coding agent provider (repeatable)")
    sp_ip.add_argument("--provider-note", help="Provider compatibility limitations or untested-provider note")
    sp_ip.add_argument(
        "--applicability",
        action="append",
        help="Condition under which this intervention remains valid (repeatable; supports staleness review)",
    )
    sp_ip.add_argument("--redact", action="store_true")
    sp_ip.add_argument("--json", action="store_true")
    sp_ip.set_defaults(func=_cmd_improve_propose)

    sp_id = imp_sub.add_parser("decide", help="Record human decision on a proposed improvement")
    sp_id.add_argument("improvement_id")
    sp_id.add_argument("--root")
    sp_id.add_argument("--decision", required=True, choices=[d for d in HUMAN_DECISIONS if d != "pending"])
    sp_id.add_argument("--rationale")
    sp_id.add_argument("--json", action="store_true")
    sp_id.set_defaults(func=_cmd_improve_decide)

    sp_im = imp_sub.add_parser("mark-implemented", help="Mark an approved improvement as implemented")
    sp_im.add_argument("improvement_id")
    sp_im.add_argument("--root")
    sp_im.add_argument("--note")
    sp_im.add_argument("--json", action="store_true")
    sp_im.set_defaults(func=_cmd_improve_implemented)

    sp_iv = imp_sub.add_parser("verify-regression", help="Record regression test/check verification")
    sp_iv.add_argument("improvement_id")
    sp_iv.add_argument("--root")
    sp_iv.add_argument("--evidence", action="append", required=True)
    sp_iv.add_argument("--results", required=True)
    sp_iv.add_argument("--limitations")
    sp_iv.add_argument("--redact", action="store_true")
    sp_iv.add_argument("--json", action="store_true")
    sp_iv.set_defaults(func=_cmd_improve_verify_regression)

    sp_io = imp_sub.add_parser("observe", help="Record real-world effectiveness observation & verdict")
    sp_io.add_argument("improvement_id")
    sp_io.add_argument("--root")
    sp_io.add_argument("--observation", action="append", required=True)
    sp_io.add_argument(
        "--verdict",
        default="continue_observing",
        choices=[v for v in EFFECTIVENESS_VERDICTS if v not in ("pending", "rolled_back")],
        help="Real-world evaluation verdict (default: continue_observing; pass --verdict effective explicitly once multi-session evidence holds)",
    )
    sp_io.add_argument(
        "--cost-impact",
        choices=COST_IMPACTS,
        help="Observed ongoing resource/latency/maintenance cost impact",
    )
    sp_io.add_argument("--cost-note", help="Details on observed resource or maintenance cost trade-offs")
    sp_io.add_argument("--limitations")
    sp_io.add_argument("--redact", action="store_true")
    sp_io.add_argument("--json", action="store_true")
    sp_io.set_defaults(func=_cmd_improve_observe)

    sp_ir = imp_sub.add_parser("rollback", help="Mark an improvement as rolled back")
    sp_ir.add_argument("improvement_id")
    sp_ir.add_argument("--root")
    sp_ir.add_argument("--reason", required=True)
    sp_ir.add_argument("--json", action="store_true")
    sp_ir.set_defaults(func=_cmd_improve_rollback)

    sp_il = imp_sub.add_parser("list", help="List tracked improvements")
    sp_il.add_argument("--root")
    sp_il.add_argument("--status")
    sp_il.add_argument("--json", action="store_true")
    sp_il.set_defaults(func=_cmd_improve_list)

    # export-lesson
    sp_exp = sub.add_parser("export-lesson", help="Export Harness Lab-compatible engineering lesson JSON")
    sp_exp.add_argument("improvement_id")
    sp_exp.add_argument("--root")
    sp_exp.add_argument("--context", help="Abstracted project context summary")
    sp_exp.add_argument("--applicability", action="append", help="Applicability condition (repeatable)")
    sp_exp.add_argument("--no-sanitize", action="store_true", help="Keep project identifiers and paths")
    sp_exp.add_argument("--save", action="store_true", help="Save lesson JSON into private .harness-loop/lessons/")
    sp_exp.add_argument("--out", help="Write sanitized lesson JSON to an explicit (optionally git-tracked) file path")
    sp_exp.add_argument("--json", action="store_true")
    sp_exp.set_defaults(func=_cmd_export_lesson)

    # install / rollback / doctor / measure
    sp_ins = sub.add_parser("install", help="Preview or apply safe project-local provider integration")
    sp_ins.add_argument("--target", required=True, help="Target project repository directory")
    sp_ins.add_argument(
        "--providers",
        default="claude,codex",
        help=f"Comma-separated providers ({','.join(SUPPORTED_PROVIDERS)})",
    )
    sp_ins.add_argument("--mode", default="symlink", choices=("symlink", "copy"))
    sp_ins.add_argument("--hil-cmd", help="Override hil command path in routing snippet")
    sp_ins.add_argument("--apply", action="store_true", help="Apply changes (omit for preview dry-run)")
    sp_ins.set_defaults(func=_cmd_install)

    sp_rb = sub.add_parser("rollback", help="Rollback a previous project-local installation using backup ID")
    sp_rb.add_argument("--target", required=True)
    sp_rb.add_argument("--backup", required=True)
    sp_rb.set_defaults(func=_cmd_rollback)

    sp_doc = sub.add_parser("doctor", help="Check provider file discovery and report unverified runtime layers")
    sp_doc.add_argument("--target")
    sp_doc.add_argument("--json", action="store_true")
    sp_doc.set_defaults(func=_cmd_doctor)

    sp_mea = sub.add_parser("measure", help="Measure always-loaded instruction & progressive disclosure overhead")
    sp_mea.add_argument("--target")
    sp_mea.add_argument("--json", action="store_true")
    sp_mea.set_defaults(func=_cmd_measure)

    sp_ws = sub.add_parser("workspace", help="Inspect resolved active workspace vs plugin root and write safety")
    sp_ws.add_argument("--root")
    sp_ws.add_argument("--json", action="store_true")
    sp_ws.set_defaults(func=_cmd_workspace)

    # inventory subcommands
    sp_inv = sub.add_parser("inventory", help="On-demand project Harness Inventory (init, show, refresh, inspect, update)")
    inv_sub = sp_inv.add_subparsers(dest="inventory_cmd", required=True)

    for action_name, help_text in (
        ("init", "Initialize project-local Harness Inventory baseline"),
        ("refresh", "Refresh Harness Inventory while preserving stable IDs and verification evidence"),
    ):
        sp_ia = inv_sub.add_parser(action_name, help=help_text)
        sp_ia.add_argument("--root")
        sp_ia.add_argument(
            "--include-user",
            action="store_true",
            help="Explicitly authorize read-only inspection of user-level/global capabilities",
        )
        sp_ia.add_argument("--user-home", help="Override user home directory when --include-user is set")
        sp_ia.add_argument("--json", action="store_true")
        sp_ia.set_defaults(func=_cmd_inventory_init_or_refresh)

    sp_ishow = inv_sub.add_parser("show", help="Show current persisted Harness Inventory")
    sp_ishow.add_argument("--root")
    sp_ishow.add_argument("--category", choices=CAPABILITY_CATEGORIES)
    sp_ishow.add_argument("--status", choices=DISCOVERY_STATUSES)
    sp_ishow.add_argument("--concern", help="Filter capabilities by addressed taxonomy concern ID")
    sp_ishow.add_argument("--json", action="store_true")
    sp_ishow.set_defaults(func=_cmd_inventory_show)

    sp_iinsp = inv_sub.add_parser("inspect", help="Inspect a single capability record by CAP-* ID")
    sp_iinsp.add_argument("capability_id")
    sp_iinsp.add_argument("--root")
    sp_iinsp.set_defaults(func=_cmd_inventory_inspect)

    sp_iupd = inv_sub.add_parser("update", help="Update execution verification, limitations, or effectiveness evidence")
    sp_iupd.add_argument("capability_id")
    sp_iupd.add_argument("--root")
    sp_iupd.add_argument("--purpose")
    sp_iupd.add_argument("--discovery-status", choices=DISCOVERY_STATUSES)
    sp_iupd.add_argument("--exec-status", choices=EXECUTION_VERIFICATION_STATUSES)
    sp_iupd.add_argument("--limitation", action="append")
    sp_iupd.add_argument("--effectiveness", action="append")
    sp_iupd.add_argument("--add-concern", action="append", help="Add addressed taxonomy concern ID (repeatable)")
    sp_iupd.add_argument("--json", action="store_true")
    sp_iupd.set_defaults(func=_cmd_inventory_update)

    # taxonomy (progressive on-demand reference lookup)
    sp_tax = sub.add_parser("taxonomy", help="Inspect the extensible Concern, Failure-Mode & Intervention Taxonomy progressively")
    sp_tax.add_argument("--concerns", action="store_true", help="List concern domains and IDs")
    sp_tax.add_argument("--failure-modes", action="store_true", help="List failure modes (optionally filtered by --concern)")
    sp_tax.add_argument("--concern", help="Filter failure modes by concern ID")
    sp_tax.add_argument("--degradation", action="store_true", help="Show observable degradation signals, alternative explanations, and manual-only interventions")
    sp_tax.add_argument("--interventions", action="store_true", help="List intervention mechanism families and decision guidance (when to use vs avoid)")
    sp_tax.add_argument("--family", help="Filter intervention mechanisms by family ID")
    sp_tax.add_argument("--all", action="store_true", help="Show complete taxonomy")
    sp_tax.add_argument("--json", action="store_true")
    sp_tax.set_defaults(func=_cmd_taxonomy)

    # recall (progressive read-only historical intervention & lesson retrieval)
    sp_rec = sub.add_parser(
        "recall",
        help="Progressively retrieve relevant historical interventions & lessons with freshness status (read-only)",
    )
    sp_rec.add_argument("--root", help="Project root directory")
    sp_rec.add_argument("--concern", help="Filter by taxonomy concern ID")
    sp_rec.add_argument("--failure-mode", help="Filter by taxonomy failure mode ID")
    sp_rec.add_argument("--component", help="Filter by affected file/module substring")
    sp_rec.add_argument("--intervention-type", help="Filter by intervention mechanism ID")
    sp_rec.add_argument(
        "--outcome-group",
        default="all",
        choices=("all", "effective", "unsuccessful"),
        help="Filter by effective vs unsuccessful/reverted historical outcomes",
    )
    sp_rec.add_argument("--query", help="Optional keyword query across problem/intervention text")
    sp_rec.add_argument("--limit", type=int, default=15, help="Maximum matching records to return")
    sp_rec.add_argument("--json", action="store_true")
    sp_rec.set_defaults(func=_cmd_recall)

    # mode (per-project Ponytail-style observe mode toggle: on/auto | manual | off | status)
    sp_mode = sub.add_parser("mode", help="Get or set project-scoped observe mode (status, on/auto, manual, off)")
    sp_mode.add_argument(
        "value",
        nargs="?",
        default="status",
        choices=("status", "on", "auto", "manual", "manual-only", "off"),
        help="Mode to inspect or set for this project (default when unset: auto/on)",
    )
    sp_mode.add_argument("--root", help="Project root directory")
    sp_mode.add_argument("--json", action="store_true")
    sp_mode.set_defaults(func=_cmd_mode)

    # session-start (lightweight read-only SessionStart hook handler)
    sp_ss = sub.add_parser("session-start", help="Emit lightweight read-only SessionStart observe status banner")
    sp_ss.add_argument("--root", help="Project root directory (defaults to hook stdin cwd or current directory)")
    sp_ss.add_argument("--plain", action="store_true", help="Print plain status line instead of Claude Code hook JSON")
    sp_ss.set_defaults(func=_cmd_session_start)

    # metrics (read-only repo harness & HIL self-evaluation metrics; 0 LLM calls)
    sp_met = sub.add_parser("metrics", help="Evaluate repo harness improvement and HIL self-effectiveness (0 LLM calls)")
    sp_met.add_argument("--root", help="Project root directory")
    sp_met.add_argument("--since", help="Filter records from date/timestamp (YYYY-MM-DD or ISO-8601 UTC)")
    sp_met.add_argument("--until", help="Filter records up to date/timestamp (YYYY-MM-DD or ISO-8601 UTC)")
    sp_met.add_argument("--days", type=int, help="Relative rolling window in days (e.g. 7, 30, 90)")
    sp_met.add_argument(
        "--sync-usage",
        action="store_true",
        help="Persist compact session usage snapshots into .harness-loop/usage/ before computing metrics",
    )
    sp_met.add_argument("--no-usage", action="store_true", help="Skip provider session usage telemetry scan")
    sp_met.add_argument("--json", action="store_true")
    sp_met.set_defaults(func=_cmd_metrics)

    # usage (on-demand AI usage, tool call, web search, and MCP telemetry from Claude Code & Antigravity logs)
    sp_usg = sub.add_parser(
        "usage",
        help="Inspect AI tokens, tool calls, web searches, and MCP calls from Claude Code & Antigravity logs (0 LLM calls)",
    )
    sp_usg.add_argument("--root", help="Project root directory")
    sp_usg.add_argument("--since", help="Filter sessions from date/timestamp (YYYY-MM-DD or ISO-8601 UTC)")
    sp_usg.add_argument("--until", help="Filter sessions up to date/timestamp (YYYY-MM-DD or ISO-8601 UTC)")
    sp_usg.add_argument("--days", type=int, help="Relative rolling window in days (e.g. 7, 30, 90)")
    sp_usg.add_argument(
        "--agent",
        action="append",
        help="Filter by coding agent provider (repeatable: claude-code, antigravity; aliases: claude, agy)",
    )
    sp_usg.add_argument(
        "--all-projects",
        action="store_true",
        help="Scan all repositories found in local provider logs instead of only the active project",
    )
    sp_usg.add_argument(
        "--sync",
        action="store_true",
        help="Persist compact counter-only session snapshots into .harness-loop/usage/ for long-term retention",
    )
    sp_usg.add_argument(
        "--snapshots-only",
        action="store_true",
        help="Read only persisted snapshots in .harness-loop/usage/ (skip live provider logs)",
    )
    sp_usg.add_argument(
        "--live-only",
        action="store_true",
        help="Read only live provider logs (skip persisted snapshots)",
    )
    sp_usg.add_argument("--claude-dir", help="Override Claude Code projects log directory (default: ~/.claude/projects)")
    sp_usg.add_argument(
        "--antigravity-dir",
        help="Override Antigravity brain directory (default: ~/.gemini/antigravity/brain)",
    )
    sp_usg.add_argument("--json", action="store_true")
    sp_usg.set_defaults(func=_cmd_usage)

    # task (lightweight task outcome denominator records)
    sp_tsk = sub.add_parser("task", help="Log or list lightweight task outcome records (denominator for rate metrics)")
    tsk_sub = sp_tsk.add_subparsers(dest="task_cmd", required=True)

    sp_tl = tsk_sub.add_parser("log", help="Log a task outcome (clean, rework, failed, abandoned, interrupted, or unknown)")
    sp_tl.add_argument("--root")
    sp_tl.add_argument("--summary", required=True, help="Concise 1-line engineering task summary")
    sp_tl.add_argument("--outcome", default="unknown", choices=TASK_OUTCOMES)
    sp_tl.add_argument("--agent", default="unknown", help="Coding agent used (e.g. claude-code, codex, gemini)")
    sp_tl.add_argument("--category", default="unknown", choices=TASK_CATEGORIES)
    sp_tl.add_argument("--complexity", default="unknown", choices=TASK_COMPLEXITIES)
    sp_tl.add_argument("--model", help="Model used (leave omitted if unknown)")
    sp_tl.add_argument("--reasoning-effort", help="Reasoning effort level if known")
    sp_tl.add_argument("--first-pass", choices=("true", "false"), help="Whether task succeeded on first pass")
    sp_tl.add_argument("--human-corrections", type=int, help="Count of human corrections required (omit if unknown)")
    sp_tl.add_argument("--incident", action="append", help="Linked incident ID (repeatable)")
    sp_tl.add_argument("--evidence", action="append", help="Compact verification evidence reference (repeatable)")
    sp_tl.add_argument("--sampling-mode", default="routine", choices=TASK_SAMPLING_MODES)
    sp_tl.add_argument("--measured-input-tokens", type=int)
    sp_tl.add_argument("--measured-output-tokens", type=int)
    sp_tl.add_argument("--measured-total-tokens", type=int)
    sp_tl.add_argument("--measured-source", help="Source of measured tokens (required if measured tokens given)")
    sp_tl.add_argument("--estimated-total-tokens", type=int)
    sp_tl.add_argument("--estimated-basis", help="Basis for estimated token figure")
    sp_tl.add_argument("--observed-quota", help="User-reported subscription quota observation")
    sp_tl.add_argument("--duration-seconds", type=float)
    sp_tl.add_argument(
        "--from-latest-session",
        action="store_true",
        help="Auto-populate measured tokens, duration, model, and tool/web/MCP usage from the latest local session log (and snapshot it)",
    )
    sp_tl.add_argument(
        "--session-id",
        help="Auto-populate measured usage from a specific session ID or USG-* snapshot ID",
    )
    sp_tl.add_argument("--redact", action="store_true")
    sp_tl.add_argument("--json", action="store_true")
    sp_tl.set_defaults(func=_cmd_task_log)

    sp_tls = tsk_sub.add_parser("list", help="List logged task outcome records")
    sp_tls.add_argument("--root")
    sp_tls.add_argument("--outcome", choices=TASK_OUTCOMES)
    sp_tls.add_argument("--category", choices=TASK_CATEGORIES)
    sp_tls.add_argument("--json", action="store_true")
    sp_tls.set_defaults(func=_cmd_task_list)

    # feedback (independent observer quality signals: missed incidents, false positives, spot checks)
    sp_fb = sub.add_parser("feedback", help="Record or list independent observer feedback (missed incidents, spot checks)")
    fb_sub = sp_fb.add_subparsers(dest="feedback_cmd", required=True)

    sp_fba = fb_sub.add_parser("add", help="Record a missed incident, false positive, or session spot-check tally")
    sp_fba.add_argument("--root")
    sp_fba.add_argument("--type", required=True, choices=OBSERVER_FEEDBACK_TYPES)
    sp_fba.add_argument("--summary", required=True)
    sp_fba.add_argument("--agent", default="unknown")
    sp_fba.add_argument("--incident-id", help="Optional related INC-* ID")
    sp_fba.add_argument("--task-id", help="Optional related TSK-* ID")
    sp_fba.add_argument("--caught", type=int, help="Caught count (for session_spot_check)")
    sp_fba.add_argument("--missed", type=int, help="Missed count")
    sp_fba.add_argument("--noisy", type=int, help="Noisy/false-positive count")
    sp_fba.add_argument("--redact", action="store_true")
    sp_fba.add_argument("--json", action="store_true")
    sp_fba.set_defaults(func=_cmd_feedback_add)

    sp_fbl = fb_sub.add_parser("list", help="List observer feedback records")
    sp_fbl.add_argument("--root")
    sp_fbl.add_argument("--type", choices=OBSERVER_FEEDBACK_TYPES)
    sp_fbl.add_argument("--json", action="store_true")
    sp_fbl.set_defaults(func=_cmd_feedback_list)

    # impact (period-based single- or multi-repo read-only Product Impact & Evidence Report)
    sp_impact = sub.add_parser("impact", help="Generate period-based, evidence-backed HIL impact report (MD/JSON/CSV)")
    sp_impact.add_argument("--root", help="Single project root directory")
    sp_impact.add_argument("--repos", nargs="+", help="Explicit list of authorized repository paths for read-only aggregation")
    sp_impact.add_argument("--since", help="Period start (YYYY-MM-DD or ISO-8601 UTC)")
    sp_impact.add_argument("--until", help="Period end (YYYY-MM-DD or ISO-8601 UTC)")
    sp_impact.add_argument("--days", type=int, help="Rolling window in days (e.g. 7, 30, 90)")
    sp_impact.add_argument("--compare-before-after", help="Compare metrics before vs after a specific IMP-* ID")
    sp_impact.add_argument("--format", default="markdown", choices=("markdown", "json", "csv"))
    sp_impact.add_argument("--sanitize", action="store_true", help="Redact secrets and absolute paths")
    sp_impact.add_argument("--redact-repo-names", action="store_true", help="Also anonymize repository names (with --sanitize)")
    sp_impact.add_argument("--out", help="Write exported report to file path (requires --sanitize by default)")
    sp_impact.add_argument("--allow-unsanitized-out", action="store_true", help="Explicitly allow writing unsanitized report to --out")
    sp_impact.set_defaults(func=_cmd_impact)

    # case-study (structured 13-part engineering case study for any improvement, including unsuccessful ones)
    sp_cs = sub.add_parser("case-study", help="Generate structured engineering case study for an improvement")
    sp_cs.add_argument("improvement_id")
    sp_cs.add_argument("--root")
    sp_cs.add_argument("--format", default="markdown", choices=("markdown", "json"))
    sp_cs.add_argument("--no-sanitize", action="store_true", help="Keep project identifiers and paths (blocked with --out)")
    sp_cs.add_argument("--redact-repo-names", action="store_true", help="Anonymize repository name in sanitized output")
    sp_cs.add_argument("--out", help="Write sanitized case study to file path")
    sp_cs.set_defaults(func=_cmd_case_study)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (
        ValidationError,
        SensitiveDataError,
        DuplicateIncidentError,
        ObserveModeBlockedError,
        StoreError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Command-line interface for the Harness Improvement Loop (`hil`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from . import __version__
from .audit import (
    build_pre_audit_report,
    evaluate_proposal_proportion,
    format_pre_audit_markdown,
    measure_overhead,
)
from .export import build_engineering_lesson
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
from .models import (
    COST_LEVELS,
    HUMAN_DECISIONS,
    IMPROVEMENT_INTERVENTION_TYPES,
    IMPROVEMENT_OUTCOME_TYPES,
    INCIDENT_CATEGORIES,
    INCIDENT_CLASSIFICATIONS,
    INCIDENT_RESOLUTION_STATUSES,
    PRIORITY_LEVELS,
    ROOT_CAUSE_STATUSES,
    SEVERITIES,
    SUSPECTED_HARNESS_GAPS,
    TASK_COMPLEXITIES,
    TASK_OUTCOMES,
    ValidationError,
    build_resource_evidence,
    new_improvement,
    new_incident,
    utc_now_iso,
)
from .store import (
    DuplicateIncidentError,
    ProjectStore,
    SensitiveDataError,
    StoreError,
    _atomic_write_json,
    inspect_workspace,
    resolve_project_root,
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


def _cmd_capture(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    project_id = args.project_id or store.get_project_id()

    has_res = any(
        [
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
    )
    saved, similar = store.save_incident(
        rec,
        redact=args.redact,
        force_new=args.force_new,
    )
    if args.json:
        _print_json({"saved": saved, "related_candidates": similar})
    else:
        print(f"Captured incident {saved['incident_id']} [{saved['category']} / {saved['severity']}]")
        if saved["redactions_applied"]:
            print(f"  Redactions applied: {', '.join(saved['redactions_applied'])}")
        if similar:
            print("  Linked similar incidents: " + ", ".join(m["incident_id"] for m in similar[:3]))
    return 0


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
    items = store.list_incidents(status=args.status, category=args.category)
    compact = [
        {
            "incident_id": i["incident_id"],
            "timestamp": i["timestamp"],
            "status": i["resolution_status"],
            "severity": i["severity"],
            "category": i["category"],
            "classification": i["classification"],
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
    else:
        raise StoreError(f"Unrecognized ID prefix: {args.record_id} (expected INC-... or IMP-...)")
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    store = _store_from_args(args)
    report = build_pre_audit_report(store)
    if args.json:
        _print_json(report)
    else:
        print(format_pre_audit_markdown(report), end="")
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
        verification_procedure=args.verify,
        rollback_criteria=args.rollback,
        existing_relevant_capabilities=args.existing_capability,
        simpler_alternatives=args.simpler_alt,
        why_not_do_nothing=args.why_not_noop or "",
        estimated_cost=args.cost,
        priority=args.priority,
        remaining_uncertainty=args.uncertainty or "",
        harness_engineering_concepts=args.concept,
    )
    saved = store.save_improvement(rec, redact=args.redact)
    warnings = evaluate_proposal_proportion(saved, store.list_incidents())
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
        rec["human_decision"]["decision"] = args.decision
        rec["human_decision"]["decided_at"] = utc_now_iso()
        rec["human_decision"]["rationale"] = (args.rationale or "").strip()
        if args.decision == "approved":
            rec["status"] = "approved"
        elif args.decision == "deferred":
            rec["status"] = "deferred"
        elif args.decision == "rejected":
            rec["status"] = "rejected"

    updated = store.update_improvement(args.improvement_id, _mutate)
    if args.json:
        _print_json(updated)
    else:
        print(f"Recorded human decision for {updated['improvement_id']}: {updated['status']}")
    return 0


def _cmd_improve_implemented(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        rec["status"] = "implemented"
        if args.note:
            rec["validation"]["remaining_limitations"] = args.note.strip()

    updated = store.update_improvement(args.improvement_id, _mutate)
    if args.json:
        _print_json(updated)
    else:
        print(f"Marked {updated['improvement_id']} as implemented (awaiting regression verification).")
    return 0


def _cmd_improve_verify_regression(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        rec["status"] = "regression_verified"
        rec["validation"]["regression_verified_at"] = utc_now_iso()
        for ev in args.evidence:
            if ev not in rec["validation"]["regression_evidence"]:
                rec["validation"]["regression_evidence"].append(ev)
        rec["validation"]["actual_results"] = args.results.strip()
        if args.limitations:
            rec["validation"]["remaining_limitations"] = args.limitations.strip()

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

    def _mutate(rec: dict) -> None:
        rec["status"] = "observed_effective"
        rec["validation"]["real_world_observed_at"] = utc_now_iso()
        for obs in args.observation:
            if obs not in rec["validation"]["real_world_observations"]:
                rec["validation"]["real_world_observations"].append(obs)
        if args.limitations:
            rec["validation"]["remaining_limitations"] = args.limitations.strip()

    updated = store.update_improvement(args.improvement_id, _mutate, redact=args.redact)
    if args.json:
        _print_json(updated)
    else:
        print(f"Recorded real-world effectiveness observation for {updated['improvement_id']}.")
    return 0


def _cmd_improve_rollback(args: argparse.Namespace) -> int:
    store = _store_from_args(args)

    def _mutate(rec: dict) -> None:
        rec["status"] = "rolled_back"
        rec["validation"]["remaining_limitations"] = f"Rolled back: {args.reason.strip()}"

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
            print(
                f"  [{prov}] file_discovery={fd['status']} "
                f"(skills={fd['skills_valid']}, routing={fd['routing_snippet_present']}) | "
                f"activation={info['automatic_activation']['status']} "
                f"(fallback: {info['automatic_activation']['manual_fallback']})"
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
        out = dict(inv)
        out["capabilities"] = caps
        _print_json(out)
    else:
        print(format_inventory_markdown(inv, category=args.category, status=args.status), end="")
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
    )
    if args.json:
        _print_json(updated)
    else:
        print(
            f"Updated {updated['capability_id']}: discovery={updated['discovery_status']}, "
            f"exec={updated['execution_verification_status']}"
        )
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
    sp_upd.add_argument("--redact", action="store_true")
    sp_upd.add_argument("--json", action="store_true")
    sp_upd.set_defaults(func=_cmd_update)

    # list
    sp_list = sub.add_parser("list", help="List compact incident summaries")
    sp_list.add_argument("--root")
    sp_list.add_argument("--status", choices=INCIDENT_RESOLUTION_STATUSES)
    sp_list.add_argument("--category", choices=INCIDENT_CATEGORIES)
    sp_list.add_argument("--json", action="store_true")
    sp_list.set_defaults(func=_cmd_list)

    # show
    sp_show = sub.add_parser("show", help="Show full JSON record for an incident or improvement ID")
    sp_show.add_argument("record_id")
    sp_show.add_argument("--root")
    sp_show.set_defaults(func=_cmd_show)

    # audit
    sp_aud = sub.add_parser("audit", help="Run deterministic pre-audit report")
    sp_aud.add_argument("--root")
    sp_aud.add_argument("--json", action="store_true")
    sp_aud.set_defaults(func=_cmd_audit)

    # improve subcommands
    sp_imp = sub.add_parser("improve", help="Manage tracked harness improvements")
    imp_sub = sp_imp.add_subparsers(dest="improve_cmd", required=True)

    sp_ip = imp_sub.add_parser("propose", help="Propose a harness improvement linked to incidents")
    sp_ip.add_argument("--root")
    sp_ip.add_argument("--incidents", nargs="+", required=True, help="Motivating incident IDs")
    sp_ip.add_argument("--outcome", required=True, choices=IMPROVEMENT_OUTCOME_TYPES)
    sp_ip.add_argument("--intervention-type", required=True, choices=IMPROVEMENT_INTERVENTION_TYPES)
    sp_ip.add_argument("--problem", required=True)
    sp_ip.add_argument("--baseline", action="append", required=True)
    sp_ip.add_argument("--intervention", required=True)
    sp_ip.add_argument("--expected-outcome", required=True)
    sp_ip.add_argument("--verify", required=True, help="Verification procedure")
    sp_ip.add_argument("--rollback", required=True, help="Rollback or removal criteria")
    sp_ip.add_argument("--existing-capability", action="append")
    sp_ip.add_argument("--simpler-alt", action="append")
    sp_ip.add_argument("--why-not-noop")
    sp_ip.add_argument("--cost", default="low", choices=COST_LEVELS)
    sp_ip.add_argument("--priority", default="medium", choices=PRIORITY_LEVELS)
    sp_ip.add_argument("--uncertainty")
    sp_ip.add_argument("--concept", action="append")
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

    sp_io = imp_sub.add_parser("observe", help="Record real-world effectiveness observation")
    sp_io.add_argument("improvement_id")
    sp_io.add_argument("--root")
    sp_io.add_argument("--observation", action="append", required=True)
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
    sp_iupd.add_argument("--json", action="store_true")
    sp_iupd.set_defaults(func=_cmd_inventory_update)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ValidationError, SensitiveDataError, DuplicateIncidentError, StoreError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

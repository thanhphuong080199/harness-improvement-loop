"""Deterministic pre-audit analyzer, existing harness discovery, and overhead measurement."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Set

from .store import ProjectStore, get_harness_revision, get_repo_revision
from .taxonomy import EPISTEMIC_PLACEHOLDERS, NON_MODEL_EXPLANATION_DOMAINS

MARKER_BEGIN = "<!-- HIL:BEGIN -->"
MARKER_END = "<!-- HIL:END -->"

INSTRUCTION_FILES = (
    "CLAUDE.md",
    ".claude/CLAUDE.md",
    "AGENTS.md",
    "AGENTS.override.md",
    "GEMINI.md",
)

HOOK_AND_CONFIG_FILES = (
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".codex/hooks.json",
    ".gemini/settings.json",
)

VERIFICATION_MARKERS = (
    "Makefile",
    "pyproject.toml",
    "pytest.ini",
    "package.json",
    "tsconfig.json",
    "go.mod",
    "Cargo.toml",
    ".pre-commit-config.yaml",
    "ruff.toml",
    ".ruff.toml",
    ".eslintrc.json",
    ".eslintrc.js",
)

VERIFICATION_DIRS = (
    "tests",
    "test",
    "scripts",
    ".github/workflows",
    "docs",
)


def _file_metrics(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    b = len(raw.encode("utf-8"))
    lines = len(raw.splitlines())
    snippet_bytes = 0
    if MARKER_BEGIN in raw and MARKER_END in raw:
        start = raw.index(MARKER_BEGIN)
        end = raw.index(MARKER_END) + len(MARKER_END)
        snippet_bytes = len(raw[start:end].encode("utf-8"))
    return {
        "bytes": b,
        "lines": lines,
        "estimated_tokens_heuristic": max(1, round(len(raw) / 4)) if raw else 0,
        "hil_routing_bytes": snippet_bytes,
        "hil_routing_estimated_tokens_heuristic": round(snippet_bytes / 4) if snippet_bytes else 0,
    }


def _extract_frontmatter_bytes(skill_md: Path) -> Dict[str, Any]:
    raw = skill_md.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"^---\n(.*?)\n---\n?", raw, flags=re.DOTALL)
    fm_text = m.group(0) if m else ""
    name = ""
    desc = ""
    disable_model_invocation = False
    user_invocable = True
    if m:
        for line in m.group(1).splitlines():
            if line.startswith("name:"):
                name = line.split(":", 1)[1].strip().strip("\"'")
            elif line.startswith("description:"):
                desc = line.split(":", 1)[1].strip().strip("\"'")
            elif line.startswith("disable-model-invocation:"):
                disable_model_invocation = line.split(":", 1)[1].strip().lower() == "true"
            elif line.startswith("user-invocable:"):
                user_invocable = line.split(":", 1)[1].strip().lower() != "false"
    return {
        "name": name or skill_md.parent.name,
        "description": desc,
        "disable_model_invocation": disable_model_invocation,
        "user_invocable": user_invocable,
        "total_bytes": len(raw.encode("utf-8")),
        "total_lines": len(raw.splitlines()),
        "frontmatter_bytes": len(fm_text.encode("utf-8")),
        "frontmatter_estimated_tokens_heuristic": round(len(fm_text) / 4) if fm_text else 0,
    }


def discover_existing_harness(project_root: Path) -> Dict[str, Any]:
    """Inventory existing project instructions, skills, hooks, docs, and verification tools."""
    root = project_root.resolve()
    instructions: List[Dict[str, Any]] = []
    for rel in INSTRUCTION_FILES:
        p = root / rel
        if p.is_file():
            metrics = _file_metrics(p)
            instructions.append({"path": rel, **metrics})

    skills: List[Dict[str, Any]] = []
    for base in (".claude/skills", ".agents/skills", ".gemini/skills", "skills"):
        base_dir = root / base
        if not base_dir.is_dir():
            continue
        for skill_md in sorted(base_dir.glob("*/SKILL.md")):
            rel_path = str(skill_md.relative_to(root))
            info = _extract_frontmatter_bytes(skill_md)
            skills.append({"path": rel_path, "provider_root": base, **info})

    hooks_and_configs: List[str] = [rel for rel in HOOK_AND_CONFIG_FILES if (root / rel).is_file()]
    verification_files: List[str] = [rel for rel in VERIFICATION_MARKERS if (root / rel).is_file()]
    verification_dirs: List[str] = [rel for rel in VERIFICATION_DIRS if (root / rel).is_dir()]

    return {
        "instructions": instructions,
        "skills": skills,
        "hooks_and_configs": hooks_and_configs,
        "verification_files": verification_files,
        "verification_dirs": verification_dirs,
    }


def _collect_imp_signals(
    imp: Dict[str, Any],
    incidents_by_id: Dict[str, Dict[str, Any]],
) -> Dict[str, Set[str]]:
    concerns: Set[str] = set()
    failure_modes: Set[str] = set()
    components: Set[str] = set()
    tax = imp.get("taxonomy") if isinstance(imp.get("taxonomy"), dict) else {}
    for c in tax.get("concerns", []):
        if c and c not in EPISTEMIC_PLACEHOLDERS:
            concerns.add(c)
    for m in tax.get("failure_modes", []):
        if m and m not in EPISTEMIC_PLACEHOLDERS:
            failure_modes.add(m)
    for inc_id in imp.get("motivating_incidents", []):
        inc = incidents_by_id.get(inc_id)
        if not inc:
            continue
        itax = inc.get("taxonomy") if isinstance(inc.get("taxonomy"), dict) else {}
        for c in itax.get("concerns", []):
            if c and c not in EPISTEMIC_PLACEHOLDERS:
                concerns.add(c)
        for m in itax.get("failure_modes", []):
            if m and m not in EPISTEMIC_PLACEHOLDERS:
                failure_modes.add(m)
        for comp in inc.get("facts", {}).get("affected_components", []):
            if comp:
                components.add(comp)
    return {"concerns": concerns, "failure_modes": failure_modes, "components": components}


def evaluate_proposal_proportion(
    improvement: Dict[str, Any],
    incidents: List[Dict[str, Any]],
    historical_improvements: Optional[List[Dict[str, Any]]] = None,
) -> List[str]:
    """Deterministic anti-bloat, historical-learning, and proportion warnings."""
    warnings: List[str] = []
    incidents_by_id = {i["incident_id"]: i for i in incidents if i.get("incident_id")}
    motivating_ids = set(improvement.get("motivating_incidents", []))
    linked = [i for i in incidents if i.get("incident_id") in motivating_ids]

    outcome = improvement.get("outcome_type")
    cost = improvement.get("proposal", {}).get("estimated_cost")
    prob = improvement.get("problem", {})
    prop = improvement.get("proposal", {})
    existing_caps = prob.get("existing_relevant_capabilities", [])
    simpler_alts = prob.get("simpler_alternatives", [])

    if outcome == "add_new_capability" and existing_caps:
        warnings.append(
            "Existing relevant capabilities were identified ("
            + ", ".join(existing_caps)
            + "); verify why improving an existing capability is insufficient before adding a new one."
        )

    if outcome in ("add_new_capability", "improve_existing_capability", "replace_capability") and not simpler_alts:
        warnings.append(
            "No simpler alternatives are documented in 'problem.simpler_alternatives'. "
            "Document at least one lower-cost alternative or explain why doing nothing is insufficient."
        )

    if len(linked) <= 1 and cost == "high":
        severities = {i.get("severity") for i in linked}
        if not (severities & {"high", "critical"}):
            warnings.append(
                "High-cost intervention proposed from a single non-critical incident. "
                "Consider fixing the defect only, running a small experiment, or waiting for recurrence."
            )

    if linked and all(i.get("classification") == "ordinary_software_defect" for i in linked):
        if outcome not in ("fix_defect_only", "defer", "reject", "gather_more_evidence"):
            warnings.append(
                "All motivating incidents are classified as 'ordinary_software_defect'. "
                "A harness change may be unnecessary unless a systemic verification gap is evidenced."
            )

    if linked and all(
        i.get("analysis", {}).get("root_cause_status") in ("unverified", "hypothesis")
        for i in linked
    ):
        if outcome in ("add_new_capability", "replace_capability"):
            warnings.append(
                "Motivating incident root causes are still unverified hypotheses; "
                "prefer 'experiment_first' or 'gather_more_evidence' before adding permanent harness complexity."
            )

    if prob.get("diagnosis_confidence") == "low" and outcome in ("add_new_capability", "replace_capability"):
        warnings.append(
            "Diagnosis confidence is 'low'; prefer 'gather_more_evidence' or a reversible 'experiment_first' "
            "instead of introducing permanent harness complexity."
        )

    # Historical intervention learning guard (Scenario 10): warn if repeating an unsuccessful intervention without citing it.
    if historical_improvements:
        cur_id = improvement.get("improvement_id")
        cur_type = improvement.get("intervention_type")
        prior_refs = set(prob.get("prior_experience_refs", []) or [])
        cur_sigs = _collect_imp_signals(improvement, incidents_by_id)
        for prev in historical_improvements:
            prev_id = prev.get("improvement_id")
            if not prev_id or prev_id == cur_id:
                continue
            prev_status = prev.get("status")
            prev_verdict = (prev.get("validation") or {}).get("effectiveness_verdict")
            is_unsuccessful = prev_status in ("ineffective", "harmful", "rolled_back") or prev_verdict in (
                "ineffective",
                "harmful",
                "rolled_back",
            )
            if not is_unsuccessful:
                continue
            if prev.get("intervention_type") != cur_type:
                continue
            prev_sigs = _collect_imp_signals(prev, incidents_by_id)
            overlap_fm = cur_sigs["failure_modes"] & prev_sigs["failure_modes"]
            overlap_c = cur_sigs["concerns"] & prev_sigs["concerns"]
            if (overlap_fm or overlap_c) and prev_id not in prior_refs:
                overlap_desc = ", ".join(sorted(overlap_fm or overlap_c))
                warnings.append(
                    f"Historical learning guard: prior intervention '{prev_id}' used the same mechanism "
                    f"('{cur_type}') for [{overlap_desc}] and ended '{prev_status}' (verdict='{prev_verdict}'). "
                    f"Inspect `hil show {prev_id}` and cite it in `--prior-experience` with new justification "
                    f"before repeating this approach."
                )

    # Provider compatibility guard (Scenario 12)
    pc = prop.get("provider_compatibility") if isinstance(prop.get("provider_compatibility"), dict) else {}
    if (
        pc.get("scope") == "provider_specific"
        or improvement.get("intervention_type") == "provider_hook_or_scoped_rule"
    ) and not str(pc.get("note", "")).strip():
        warnings.append(
            "Provider compatibility guard: provider-specific intervention has no compatibility note. "
            "Document which coding agents are covered (Claude Code / Codex / Gemini) and any portability limitations "
            "or untested providers via `--provider-note`."
        )

    # Resource optimization policy guardrails
    int_type = improvement.get("intervention_type")
    prop_text = (
        str(improvement.get("proposal", {}).get("intervention", ""))
        + " "
        + str(improvement.get("proposal", {}).get("verification_procedure", ""))
    ).lower()

    if int_type == "model_or_effort_guidance":
        alt_text = " ".join(simpler_alts).lower()
        if not any(k in alt_text for k in ("eliminat", "prun", "target", "cache", "redundant", "scope", "subagent")):
            warnings.append(
                "Resource policy: prefer eliminating unnecessary work (redundant reads, bloated context, "
                "unnecessary skills/subagents, broad verification) before reducing model/reasoning effort. "
                "Document why waste-elimination alternatives were insufficient."
            )
        verify_text = str(improvement.get("proposal", {}).get("verification_procedure", "")).lower()
        if not any(k in verify_text for k in ("correct", "quality", "test", "pass", "regression", "accuracy")):
            warnings.append(
                "Resource policy: verify that changing model or reasoning effort preserves or improves "
                "task correctness in 'proposal.verification_procedure'."
            )

    if int_type == "model_escalation_guidance":
        alt_text = " ".join(simpler_alts).lower()
        if not any(
            k in alt_text
            for k in ("checkpoint", "context", "fresh session", "strategy", "verif", "instruction", "tool", "compact")
        ):
            warnings.append(
                "Degradation policy: before proposing model escalation, document why lower-cost interventions "
                "(checkpointing, context refresh, fresh session, strategy change, independent verification, or "
                "fixing context/instructions/tooling) were insufficient in 'problem.simpler_alternatives'."
            )

    forbidden_mvp_phrases = (
        ("automatic model routing", "automatic model routing"),
        ("auto-routing", "automatic model routing"),
        ("auto-escalat", "automatic model escalation"),
        ("automatic session reset", "automatic session reset"),
        ("automatic degradation intervention", "automatic degradation intervention execution"),
        ("agent intelligence scor", "automated agent intelligence scoring"),
        ("intelligence scoring", "automated agent intelligence scoring"),
        ("speculative monitoring", "speculative monitoring infrastructure"),
        ("continuous telemetry", "continuous telemetry collection"),
        ("telemetry daemon", "continuous telemetry collection"),
        ("external monitoring", "external monitoring services"),
        ("hard budget", "hard budget enforcement"),
    )
    for needle, label in forbidden_mvp_phrases:
        if needle in prop_text:
            warnings.append(
                f"MVP scope guard: proposal mentions '{label}', which is out of scope for the lightweight MVP. "
                f"Prefer eliminating unnecessary work or manual human-approved workflows using native agent capabilities."
            )

    return warnings


def _assess_intervention_freshness(
    imp: Dict[str, Any],
    *,
    current_harness_rev: Optional[str],
    current_repo_rev: Optional[str],
    post_recurrence_count: int = 0,
) -> Dict[str, Any]:
    """Assess whether a historical intervention's applicability may be stale or invalidated."""
    status = imp.get("status", "proposed")
    val = imp.get("validation") or {}
    verdict = val.get("effectiveness_verdict", "pending")
    impl_hrev = imp.get("implemented_harness_revision") or imp.get("harness_revision")
    impl_rrev = imp.get("implemented_repo_revision") or imp.get("repo_revision")
    reasons: List[str] = []

    if status in ("ineffective", "harmful", "rolled_back", "removed") or verdict in (
        "ineffective",
        "harmful",
        "rolled_back",
        "removed",
    ):
        freshness = "unsuccessful_or_reverted"
        reasons.append(f"Historical intervention ended '{status}' (verdict='{verdict}').")
    elif post_recurrence_count > 0:
        freshness = "regressed_or_invalidated"
        reasons.append(
            f"{post_recurrence_count} matching incident(s) recurred after implementation; re-evaluate effectiveness."
        )
    elif status not in ("observed_effective", "partially_effective", "adapted"):
        freshness = "unverified_in_real_world"
        reasons.append(f"Status is '{status}'; real-world effectiveness not yet established.")
    elif impl_hrev and current_harness_rev and impl_hrev != current_harness_rev:
        freshness = "harness_changed_verify_applicability"
        reasons.append(
            f"Harness revision changed since implementation ({impl_hrev} -> {current_harness_rev}); verify applicability before reusing."
        )
    elif impl_rrev and current_repo_rev and impl_rrev != current_repo_rev:
        freshness = "repo_changed_verify_applicability"
        reasons.append(
            f"Repository revision advanced ({impl_rrev} -> {current_repo_rev}); confirm conditions still hold."
        )
    else:
        freshness = "current"

    return {
        "freshness_status": freshness,
        "implemented_harness_revision": impl_hrev,
        "current_harness_revision": current_harness_rev,
        "implemented_repo_revision": impl_rrev,
        "current_repo_revision": current_repo_rev,
        "reasons": reasons,
    }


def _count_post_fix_recurrences_for_imp(
    imp: Dict[str, Any],
    active_incidents: List[Dict[str, Any]],
    incidents_by_id: Dict[str, Dict[str, Any]],
) -> int:
    cutoff = (
        imp.get("implemented_at")
        or (imp.get("validation") or {}).get("regression_verified_at")
        or (imp.get("human_decision") or {}).get("decided_at")
        or ""
    )
    if not cutoff:
        return 0
    sigs = _collect_imp_signals(imp, incidents_by_id)
    target_fms = sigs["failure_modes"]
    if not target_fms:
        return 0
    motivating = set(imp.get("motivating_incidents", []))
    count = 0
    for inc in active_incidents:
        iid = inc.get("incident_id")
        if not iid or iid in motivating:
            continue
        ts = str(inc.get("timestamp", ""))
        if not ts or ts <= cutoff:
            continue
        itax = inc.get("taxonomy") if isinstance(inc.get("taxonomy"), dict) else {}
        inc_fms = {m for m in itax.get("failure_modes", []) if m and m not in EPISTEMIC_PLACEHOLDERS}
        if inc_fms & target_fms:
            count += 1
    return count


def build_historical_recall(
    store: ProjectStore,
    *,
    concern: Optional[str] = None,
    failure_mode: Optional[str] = None,
    component: Optional[str] = None,
    intervention_type: Optional[str] = None,
    outcome_group: str = "all",
    query: Optional[str] = None,
    limit: int = 15,
) -> Dict[str, Any]:
    """Read-only, progressive retrieval of relevant historical interventions and lessons (0 LLM calls).

    Surfaces BOTH effective and unsuccessful/reverted interventions alongside explicit freshness flags
    so future coding sessions and audits can learn from history without loading the entire store or
    blindly following obsolete conclusions.
    """
    incidents = store.list_incidents()
    active_incidents = [
        i for i in incidents if i.get("resolution_status") not in ("duplicate", "dismissed")
    ]
    incidents_by_id = {i["incident_id"]: i for i in incidents if i.get("incident_id")}
    improvements = store.list_improvements()
    lessons = store.list_lessons()

    cur_hrev = get_harness_revision(store.project_root)
    cur_rrev = get_repo_revision(store.project_root)

    q_tokens = {t for t in re.findall(r"[a-z0-9_./-]{3,}", (query or "").lower())}
    comp_filter = (component or "").strip().lower()

    matched_improvements: List[Dict[str, Any]] = []
    for imp in improvements:
        st = imp.get("status", "proposed")
        verdict = (imp.get("validation") or {}).get("effectiveness_verdict", "pending")
        is_effective = st in ("observed_effective", "partially_effective", "adapted") or verdict in (
            "effective",
            "partially_effective",
            "adapted",
        )
        is_unsuccessful = st in ("ineffective", "harmful", "rolled_back", "removed", "rejected") or verdict in (
            "ineffective",
            "harmful",
            "rolled_back",
            "removed",
        )

        if outcome_group == "effective" and not is_effective:
            continue
        if outcome_group == "unsuccessful" and not is_unsuccessful:
            continue

        sigs = _collect_imp_signals(imp, incidents_by_id)
        if concern and concern not in sigs["concerns"]:
            continue
        if failure_mode and failure_mode not in sigs["failure_modes"]:
            continue
        if intervention_type and imp.get("intervention_type") != intervention_type:
            continue
        if comp_filter and not any(comp_filter in c.lower() for c in sigs["components"]):
            continue

        score = 0
        if concern and concern in sigs["concerns"]:
            score += 3
        if failure_mode and failure_mode in sigs["failure_modes"]:
            score += 4
        if comp_filter and any(comp_filter in c.lower() for c in sigs["components"]):
            score += 3
        if intervention_type and imp.get("intervention_type") == intervention_type:
            score += 2
        if q_tokens:
            blob = " ".join(
                [
                    str(imp.get("problem", {}).get("original_problem", "")),
                    str(imp.get("proposal", {}).get("intervention", "")),
                    str(imp.get("intervention_type", "")),
                    " ".join(sigs["concerns"]),
                    " ".join(sigs["failure_modes"]),
                    " ".join(sigs["components"]),
                ]
            ).lower()
            hits = sum(1 for tok in q_tokens if tok in blob)
            if hits == 0:
                continue
            score += hits

        post_rec = _count_post_fix_recurrences_for_imp(imp, active_incidents, incidents_by_id)
        freshness = _assess_intervention_freshness(
            imp,
            current_harness_rev=cur_hrev,
            current_repo_rev=cur_rrev,
            post_recurrence_count=post_rec,
        )
        val = imp.get("validation") or {}
        prop = imp.get("proposal") or {}
        matched_improvements.append(
            {
                "improvement_id": imp["improvement_id"],
                "status": st,
                "effectiveness_verdict": verdict,
                "outcome_bucket": "unsuccessful" if is_unsuccessful else ("effective" if is_effective else "pending_or_in_progress"),
                "outcome_type": imp.get("outcome_type"),
                "intervention_type": imp.get("intervention_type"),
                "problem": imp.get("problem", {}).get("original_problem", ""),
                "intervention": prop.get("intervention", ""),
                "concerns": sorted(sigs["concerns"]),
                "failure_modes": sorted(sigs["failure_modes"]),
                "affected_components": sorted(sigs["components"]),
                "applicability_conditions": prop.get("applicability_conditions", []),
                "provider_compatibility": prop.get("provider_compatibility"),
                "observed_cost_impact": val.get("observed_cost_impact", "unknown"),
                "remaining_limitations": val.get("remaining_limitations", ""),
                "post_fix_recurrences": post_rec,
                "freshness": freshness,
                "prior_experience_refs": imp.get("problem", {}).get("prior_experience_refs", []),
                "relevance_score": score,
                "updated_at": imp.get("updated_at") or imp.get("created_at"),
            }
        )

    matched_improvements.sort(
        key=lambda r: (r["relevance_score"], r["outcome_bucket"] == "unsuccessful", r["updated_at"] or ""),
        reverse=True,
    )
    matched_improvements = matched_improvements[: max(1, limit)]

    matched_lessons: List[Dict[str, Any]] = []
    for les in lessons:
        ltax = les.get("taxonomy") if isinstance(les.get("taxonomy"), dict) else {}
        l_concerns = set(ltax.get("concerns", []))
        l_fms = set(ltax.get("failure_modes", []))
        if concern and concern not in l_concerns:
            continue
        if failure_mode and failure_mode not in l_fms:
            continue
        if intervention_type and (les.get("intervention") or {}).get("intervention_type") != intervention_type:
            continue
        if q_tokens:
            lblob = " ".join(
                [
                    str(les.get("engineering_problem", "")),
                    str((les.get("intervention") or {}).get("description", "")),
                    " ".join(l_concerns),
                    " ".join(l_fms),
                ]
            ).lower()
            if not any(tok in lblob for tok in q_tokens):
                continue
        matched_lessons.append(
            {
                "lesson_id": les.get("lesson_id"),
                "validation_scope": les.get("validation_scope"),
                "confidence": les.get("confidence"),
                "engineering_problem": les.get("engineering_problem"),
                "intervention_type": (les.get("intervention") or {}).get("intervention_type"),
                "applicability_conditions": les.get("applicability_conditions", []),
                "limitations": les.get("limitations", ""),
                "source_improvement_id": (les.get("provenance") or {}).get("source_improvement_id"),
            }
        )

    return {
        "project_id": store.get_project_id(),
        "store_initialized": store.is_initialized(),
        "filters": {
            "concern": concern,
            "failure_mode": failure_mode,
            "component": component,
            "intervention_type": intervention_type,
            "outcome_group": outcome_group,
            "query": query,
            "limit": limit,
        },
        "current_revisions": {
            "repo_revision": cur_rrev,
            "harness_revision": cur_hrev,
        },
        "summary": {
            "total_improvements_scanned": len(improvements),
            "matched_improvements": len(matched_improvements),
            "effective_matches": sum(1 for m in matched_improvements if m["outcome_bucket"] == "effective"),
            "unsuccessful_matches": sum(1 for m in matched_improvements if m["outcome_bucket"] == "unsuccessful"),
            "stale_or_regressed_matches": sum(
                1
                for m in matched_improvements
                if m["freshness"]["freshness_status"]
                in ("harness_changed_verify_applicability", "repo_changed_verify_applicability", "regressed_or_invalidated")
            ),
            "matched_lessons": len(matched_lessons),
        },
        "historical_improvements": matched_improvements,
        "exported_lessons": matched_lessons[: max(1, limit)],
        "epistemic_note": (
            "Historical interventions are inspectable engineering evidence, NOT permanent automatic rules. "
            "Verify applicability conditions, check freshness status, and confirm current symptoms share the same root cause before reusing."
        ),
    }


def format_historical_recall_markdown(recall: Dict[str, Any]) -> str:
    s = recall["summary"]
    lines: List[str] = [
        f"# Historical Intervention Recall: `{recall['project_id']}`",
        "",
        f"- **Matched improvements:** {s['matched_improvements']} (scanned={s['total_improvements_scanned']} | "
        f"effective={s['effective_matches']}, unsuccessful={s['unsuccessful_matches']}, "
        f"stale/regressed={s['stale_or_regressed_matches']}) | **Lessons:** {s['matched_lessons']}",
        f"- **Current revisions:** repo=`{recall['current_revisions']['repo_revision']}`, "
        f"harness=`{recall['current_revisions']['harness_revision']}`",
        f"- **Guidance:** {recall['epistemic_note']}",
        "",
        "## Matching Historical Improvements",
    ]
    if not recall["historical_improvements"]:
        lines.append("- No matching historical improvements found for the given filters.")
    for item in recall["historical_improvements"]:
        fr = item["freshness"]["freshness_status"]
        lines.append(
            f"- `{item['improvement_id']}` [{item['status']} / verdict=`{item['effectiveness_verdict']}` | "
            f"`{item['intervention_type']}` | freshness=`{fr}` | post_recurrences={item['post_fix_recurrences']}]"
        )
        lines.append(f"  - *Problem:* {item['problem']}")
        lines.append(f"  - *Intervention:* {item['intervention']}")
        if item["freshness"]["reasons"]:
            lines.append(f"  - *Freshness note:* {'; '.join(item['freshness']['reasons'])}")
        if item["applicability_conditions"]:
            lines.append(f"  - *Applicability:* {'; '.join(item['applicability_conditions'])}")
        if item["remaining_limitations"]:
            lines.append(f"  - *Limitations:* {item['remaining_limitations']}")

    if recall["exported_lessons"]:
        lines.extend(["", "## Matching Local Exported Lessons"])
        for les in recall["exported_lessons"]:
            lines.append(
                f"- `{les['lesson_id']}` [scope=`{les['validation_scope']}` | confidence=`{les['confidence']}` | "
                f"from=`{les['source_improvement_id']}`]: {les['engineering_problem']}"
            )
    return "\n".join(lines) + "\n"


def build_pre_audit_report(
    store: ProjectStore,
    *,
    include_usage: bool = True,
    sync_usage: bool = False,
    claude_projects_dir: Optional[Path] = None,
    antigravity_brain_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Generate a compact, evidence-first pre-audit summary without any LLM calls."""
    from .inventory import load_inventory
    from .usage import build_usage_report

    incidents = store.list_incidents()
    improvements = store.list_improvements()
    existing_harness = discover_existing_harness(store.project_root)
    inv = load_inventory(store)

    inventory_summary: Dict[str, Any]
    if inv:
        caps = inv.get("capabilities", [])
        active_caps = [c for c in caps if c.get("discovery_status") != "deprecated"]
        inventory_summary = {
            "initialized": True,
            "refreshed_at": inv.get("refreshed_at"),
            "inspected_scopes": inv.get("inspected_scopes", []),
            "total_capabilities": len(caps),
            "active_capabilities": len(active_caps),
            "stale_count": sum(1 for c in caps if c.get("stale")),
            "unverified_execution_count": sum(
                1 for c in active_caps if c.get("execution_verification_status") == "unverified"
            ),
            "category_coverage": inv.get("category_coverage", {}),
            "concern_coverage": inv.get("concern_coverage", {}),
            "capabilities": [
                {
                    "capability_id": c["capability_id"],
                    "category": c["category"],
                    "addressed_concerns": c.get("addressed_concerns", []),
                    "name": c["name"],
                    "location": c["location"],
                    "scope": c["scope"],
                    "discovery_status": c["discovery_status"],
                    "execution_verification_status": c["execution_verification_status"],
                    "related_incidents": c.get("related_incidents", []),
                    "stale": bool(c.get("stale")),
                }
                for c in active_caps
            ],
        }
    else:
        inventory_summary = {
            "initialized": False,
            "note": "No persisted inventory yet. Run `hil inventory init` to record a reusable project baseline.",
            "capabilities": [],
        }

    active_incidents = [
        i for i in incidents if i.get("resolution_status") not in ("duplicate", "dismissed")
    ]
    open_incidents = [i for i in active_incidents if i.get("resolution_status") == "open"]

    by_category: Dict[str, List[str]] = defaultdict(list)
    by_gap: Dict[str, List[str]] = defaultdict(list)
    by_component: Dict[str, List[str]] = defaultdict(list)
    by_concern: Dict[str, List[str]] = defaultdict(list)
    by_failure_mode: Dict[str, List[str]] = defaultdict(list)
    by_classification: Dict[str, int] = defaultdict(int)

    unresolved_hypotheses: List[Dict[str, Any]] = []
    unclassified_or_uncertain: List[Dict[str, Any]] = []
    degradation_observations: List[Dict[str, Any]] = []

    for inc in active_incidents:
        inc_id = inc["incident_id"]
        cat = inc.get("category", "other")
        if cat not in ("unclassified", "other"):
            by_category[cat].append(inc_id)
        gap = inc.get("analysis", {}).get("suspected_harness_gap", "unknown")
        if gap not in ("none", "unknown", "unclassified"):
            by_gap[gap].append(inc_id)
        for comp in inc.get("facts", {}).get("affected_components", []):
            by_component[comp].append(inc_id)
        by_classification[inc.get("classification", "unverified_hypothesis")] += 1

        # Multi-label taxonomy aggregation (gracefully handles legacy v1.0 records without 'taxonomy')
        tax = inc.get("taxonomy") if isinstance(inc.get("taxonomy"), dict) else None
        inc_concerns = tax.get("concerns", ["unclassified"]) if tax else ["unclassified"]
        inc_modes = tax.get("failure_modes", ["unclassified"]) if tax else ["unclassified"]
        tax_conf = tax.get("classification_confidence", "unclassified") if tax else "unclassified"

        for cid in inc_concerns:
            by_concern[cid].append(inc_id)
        for fmid in inc_modes:
            by_failure_mode[fmid].append(inc_id)

        is_uncertain_or_unclassified = (
            tax is None
            or tax_conf in ("unclassified", "uncertain")
            or inc.get("category") == "unclassified"
            or inc.get("classification") == "unclassified"
            or all(c in EPISTEMIC_PLACEHOLDERS for c in inc_concerns)
            or all(m in EPISTEMIC_PLACEHOLDERS for m in inc_modes)
        )
        if is_uncertain_or_unclassified:
            unclassified_or_uncertain.append(
                {
                    "incident_id": inc_id,
                    "classification_confidence": tax_conf,
                    "concerns": inc_concerns,
                    "failure_modes": inc_modes,
                    "legacy_v1_record": tax is None,
                }
            )

        deg = inc.get("degradation_evidence")
        if isinstance(deg, dict):
            checked_domains = sorted(
                {
                    str(a.get("domain", "")).strip()
                    for a in deg.get("alternative_explanations_considered", [])
                    if isinstance(a, dict) and str(a.get("domain", "")).strip() in NON_MODEL_EXPLANATION_DOMAINS
                }
            )
            degradation_observations.append(
                {
                    "incident_id": inc_id,
                    "observed_behaviors": list(deg.get("observed_behaviors", [])),
                    "session_stage": deg.get("session_stage", "unknown"),
                    "compaction_occurred": deg.get("compaction_occurred"),
                    "non_model_alternatives_checked": checked_domains,
                    "candidate_interventions_manual_only": list(deg.get("candidate_interventions", [])),
                    "root_cause_status": inc.get("analysis", {}).get("root_cause_status", "unverified"),
                }
            )

        rc_status = inc.get("analysis", {}).get("root_cause_status")
        if rc_status in ("unverified", "hypothesis") and inc.get("resolution_status") in (
            "open",
            "linked_to_improvement",
        ):
            unresolved_hypotheses.append(
                {
                    "incident_id": inc_id,
                    "root_cause_status": rc_status,
                    "hypotheses": inc.get("analysis", {}).get("hypotheses", []),
                    "suspected_harness_gap": gap,
                }
            )

    recurring_patterns: List[Dict[str, Any]] = []
    for fmid, ids in sorted(by_failure_mode.items(), key=lambda kv: len(kv[1]), reverse=True):
        if fmid not in EPISTEMIC_PLACEHOLDERS and len(ids) >= 2:
            recurring_patterns.append(
                {
                    "dimension": "failure_mode",
                    "key": fmid,
                    "count": len(ids),
                    "incident_ids": ids,
                }
            )
    for cid, ids in sorted(by_concern.items(), key=lambda kv: len(kv[1]), reverse=True):
        if cid not in EPISTEMIC_PLACEHOLDERS and len(ids) >= 2:
            recurring_patterns.append(
                {
                    "dimension": "concern",
                    "key": cid,
                    "count": len(ids),
                    "incident_ids": ids,
                }
            )
    for gap, ids in sorted(by_gap.items(), key=lambda kv: len(kv[1]), reverse=True):
        if len(ids) >= 2:
            recurring_patterns.append(
                {
                    "dimension": "suspected_harness_gap",
                    "key": gap,
                    "count": len(ids),
                    "incident_ids": ids,
                }
            )
    for cat, ids in sorted(by_category.items(), key=lambda kv: len(kv[1]), reverse=True):
        if len(ids) >= 2:
            recurring_patterns.append(
                {
                    "dimension": "category",
                    "key": cat,
                    "count": len(ids),
                    "incident_ids": ids,
                }
            )
    for comp, ids in sorted(by_component.items(), key=lambda kv: len(kv[1]), reverse=True):
        if len(ids) >= 2:
            recurring_patterns.append(
                {
                    "dimension": "affected_component",
                    "key": comp,
                    "count": len(ids),
                    "incident_ids": ids,
                }
            )

    high_impact_open = [
        i["incident_id"]
        for i in open_incidents
        if i.get("severity") in ("high", "critical")
        and i.get("classification") != "ordinary_software_defect"
    ]

    if not active_incidents:
        default_recommendation = "no_action_no_incidents"
        recommendation_note = "No active incidents recorded. No harness change is warranted."
    elif not recurring_patterns and not high_impact_open:
        default_recommendation = "no_harness_change_likely_sufficient"
        recommendation_note = (
            "No recurring patterns (>=2 incidents) and no high/critical systemic open incidents. "
            "Default to fixing individual defects only unless strong systemic risk is demonstrated."
        )
    else:
        default_recommendation = "audit_candidates_present"
        recommendation_note = (
            "Recurring patterns or high-impact systemic incidents detected. "
            "Inspect existing harness capabilities first and prefer the smallest effective intervention."
        )

    incidents_by_id = {i["incident_id"]: i for i in incidents if i.get("incident_id")}
    cur_hrev = get_harness_revision(store.project_root)
    cur_rrev = get_repo_revision(store.project_root)

    improvement_summary = {
        "total": len(improvements),
        "pending_human_decision": [
            imp["improvement_id"]
            for imp in improvements
            if imp.get("human_decision", {}).get("decision") == "pending"
            and imp.get("status") == "proposed"
        ],
        "awaiting_regression_verification": [
            imp["improvement_id"] for imp in improvements if imp.get("status") == "implemented"
        ],
        "awaiting_real_world_observation": [
            imp["improvement_id"]
            for imp in improvements
            if imp.get("status") == "regression_verified"
        ],
        "observed_effective": [
            imp["improvement_id"]
            for imp in improvements
            if imp.get("status") == "observed_effective"
        ],
        "partially_effective": [
            imp["improvement_id"]
            for imp in improvements
            if imp.get("status") == "partially_effective"
        ],
        "adapted": [
            imp["improvement_id"] for imp in improvements if imp.get("status") == "adapted"
        ],
        "unsuccessful_or_reverted": [
            {
                "improvement_id": imp["improvement_id"],
                "status": imp.get("status"),
                "verdict": (imp.get("validation") or {}).get("effectiveness_verdict"),
                "intervention_type": imp.get("intervention_type"),
                "problem": imp.get("problem", {}).get("original_problem", ""),
            }
            for imp in improvements
            if imp.get("status") in ("ineffective", "harmful", "rolled_back", "removed", "rejected")
        ],
        "proportion_warnings": {
            imp["improvement_id"]: warnings
            for imp in improvements
            for warnings in [
                evaluate_proposal_proportion(imp, incidents, historical_improvements=improvements)
            ]
            if warnings
        },
    }

    # Progressive historical experience matching current open/recurring failure modes & concerns
    open_fms: Set[str] = set()
    open_concerns: Set[str] = set()
    open_components: Set[str] = set()
    for inc in open_incidents:
        itax = inc.get("taxonomy") if isinstance(inc.get("taxonomy"), dict) else {}
        open_fms.update(m for m in itax.get("failure_modes", []) if m and m not in EPISTEMIC_PLACEHOLDERS)
        open_concerns.update(c for c in itax.get("concerns", []) if c and c not in EPISTEMIC_PLACEHOLDERS)
        open_components.update(inc.get("facts", {}).get("affected_components", []))

    relevant_history: List[Dict[str, Any]] = []
    for imp in improvements:
        if imp.get("status") == "proposed":
            continue
        sigs = _collect_imp_signals(imp, incidents_by_id)
        matched_fms = sorted(sigs["failure_modes"] & open_fms)
        matched_concerns = sorted(sigs["concerns"] & open_concerns)
        matched_comps = sorted(sigs["components"] & open_components)
        if not (matched_fms or matched_concerns or matched_comps):
            continue
        post_rec = _count_post_fix_recurrences_for_imp(imp, active_incidents, incidents_by_id)
        freshness = _assess_intervention_freshness(
            imp,
            current_harness_rev=cur_hrev,
            current_repo_rev=cur_rrev,
            post_recurrence_count=post_rec,
        )
        relevant_history.append(
            {
                "improvement_id": imp["improvement_id"],
                "status": imp.get("status"),
                "effectiveness_verdict": (imp.get("validation") or {}).get("effectiveness_verdict", "pending"),
                "intervention_type": imp.get("intervention_type"),
                "matched_failure_modes": matched_fms,
                "matched_concerns": matched_concerns,
                "matched_components": matched_comps,
                "freshness_status": freshness["freshness_status"],
                "freshness_reasons": freshness["reasons"],
                "post_fix_recurrences": post_rec,
                "problem": imp.get("problem", {}).get("original_problem", ""),
            }
        )

    # Lightweight cumulative harness complexity signals (Scenario 19)
    cumulative_complexity_signals: List[str] = []
    total_instr_bytes = sum(i.get("bytes", 0) for i in existing_harness.get("instructions", []))
    if total_instr_bytes > 12288:
        cumulative_complexity_signals.append(
            f"Always-loaded instructions total {total_instr_bytes} bytes (>12 KiB); review for pruning or path-scoping before adding more rules."
        )
    auto_skills = [
        s for s in existing_harness.get("skills", []) if not s.get("disable_model_invocation")
    ]
    unique_auto_names = sorted({s.get("name", "") for s in auto_skills if s.get("name")})
    if len(unique_auto_names) >= 4:
        cumulative_complexity_signals.append(
            f"{len(unique_auto_names)} auto-eligible skills detected ({', '.join(unique_auto_names[:6])}); check for overlapping triggers or consolidation opportunities."
        )
    ineffective_or_stale_count = len(improvement_summary["unsuccessful_or_reverted"])
    if ineffective_or_stale_count >= 2:
        cumulative_complexity_signals.append(
            f"{ineffective_or_stale_count} historical improvement(s) ended ineffective/harmful/rolled_back/removed; prefer simplifying or replacing over stacking new rules."
        )

    taxonomy_summary = {
        "by_concern": {k: list(v) for k, v in sorted(by_concern.items())},
        "by_failure_mode": {k: list(v) for k, v in sorted(by_failure_mode.items())},
        "unclassified_or_uncertain_incidents": unclassified_or_uncertain,
        "degradation_observations": degradation_observations,
    }

    usage_summary: Optional[Dict[str, Any]] = None
    if include_usage:
        u_rep = build_usage_report(
            store,
            sync=sync_usage,
            claude_projects_dir=claude_projects_dir,
            antigravity_brain_dir=antigravity_brain_dir,
        )
        us = u_rep["summary"]
        usage_summary = {
            "sessions_count": us["sessions_count"],
            "sources": u_rep["sources"],
            "sync_result": u_rep.get("sync_result"),
            "tokens": us["tokens"],
            "cost_usd_known_total": us["cost_usd_known_total"],
            "tool_calls_total": us["tool_calls_total"],
            "tool_calls_failed": us["tool_calls_failed"],
            "tool_failure_rate": us["tool_failure_rate"],
            "web_search_requests": us["web_search_requests"],
            "web_fetch_requests": us["web_fetch_requests"],
            "mcp_calls_total": us["mcp_calls_total"],
            "by_agent": us["by_agent"],
            "top_tools": us["top_tools"][:8],
            "by_mcp_server": us["by_mcp_server"][:8],
            "signals": u_rep["signals"],
            "warnings": u_rep["warnings"],
        }

    return {
        "project_id": store.get_project_id(),
        "project_root": str(store.project_root),
        "counts": {
            "total_incidents": len(incidents),
            "active_incidents": len(active_incidents),
            "open_incidents": len(open_incidents),
            "by_classification": dict(by_classification),
        },
        "default_recommendation": default_recommendation,
        "recommendation_note": recommendation_note,
        "recurring_patterns": recurring_patterns,
        "high_impact_open_incidents": high_impact_open,
        "unresolved_hypotheses": unresolved_hypotheses,
        "taxonomy_summary": taxonomy_summary,
        "existing_harness": existing_harness,
        "inventory_summary": inventory_summary,
        "improvements": improvement_summary,
        "historical_experience": {
            "relevant_to_open_incidents": relevant_history[:10],
            "recall_command_hint": "hil recall --concern <id> | --failure-mode <id> | --component <path>",
        },
        "cumulative_complexity_signals": cumulative_complexity_signals,
        "usage_summary": usage_summary,
    }


def format_pre_audit_markdown(report: Dict[str, Any]) -> str:
    lines: List[str] = [
        f"# Harness Pre-Audit Report: `{report['project_id']}`",
        "",
        f"- **Default recommendation:** `{report['default_recommendation']}` — {report['recommendation_note']}",
        f"- **Incidents:** total={report['counts']['total_incidents']}, "
        f"active={report['counts']['active_incidents']}, open={report['counts']['open_incidents']}",
        "",
        "## Recurring Patterns (>= 2 incidents)",
    ]
    if report["recurring_patterns"]:
        for p in report["recurring_patterns"]:
            lines.append(
                f"- `{p['dimension']}` = `{p['key']}` (count={p['count']}): {', '.join(p['incident_ids'])}"
            )
    else:
        lines.append("- None detected.")

    tax_sum = report.get("taxonomy_summary", {})
    unc_list = tax_sum.get("unclassified_or_uncertain_incidents", [])
    if unc_list:
        lines.extend(["", "## Unclassified or Uncertain Incidents (Do Not Force Premature Categories)"])
        for u in unc_list:
            legacy_tag = " [legacy v1.0]" if u.get("legacy_v1_record") else ""
            lines.append(
                f"- `{u['incident_id']}` confidence=`{u['classification_confidence']}` "
                f"concerns={u['concerns']} failure_modes={u['failure_modes']}{legacy_tag}"
            )

    deg_list = tax_sum.get("degradation_observations", [])
    if deg_list:
        lines.extend(["", "## Observed Agent Performance Degradation (Facts Separate From Root Causes)"])
        for d in deg_list:
            alts = ", ".join(d["non_model_alternatives_checked"]) or "none checked yet"
            cands = ", ".join(d["candidate_interventions_manual_only"]) or "none"
            lines.append(
                f"- `{d['incident_id']}` stage=`{d['session_stage']}` behaviors={d['observed_behaviors']} | "
                f"non_model_alts_checked=[{alts}] | manual_candidates=[{cands}] | rc=`{d['root_cause_status']}`"
            )

    lines.extend(["", "## Unresolved Hypotheses"])
    if report["unresolved_hypotheses"]:
        for h in report["unresolved_hypotheses"]:
            hyps = "; ".join(h["hypotheses"]) or "(none stated yet)"
            lines.append(
                f"- `{h['incident_id']}` [{h['root_cause_status']}] gap=`{h['suspected_harness_gap']}`: {hyps}"
            )
    else:
        lines.append("- None.")

    inv_sum = report.get("inventory_summary", {})
    lines.extend(["", "## Persisted Harness Inventory Baseline"])
    if inv_sum.get("initialized"):
        lines.append(
            f"- Refreshed: {inv_sum.get('refreshed_at')} | scopes={inv_sum.get('inspected_scopes')} | "
            f"active={inv_sum.get('active_capabilities')}, stale={inv_sum.get('stale_count')}, "
            f"unverified_exec={inv_sum.get('unverified_execution_count')}"
        )
        for cap in inv_sum.get("capabilities", [])[:20]:
            rel = f" incidents={cap['related_incidents']}" if cap.get("related_incidents") else ""
            lines.append(
                f"  - `{cap['capability_id']}` [{cap['category']}] **{cap['name']}** "
                f"(`{cap['location']}`, exec=`{cap['execution_verification_status']}`){rel}"
            )
    else:
        lines.append(f"- {inv_sum.get('note', 'Not initialized.')}")

    eh = report["existing_harness"]
    lines.extend(["", "## Existing Project Harness Inventory"])
    lines.append(
        "- Instructions: "
        + (
            ", ".join(f"`{x['path']}` ({x['bytes']} B)" for x in eh["instructions"])
            or "none"
        )
    )
    lines.append(
        "- Skills: "
        + (", ".join(f"`{x['name']}` ({x['path']})" for x in eh["skills"]) or "none")
    )
    lines.append(
        "- Hooks/Configs: " + (", ".join(f"`{x}`" for x in eh["hooks_and_configs"]) or "none")
    )
    lines.append(
        "- Verification markers: "
        + (
            ", ".join(f"`{x}`" for x in eh["verification_files"] + eh["verification_dirs"])
            or "none"
        )
    )

    imps = report["improvements"]
    lines.extend(["", "## Improvement Registry"])
    lines.append(
        f"- Total={imps['total']}, pending_decision={imps['pending_human_decision']}, "
        f"awaiting_regression={imps['awaiting_regression_verification']}, "
        f"awaiting_real_world={imps['awaiting_real_world_observation']}, "
        f"observed_effective={imps['observed_effective']}, "
        f"partially_effective={imps.get('partially_effective', [])}, "
        f"adapted={imps.get('adapted', [])}"
    )
    unsuc = imps.get("unsuccessful_or_reverted", [])
    if unsuc:
        lines.append("- Unsuccessful / reverted / rejected historical interventions (do not repeat blindly):")
        for u in unsuc:
            lines.append(
                f"  - `{u['improvement_id']}` [{u['status']} / verdict=`{u['verdict']}` | `{u['intervention_type']}`]: {u['problem']}"
            )
    if imps["proportion_warnings"]:
        lines.append("- Anti-bloat & historical-learning warnings:")
        for imp_id, ws in imps["proportion_warnings"].items():
            for w in ws:
                lines.append(f"  - `{imp_id}`: {w}")

    rel_hist = (report.get("historical_experience") or {}).get("relevant_to_open_incidents", [])
    if rel_hist:
        lines.extend(["", "## Relevant Historical Interventions (Inspect Freshness Before Reusing)"])
        for h in rel_hist:
            matched = ", ".join(h["matched_failure_modes"] + h["matched_concerns"] + h["matched_components"])
            lines.append(
                f"- `{h['improvement_id']}` [{h['status']} | `{h['intervention_type']}` | freshness=`{h['freshness_status']}`] "
                f"matches=[{matched}] — {h['problem']}"
            )

    comp_sigs = report.get("cumulative_complexity_signals", [])
    if comp_sigs:
        lines.extend(["", "## Cumulative Harness Complexity Signals (Consider Consolidation / Removal)"])
        for s in comp_sigs:
            lines.append(f"- {s}")

    u_sum = report.get("usage_summary")
    if isinstance(u_sum, dict) and u_sum.get("sessions_count", 0) > 0:
        toks = u_sum.get("tokens") or {}
        cost_part = (
            f" | cost=${u_sum['cost_usd_known_total']:.4f}"
            if u_sum.get("cost_usd_known_total") is not None
            else ""
        )
        lines.extend(
            [
                "",
                "## AI Usage & Tool Signals (Read-Only Telemetry)",
                f"- **Observed sessions:** {u_sum['sessions_count']} | "
                f"tokens_io={toks.get('total', 0):,} (cache_read={toks.get('cache_read', 0):,}){cost_part}",
                f"- **Tool activity:** total={u_sum['tool_calls_total']:,} (failed={u_sum['tool_calls_failed']}) | "
                f"web_search={u_sum['web_search_requests']} | web_fetch={u_sum['web_fetch_requests']} | "
                f"mcp={u_sum['mcp_calls_total']}",
            ]
        )
        if u_sum.get("by_mcp_server"):
            mcp_s = ", ".join(
                f"`{m['server']}`={m['calls']}" + (f" (fail={m['failed']})" if m.get("failed") else "")
                for m in u_sum["by_mcp_server"][:6]
            )
            lines.append(f"- **MCP servers:** {mcp_s}")
        for sig in u_sum.get("signals", []):
            lines.append(
                f"- **Signal [{sig['severity']}] `{sig['signal_type']}`:** {sig['observation']} — {sig['suggested_check']}"
            )

    return "\n".join(lines) + "\n"


def measure_overhead(project_root: Path, skills_root: Optional[Path] = None) -> Dict[str, Any]:
    """Measure exact bytes/lines of always-loaded context vs on-demand plugin skill tiers."""
    root = project_root.resolve()
    harness = discover_existing_harness(root)

    always_loaded_total_bytes = sum(i["bytes"] for i in harness["instructions"])
    hil_routing_total_bytes = sum(i["hil_routing_bytes"] for i in harness["instructions"])

    plugin_skills: List[Dict[str, Any]] = []
    auto_eligible_l1_bytes = 0
    total_l1_bytes = 0
    total_l2_bytes = 0
    total_l3_bytes = 0

    if skills_root and skills_root.is_dir():
        for skill_md in sorted(skills_root.glob("*/SKILL.md")):
            sdir = skill_md.parent
            fm = _extract_frontmatter_bytes(skill_md)
            ref_files = (
                sorted((sdir / "references").glob("*.md"))
                if (sdir / "references").is_dir()
                else []
            )
            ref_bytes = sum(len(p.read_bytes()) for p in ref_files)
            entry = {
                "skill": fm["name"],
                "disable_model_invocation": fm["disable_model_invocation"],
                "user_invocable": fm["user_invocable"],
                "level1_frontmatter_bytes": fm["frontmatter_bytes"],
                "level1_estimated_tokens_heuristic": fm["frontmatter_estimated_tokens_heuristic"],
                "level2_skill_md_bytes": fm["total_bytes"],
                "level2_skill_md_lines": fm["total_lines"],
                "level2_estimated_tokens_heuristic": round(fm["total_bytes"] / 4),
                "level3_references_count": len(ref_files),
                "level3_references_bytes": ref_bytes,
                "level3_estimated_tokens_heuristic": round(ref_bytes / 4),
            }
            plugin_skills.append(entry)
            total_l1_bytes += fm["frontmatter_bytes"]
            if not fm["disable_model_invocation"]:
                auto_eligible_l1_bytes += fm["frontmatter_bytes"]
            total_l2_bytes += fm["total_bytes"]
            total_l3_bytes += ref_bytes

    session_start_hook: Optional[Dict[str, Any]] = None
    if skills_root and (skills_root.parent / "hooks" / "hooks.json").is_file():
        sample_pid = ProjectStore(root).get_project_id()
        # Mirrors cli._format_observe_status_line / _format_observe_additional_context for default auto mode
        sample_banner = (
            f"[harness-improvement-loop] observe: ON (auto) — project: {sample_pid} "
            f"(toggle: /harness-improvement-loop:observe off|manual|on)"
        )
        sample_ctx = (
            f"Harness Improvement Loop project observe_mode=auto (ON) for '{sample_pid}'. "
            f"Auto-eligible observation is enabled ONLY for coding-agent development workflow "
            f"failures, human corrections, verification gaps, resource inefficiency, or observable "
            f"agent degradation (never ordinary TDD red tests, routine typos, product AI agent "
            f"runtime/design/evaluation decisions, urgent incidents, or read-only reviews). "
            f"When auto-capturing without an explicit user request, pass `--invocation-source auto` to `hil capture`."
        )
        banner_bytes = len(sample_banner.encode("utf-8"))
        ctx_bytes = len(sample_ctx.encode("utf-8"))
        session_start_hook = {
            "event": "SessionStart",
            "system_message_bytes": banner_bytes,
            "additional_context_bytes": ctx_bytes,
            "additional_context_estimated_tokens_heuristic": round(ctx_bytes / 4),
            "note": "Injected by Claude Code plugin SessionStart hook on startup/resume/clear/compact.",
        }

    return {
        "measurement_note": (
            "Bytes and line counts are measured directly from disk. "
            "Token counts are heuristic estimates (chars/4), NOT billed API token measurements."
        ),
        "always_loaded_instructions": harness["instructions"],
        "always_loaded_total_bytes": always_loaded_total_bytes,
        "hil_routing_total_bytes": hil_routing_total_bytes,
        "hil_routing_estimated_tokens_heuristic": round(hil_routing_total_bytes / 4),
        "session_start_hook": session_start_hook,
        "plugin_skills_progressive_disclosure": {
            "skills_root": str(skills_root) if skills_root else None,
            "skill_count": len(plugin_skills),
            "auto_eligible_level1_bytes": auto_eligible_l1_bytes,
            "auto_eligible_level1_estimated_tokens_heuristic": round(auto_eligible_l1_bytes / 4),
            "all_skills_level1_bytes": total_l1_bytes,
            "all_skills_level1_estimated_tokens_heuristic": round(total_l1_bytes / 4),
            "all_skills_level2_bytes": total_l2_bytes,
            "all_skills_level3_bytes": total_l3_bytes,
            "skills": plugin_skills,
        },
    }

"""Deterministic pre-audit analyzer, existing harness discovery, and overhead measurement."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from .store import ProjectStore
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


def evaluate_proposal_proportion(
    improvement: Dict[str, Any],
    incidents: List[Dict[str, Any]],
) -> List[str]:
    """Deterministic anti-bloat warnings when a proposal may be disproportionate to the evidence."""
    warnings: List[str] = []
    motivating_ids = set(improvement.get("motivating_incidents", []))
    linked = [i for i in incidents if i.get("incident_id") in motivating_ids]

    outcome = improvement.get("outcome_type")
    cost = improvement.get("proposal", {}).get("estimated_cost")
    prob = improvement.get("problem", {})
    existing_caps = prob.get("existing_relevant_capabilities", [])
    simpler_alts = prob.get("simpler_alternatives", [])

    if outcome == "add_new_capability" and existing_caps:
        warnings.append(
            "Existing relevant capabilities were identified ("
            + ", ".join(existing_caps)
            + "); verify why improving an existing capability is insufficient before adding a new one."
        )

    if outcome in ("add_new_capability", "improve_existing_capability") and not simpler_alts:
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
        if outcome not in ("fix_defect_only", "defer", "reject"):
            warnings.append(
                "All motivating incidents are classified as 'ordinary_software_defect'. "
                "A harness change may be unnecessary unless a systemic verification gap is evidenced."
            )

    if linked and all(
        i.get("analysis", {}).get("root_cause_status") in ("unverified", "hypothesis")
        for i in linked
    ):
        if outcome == "add_new_capability":
            warnings.append(
                "Motivating incident root causes are still unverified hypotheses; "
                "prefer 'experiment_first' or verifying root cause before adding permanent harness complexity."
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


def build_pre_audit_report(store: ProjectStore) -> Dict[str, Any]:
    """Generate a compact, evidence-first pre-audit summary without any LLM calls."""
    from .inventory import load_inventory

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
        "proportion_warnings": {
            imp["improvement_id"]: warnings
            for imp in improvements
            for warnings in [evaluate_proposal_proportion(imp, incidents)]
            if warnings
        },
    }

    taxonomy_summary = {
        "by_concern": {k: list(v) for k, v in sorted(by_concern.items())},
        "by_failure_mode": {k: list(v) for k, v in sorted(by_failure_mode.items())},
        "unclassified_or_uncertain_incidents": unclassified_or_uncertain,
        "degradation_observations": degradation_observations,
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
        f"observed_effective={imps['observed_effective']}"
    )
    if imps["proportion_warnings"]:
        lines.append("- Anti-bloat warnings:")
        for imp_id, ws in imps["proportion_warnings"].items():
            for w in ws:
                lines.append(f"  - `{imp_id}`: {w}")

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

    return {
        "measurement_note": (
            "Bytes and line counts are measured directly from disk. "
            "Token counts are heuristic estimates (chars/4), NOT billed API token measurements."
        ),
        "always_loaded_instructions": harness["instructions"],
        "always_loaded_total_bytes": always_loaded_total_bytes,
        "hil_routing_total_bytes": hil_routing_total_bytes,
        "hil_routing_estimated_tokens_heuristic": round(hil_routing_total_bytes / 4),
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

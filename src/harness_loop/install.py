"""Safe project-local installer with preview, backup, rollback, and plugin/provider doctor."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import shutil
from typing import Any, Dict, List, Optional

from .audit import MARKER_BEGIN, MARKER_END, _extract_frontmatter_bytes
from .store import STORE_DIR_NAME, STORE_GITIGNORE_CONTENT, inspect_workspace

PLUGIN_NAME = "harness-improvement-loop"
SKILL_NAMES = ("observe", "audit", "improve", "inventory")
SUPPORTED_PROVIDERS = ("claude", "codex", "gemini")
INSTRUCTION_DOC_NAMES = frozenset(("CLAUDE.md", "AGENTS.md", "GEMINI.md"))


def repo_source_root() -> Path:
    """Locate the harness-improvement-loop plugin/source repository root."""
    return Path(__file__).resolve().parents[2]


def canonical_skills_root() -> Path:
    return repo_source_root() / "skills"


def hil_binary_path() -> Path:
    return repo_source_root() / "bin" / "hil"


def render_routing_snippet(provider: str, hil_cmd: str) -> str:
    """Render a minimal always-loaded routing snippet (~6 lines) inside fenced markers."""
    if provider == "claude":
        manual_triggers = (
            "`/harness-improvement-loop:observe` (capture), "
            "`/harness-improvement-loop:audit` (audit), `/harness-improvement-loop:improve`"
        )
    elif provider == "codex":
        manual_triggers = "`$observe` (capture), `$audit` (audit), `$improve`"
    else:
        manual_triggers = "`.agents/skills/{observe,audit,improve}/SKILL.md`"

    return (
        f"{MARKER_BEGIN}\n"
        "## Harness Improvement Loop (On-Demand)\n"
        f"- Primary development comes first. Only on meaningful coding-agent workflow failures, "
        f"human corrections, or verification gaps (never TDD red tests, product AI agent runtime/design, "
        f"urgent incidents, or read-only reviews), capture via `{hil_cmd} capture` "
        f"(skills: {manual_triggers}).\n"
        f"- Never auto-run audits or inject `.harness-loop/` history upfront; "
        f"run `{hil_cmd} audit` only when explicitly requested.\n"
        "- Never modify global instructions, skills, or workflows without explicit user approval.\n"
        f"{MARKER_END}\n"
    )


def _strip_fenced_block(text: str) -> Optional[str]:
    """Remove a single HIL fenced block while preserving all surrounding content."""
    if MARKER_BEGIN not in text or MARKER_END not in text:
        return None
    if text.count(MARKER_BEGIN) != 1 or text.count(MARKER_END) != 1:
        return None
    pattern = re.compile(
        r"\n?" + re.escape(MARKER_BEGIN) + r".*?" + re.escape(MARKER_END) + r"\n?",
        flags=re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        return None
    before = text[: match.start()]
    after = text[match.end() :]
    if before and after:
        if not before.endswith("\n") and not after.startswith("\n"):
            return before + "\n" + after
        return before + after
    if before:
        return before.rstrip("\n") + "\n" if before.strip() else ""
    if after:
        return after.lstrip("\n")
    return ""


def _patch_fenced_block(existing_text: str, block: str) -> str:
    if MARKER_BEGIN in existing_text and MARKER_END in existing_text:
        pattern = re.compile(
            re.escape(MARKER_BEGIN) + r".*?" + re.escape(MARKER_END) + r"\n?",
            flags=re.DOTALL,
        )
        return pattern.sub(block, existing_text, count=1)
    if existing_text and not existing_text.endswith("\n"):
        return existing_text + "\n\n" + block
    if existing_text:
        return existing_text + "\n" + block
    return block


def _plan_actions(
    target_root: Path,
    providers: List[str],
    *,
    mode: str = "symlink",
    hil_cmd: Optional[str] = None,
) -> Dict[str, Any]:
    target = target_root.resolve()
    src_skills_root = canonical_skills_root()
    for sname in SKILL_NAMES:
        if not (src_skills_root / sname / "SKILL.md").is_file():
            raise FileNotFoundError(f"Canonical skill not found at {src_skills_root / sname / 'SKILL.md'}")

    cmd_str = hil_cmd or str(hil_binary_path())
    skill_links: List[Dict[str, str]] = []
    seen_skill_targets = set()
    instruction_patches: List[Dict[str, Any]] = []

    provider_map = {
        "claude": (".claude/skills", "CLAUDE.md"),
        "codex": (".agents/skills", "AGENTS.md"),
        "gemini": (".agents/skills", "GEMINI.md"),
    }

    for prov in providers:
        if prov not in provider_map:
            raise ValueError(
                f"Unsupported provider '{prov}'. Choose from: {', '.join(SUPPORTED_PROVIDERS)}"
            )
        skills_base, doc_rel = provider_map[prov]
        for sname in SKILL_NAMES:
            skill_rel = f"{skills_base}/{sname}"
            if skill_rel not in seen_skill_targets:
                seen_skill_targets.add(skill_rel)
                dest = target / skill_rel
                skill_links.append(
                    {
                        "provider": prov,
                        "skill": sname,
                        "source": str(src_skills_root / sname),
                        "target": str(dest),
                        "relative_target": skill_rel,
                        "mode": mode,
                        "exists": str(dest.exists() or dest.is_symlink()),
                    }
                )

        snippet = render_routing_snippet(prov, cmd_str)
        doc_path = target / doc_rel
        existing = doc_path.read_text(encoding="utf-8") if doc_path.is_file() else ""
        patched = _patch_fenced_block(existing, snippet)
        added_bytes = len(patched.encode("utf-8")) - len(existing.encode("utf-8"))
        instruction_patches.append(
            {
                "provider": prov,
                "target": str(doc_path),
                "relative_target": doc_rel,
                "existed": doc_path.is_file(),
                "already_has_block": MARKER_BEGIN in existing and MARKER_END in existing,
                "snippet_bytes": len(snippet.encode("utf-8")),
                "snippet_lines": len(snippet.splitlines()),
                "net_bytes_delta": added_bytes,
                "snippet": snippet,
                "patched_content": patched,
            }
        )

    return {
        "target_root": str(target),
        "providers": providers,
        "mode": mode,
        "hil_cmd": cmd_str,
        "skill_links": skill_links,
        "instruction_patches": instruction_patches,
    }


def install_into_project(
    target_root: Path,
    providers: List[str],
    *,
    mode: str = "symlink",
    preview: bool = True,
    hil_cmd: Optional[str] = None,
) -> Dict[str, Any]:
    """Install canonical skill links and minimal routing snippets safely into a target repository."""
    if mode not in ("symlink", "copy"):
        raise ValueError("Install mode must be 'symlink' or 'copy'.")

    plan = _plan_actions(target_root, providers, mode=mode, hil_cmd=hil_cmd)
    if preview:
        clean_patches = [
            {k: v for k, v in p.items() if k not in ("patched_content", "snippet")}
            for p in plan["instruction_patches"]
        ]
        return {
            "preview": True,
            "target_root": plan["target_root"],
            "providers": plan["providers"],
            "mode": plan["mode"],
            "hil_cmd": plan["hil_cmd"],
            "skill_links": plan["skill_links"],
            "instruction_patches": clean_patches,
        }

    target = Path(plan["target_root"])
    backup_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
    backup_dir = target / STORE_DIR_NAME / ".backups" / backup_id
    backup_dir.mkdir(parents=True, exist_ok=True)
    gitignore_path = target / STORE_DIR_NAME / ".gitignore"
    if not gitignore_path.exists():
        gitignore_path.write_text(STORE_GITIGNORE_CONTENT, encoding="utf-8")

    manifest: Dict[str, Any] = {
        "backup_id": backup_id,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_root": str(target),
        "providers": providers,
        "created_paths": [],
        "modified_files": [],
    }

    for link in plan["skill_links"]:
        dest = Path(link["target"])
        src = Path(link["source"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink() or dest.exists():
            rel = link["relative_target"]
            if dest.is_symlink():
                manifest["modified_files"].append(
                    {"relative_path": rel, "kind": "symlink", "previous_target": os.readlink(dest)}
                )
                dest.unlink()
            elif dest.is_dir():
                bkp_copy = backup_dir / "files" / rel
                bkp_copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(dest, bkp_copy)
                manifest["modified_files"].append(
                    {"relative_path": rel, "kind": "dir", "backup_subpath": f"files/{rel}"}
                )
                shutil.rmtree(dest)
        else:
            manifest["created_paths"].append(link["relative_target"])

        if mode == "symlink":
            rel_src = os.path.relpath(src, start=dest.parent)
            dest.symlink_to(rel_src)
        else:
            shutil.copytree(src, dest)

    for patch in plan["instruction_patches"]:
        doc_path = Path(patch["target"])
        rel = patch["relative_target"]
        if doc_path.is_file():
            bkp_file = backup_dir / "files" / rel
            bkp_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(doc_path, bkp_file)
            manifest["modified_files"].append(
                {"relative_path": rel, "kind": "file", "backup_subpath": f"files/{rel}"}
            )
        else:
            manifest["created_paths"].append(rel)
        doc_path.parent.mkdir(parents=True, exist_ok=True)
        doc_path.write_text(patch["patched_content"], encoding="utf-8")

    (backup_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    return {
        "preview": False,
        "backup_id": backup_id,
        "backup_dir": str(backup_dir),
        "target_root": plan["target_root"],
        "providers": providers,
        "skill_links": [l["relative_target"] for l in plan["skill_links"]],
        "instruction_files": [p["relative_target"] for p in plan["instruction_patches"]],
    }


def rollback_installation(target_root: Path, backup_id: str) -> Dict[str, Any]:
    """Restore backed-up files and remove newly created install artifacts."""
    if (
        not isinstance(backup_id, str)
        or not backup_id.strip()
        or "/" in backup_id
        or "\\" in backup_id
        or ".." in backup_id
        or "\x00" in backup_id
    ):
        raise ValueError(f"Invalid backup ID: {backup_id!r}")
    target = target_root.resolve()
    backup_dir = target / STORE_DIR_NAME / ".backups" / backup_id
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Backup manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    removed: List[str] = []
    restored: List[str] = []

    for rel in manifest.get("created_paths", []):
        p = target / rel
        if rel in INSTRUCTION_DOC_NAMES and p.is_file() and not p.is_symlink():
            current = p.read_text(encoding="utf-8")
            stripped = _strip_fenced_block(current)
            if stripped is None:
                # Marker already absent; preserve external content instead of deleting the file
                if current.strip():
                    restored.append(rel)
                    continue
            elif stripped.strip():
                p.write_text(stripped, encoding="utf-8")
                restored.append(rel)
                continue
        if p.is_symlink() or p.is_file():
            p.unlink()
            removed.append(rel)
        elif p.is_dir():
            shutil.rmtree(p)
            removed.append(rel)

    for item in manifest.get("modified_files", []):
        rel = item["relative_path"]
        dest = target / rel
        kind = item["kind"]
        if kind == "file":
            bkp = backup_dir / item["backup_subpath"]
            if rel in INSTRUCTION_DOC_NAMES and dest.is_file() and not dest.is_symlink():
                current = dest.read_text(encoding="utf-8")
                bkp_text = bkp.read_text(encoding="utf-8")
                stripped = _strip_fenced_block(current)
                if stripped is None:
                    # HIL block already removed; keep external edits intact
                    restored.append(rel)
                    continue
                if stripped == bkp_text or stripped.rstrip("\n") == bkp_text.rstrip("\n"):
                    shutil.copy2(bkp, dest)
                else:
                    # External edits occurred after install (e.g., another tool added/removed a block);
                    # strip only HIL's fenced block so sibling blocks are neither clobbered nor resurrected.
                    dest.write_text(stripped, encoding="utf-8")
                restored.append(rel)
            else:
                shutil.copy2(bkp, dest)
                restored.append(rel)
        elif kind == "symlink":
            if dest.is_symlink() or dest.is_file():
                dest.unlink()
            elif dest.is_dir():
                shutil.rmtree(dest)
            dest.symlink_to(item["previous_target"])
            restored.append(rel)
        elif kind == "dir":
            if dest.is_symlink() or dest.is_file():
                dest.unlink()
            elif dest.is_dir():
                shutil.rmtree(dest)
            shutil.copytree(backup_dir / item["backup_subpath"], dest)
            restored.append(rel)

    return {
        "backup_id": backup_id,
        "target_root": str(target),
        "removed_created_paths": removed,
        "restored_modified_files": restored,
    }


def inspect_plugin_package(plugin_root: Optional[Path] = None) -> Dict[str, Any]:
    """Deterministically inspect native Claude Code plugin & marketplace manifests and activation policies."""
    root = (plugin_root or repo_source_root()).resolve()
    plugin_manifest_path = root / ".claude-plugin" / "plugin.json"
    marketplace_manifest_path = root / ".claude-plugin" / "marketplace.json"

    plugin_manifest = (
        json.loads(plugin_manifest_path.read_text(encoding="utf-8"))
        if plugin_manifest_path.is_file()
        else None
    )
    marketplace_manifest = (
        json.loads(marketplace_manifest_path.read_text(encoding="utf-8"))
        if marketplace_manifest_path.is_file()
        else None
    )

    skills_info: Dict[str, Any] = {}
    expected_manual_only = {"observe": False, "audit": True, "improve": True, "inventory": True}
    all_skills_valid = True

    for sname in SKILL_NAMES:
        sfile = root / "skills" / sname / "SKILL.md"
        if not sfile.is_file():
            all_skills_valid = False
            skills_info[sname] = {"present": False}
            continue
        fm = _extract_frontmatter_bytes(sfile)
        policy_ok = (
            fm["name"] == sname
            and bool(fm["description"])
            and fm["disable_model_invocation"] == expected_manual_only[sname]
            and fm["user_invocable"] is True
        )
        if not policy_ok:
            all_skills_valid = False
        skills_info[sname] = {
            "present": True,
            "slash_command": f"/{PLUGIN_NAME}:{sname}",
            "disable_model_invocation": fm["disable_model_invocation"],
            "user_invocable": fm["user_invocable"],
            "activation_policy_matches_spec": policy_ok,
            "frontmatter_bytes": fm["frontmatter_bytes"],
        }

    hooks_path = root / "hooks" / "hooks.json"
    has_hooks = hooks_path.is_file()
    hook_events: List[str] = []
    if has_hooks:
        try:
            hooks_doc = json.loads(hooks_path.read_text(encoding="utf-8"))
            if isinstance(hooks_doc, dict) and isinstance(hooks_doc.get("hooks"), dict):
                hook_events = sorted(hooks_doc["hooks"].keys())
        except (OSError, json.JSONDecodeError):
            hook_events = []
    has_per_tool_hooks = any(e in ("PreToolUse", "PostToolUse", "UserPromptSubmit") for e in hook_events)
    has_mcp = (root / ".mcp.json").is_file()

    return {
        "plugin_root": str(root),
        "plugin_discovery": {
            "status": "pass" if (plugin_manifest and marketplace_manifest) else "incomplete",
            "plugin_manifest_present": bool(plugin_manifest),
            "plugin_name": plugin_manifest.get("name") if plugin_manifest else None,
            "plugin_version": plugin_manifest.get("version") if plugin_manifest else None,
            "marketplace_manifest_present": bool(marketplace_manifest),
            "marketplace_name": marketplace_manifest.get("name") if marketplace_manifest else None,
            "has_hooks": has_hooks,
            "hook_events": hook_events,
            "has_per_tool_hooks": has_per_tool_hooks,
            "has_mcp_servers": has_mcp,
        },
        "skill_discovery": {
            "status": "pass" if all_skills_valid else "incomplete",
            "skills": skills_info,
        },
        "automatic_activation": {
            "status": "unverified_requires_live_trial",
            "eligible_skills": [f"/{PLUGIN_NAME}:observe"],
            "manual_only_skills": [
                f"/{PLUGIN_NAME}:audit",
                f"/{PLUGIN_NAME}:improve",
                f"/{PLUGIN_NAME}:inventory",
            ],
        },
        "behavioral_compliance": {
            "status": "unverified_requires_live_trial",
            "note": "Deterministic checks confirm plugin/skill manifests and activation flags only.",
        },
    }


def run_doctor(target_root: Path) -> Dict[str, Any]:
    """Diagnose plugin package, project-local provider file discovery, and unverified runtime layers."""
    target = target_root.resolve()
    checks: Dict[str, Any] = {}

    provider_specs = {
        "claude": (
            ".claude/skills",
            "CLAUDE.md",
            "/harness-improvement-loop:observe | /harness-improvement-loop:audit | /harness-improvement-loop:improve",
        ),
        "codex": (".agents/skills", "AGENTS.md", "$observe | $audit | $improve"),
        "gemini": (".agents/skills", "GEMINI.md", "/skills or direct SKILL.md read"),
    }

    for prov, (skills_base, doc_rel, fallback) in provider_specs.items():
        skill_statuses: Dict[str, bool] = {}
        for sname in SKILL_NAMES:
            skill_path = target / skills_base / sname / "SKILL.md"
            if skill_path.is_file():
                fm = _extract_frontmatter_bytes(skill_path)
                skill_statuses[sname] = bool(fm.get("name") == sname and fm.get("description"))
            else:
                skill_statuses[sname] = False

        all_skills_present = all(skill_statuses.values())
        doc_path = target / doc_rel
        doc_exists = doc_path.is_file()
        has_routing = False
        if doc_exists:
            raw = doc_path.read_text(encoding="utf-8", errors="replace")
            has_routing = MARKER_BEGIN in raw and MARKER_END in raw

        file_discovery_ok = all_skills_present and has_routing
        entry: Dict[str, Any] = {
            "file_discovery": {
                "status": "pass" if file_discovery_ok else "incomplete",
                "skills_base": skills_base,
                "skills_valid": skill_statuses,
                "instruction_file": doc_rel,
                "instruction_file_present": doc_exists,
                "routing_snippet_present": has_routing,
            },
            "automatic_activation": {
                "status": "unverified_requires_live_trial",
                "manual_fallback": fallback,
            },
            "behavioral_compliance": {
                "status": "unverified_requires_live_trial",
                "note": "Deterministic checks confirm file discovery only; verify actual agent behavior via live trials.",
            },
        }
        if prov == "claude" and not file_discovery_ok:
            entry["file_discovery"]["native_plugin_note"] = (
                "Project-local .claude/skills and CLAUDE.md routing are optional when using "
                "the native Claude Code plugin."
            )
        checks[prov] = entry

    return {
        "target_root": str(target),
        "workspace": inspect_workspace(str(target)),
        "store_initialized": (target / STORE_DIR_NAME / "project.json").is_file(),
        "hil_binary": str(hil_binary_path()),
        "hil_binary_executable": os.access(hil_binary_path(), os.X_OK),
        "claude_plugin_package": inspect_plugin_package(),
        "providers": checks,
    }

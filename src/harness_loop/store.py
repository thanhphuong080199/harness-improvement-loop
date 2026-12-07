"""Project-local file storage with atomic writes, advisory locking, secret guard, and deduplication."""

from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from . import SCHEMA_VERSION, __version__
from .models import (
    ValidationError,
    append_status_history,
    utc_now_iso,
    validate_improvement,
    validate_incident,
    validate_observer_feedback,
    validate_task,
    validate_usage_snapshot,
)
from .redact import redact_object, scan_object

STORE_DIR_NAME = ".harness-loop"
INCIDENTS_DIR = "incidents"
IMPROVEMENTS_DIR = "improvements"
TASKS_DIR = "tasks"
FEEDBACK_DIR = "feedback"
LESSONS_DIR = "lessons"
USAGE_DIR = "usage"
PROJECT_META_FILE = "project.json"
LOCK_FILE = ".lock"

OBSERVE_MODES = ("auto", "manual", "off")
DEFAULT_OBSERVE_MODE = "auto"
OBSERVE_MODE_ALIASES = {
    "on": "auto",
    "auto": "auto",
    "manual": "manual",
    "manual-only": "manual",
    "manual_only": "manual",
    "off": "off",
}
INVOCATION_SOURCES = ("auto", "manual")


def normalize_observe_mode(raw: str) -> str:
    key = str(raw).strip().lower()
    if key not in OBSERVE_MODE_ALIASES:
        raise ValidationError(
            f"Invalid observe mode '{raw}'. Allowed: on/auto, manual, off."
        )
    return OBSERVE_MODE_ALIASES[key]

_STOPWORDS: Set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "when", "into", "not", "are",
    "was", "were", "has", "have", "had", "but", "after", "before", "does", "did", "still",
    "should", "could", "would", "only", "user", "agent", "code", "task", "file", "files",
}
_TOKEN_RE = re.compile(r"[a-z0-9_./-]{3,}")


class StoreError(RuntimeError):
    """Base error for store operations."""


class SensitiveDataError(StoreError):
    """Raised when unredacted secrets are detected before persistence."""

    def __init__(self, findings: List[Dict[str, str]]) -> None:
        self.findings = findings
        summary = ", ".join(f"{f['field']} ({f['type']})" for f in findings)
        super().__init__(
            f"Sensitive data detected in: {summary}. "
            f"Remove secrets before saving or pass --redact to sanitize automatically."
        )


class DuplicateIncidentError(StoreError):
    """Raised when a new incident strongly matches an existing incident."""

    def __init__(self, matches: List[Dict[str, Any]]) -> None:
        self.matches = matches
        desc = "; ".join(
            f"{m['incident_id']} (score={m['score']:.2f}, status={m['resolution_status']}): {m['symptom']}"
            for m in matches
        )
        super().__init__(
            f"Potential duplicate incident(s) detected: {desc}. "
            f"Use `hil append <INC-ID>` to add evidence to the existing incident, "
            f"or pass --force-new to create a distinct linked incident."
        )


class ObserveModeBlockedError(StoreError):
    """Raised when an incident capture is blocked by the project's observe_mode setting."""

    def __init__(self, mode: str, invocation_source: str, project_id: str) -> None:
        self.mode = mode
        self.invocation_source = invocation_source
        if mode == "off":
            msg = (
                f"Observation is turned OFF for project '{project_id}' (observe_mode=off). "
                f"Enable with `hil mode on` (or `/harness-improvement-loop:observe on`), "
                f"or pass --allow-when-off for a one-off manual capture."
            )
        else:
            msg = (
                f"Auto-observation is disabled for project '{project_id}' (observe_mode={mode}, "
                f"invocation_source={invocation_source}). Only explicit user-invoked captures are allowed; "
                f"enable auto mode with `hil mode on` (or `/harness-improvement-loop:observe on`)."
            )
        super().__init__(msg)


def _is_within(path: Path, ancestor: Path) -> bool:
    try:
        path.resolve().relative_to(ancestor.resolve())
        return True
    except ValueError:
        return False


def _is_plugin_cache_path(path: Path) -> bool:
    parts = path.resolve().parts
    for i in range(len(parts) - 1):
        if parts[i] == ".claude" and parts[i + 1] == "plugins":
            return True
    return False


def assert_safe_workspace(project_root: Path) -> None:
    """Refuse to write project-local incident data inside a Claude plugin install/cache dir."""
    resolved = project_root.resolve()
    if _is_plugin_cache_path(resolved):
        raise StoreError(
            f"Refusing to store project-specific incident data inside the Claude plugin "
            f"installation/cache directory ({resolved}). Run `hil` from your active project "
            f"workspace or pass --root <workspace>."
        )

    plugin_data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if plugin_data and _is_within(resolved, Path(plugin_data).expanduser()):
        raise StoreError(
            f"Refusing to store project-specific incident data inside CLAUDE_PLUGIN_DATA "
            f"({resolved}). Project incidents must live in the active repository."
        )

    plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    allow_plugin_root = os.environ.get("HIL_ALLOW_PLUGIN_ROOT") == "1"
    if plugin_root and not allow_plugin_root and _is_within(resolved, Path(plugin_root).expanduser()):
        raise StoreError(
            f"Refusing to store project-specific incident data inside CLAUDE_PLUGIN_ROOT "
            f"({resolved}). Switch to your active project workspace or pass --root <workspace>."
        )


STORE_GITIGNORE_CONTENT = (
    "# Private by default: keep raw incident evidence, improvements, metadata,\n"
    "# locks, and backups excluded from version control across all repositories.\n"
    "# To intentionally version a sanitized, reusable engineering lesson, export it\n"
    "# to a tracked path via: `hil export-lesson <IMP-ID> --out <tracked-path>`\n"
    "*\n"
)


def _resolve_worktree_primary_root(worktree_root: Path) -> Tuple[Path, str]:
    """Resolve a linked Git worktree to its canonical primary repository root.

    Policy: All linked worktrees of a normal (non-bare) Git repository share ONE canonical
    `.harness-loop/` store at the primary repository root so incidents survive temporary
    worktree removal (e.g., `claude -w`). For worktrees attached to a bare repository
    (no primary working tree), falls back safely to the worktree root.
    """
    dot_git = worktree_root / ".git"
    if not dot_git.is_file():
        return worktree_root, "git_repo" if dot_git.is_dir() else "non_git_dir"

    try:
        first_line = dot_git.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
    except (OSError, IndexError):
        return worktree_root, "git_worktree_bare_fallback"

    if not first_line.startswith("gitdir:"):
        return worktree_root, "git_worktree_bare_fallback"

    raw_gitdir = first_line.split(":", 1)[1].strip()
    gitdir = Path(raw_gitdir)
    if not gitdir.is_absolute():
        gitdir = (worktree_root / gitdir).resolve()
    else:
        gitdir = gitdir.resolve()

    commondir_file = gitdir / "commondir"
    if commondir_file.is_file():
        try:
            rel_common = commondir_file.read_text(encoding="utf-8", errors="replace").strip()
            common_dir = (gitdir / rel_common).resolve()
            if common_dir.name == ".git" and common_dir.is_dir():
                return common_dir.parent.resolve(), "git_worktree_shared"
        except OSError:
            pass
    elif gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
        return gitdir.parent.parent.parent.resolve(), "git_worktree_shared"

    return worktree_root, "git_worktree_bare_fallback"


def detect_workspace_kind(root: Path, invoked_from: Optional[Path] = None) -> str:
    """Classify the resolved workspace as git_repo, git_worktree_shared, git_worktree_bare_fallback, or non_git_dir."""
    if invoked_from is not None:
        cur = invoked_from.resolve()
        for candidate in (cur, *cur.parents):
            if _is_plugin_cache_path(candidate):
                break
            if (candidate / ".git").is_file():
                _, kind = _resolve_worktree_primary_root(candidate)
                return kind
            if (candidate / ".git").is_dir():
                return "git_repo"
    dot_git = root / ".git"
    if dot_git.is_dir():
        return "git_repo"
    if dot_git.is_file():
        _, kind = _resolve_worktree_primary_root(root)
        return kind
    return "non_git_dir"


def resolve_project_root(explicit_root: Optional[str] = None) -> Path:
    """Resolve the canonical project root (primary git root for repos & worktrees, or non-git dir).

    Always resolves from explicit_root or Path.cwd(), never from the plugin installation path.
    Walks upward from the starting directory to locate the nearest `.git` root (resolving linked
    worktrees to their primary repository root) or existing `.harness-loop/` store.
    """
    if explicit_root:
        start = Path(explicit_root).expanduser().resolve()
        if start.is_file():
            start = start.parent
    else:
        start = Path.cwd().resolve()

    for candidate in (start, *start.parents):
        if _is_plugin_cache_path(candidate):
            # Never walk upward out of or into a plugin cache directory
            return start
        if (candidate / ".git").is_file():
            primary, _ = _resolve_worktree_primary_root(candidate)
            return primary
        if (candidate / ".git").is_dir() or (candidate / STORE_DIR_NAME).is_dir():
            return candidate
    return start


def inspect_workspace(explicit_root: Optional[str] = None) -> Dict[str, Any]:
    """Return diagnostic details distinguishing plugin install root from canonical active workspace."""
    invoked = Path(explicit_root).expanduser().resolve() if explicit_root else Path.cwd().resolve()
    active_root = resolve_project_root(explicit_root)
    plugin_install_root = Path(__file__).resolve().parents[2]
    safe = True
    safety_error = ""
    try:
        assert_safe_workspace(active_root)
    except StoreError as exc:
        safe = False
        safety_error = str(exc)

    return {
        "invoked_cwd": str(invoked),
        "active_workspace": str(active_root),
        "workspace_kind": detect_workspace_kind(active_root, invoked_from=invoked),
        "store_dir": str(active_root / STORE_DIR_NAME),
        "plugin_code_root": str(plugin_install_root),
        "env_claude_plugin_root": os.environ.get("CLAUDE_PLUGIN_ROOT"),
        "env_claude_plugin_data": os.environ.get("CLAUDE_PLUGIN_DATA"),
        "workspace_safe_for_writes": safe,
        "safety_error": safety_error,
    }


def derive_project_id(root: Path) -> str:
    return root.name or "unnamed-project"


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _tokenize(text: str) -> Set[str]:
    tokens = set(_TOKEN_RE.findall(text.lower()))
    return {t for t in tokens if t not in _STOPWORDS}


def _incident_text(record: Dict[str, Any]) -> str:
    facts = record.get("facts", {})
    parts = [
        str(facts.get("user_reported_symptom", "")),
        str(facts.get("expected_behavior", "")),
        str(facts.get("actual_behavior", "")),
        " ".join(facts.get("affected_components", [])),
    ]
    return " ".join(parts)


def compute_similarity(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    """Lightweight deterministic similarity score in [0.0, 1.0]."""
    tok_a = _tokenize(_incident_text(a))
    tok_b = _tokenize(_incident_text(b))
    if not tok_a or not tok_b:
        return 0.0
    jaccard = len(tok_a & tok_b) / float(len(tok_a | tok_b))

    comp_a = {c.lower() for c in a.get("facts", {}).get("affected_components", [])}
    comp_b = {c.lower() for c in b.get("facts", {}).get("affected_components", [])}
    comp_boost = 0.0
    if comp_a and comp_b and (comp_a & comp_b):
        comp_boost = 0.20

    cat_boost = 0.10 if a.get("category") and a.get("category") == b.get("category") else 0.0
    return min(1.0, jaccard + comp_boost + cat_boost)


def get_repo_revision(project_root: Path) -> Optional[str]:
    """Read-only git HEAD short SHA if inside a git repository with commits; else None."""
    root = project_root.resolve()
    if not (root / ".git").exists():
        return None
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if res.returncode != 0:
        return None
    sha = res.stdout.strip()
    return sha or None


def get_harness_revision(project_root: Path) -> Optional[str]:
    """Deterministic read-only fingerprint of key repository harness files (instructions, skills, inventory)."""
    root = project_root.resolve()
    digest = hashlib.sha256()
    found_any = False

    candidates = [
        "CLAUDE.md",
        ".claude/CLAUDE.md",
        "AGENTS.md",
        "AGENTS.override.md",
        "GEMINI.md",
        ".claude/settings.json",
        ".codex/hooks.json",
        ".gemini/settings.json",
        ".harness-loop/inventory.json",
    ]
    for rel in candidates:
        p = root / rel
        if p.is_file():
            try:
                raw = p.read_bytes()
            except OSError:
                continue
            found_any = True
            digest.update(rel.encode("utf-8"))
            digest.update(b"\x00")
            digest.update(hashlib.sha256(raw).digest())

    for base in (".claude/skills", ".agents/skills", ".gemini/skills", "skills"):
        bdir = root / base
        if not bdir.is_dir():
            continue
        for skill_md in sorted(bdir.glob("*/SKILL.md")):
            try:
                raw = skill_md.read_bytes()
            except OSError:
                continue
            found_any = True
            rel = str(skill_md.relative_to(root))
            digest.update(rel.encode("utf-8"))
            digest.update(b"\x00")
            digest.update(hashlib.sha256(raw).digest())

    if not found_any:
        return None
    return f"hrv-{digest.hexdigest()[:10]}"


class ProjectStore:
    """Project-local persistence layer under `<repo>/.harness-loop/`."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root.resolve()
        self.store_dir = self.project_root / STORE_DIR_NAME
        self.incidents_dir = self.store_dir / INCIDENTS_DIR
        self.improvements_dir = self.store_dir / IMPROVEMENTS_DIR
        self.tasks_dir = self.store_dir / TASKS_DIR
        self.feedback_dir = self.store_dir / FEEDBACK_DIR
        self.lessons_dir = self.store_dir / LESSONS_DIR
        self.usage_dir = self.store_dir / USAGE_DIR
        self.meta_path = self.store_dir / PROJECT_META_FILE
        self.lock_path = self.store_dir / LOCK_FILE

    def is_initialized(self) -> bool:
        return self.meta_path.is_file()

    def get_project_meta(self) -> Optional[Dict[str, Any]]:
        """Read project.json without creating `.harness-loop/`."""
        if self.meta_path.is_file():
            return _read_json(self.meta_path)
        return None

    def init(self, project_id: Optional[str] = None) -> Dict[str, Any]:
        assert_safe_workspace(self.project_root)
        self.incidents_dir.mkdir(parents=True, exist_ok=True)
        self.improvements_dir.mkdir(parents=True, exist_ok=True)
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        self.feedback_dir.mkdir(parents=True, exist_ok=True)
        self.lessons_dir.mkdir(parents=True, exist_ok=True)
        self.usage_dir.mkdir(parents=True, exist_ok=True)
        gitignore_path = self.store_dir / ".gitignore"
        if not gitignore_path.exists():
            gitignore_path.write_text(STORE_GITIGNORE_CONTENT, encoding="utf-8")
        if self.meta_path.is_file():
            meta = _read_json(self.meta_path)
            changed = False
            if project_id and project_id.strip() and meta.get("project_id") != project_id.strip():
                meta["project_id"] = project_id.strip()
                changed = True
            seen = list(meta.get("hil_versions_seen", []))
            if __version__ not in seen:
                seen.append(__version__)
                meta["hil_versions_seen"] = seen
                meta["hil_version"] = __version__
                changed = True
            if changed:
                meta["updated_at"] = utc_now_iso()
                _atomic_write_json(self.meta_path, meta)
            return meta
        now = utc_now_iso()
        meta = {
            "schema_version": SCHEMA_VERSION,
            "hil_version": __version__,
            "hil_versions_seen": [__version__],
            "project_id": (project_id or derive_project_id(self.project_root)).strip(),
            "workspace_kind": detect_workspace_kind(self.project_root),
            "created_at": now,
            "updated_at": now,
            "observe_mode_history": [],
        }
        _atomic_write_json(self.meta_path, meta)
        return meta

    def get_project_id(self) -> str:
        if self.meta_path.is_file():
            return str(_read_json(self.meta_path).get("project_id", derive_project_id(self.project_root)))
        return derive_project_id(self.project_root)

    def get_observe_mode(self) -> Dict[str, Any]:
        """Read project-scoped observe_mode without initializing `.harness-loop/` (defaults to 'auto')."""
        mode = DEFAULT_OBSERVE_MODE
        source = "default"
        updated_at: Optional[str] = None
        if self.meta_path.is_file():
            meta = _read_json(self.meta_path)
            raw_mode = meta.get("observe_mode")
            if isinstance(raw_mode, str) and raw_mode.strip().lower() in OBSERVE_MODE_ALIASES:
                mode = OBSERVE_MODE_ALIASES[raw_mode.strip().lower()]
                source = "project_config"
                updated_at = meta.get("observe_mode_updated_at")
        return {
            "project_id": self.get_project_id(),
            "project_root": str(self.project_root),
            "mode": mode,
            "auto_eligible": mode == "auto",
            "manual_allowed": mode in ("auto", "manual"),
            "source": source,
            "updated_at": updated_at,
        }

    def set_observe_mode(self, raw_mode: str) -> Dict[str, Any]:
        """Persist project-scoped observe_mode ('auto', 'manual', or 'off') in `.harness-loop/project.json`."""
        mode = normalize_observe_mode(raw_mode)
        assert_safe_workspace(self.project_root)
        with self._locked():
            prev_mode = self.get_observe_mode()["mode"]
            meta = self.init()
            now = utc_now_iso()
            meta["observe_mode"] = mode
            meta["observe_mode_updated_at"] = now
            meta["updated_at"] = now
            hist = list(meta.get("observe_mode_history", []))
            if prev_mode != mode or not hist:
                hist.append({"timestamp": now, "from_mode": prev_mode, "to_mode": mode})
            meta["observe_mode_history"] = hist
            _atomic_write_json(self.meta_path, meta)
        return self.get_observe_mode()

    @contextmanager
    def _locked(self) -> Iterator[None]:
        assert_safe_workspace(self.project_root)
        self.store_dir.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+", encoding="utf-8") as lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)

    def _guard_secrets(self, record: Dict[str, Any], *, redact: bool) -> Dict[str, Any]:
        findings = scan_object(record)
        if not findings:
            return record
        if not redact:
            raise SensitiveDataError(findings)
        cleaned, notes = redact_object(record)
        existing_notes = list(cleaned.get("redactions_applied", []))
        for n in notes:
            if n not in existing_notes:
                existing_notes.append(n)
        cleaned["redactions_applied"] = existing_notes
        return cleaned

    @staticmethod
    def _validate_record_id(record_id: str) -> str:
        if (
            not isinstance(record_id, str)
            or not record_id.strip()
            or "/" in record_id
            or "\\" in record_id
            or ".." in record_id
            or "\x00" in record_id
        ):
            raise ValidationError(f"Invalid record ID: {record_id!r}")
        return record_id

    def incident_path(self, incident_id: str) -> Path:
        return self.incidents_dir / f"{self._validate_record_id(incident_id)}.json"

    def improvement_path(self, improvement_id: str) -> Path:
        return self.improvements_dir / f"{self._validate_record_id(improvement_id)}.json"

    def task_path(self, task_id: str) -> Path:
        return self.tasks_dir / f"{self._validate_record_id(task_id)}.json"

    def feedback_path(self, feedback_id: str) -> Path:
        return self.feedback_dir / f"{self._validate_record_id(feedback_id)}.json"

    def lesson_path(self, lesson_id: str) -> Path:
        return self.lessons_dir / f"{self._validate_record_id(lesson_id)}.json"

    def usage_path(self, usage_id: str) -> Path:
        return self.usage_dir / f"{self._validate_record_id(usage_id)}.json"

    def get_lesson(self, lesson_id: str) -> Dict[str, Any]:
        path = self.lesson_path(lesson_id)
        if not path.is_file():
            raise StoreError(f"Lesson not found: {lesson_id}")
        return _read_json(path)

    def get_observer_feedback(self, feedback_id: str) -> Dict[str, Any]:
        path = self.feedback_path(feedback_id)
        if not path.is_file():
            raise StoreError(f"Feedback record not found: {feedback_id}")
        return _read_json(path)

    def _stamp_revisions(self, record: Dict[str, Any]) -> None:
        if not record.get("hil_version"):
            record["hil_version"] = __version__
        if record.get("repo_revision") is None:
            record["repo_revision"] = get_repo_revision(self.project_root)
        if record.get("harness_revision") is None:
            record["harness_revision"] = get_harness_revision(self.project_root)

    def list_incidents(
        self,
        *,
        status: Optional[str] = None,
        category: Optional[str] = None,
        concern: Optional[str] = None,
        failure_mode: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if not self.incidents_dir.is_dir():
            return []
        records: List[Dict[str, Any]] = []
        for path in sorted(self.incidents_dir.glob("INC-*.json")):
            rec = _read_json(path)
            if status and rec.get("resolution_status") != status:
                continue
            if category and rec.get("category") != category:
                continue
            tax = rec.get("taxonomy") if isinstance(rec.get("taxonomy"), dict) else {}
            if concern and concern not in tax.get("concerns", ["unclassified"]):
                continue
            if failure_mode and failure_mode not in tax.get("failure_modes", ["unclassified"]):
                continue
            records.append(rec)
        records.sort(key=lambda r: (r.get("timestamp", ""), r.get("incident_id", "")))
        return records

    def get_incident(self, incident_id: str) -> Dict[str, Any]:
        path = self.incident_path(incident_id)
        if not path.is_file():
            raise StoreError(f"Incident not found: {incident_id}")
        return _read_json(path)

    def find_similar_incidents(
        self,
        candidate: Dict[str, Any],
        *,
        threshold: float = 0.50,
    ) -> List[Dict[str, Any]]:
        matches: List[Dict[str, Any]] = []
        for existing in self.list_incidents():
            if existing.get("incident_id") == candidate.get("incident_id"):
                continue
            if existing.get("resolution_status") in ("duplicate", "dismissed"):
                continue
            score = compute_similarity(candidate, existing)
            if score >= threshold:
                matches.append(
                    {
                        "incident_id": existing["incident_id"],
                        "score": round(score, 3),
                        "resolution_status": existing.get("resolution_status"),
                        "category": existing.get("category"),
                        "symptom": existing.get("facts", {}).get("user_reported_symptom", ""),
                    }
                )
        matches.sort(key=lambda m: m["score"], reverse=True)
        return matches

    def save_incident(
        self,
        record: Dict[str, Any],
        *,
        redact: bool = False,
        force_new: bool = False,
        duplicate_threshold: float = 0.50,
        invocation_source: str = "manual",
        allow_when_off: bool = False,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        # True lazy init: validate workspace, observe mode, secrets, and schema BEFORE creating `.harness-loop/`
        assert_safe_workspace(self.project_root)
        if invocation_source not in INVOCATION_SOURCES:
            raise ValidationError(
                f"Invalid invocation_source '{invocation_source}'. Allowed: {', '.join(INVOCATION_SOURCES)}"
            )
        mode_info = self.get_observe_mode()
        cur_mode = mode_info["mode"]
        if cur_mode == "off" and not allow_when_off:
            raise ObserveModeBlockedError(cur_mode, invocation_source, mode_info["project_id"])
        if cur_mode == "manual" and invocation_source == "auto":
            raise ObserveModeBlockedError(cur_mode, invocation_source, mode_info["project_id"])

        guarded = self._guard_secrets(record, redact=redact)
        validate_incident(guarded)

        with self._locked():
            similar = self.find_similar_incidents(guarded, threshold=duplicate_threshold)
            if similar and not force_new:
                raise DuplicateIncidentError(similar)

            self.init(guarded.get("project_id"))
            self._stamp_revisions(guarded)

            # Link top related incidents if caller explicitly forced a new record
            if similar and force_new:
                rel = list(guarded["links"].get("related_incidents", []))
                for m in similar[:3]:
                    if m["incident_id"] not in rel:
                        rel.append(m["incident_id"])
                guarded["links"]["related_incidents"] = rel

            target = self.incident_path(guarded["incident_id"])
            if target.exists():
                raise StoreError(f"Incident ID collision: {guarded['incident_id']}")
            _atomic_write_json(target, guarded)
            return guarded, similar

    def update_incident(
        self,
        incident_id: str,
        mutator,
        *,
        redact: bool = False,
    ) -> Dict[str, Any]:
        with self._locked():
            rec = self.get_incident(incident_id)
            prev_status = rec.get("resolution_status")
            prev_hist_len = len(rec.get("status_history", [])) if isinstance(rec.get("status_history"), list) else 0
            mutator(rec)
            now = utc_now_iso()
            rec["updated_at"] = now
            new_status = rec.get("resolution_status")
            cur_hist_len = len(rec.get("status_history", [])) if isinstance(rec.get("status_history"), list) else 0
            if new_status and new_status != prev_status and cur_hist_len == prev_hist_len:
                append_status_history(rec, new_status, timestamp=now)
            guarded = self._guard_secrets(rec, redact=redact)
            validate_incident(guarded)
            _atomic_write_json(self.incident_path(incident_id), guarded)
            return guarded

    def list_improvements(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        if not self.improvements_dir.is_dir():
            return []
        records: List[Dict[str, Any]] = []
        for path in sorted(self.improvements_dir.glob("IMP-*.json")):
            rec = _read_json(path)
            if status and rec.get("status") != status:
                continue
            records.append(rec)
        records.sort(key=lambda r: (r.get("created_at", ""), r.get("improvement_id", "")))
        return records

    def get_improvement(self, improvement_id: str) -> Dict[str, Any]:
        path = self.improvement_path(improvement_id)
        if not path.is_file():
            raise StoreError(f"Improvement not found: {improvement_id}")
        return _read_json(path)

    def save_improvement(
        self,
        record: Dict[str, Any],
        *,
        redact: bool = False,
    ) -> Dict[str, Any]:
        # True lazy init: validate before touching disk
        assert_safe_workspace(self.project_root)
        guarded = self._guard_secrets(record, redact=redact)
        validate_improvement(guarded)

        # Verify every referenced motivating incident exists BEFORE initializing store
        for inc_id in guarded["motivating_incidents"]:
            if not self.incident_path(inc_id).is_file():
                raise ValidationError(
                    f"Motivating incident '{inc_id}' does not exist in {self.incidents_dir}."
                )

        with self._locked():
            self.init(guarded.get("project_id"))
            self._stamp_revisions(guarded)

            target = self.improvement_path(guarded["improvement_id"])
            if target.exists():
                raise StoreError(f"Improvement ID collision: {guarded['improvement_id']}")
            _atomic_write_json(target, guarded)

            # Back-link motivating incidents unless outcome is reject/defer
            if guarded["outcome_type"] not in ("reject", "defer"):
                for inc_id in guarded["motivating_incidents"]:
                    inc = self.get_incident(inc_id)
                    inc["links"]["proposed_improvement_id"] = guarded["improvement_id"]
                    now = utc_now_iso()
                    if inc["resolution_status"] == "open":
                        inc["resolution_status"] = "linked_to_improvement"
                        append_status_history(
                            inc,
                            "linked_to_improvement",
                            note=guarded["improvement_id"],
                            timestamp=now,
                        )
                    inc["updated_at"] = now
                    _atomic_write_json(self.incident_path(inc_id), inc)

            return guarded

    def update_improvement(
        self,
        improvement_id: str,
        mutator,
        *,
        redact: bool = False,
    ) -> Dict[str, Any]:
        with self._locked():
            rec = self.get_improvement(improvement_id)
            prev_status = rec.get("status")
            prev_hist_len = len(rec.get("status_history", [])) if isinstance(rec.get("status_history"), list) else 0
            mutator(rec)
            now = utc_now_iso()
            rec["updated_at"] = now
            new_status = rec.get("status")
            cur_hist_len = len(rec.get("status_history", [])) if isinstance(rec.get("status_history"), list) else 0
            if new_status and new_status != prev_status and cur_hist_len == prev_hist_len:
                append_status_history(rec, new_status, timestamp=now)
            guarded = self._guard_secrets(rec, redact=redact)
            validate_improvement(guarded)
            _atomic_write_json(self.improvement_path(improvement_id), guarded)
            return guarded

    def list_tasks(
        self,
        *,
        outcome: Optional[str] = None,
        task_category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if not self.tasks_dir.is_dir():
            return []
        records: List[Dict[str, Any]] = []
        for path in sorted(self.tasks_dir.glob("TSK-*.json")):
            rec = _read_json(path)
            if outcome and rec.get("outcome") != outcome:
                continue
            if task_category and rec.get("task_category") != task_category:
                continue
            records.append(rec)
        records.sort(key=lambda r: (r.get("timestamp", ""), r.get("task_id", "")))
        return records

    def get_task(self, task_id: str) -> Dict[str, Any]:
        path = self.task_path(task_id)
        if not path.is_file():
            raise StoreError(f"Task not found: {task_id}")
        return _read_json(path)

    def save_task(
        self,
        record: Dict[str, Any],
        *,
        redact: bool = False,
    ) -> Dict[str, Any]:
        assert_safe_workspace(self.project_root)
        guarded = self._guard_secrets(record, redact=redact)
        validate_task(guarded)
        with self._locked():
            self.init(guarded.get("project_id"))
            self._stamp_revisions(guarded)
            target = self.task_path(guarded["task_id"])
            if target.exists():
                raise StoreError(f"Task ID collision: {guarded['task_id']}")
            _atomic_write_json(target, guarded)
            return guarded

    def list_observer_feedback(
        self,
        *,
        feedback_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if not self.feedback_dir.is_dir():
            return []
        records: List[Dict[str, Any]] = []
        for path in sorted(self.feedback_dir.glob("OBS-*.json")):
            rec = _read_json(path)
            if feedback_type and rec.get("feedback_type") != feedback_type:
                continue
            records.append(rec)
        records.sort(key=lambda r: (r.get("timestamp", ""), r.get("feedback_id", "")))
        return records

    def save_observer_feedback(
        self,
        record: Dict[str, Any],
        *,
        redact: bool = False,
    ) -> Dict[str, Any]:
        assert_safe_workspace(self.project_root)
        guarded = self._guard_secrets(record, redact=redact)
        validate_observer_feedback(guarded)
        with self._locked():
            self.init(guarded.get("project_id"))
            target = self.feedback_path(guarded["feedback_id"])
            if target.exists():
                raise StoreError(f"Feedback ID collision: {guarded['feedback_id']}")
            _atomic_write_json(target, guarded)
            return guarded

    def list_lessons(self) -> List[Dict[str, Any]]:
        if not self.lessons_dir.is_dir():
            return []
        records: List[Dict[str, Any]] = []
        for path in sorted(self.lessons_dir.glob("LES-*.json")):
            records.append(_read_json(path))
        records.sort(key=lambda r: (r.get("exported_at", ""), r.get("lesson_id", "")))
        return records

    def save_lesson(self, lesson: Dict[str, Any], *, redact: bool = False) -> Path:
        with self._locked():
            self.init()
            guarded = self._guard_secrets(lesson, redact=redact)
            target = self.lesson_path(guarded["lesson_id"])
            _atomic_write_json(target, guarded)
            return target

    def list_usage_snapshots(self, *, coding_agent: Optional[str] = None) -> List[Dict[str, Any]]:
        """Read persisted session usage snapshots without creating `.harness-loop/`."""
        if not self.usage_dir.is_dir():
            return []
        records: List[Dict[str, Any]] = []
        for path in sorted(self.usage_dir.glob("USG-*.json")):
            try:
                rec = _read_json(path)
            except (OSError, ValueError):
                continue
            if coding_agent and rec.get("coding_agent") != coding_agent:
                continue
            records.append(rec)
        records.sort(
            key=lambda r: (
                str(r.get("ended_at") or r.get("started_at") or ""),
                str(r.get("usage_id", "")),
            )
        )
        return records

    def get_usage_snapshot(self, usage_id: str) -> Dict[str, Any]:
        path = self.usage_path(usage_id)
        if not path.is_file():
            raise StoreError(f"Usage snapshot not found: {usage_id}")
        return _read_json(path)

    def save_usage_snapshot(
        self,
        record: Dict[str, Any],
        *,
        redact: bool = True,
    ) -> Tuple[Dict[str, Any], str]:
        """Idempotently persist or update a compact session usage snapshot in `.harness-loop/usage/`."""
        assert_safe_workspace(self.project_root)
        to_save = dict(record)
        to_save.setdefault("redactions_applied", [])
        to_save["source_kind"] = "snapshot"
        to_save["synced_at"] = utc_now_iso()
        guarded = self._guard_secrets(to_save, redact=redact)
        validate_usage_snapshot(guarded)

        with self._locked():
            self.init(guarded.get("project_id"))
            self._stamp_revisions(guarded)
            target = self.usage_path(guarded["usage_id"])
            action = "created"
            if target.is_file():
                try:
                    existing = _read_json(target)
                except (OSError, ValueError):
                    existing = None
                if existing is not None:
                    # Skip unnecessary rewrite if counters & timestamps are unchanged
                    compare_keys = (
                        "ended_at",
                        "turns",
                        "tool_calls_total",
                        "tool_calls_failed",
                        "tokens",
                        "cost_usd",
                        "by_tool",
                        "by_mcp_server",
                    )
                    if all(existing.get(k) == guarded.get(k) for k in compare_keys):
                        return existing, "unchanged"
                    action = "updated"
            _atomic_write_json(target, guarded)
            return guarded, action

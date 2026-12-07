"""Deterministic, on-demand AI usage, tool call, web search, and MCP telemetry parser (0 LLM calls).

Reads local provider session transcripts on demand (Claude Code and Antigravity), merges them with
persisted compact snapshots in `<repo>/.harness-loop/usage/USG-*.json`, and exposes structured
aggregates, deterministic audit signals, before/after comparisons, and `resource_evidence` helpers.

Privacy & Epistemic Invariants:
- Never copies raw prompts, chat messages, thinking blocks, or tool inputs/outputs into snapshots.
- Never invents missing fields (e.g. cost_usd or model when absent in Antigravity transcripts).
- Never creates `.harness-loop/` during read-only inspection (`hil usage`, `hil audit`, `hil metrics`).
- Gracefully handles missing directories or permission errors (e.g. sandboxed environments).
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from . import SCHEMA_VERSION, __version__
from .models import ValidationError, build_resource_evidence, utc_now_iso
from .store import ProjectStore

SUPPORTED_USAGE_AGENTS = ("claude-code", "antigravity")
AGENT_ALIASES = {
    "claude": "claude-code",
    "claude-code": "claude-code",
    "claude_code": "claude-code",
    "antigravity": "antigravity",
    "agy": "antigravity",
}

_WEB_SEARCH_TOOLS = frozenset(
    {
        "websearch",
        "web_search",
        "search_web",
        "web_search_call",
        "google_web_search",
    }
)
_WEB_FETCH_TOOLS = frozenset(
    {
        "webfetch",
        "web_fetch",
        "fetch_url",
        "read_url_content",
        "web_fetch_call",
    }
)
_SUBAGENT_TOOLS = frozenset(
    {
        "agent",
        "task",
        "invoke_subagent",
        "swarm",
        "subagent",
    }
)
_SKILL_TOOLS = frozenset({"skill"})
_BUILTIN_TOOLS = frozenset(
    {
        # Claude Code
        "read",
        "edit",
        "write",
        "multiedit",
        "bash",
        "glob",
        "grep",
        "ls",
        "notebookedit",
        "todowrite",
        "todoread",
        "toolsearch",
        "askuserquestion",
        "schedulewakeup",
        "taskstop",
        "taskoutput",
        "artifact",
        "enterplanmode",
        "exitplanmode",
        "enterworktree",
        "exitworktree",
        "croncreate",
        "crondelete",
        "cronlist",
        # Antigravity
        "read_file",
        "edit_file",
        "write_file",
        "run_command",
        "manage_task",
        "ask_question",
        "send_message",
        "schedule",
        "manage_subagents",
        "define_subagent",
        "generate_image",
        "search_marketplace",
        "list_plugin_accounts",
        "find_by_name",
        "grep_search",
        "list_dir",
        "view_file",
        "view_file_outline",
        "view_code_item",
        "replace_file_content",
        "multi_replace_file_content",
        "write_to_file",
        "command_status",
        "send_command_input",
        "read_terminal",
    }
)

_SKILL_PATH_RE = re.compile(r"/skills/([^/]+)/SKILL\.md$", re.IGNORECASE)
_PATH_ARG_KEYS = (
    "Path",
    "path",
    "TargetFile",
    "AbsolutePath",
    "DirectoryPath",
    "SearchPath",
    "Cwd",
    "cwd",
)


def normalize_usage_agent(raw: str) -> str:
    key = str(raw).strip().lower()
    if key not in AGENT_ALIASES:
        raise ValidationError(
            f"Unsupported usage provider '{raw}'. Supported: {', '.join(SUPPORTED_USAGE_AGENTS)} (alias: claude, agy)."
        )
    return AGENT_ALIASES[key]


def make_usage_id(coding_agent: str, session_id: str) -> str:
    """Deterministic, collision-resistant USG-* ID for idempotent snapshot upserts."""
    slug = re.sub(r"[^a-z0-9-]+", "-", coding_agent.strip().lower()).strip("-") or "agent"
    digest = hashlib.sha256(f"{slug}:{session_id}".encode("utf-8")).hexdigest()[:12]
    return f"USG-{slug}-{digest}"


def classify_tool_call(tool_name: str) -> Tuple[str, Optional[str], Optional[str]]:
    """Classify a tool call name into (category, mcp_server, mcp_tool_short).

    Categories: builtin, web_search, web_fetch, mcp, subagent, skill, other.
    """
    raw = str(tool_name or "").strip()
    if not raw:
        return "other", None, None
    low = raw.lower()

    # MCP conventions:
    # 1. Claude Code: mcp__<server>__<tool>
    if raw.startswith("mcp__") or low.startswith("mcp__"):
        parts = raw.split("__")
        server = parts[1].strip() if len(parts) >= 2 and parts[1].strip() else "unknown"
        short_tool = "__".join(parts[2:]).strip() if len(parts) >= 3 else raw
        return "mcp", server, short_tool or raw

    # 2. Colon form: mcp:<server>:<tool>
    if low.startswith("mcp:"):
        parts = raw.split(":")
        server = parts[1].strip() if len(parts) >= 2 and parts[1].strip() else "unknown"
        short_tool = ":".join(parts[2:]).strip() if len(parts) >= 3 else raw
        return "mcp", server, short_tool or raw

    # 3. Underscore form (Antigravity / Codex / Gemini): mcp_<server>_<tool>
    if low.startswith("mcp_"):
        rest = raw[4:]
        if "_" in rest:
            server, short_tool = rest.split("_", 1)
            return "mcp", server.strip() or "unknown", short_tool.strip() or raw
        return "mcp", rest.strip() or "unknown", raw

    if low in _WEB_SEARCH_TOOLS:
        return "web_search", None, None
    if low in _WEB_FETCH_TOOLS:
        return "web_fetch", None, None
    if low in _SUBAGENT_TOOLS:
        return "subagent", None, None
    if low in _SKILL_TOOLS:
        return "skill", None, None
    if low in _BUILTIN_TOOLS:
        return "builtin", None, None
    return "other", None, None


def _parse_iso_dt(ts: Optional[str]) -> Optional[datetime]:
    if not ts or not isinstance(ts, str):
        return None
    s = ts.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _to_iso_utc(ts: Any) -> Optional[str]:
    if ts is None:
        return None
    if isinstance(ts, (int, float)) and not isinstance(ts, bool):
        # Unix epoch seconds or milliseconds
        sec = float(ts) / 1000.0 if float(ts) > 1e11 else float(ts)
        try:
            return datetime.fromtimestamp(sec, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(ts, str):
        dt = _parse_iso_dt(ts)
        if dt is not None:
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return None


def _normalize_period(
    since: Optional[str] = None,
    until: Optional[str] = None,
    days: Optional[int] = None,
) -> Tuple[Optional[str], Optional[str]]:
    s = since.strip() if isinstance(since, str) and since.strip() else None
    u = until.strip() if isinstance(until, str) and until.strip() else None
    if s and len(s) == 10 and s[4] == "-" and s[7] == "-":
        s = f"{s}T00:00:00Z"
    if u and len(u) == 10 and u[4] == "-" and u[7] == "-":
        u = f"{u}T23:59:59Z"
    if days is not None:
        if days <= 0:
            raise ValidationError("--days must be a positive integer.")
        now = datetime.now(timezone.utc)
        if u is None:
            u = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        if s is None:
            s = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return s, u


def _session_in_period(session: Dict[str, Any], since: Optional[str], until: Optional[str]) -> bool:
    if not since and not until:
        return True
    ts = str(session.get("ended_at") or session.get("started_at") or "").strip()
    if not ts:
        return False
    if since and ts < since:
        return False
    if until and ts > until:
        return False
    return True


def _default_claude_projects_dir(override: Optional[Path] = None) -> Path:
    if override is not None:
        return override.expanduser()
    env = os.environ.get("HIL_CLAUDE_PROJECTS_DIR")
    if env and env.strip():
        return Path(env.strip()).expanduser()
    return Path.home() / ".claude" / "projects"


def _default_antigravity_brain_dir(override: Optional[Path] = None) -> Path:
    if override is not None:
        return override.expanduser()
    env = os.environ.get("HIL_ANTIGRAVITY_BRAIN_DIR")
    if env and env.strip():
        return Path(env.strip()).expanduser()
    return Path.home() / ".gemini" / "antigravity" / "brain"


def encode_claude_project_dir_candidates(project_root: Path) -> Set[str]:
    """Return Claude Code `~/.claude/projects/<encoded>` candidate directory names for a project root."""
    resolved = str(project_root.resolve())
    candidates = {
        resolved.replace("/", "-"),
        re.sub(r"[^A-Za-z0-9-]", "-", resolved),
    }
    return {c for c in candidates if c}


def _path_is_within(child_str: str, root_resolved: Path) -> bool:
    if not child_str:
        return False
    try:
        child = Path(child_str).expanduser().resolve()
    except (OSError, ValueError):
        return False
    try:
        child.relative_to(root_resolved)
        return True
    except ValueError:
        return False


def _unwrap_arg_string(val: Any) -> str:
    """Decode Antigravity tool_call arg values which may be JSON-quoted strings (e.g. '\"/Users/...\"')."""
    if val is None:
        return ""
    if not isinstance(val, str):
        return str(val)
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            decoded = json.loads(s)
            if isinstance(decoded, str):
                return decoded
        except ValueError:
            return s[1:-1]
    return s


def _safe_int(val: Any) -> int:
    if isinstance(val, bool) or val is None:
        return 0
    if isinstance(val, int):
        return max(0, val)
    if isinstance(val, float):
        return max(0, int(val))
    try:
        return max(0, int(str(val).strip()))
    except (ValueError, TypeError):
        return 0


def parse_claude_session_file(
    session_file: Path,
    *,
    project_id: str,
    workspace_match_method: str = "encoded_project_dir",
) -> Optional[Dict[str, Any]]:
    """Parse one Claude Code session JSONL (and any linked subagent JSONLs) into a compact counter summary."""
    session_id = session_file.stem
    subagent_files: List[Path] = []
    sub_dir = session_file.parent / session_id / "subagents"
    if sub_dir.is_dir():
        try:
            subagent_files = sorted(sub_dir.glob("*.jsonl"))
        except OSError:
            subagent_files = []

    files_to_scan = [session_file, *subagent_files]

    timestamps: List[str] = []
    git_branch: Optional[str] = None
    observed_cwd: Optional[str] = None

    # Deduplicate tool calls & assistant message usage across streaming chunks
    seen_tool_uses: Dict[str, str] = {}  # tool_use_id -> tool_name
    tool_use_order: List[Tuple[str, str]] = []
    failed_tool_ids: Set[str] = set()
    skills_invoked: List[str] = []

    assistant_msg_usage: Dict[str, Dict[str, Any]] = {}
    assistant_models: Dict[str, str] = {}
    user_turns = 0
    api_errors_count = 0

    latest_cost_state: Optional[Dict[str, Any]] = None
    server_web_search_by_msg: Dict[str, int] = {}
    server_web_fetch_by_msg: Dict[str, int] = {}

    for idx_file, fpath in enumerate(files_to_scan):
        is_subagent = idx_file > 0
        try:
            raw_lines = fpath.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line_no, line in enumerate(raw_lines):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue

            ts_iso = _to_iso_utc(obj.get("timestamp") or obj.get("startTime"))
            if ts_iso:
                timestamps.append(ts_iso)
            if not observed_cwd and isinstance(obj.get("cwd"), str) and obj["cwd"].strip():
                observed_cwd = obj["cwd"].strip()
            if not git_branch and isinstance(obj.get("gitBranch"), str) and obj["gitBranch"].strip():
                git_branch = obj["gitBranch"].strip()

            etype = obj.get("type")
            if etype == "cost-state" and not is_subagent:
                latest_cost_state = obj
                continue

            if etype == "user" and not is_subagent:
                msg = obj.get("message")
                if isinstance(msg, dict):
                    content = msg.get("content")
                    if isinstance(content, str) and content.strip():
                        user_turns += 1
                    elif isinstance(content, list):
                        has_text = any(
                            isinstance(b, dict) and b.get("type") == "text" and str(b.get("text", "")).strip()
                            for b in content
                        )
                        if has_text and not obj.get("isMeta"):
                            user_turns += 1
                        for b in content:
                            if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error") is True:
                                tid = str(b.get("tool_use_id", "")).strip()
                                if tid:
                                    failed_tool_ids.add(tid)
                continue

            if etype == "user" and is_subagent:
                msg = obj.get("message")
                if isinstance(msg, dict) and isinstance(msg.get("content"), list):
                    for b in msg["content"]:
                        if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error") is True:
                            tid = str(b.get("tool_use_id", "")).strip()
                            if tid:
                                failed_tool_ids.add(tid)
                continue

            if etype == "system" and obj.get("level") == "error":
                api_errors_count += 1
                continue

            if etype == "assistant":
                msg = obj.get("message")
                if not isinstance(msg, dict):
                    continue
                msg_key = (
                    str(msg.get("id") or obj.get("requestId") or f"{fpath.name}:{line_no}")
                )
                mdl = msg.get("model")
                if isinstance(mdl, str) and mdl.strip():
                    assistant_models[msg_key] = mdl.strip()

                usage = msg.get("usage")
                if isinstance(usage, dict):
                    assistant_msg_usage[msg_key] = usage
                    stu = usage.get("server_tool_use")
                    if isinstance(stu, dict):
                        ws = _safe_int(stu.get("web_search_requests"))
                        wf = _safe_int(stu.get("web_fetch_requests"))
                        if ws:
                            server_web_search_by_msg[msg_key] = max(server_web_search_by_msg.get(msg_key, 0), ws)
                        if wf:
                            server_web_fetch_by_msg[msg_key] = max(server_web_fetch_by_msg.get(msg_key, 0), wf)

                content = msg.get("content")
                if isinstance(content, list):
                    for block_idx, block in enumerate(content):
                        if not isinstance(block, dict) or block.get("type") != "tool_use":
                            continue
                        tname = str(block.get("name", "")).strip()
                        if not tname:
                            continue
                        tid = str(block.get("id") or f"{msg_key}:tool:{block_idx}")
                        if tid not in seen_tool_uses:
                            seen_tool_uses[tid] = tname
                            tool_use_order.append((tid, tname))
                            if tname.lower() == "skill":
                                inp = block.get("input")
                                if isinstance(inp, dict):
                                    sk = str(inp.get("skill") or inp.get("name") or "").strip()
                                    if sk and sk not in skills_invoked:
                                        skills_invoked.append(sk)

    # Aggregate tool counts
    by_category: Counter = Counter()
    by_tool: Counter = Counter()
    by_mcp_server: Counter = Counter()
    by_mcp_tool: Counter = Counter()
    failed_by_tool: Counter = Counter()
    failed_by_mcp_server: Counter = Counter()

    for tid, tname in tool_use_order:
        cat, mcp_srv, mcp_short = classify_tool_call(tname)
        by_category[cat] += 1
        by_tool[tname] += 1
        is_failed = tid in failed_tool_ids
        if is_failed:
            failed_by_tool[tname] += 1
        if cat == "mcp" and mcp_srv:
            by_mcp_server[mcp_srv] += 1
            by_mcp_tool[f"{mcp_srv}:{mcp_short or tname}"] += 1
            if is_failed:
                failed_by_mcp_server[mcp_srv] += 1

    # Tokens, cost, models, duration
    models_counter: Counter = Counter(assistant_models.values())
    cost_usd: Optional[float] = None
    cost_by_model: Dict[str, float] = {}
    duration_seconds: Optional[float] = None
    api_duration_seconds: Optional[float] = None
    tool_duration_seconds: Optional[float] = None
    lines_added: Optional[int] = None
    lines_removed: Optional[int] = None
    cost_state_web_searches = 0

    if latest_cost_state is not None and isinstance(latest_cost_state.get("modelUsage"), dict):
        inp_tok = 0
        out_tok = 0
        cache_read = 0
        cache_create = 0
        thinking_tok = 0
        for mname, mdata in latest_cost_state["modelUsage"].items():
            if not isinstance(mdata, dict):
                continue
            inp_tok += _safe_int(mdata.get("inputTokens"))
            out_tok += _safe_int(mdata.get("outputTokens"))
            cache_read += _safe_int(mdata.get("cacheReadInputTokens"))
            cache_create += _safe_int(mdata.get("cacheCreationInputTokens"))
            thinking_tok += _safe_int(mdata.get("thinkingTokens"))
            cost_state_web_searches += _safe_int(mdata.get("webSearchRequests"))
            if isinstance(mdata.get("costUSD"), (int, float)) and not isinstance(mdata.get("costUSD"), bool):
                cost_by_model[str(mname)] = round(float(mdata["costUSD"]), 6)
            if str(mname) not in models_counter:
                models_counter[str(mname)] = 1
        raw_cost = latest_cost_state.get("totalCostUSD")
        if isinstance(raw_cost, (int, float)) and not isinstance(raw_cost, bool):
            cost_usd = round(float(raw_cost), 6)
        raw_dur = latest_cost_state.get("totalDuration")
        if isinstance(raw_dur, (int, float)) and not isinstance(raw_dur, bool) and raw_dur >= 0:
            duration_seconds = round(float(raw_dur) / 1000.0, 2)
        raw_api_dur = latest_cost_state.get("totalAPIDuration")
        if isinstance(raw_api_dur, (int, float)) and not isinstance(raw_api_dur, bool) and raw_api_dur >= 0:
            api_duration_seconds = round(float(raw_api_dur) / 1000.0, 2)
        raw_tool_dur = latest_cost_state.get("totalToolDuration")
        if isinstance(raw_tool_dur, (int, float)) and not isinstance(raw_tool_dur, bool) and raw_tool_dur >= 0:
            tool_duration_seconds = round(float(raw_tool_dur) / 1000.0, 2)
        if latest_cost_state.get("totalLinesAdded") is not None:
            lines_added = _safe_int(latest_cost_state.get("totalLinesAdded"))
        if latest_cost_state.get("totalLinesRemoved") is not None:
            lines_removed = _safe_int(latest_cost_state.get("totalLinesRemoved"))
        tok_source = "claude_session_cost_state"
    else:
        inp_tok = sum(_safe_int(u.get("input_tokens")) for u in assistant_msg_usage.values())
        out_tok = sum(_safe_int(u.get("output_tokens")) for u in assistant_msg_usage.values())
        cache_read = sum(_safe_int(u.get("cache_read_input_tokens")) for u in assistant_msg_usage.values())
        cache_create = sum(_safe_int(u.get("cache_creation_input_tokens")) for u in assistant_msg_usage.values())
        thinking_tok = 0
        tok_source = "claude_session_jsonl"

    total_io_tokens = inp_tok + out_tok
    turns = len(assistant_msg_usage)
    tool_calls_total = len(tool_use_order)

    # Skip completely empty/metadata-only files
    if turns == 0 and tool_calls_total == 0 and total_io_tokens == 0 and cache_read == 0:
        return None

    started_at = min(timestamps) if timestamps else None
    ended_at = max(timestamps) if timestamps else None
    if duration_seconds is None and started_at and ended_at:
        dt_s = _parse_iso_dt(started_at)
        dt_e = _parse_iso_dt(ended_at)
        if dt_s and dt_e and dt_e >= dt_s:
            duration_seconds = round((dt_e - dt_s).total_seconds(), 2)

    # Reconcile web search / fetch counts without double-counting tool_use vs server_tool_use/cost-state
    web_search_requests = max(
        by_category.get("web_search", 0),
        sum(server_web_search_by_msg.values()),
        cost_state_web_searches,
    )
    web_fetch_requests = max(
        by_category.get("web_fetch", 0),
        sum(server_web_fetch_by_msg.values()),
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "hil_version": __version__,
        "usage_id": make_usage_id("claude-code", session_id),
        "session_id": session_id,
        "coding_agent": "claude-code",
        "project_id": project_id,
        "workspace_match_method": workspace_match_method,
        "git_branch": git_branch,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration_seconds,
        "api_duration_seconds": api_duration_seconds,
        "tool_duration_seconds": tool_duration_seconds,
        "turns": turns,
        "user_turns": user_turns,
        "models": dict(sorted(models_counter.items())),
        "tokens": {
            "input": inp_tok,
            "output": out_tok,
            "cache_read": cache_read,
            "cache_creation": cache_create,
            "thinking": thinking_tok if thinking_tok > 0 else None,
            "total": total_io_tokens,
            "source": tok_source,
        },
        "cost_usd": cost_usd,
        "cost_by_model": cost_by_model,
        "tool_calls_total": tool_calls_total,
        "tool_calls_failed": len(failed_tool_ids),
        "api_errors_count": api_errors_count,
        "web_search_requests": web_search_requests,
        "web_fetch_requests": web_fetch_requests,
        "by_category": dict(sorted(by_category.items())),
        "by_tool": dict(sorted(by_tool.items(), key=lambda kv: (-kv[1], kv[0]))),
        "by_mcp_server": dict(sorted(by_mcp_server.items(), key=lambda kv: (-kv[1], kv[0]))),
        "by_mcp_tool": dict(sorted(by_mcp_tool.items(), key=lambda kv: (-kv[1], kv[0]))),
        "failed_by_tool": dict(sorted(failed_by_tool.items(), key=lambda kv: (-kv[1], kv[0]))),
        "failed_by_mcp_server": dict(sorted(failed_by_mcp_server.items(), key=lambda kv: (-kv[1], kv[0]))),
        "subagent_sessions_count": len(subagent_files),
        "skills_invoked": skills_invoked,
        "lines_added": lines_added,
        "lines_removed": lines_removed,
        "source_kind": "live_session_log",
    }


def discover_claude_sessions(
    project_root: Optional[Path],
    *,
    project_id: str,
    claude_projects_dir: Optional[Path] = None,
    all_projects: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Discover and parse Claude Code session JSONL files for a repository (or all projects)."""
    root_dir = _default_claude_projects_dir(claude_projects_dir)
    warnings: List[str] = []
    if not root_dir.exists():
        return [], warnings

    try:
        proj_dirs = [p for p in root_dir.iterdir() if p.is_dir()]
    except OSError as exc:
        warnings.append(f"Unable to access Claude Code projects directory ({root_dir}): {exc}")
        return [], warnings

    target_dirs: List[Tuple[Path, str, str]] = []  # (dir, effective_project_id, match_method)
    if all_projects or project_root is None:
        for d in sorted(proj_dirs):
            inferred_pid = d.name.rsplit("-", 1)[-1] if "-" in d.name else d.name
            target_dirs.append((d, inferred_pid or d.name, "all_projects_scan"))
    else:
        resolved_root = project_root.resolve()
        encoded_candidates = encode_claude_project_dir_candidates(resolved_root)
        for d in sorted(proj_dirs):
            if d.name in encoded_candidates:
                target_dirs.append((d, project_id, "encoded_project_dir"))
                continue
            # Also match linked git worktrees or alternate path encodings via first valid `cwd`
            try:
                sample_files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:3]
            except OSError:
                continue
            matched_cwd = False
            for sf in sample_files:
                try:
                    for line in sf.read_text(encoding="utf-8", errors="replace").splitlines()[:30]:
                        obj = json.loads(line)
                        cwd_val = obj.get("cwd") if isinstance(obj, dict) else None
                        if isinstance(cwd_val, str) and _path_is_within(cwd_val, resolved_root):
                            matched_cwd = True
                            break
                except (OSError, ValueError):
                    continue
                if matched_cwd:
                    break
            if matched_cwd:
                target_dirs.append((d, project_id, "session_cwd_match"))

    sessions: List[Dict[str, Any]] = []
    for d, eff_pid, match_method in target_dirs:
        try:
            jsonl_files = sorted(d.glob("*.jsonl"))
        except OSError as exc:
            warnings.append(f"Unable to list Claude Code sessions in {d.name}: {exc}")
            continue
        for sf in jsonl_files:
            parsed = parse_claude_session_file(
                sf,
                project_id=eff_pid,
                workspace_match_method=match_method,
            )
            if parsed is not None:
                sessions.append(parsed)

    return sessions, warnings


def parse_antigravity_session_file(
    transcript_file: Path,
    *,
    conversation_id: str,
    project_root: Optional[Path],
    project_id: str,
    all_projects: bool = False,
) -> Optional[Dict[str, Any]]:
    """Parse one Antigravity `transcript.jsonl` into a compact counter summary."""
    try:
        raw_lines = transcript_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    resolved_root = project_root.resolve() if project_root is not None else None
    resolved_root_str = str(resolved_root) if resolved_root is not None else ""

    matched_workspace = all_projects or resolved_root is None
    workspace_match_method = "all_projects_scan" if (all_projects or resolved_root is None) else "unmatched"
    touched_project_paths: Set[str] = set()

    timestamps: List[str] = []
    turns = 0
    user_turns = 0
    inp_tok = 0
    out_tok = 0
    cache_read = 0
    api_errors_count = 0

    by_category: Counter = Counter()
    by_tool: Counter = Counter()
    by_mcp_server: Counter = Counter()
    by_mcp_tool: Counter = Counter()
    failed_by_tool: Counter = Counter()
    failed_by_mcp_server: Counter = Counter()
    skills_invoked: List[str] = []

    pending_tools_queue: List[Tuple[str, str, Optional[str]]] = []  # (tool_name, category, mcp_server)
    tool_calls_total = 0
    tool_calls_failed = 0
    subagent_sessions_count = 0

    for line in raw_lines:
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue

        ts_iso = _to_iso_utc(obj.get("created_at"))
        if ts_iso:
            timestamps.append(ts_iso)

        stype = obj.get("type")
        if stype == "USER_INPUT":
            user_turns += 1
            pending_tools_queue.clear()
            continue

        if stype == "ERROR_MESSAGE":
            api_errors_count += 1
            continue

        if stype == "PLANNER_RESPONSE":
            turns += 1
            inp_tok += _safe_int(obj.get("input_tokens"))
            out_tok += _safe_int(obj.get("output_tokens"))
            cache_read += _safe_int(obj.get("cache_read_tokens"))
            pending_tools_queue.clear()

            tcs = obj.get("tool_calls")
            if isinstance(tcs, list):
                for tc in tcs:
                    if not isinstance(tc, dict):
                        continue
                    tname = str(tc.get("name") or tc.get("tool_name") or "").strip()
                    if not tname:
                        continue
                    tool_calls_total += 1
                    cat, mcp_srv, mcp_short = classify_tool_call(tname)
                    by_category[cat] += 1
                    by_tool[tname] += 1
                    if cat == "mcp" and mcp_srv:
                        by_mcp_server[mcp_srv] += 1
                        by_mcp_tool[f"{mcp_srv}:{mcp_short or tname}"] += 1
                    if cat == "subagent":
                        subagent_sessions_count += 1
                    pending_tools_queue.append((tname, cat, mcp_srv))

                    args = tc.get("args") or tc.get("arguments")
                    if isinstance(args, dict):
                        for pk in _PATH_ARG_KEYS:
                            if pk in args:
                                pval = _unwrap_arg_string(args.get(pk))
                                if pval:
                                    # Check for skill activation via SKILL.md read
                                    sm = _SKILL_PATH_RE.search(pval)
                                    if sm:
                                        sk = sm.group(1)
                                        if sk not in skills_invoked:
                                            skills_invoked.append(sk)
                                    if resolved_root is not None and _path_is_within(pval, resolved_root):
                                        matched_workspace = True
                                        workspace_match_method = "tool_call_path_match"
                                        touched_project_paths.add(pval)
                        if not matched_workspace and resolved_root_str:
                            cmd_val = _unwrap_arg_string(args.get("CommandLine") or args.get("command"))
                            if cmd_val and resolved_root_str in cmd_val:
                                matched_workspace = True
                                workspace_match_method = "command_path_match"
            continue

        if stype == "GENERIC" and pending_tools_queue:
            tname, cat, mcp_srv = pending_tools_queue.pop(0)
            is_err = obj.get("status") == "ERROR" or bool(obj.get("error"))
            if is_err:
                tool_calls_failed += 1
                failed_by_tool[tname] += 1
                if cat == "mcp" and mcp_srv:
                    failed_by_mcp_server[mcp_srv] += 1

    if not matched_workspace:
        return None

    total_io_tokens = inp_tok + out_tok
    if turns == 0 and tool_calls_total == 0 and total_io_tokens == 0:
        return None

    started_at = min(timestamps) if timestamps else None
    ended_at = max(timestamps) if timestamps else None
    duration_seconds: Optional[float] = None
    if started_at and ended_at:
        dt_s = _parse_iso_dt(started_at)
        dt_e = _parse_iso_dt(ended_at)
        if dt_s and dt_e and dt_e >= dt_s:
            duration_seconds = round((dt_e - dt_s).total_seconds(), 2)

    return {
        "schema_version": SCHEMA_VERSION,
        "hil_version": __version__,
        "usage_id": make_usage_id("antigravity", conversation_id),
        "session_id": conversation_id,
        "coding_agent": "antigravity",
        "project_id": project_id,
        "workspace_match_method": workspace_match_method,
        "git_branch": None,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration_seconds,
        "api_duration_seconds": None,
        "tool_duration_seconds": None,
        "turns": turns,
        "user_turns": user_turns,
        "models": {},
        "tokens": {
            "input": inp_tok,
            "output": out_tok,
            "cache_read": cache_read,
            "cache_creation": None,
            "thinking": None,
            "total": total_io_tokens,
            "source": "antigravity_transcript_jsonl",
        },
        "cost_usd": None,
        "cost_by_model": {},
        "tool_calls_total": tool_calls_total,
        "tool_calls_failed": tool_calls_failed,
        "api_errors_count": api_errors_count,
        "web_search_requests": by_category.get("web_search", 0),
        "web_fetch_requests": by_category.get("web_fetch", 0),
        "by_category": dict(sorted(by_category.items())),
        "by_tool": dict(sorted(by_tool.items(), key=lambda kv: (-kv[1], kv[0]))),
        "by_mcp_server": dict(sorted(by_mcp_server.items(), key=lambda kv: (-kv[1], kv[0]))),
        "by_mcp_tool": dict(sorted(by_mcp_tool.items(), key=lambda kv: (-kv[1], kv[0]))),
        "failed_by_tool": dict(sorted(failed_by_tool.items(), key=lambda kv: (-kv[1], kv[0]))),
        "failed_by_mcp_server": dict(sorted(failed_by_mcp_server.items(), key=lambda kv: (-kv[1], kv[0]))),
        "subagent_sessions_count": subagent_sessions_count,
        "skills_invoked": skills_invoked,
        "lines_added": None,
        "lines_removed": None,
        "source_kind": "live_session_log",
    }


def discover_antigravity_sessions(
    project_root: Optional[Path],
    *,
    project_id: str,
    antigravity_brain_dir: Optional[Path] = None,
    all_projects: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Discover and parse Antigravity conversation transcripts matching a repository (or all projects)."""
    brain_dir = _default_antigravity_brain_dir(antigravity_brain_dir)
    warnings: List[str] = []
    if not brain_dir.exists():
        return [], warnings

    try:
        conv_dirs = [p for p in brain_dir.iterdir() if p.is_dir()]
    except OSError as exc:
        warnings.append(f"Unable to access Antigravity brain directory ({brain_dir}): {exc}")
        return [], warnings

    sessions: List[Dict[str, Any]] = []
    for cdir in sorted(conv_dirs):
        tfile = cdir / ".system_generated" / "logs" / "transcript.jsonl"
        if not tfile.is_file():
            continue
        parsed = parse_antigravity_session_file(
            tfile,
            conversation_id=cdir.name,
            project_root=project_root,
            project_id=project_id if not all_projects else "all-projects",
            all_projects=all_projects,
        )
        if parsed is not None:
            sessions.append(parsed)

    return sessions, warnings


def _session_richness_key(session: Dict[str, Any]) -> Tuple[int, int, int, str]:
    toks = session.get("tokens") or {}
    return (
        int(session.get("tool_calls_total") or 0),
        int(session.get("turns") or 0),
        int(toks.get("total") or 0),
        str(session.get("ended_at") or session.get("started_at") or ""),
    )


def collect_project_usage_sessions(
    store: ProjectStore,
    *,
    since: Optional[str] = None,
    until: Optional[str] = None,
    days: Optional[int] = None,
    agents: Optional[Sequence[str]] = None,
    all_projects: bool = False,
    include_live: bool = True,
    include_snapshots: bool = True,
    claude_projects_dir: Optional[Path] = None,
    antigravity_brain_dir: Optional[Path] = None,
) -> Tuple[List[Dict[str, Any]], List[str], Dict[str, int]]:
    """Collect and deduplicate live + snapshot usage sessions for a project (read-only).

    Returns (sessions, warnings, source_counts).
    """
    norm_since, norm_until = _normalize_period(since, until, days)
    selected_agents = (
        {normalize_usage_agent(a) for a in agents}
        if agents
        else set(SUPPORTED_USAGE_AGENTS)
    )

    warnings: List[str] = []
    merged: Dict[Tuple[str, str], Dict[str, Any]] = {}
    live_count = 0
    snapshot_count = 0

    if include_snapshots and not all_projects:
        for snap in store.list_usage_snapshots():
            ag = str(snap.get("coding_agent", "")).strip()
            sid = str(snap.get("session_id", "")).strip()
            if ag not in selected_agents or not sid:
                continue
            snapshot_count += 1
            merged[(ag, sid)] = snap

    if include_live:
        project_id = store.get_project_id()
        if "claude-code" in selected_agents:
            cs, cw = discover_claude_sessions(
                None if all_projects else store.project_root,
                project_id=project_id,
                claude_projects_dir=claude_projects_dir,
                all_projects=all_projects,
            )
            warnings.extend(cw)
            for s in cs:
                live_count += 1
                key = (s["coding_agent"], s["session_id"])
                if key not in merged or _session_richness_key(s) >= _session_richness_key(merged[key]):
                    merged[key] = s

        if "antigravity" in selected_agents:
            ags, agw = discover_antigravity_sessions(
                None if all_projects else store.project_root,
                project_id=project_id,
                antigravity_brain_dir=antigravity_brain_dir,
                all_projects=all_projects,
            )
            warnings.extend(agw)
            for s in ags:
                live_count += 1
                key = (s["coding_agent"], s["session_id"])
                if key not in merged or _session_richness_key(s) >= _session_richness_key(merged[key]):
                    merged[key] = s

    filtered = [
        s for s in merged.values() if _session_in_period(s, norm_since, norm_until)
    ]
    filtered.sort(
        key=lambda s: (
            str(s.get("ended_at") or s.get("started_at") or ""),
            str(s.get("session_id", "")),
        )
    )
    return (
        filtered,
        warnings,
        {
            "live_discovered": live_count,
            "snapshots_loaded": snapshot_count,
            "merged_in_period": len(filtered),
        },
    )


def sync_usage_snapshots(
    store: ProjectStore,
    *,
    since: Optional[str] = None,
    until: Optional[str] = None,
    days: Optional[int] = None,
    agents: Optional[Sequence[str]] = None,
    claude_projects_dir: Optional[Path] = None,
    antigravity_brain_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Persist compact counter-only session snapshots for this repository into `.harness-loop/usage/`."""
    sessions, warnings, _ = collect_project_usage_sessions(
        store,
        since=since,
        until=until,
        days=days,
        agents=agents,
        all_projects=False,
        include_live=True,
        include_snapshots=False,
        claude_projects_dir=claude_projects_dir,
        antigravity_brain_dir=antigravity_brain_dir,
    )
    created = 0
    updated = 0
    unchanged = 0
    saved_ids: List[str] = []
    for s in sessions:
        saved, action = store.save_usage_snapshot(s, redact=True)
        saved_ids.append(saved["usage_id"])
        if action == "created":
            created += 1
        elif action == "updated":
            updated += 1
        else:
            unchanged += 1
    return {
        "synced_total": len(sessions),
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "usage_ids": saved_ids,
        "warnings": warnings,
    }


def aggregate_usage_sessions(sessions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute deterministic aggregate usage, tool, web search, and MCP telemetry."""
    total_sessions = len(sessions)
    turns_total = 0
    user_turns_total = 0
    input_tokens = 0
    output_tokens = 0
    cache_read_tokens = 0
    cache_creation_tokens = 0
    thinking_tokens = 0
    total_io_tokens = 0

    cost_usd_sum = 0.0
    sessions_with_cost = 0
    duration_sum = 0.0
    sessions_with_duration = 0

    tool_calls_total = 0
    tool_calls_failed = 0
    api_errors_total = 0
    web_search_total = 0
    web_fetch_total = 0
    subagent_sessions_total = 0

    by_agent: Dict[str, Dict[str, Any]] = {}
    models_counter: Counter = Counter()
    by_category: Counter = Counter()
    by_tool: Counter = Counter()
    by_mcp_server: Counter = Counter()
    by_mcp_tool: Counter = Counter()
    failed_by_tool: Counter = Counter()
    failed_by_mcp_server: Counter = Counter()
    skills_counter: Counter = Counter()
    daily_sessions: Counter = Counter()
    daily_tools: Counter = Counter()

    for s in sessions:
        ag = str(s.get("coding_agent", "unknown"))
        ag_bucket = by_agent.setdefault(
            ag,
            {
                "sessions": 0,
                "turns": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "total_tokens": 0,
                "cost_usd": 0.0,
                "sessions_with_cost": 0,
                "tool_calls": 0,
                "tool_calls_failed": 0,
                "web_search_requests": 0,
                "web_fetch_requests": 0,
                "mcp_calls": 0,
            },
        )
        ag_bucket["sessions"] += 1

        t_turns = _safe_int(s.get("turns"))
        u_turns = _safe_int(s.get("user_turns"))
        turns_total += t_turns
        user_turns_total += u_turns
        ag_bucket["turns"] += t_turns

        toks = s.get("tokens") or {}
        s_in = _safe_int(toks.get("input"))
        s_out = _safe_int(toks.get("output"))
        s_cr = _safe_int(toks.get("cache_read"))
        s_cc = _safe_int(toks.get("cache_creation"))
        s_th = _safe_int(toks.get("thinking"))
        s_tot = _safe_int(toks.get("total")) or (s_in + s_out)

        input_tokens += s_in
        output_tokens += s_out
        cache_read_tokens += s_cr
        cache_creation_tokens += s_cc
        thinking_tokens += s_th
        total_io_tokens += s_tot

        ag_bucket["input_tokens"] += s_in
        ag_bucket["output_tokens"] += s_out
        ag_bucket["cache_read_tokens"] += s_cr
        ag_bucket["total_tokens"] += s_tot

        c_usd = s.get("cost_usd")
        if isinstance(c_usd, (int, float)) and not isinstance(c_usd, bool):
            cost_usd_sum += float(c_usd)
            sessions_with_cost += 1
            ag_bucket["cost_usd"] += float(c_usd)
            ag_bucket["sessions_with_cost"] += 1

        dur = s.get("duration_seconds")
        if isinstance(dur, (int, float)) and not isinstance(dur, bool):
            duration_sum += float(dur)
            sessions_with_duration += 1

        tc_tot = _safe_int(s.get("tool_calls_total"))
        tc_fail = _safe_int(s.get("tool_calls_failed"))
        ws = _safe_int(s.get("web_search_requests"))
        wf = _safe_int(s.get("web_fetch_requests"))
        mcp_n = _safe_int((s.get("by_category") or {}).get("mcp"))

        tool_calls_total += tc_tot
        tool_calls_failed += tc_fail
        api_errors_total += _safe_int(s.get("api_errors_count"))
        web_search_total += ws
        web_fetch_total += wf
        subagent_sessions_total += _safe_int(s.get("subagent_sessions_count"))

        ag_bucket["tool_calls"] += tc_tot
        ag_bucket["tool_calls_failed"] += tc_fail
        ag_bucket["web_search_requests"] += ws
        ag_bucket["web_fetch_requests"] += wf
        ag_bucket["mcp_calls"] += mcp_n

        for k, v in (s.get("models") or {}).items():
            models_counter[str(k)] += _safe_int(v)
        for k, v in (s.get("by_category") or {}).items():
            by_category[str(k)] += _safe_int(v)
        for k, v in (s.get("by_tool") or {}).items():
            by_tool[str(k)] += _safe_int(v)
        for k, v in (s.get("by_mcp_server") or {}).items():
            by_mcp_server[str(k)] += _safe_int(v)
        for k, v in (s.get("by_mcp_tool") or {}).items():
            by_mcp_tool[str(k)] += _safe_int(v)
        for k, v in (s.get("failed_by_tool") or {}).items():
            failed_by_tool[str(k)] += _safe_int(v)
        for k, v in (s.get("failed_by_mcp_server") or {}).items():
            failed_by_mcp_server[str(k)] += _safe_int(v)
        for sk in s.get("skills_invoked") or []:
            if sk:
                skills_counter[str(sk)] += 1

        day = str(s.get("ended_at") or s.get("started_at") or "")[:10]
        if len(day) == 10:
            daily_sessions[day] += 1
            daily_tools[day] += tc_tot

    for ag_bucket in by_agent.values():
        if ag_bucket["sessions_with_cost"] > 0:
            ag_bucket["cost_usd"] = round(ag_bucket["cost_usd"], 4)
        else:
            ag_bucket["cost_usd"] = None

    mcp_calls_total = by_category.get("mcp", 0)
    cache_denom = input_tokens + cache_read_tokens
    cache_hit_rate = round(cache_read_tokens / float(cache_denom), 3) if cache_denom > 0 else None
    tool_failure_rate = (
        round(tool_calls_failed / float(tool_calls_total), 3) if tool_calls_total > 0 else None
    )

    def _avg(val: float) -> Optional[float]:
        return round(val / float(total_sessions), 2) if total_sessions > 0 else None

    return {
        "sessions_count": total_sessions,
        "turns_total": turns_total,
        "user_turns_total": user_turns_total,
        "tokens": {
            "input": input_tokens,
            "output": output_tokens,
            "cache_read": cache_read_tokens,
            "cache_creation": cache_creation_tokens,
            "thinking": thinking_tokens,
            "total": total_io_tokens,
            "cache_hit_rate": cache_hit_rate,
        },
        "cost_usd_known_total": round(cost_usd_sum, 4) if sessions_with_cost > 0 else None,
        "sessions_with_cost": sessions_with_cost,
        "duration_seconds_known_total": round(duration_sum, 1) if sessions_with_duration > 0 else None,
        "sessions_with_duration": sessions_with_duration,
        "tool_calls_total": tool_calls_total,
        "tool_calls_failed": tool_calls_failed,
        "tool_failure_rate": tool_failure_rate,
        "api_errors_total": api_errors_total,
        "web_search_requests": web_search_total,
        "web_fetch_requests": web_fetch_total,
        "mcp_calls_total": mcp_calls_total,
        "subagent_sessions_total": subagent_sessions_total,
        "averages_per_session": {
            "turns": _avg(turns_total),
            "tokens_io": _avg(total_io_tokens),
            "cache_read_tokens": _avg(cache_read_tokens),
            "tool_calls": _avg(tool_calls_total),
            "web_search_requests": _avg(web_search_total),
            "web_fetch_requests": _avg(web_fetch_total),
            "mcp_calls": _avg(mcp_calls_total),
            "cost_usd": (
                round(cost_usd_sum / float(sessions_with_cost), 4)
                if sessions_with_cost > 0
                else None
            ),
        },
        "by_agent": dict(sorted(by_agent.items())),
        "models": dict(sorted(models_counter.items(), key=lambda kv: (-kv[1], kv[0]))),
        "by_category": dict(sorted(by_category.items())),
        "top_tools": [
            {"tool": k, "calls": v, "failed": failed_by_tool.get(k, 0)}
            for k, v in by_tool.most_common(15)
        ],
        "by_mcp_server": [
            {
                "server": srv,
                "calls": cnt,
                "failed": failed_by_mcp_server.get(srv, 0),
                "failure_rate": round(failed_by_mcp_server.get(srv, 0) / float(cnt), 3) if cnt > 0 else None,
            }
            for srv, cnt in by_mcp_server.most_common()
        ],
        "top_mcp_tools": [
            {"mcp_tool": k, "calls": v} for k, v in by_mcp_tool.most_common(15)
        ],
        "skills_invoked": dict(sorted(skills_counter.items(), key=lambda kv: (-kv[1], kv[0]))),
        "daily_activity": {
            day: {"sessions": daily_sessions[day], "tool_calls": daily_tools[day]}
            for day in sorted(daily_sessions.keys())
        },
    }


def detect_usage_signals(summary: Dict[str, Any], sessions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Produce deterministic, factual audit signals from usage telemetry (never claiming root cause)."""
    signals: List[Dict[str, Any]] = []
    if summary.get("sessions_count", 0) == 0:
        return signals

    ws_total = int(summary.get("web_search_requests", 0))
    high_ws_sessions = [
        s["session_id"] for s in sessions if _safe_int(s.get("web_search_requests")) >= 5
    ]
    if ws_total >= 10 or high_ws_sessions:
        signals.append(
            {
                "signal_type": "frequent_web_search",
                "severity": "medium",
                "observation": (
                    f"{ws_total} web search request(s) across {summary['sessions_count']} session(s)"
                    + (
                        f" ({len(high_ws_sessions)} session(s) had >=5 searches)"
                        if high_ws_sessions
                        else ""
                    )
                    + "."
                ),
                "suggested_check": (
                    "Inspect whether agents are repeatedly searching for repo conventions, internal APIs, "
                    "or library docs that belong in concise project knowledge (`missing_project_knowledge`)."
                ),
            }
        )

    for srv in summary.get("by_mcp_server", []):
        calls = int(srv.get("calls", 0))
        failed = int(srv.get("failed", 0))
        rate = srv.get("failure_rate")
        if failed >= 2 and rate is not None and rate >= 0.25:
            signals.append(
                {
                    "signal_type": "mcp_server_high_failure_rate",
                    "severity": "high" if rate >= 0.5 else "medium",
                    "observation": (
                        f"MCP server '{srv['server']}' failed {failed}/{calls} call(s) ({rate * 100:.1f}%)."
                    ),
                    "suggested_check": (
                        "Verify MCP server health, schema/auth contract, and error messages "
                        "(`tool_or_env_contract_gap`)."
                    ),
                }
            )

    tc_total = int(summary.get("tool_calls_total", 0))
    tc_failed = int(summary.get("tool_calls_failed", 0))
    tc_rate = summary.get("tool_failure_rate")
    if tc_failed >= 5 and tc_rate is not None and tc_rate >= 0.15:
        signals.append(
            {
                "signal_type": "elevated_tool_failure_rate",
                "severity": "medium",
                "observation": (
                    f"{tc_failed}/{tc_total} tool call(s) failed ({tc_rate * 100:.1f}%)."
                ),
                "suggested_check": (
                    "Review top failing tools for unclear CLI/env contracts, retry loops, or poor error feedback "
                    "(`poor_error_feedback` / `unbounded_retry_loop`)."
                ),
            }
        )

    heavy_sessions = [
        s["session_id"]
        for s in sessions
        if _safe_int(s.get("tool_calls_total")) >= 60 or _safe_int(s.get("turns")) >= 30
    ]
    if heavy_sessions:
        signals.append(
            {
                "signal_type": "high_tool_or_turn_volume_sessions",
                "severity": "low",
                "observation": (
                    f"{len(heavy_sessions)} session(s) exceeded 60 tool calls or 30 turns "
                    "(high usage is NOT automatically a failure — check task complexity and output value)."
                ),
                "suggested_check": (
                    "Check whether long sessions involved complex high-value work or avoidable rework/context churn "
                    "(`redundant_context_or_research` / `compaction_or_context_rot`)."
                ),
            }
        )

    toks = summary.get("tokens") or {}
    cache_rate = toks.get("cache_hit_rate")
    cache_base = int(toks.get("input", 0)) + int(toks.get("cache_read", 0))
    if (
        summary.get("sessions_count", 0) >= 3
        and cache_base >= 50000
        and cache_rate is not None
        and cache_rate < 0.25
    ):
        signals.append(
            {
                "signal_type": "low_prompt_cache_reuse",
                "severity": "low",
                "observation": (
                    f"Prompt cache hit rate was {cache_rate * 100:.1f}% across {summary['sessions_count']} session(s)."
                ),
                "suggested_check": (
                    "Check whether dynamic instructions or frequent session restarts are busting prompt caches."
                ),
            }
        )

    return signals


def compare_usage_before_after(
    sessions: List[Dict[str, Any]],
    cutoff_iso: str,
) -> Dict[str, Any]:
    """Compare measured session usage before (<= cutoff) vs after (> cutoff) an improvement."""
    before = [
        s
        for s in sessions
        if str(s.get("ended_at") or s.get("started_at") or "")
        and str(s.get("ended_at") or s.get("started_at") or "") <= cutoff_iso
    ]
    after = [
        s
        for s in sessions
        if str(s.get("ended_at") or s.get("started_at") or "") > cutoff_iso
    ]
    agg_before = aggregate_usage_sessions(before)
    agg_after = aggregate_usage_sessions(after)

    def _compact(agg: Dict[str, Any]) -> Dict[str, Any]:
        avg = agg["averages_per_session"]
        return {
            "sessions": agg["sessions_count"],
            "avg_tokens_io_per_session": avg["tokens_io"],
            "avg_tool_calls_per_session": avg["tool_calls"],
            "avg_web_search_per_session": avg["web_search_requests"],
            "avg_mcp_calls_per_session": avg["mcp_calls"],
            "avg_cost_usd_per_session": avg["cost_usd"],
            "tool_failure_rate": agg["tool_failure_rate"],
        }

    return {
        "cutoff": cutoff_iso,
        "before": _compact(agg_before),
        "after": _compact(agg_after),
        "note": "Observed before/after session averages reflect correlation across changing tasks, not sole causal attribution.",
    }


def select_session_for_attachment(
    sessions: List[Dict[str, Any]],
    *,
    session_id: Optional[str] = None,
    agent: Optional[str] = None,
) -> Dict[str, Any]:
    """Select either an explicit session_id or the latest matching session."""
    candidates = list(sessions)
    if agent:
        norm = normalize_usage_agent(agent)
        candidates = [s for s in candidates if s.get("coding_agent") == norm]
    if session_id:
        sid = session_id.strip()
        for s in candidates:
            if s.get("session_id") == sid or s.get("usage_id") == sid:
                return s
        raise ValidationError(
            f"Session '{sid}' not found in local provider logs or `.harness-loop/usage/` snapshots for this project."
        )
    if not candidates:
        raise ValidationError(
            "No matching Claude Code or Antigravity sessions found for this project. "
            "Run `hil usage` to inspect discovered logs or omit `--from-latest-session`."
        )
    return candidates[-1]


def build_resource_evidence_from_session(
    session: Dict[str, Any],
    *,
    model: str = "",
    reasoning_effort: str = "",
    task_type: str = "",
    task_complexity: str = "unknown",
    task_outcome: str = "unknown",
    estimated_total_tokens: Optional[int] = None,
    estimated_basis: str = "",
    observed_quota_consumption: str = "",
    activated_skills: Optional[List[str]] = None,
    rework_and_interventions: str = "",
    suspected_overhead_sources: Optional[List[str]] = None,
    value_vs_cost_assessment: str = "",
    measured_input_tokens: Optional[int] = None,
    measured_output_tokens: Optional[int] = None,
    measured_total_tokens: Optional[int] = None,
    measured_source: str = "",
    duration_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Convert a parsed session summary into a validated `resource_evidence` block with optional overrides."""
    toks = session.get("tokens") or {}
    models_map = session.get("models") or {}
    dominant_model = ""
    if models_map:
        dominant_model = max(models_map.items(), key=lambda kv: (kv[1], kv[0]))[0]

    skills = list(session.get("skills_invoked") or [])
    for sk in activated_skills or []:
        if sk and sk not in skills:
            skills.append(sk)

    tool_usage = {
        "tool_calls_total": _safe_int(session.get("tool_calls_total")),
        "tool_calls_failed": _safe_int(session.get("tool_calls_failed")),
        "web_search_requests": _safe_int(session.get("web_search_requests")),
        "web_fetch_requests": _safe_int(session.get("web_fetch_requests")),
        "mcp_calls_total": _safe_int((session.get("by_category") or {}).get("mcp")),
        "subagent_calls_total": _safe_int((session.get("by_category") or {}).get("subagent")),
        "by_category": dict(session.get("by_category") or {}),
        "by_tool": dict(session.get("by_tool") or {}),
        "by_mcp_server": dict(session.get("by_mcp_server") or {}),
        "by_mcp_tool": dict(session.get("by_mcp_tool") or {}),
    }

    return build_resource_evidence(
        model=model or dominant_model,
        reasoning_effort=reasoning_effort,
        task_type=task_type,
        task_complexity=task_complexity,
        task_outcome=task_outcome,
        measured_input_tokens=measured_input_tokens if measured_input_tokens is not None else toks.get("input"),
        measured_output_tokens=measured_output_tokens if measured_output_tokens is not None else toks.get("output"),
        measured_total_tokens=measured_total_tokens if measured_total_tokens is not None else toks.get("total"),
        measured_cache_read_tokens=toks.get("cache_read"),
        measured_cache_creation_tokens=toks.get("cache_creation"),
        measured_cost_usd=session.get("cost_usd"),
        measured_source=measured_source or str(toks.get("source") or f"{session.get('coding_agent', 'provider')}_session_log"),
        estimated_total_tokens=estimated_total_tokens,
        estimated_basis=estimated_basis,
        observed_quota_consumption=observed_quota_consumption,
        execution_duration_seconds=duration_seconds if duration_seconds is not None else session.get("duration_seconds"),
        activated_skills=skills,
        rework_and_interventions=rework_and_interventions,
        suspected_overhead_sources=suspected_overhead_sources,
        value_vs_cost_assessment=value_vs_cost_assessment,
        session_id=str(session.get("session_id", "")),
        tool_usage=tool_usage,
    )


def build_usage_report(
    store: ProjectStore,
    *,
    since: Optional[str] = None,
    until: Optional[str] = None,
    days: Optional[int] = None,
    agents: Optional[Sequence[str]] = None,
    all_projects: bool = False,
    include_live: bool = True,
    include_snapshots: bool = True,
    sync: bool = False,
    claude_projects_dir: Optional[Path] = None,
    antigravity_brain_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Build a complete AI usage, tool call, web search, and MCP telemetry report."""
    norm_since, norm_until = _normalize_period(since, until, days)

    sync_result: Optional[Dict[str, Any]] = None
    if sync:
        if all_projects:
            raise ValidationError("Cannot combine `--sync` with `--all-projects`; snapshots are strictly project-scoped.")
        sync_result = sync_usage_snapshots(
            store,
            since=norm_since,
            until=norm_until,
            agents=agents,
            claude_projects_dir=claude_projects_dir,
            antigravity_brain_dir=antigravity_brain_dir,
        )

    sessions, warnings, source_counts = collect_project_usage_sessions(
        store,
        since=norm_since,
        until=norm_until,
        agents=agents,
        all_projects=all_projects,
        include_live=include_live,
        include_snapshots=include_snapshots,
        claude_projects_dir=claude_projects_dir,
        antigravity_brain_dir=antigravity_brain_dir,
    )
    summary = aggregate_usage_sessions(sessions)
    signals = detect_usage_signals(summary, sessions)

    recent_sessions = [
        {
            "usage_id": s["usage_id"],
            "session_id": s["session_id"],
            "coding_agent": s["coding_agent"],
            "project_id": s.get("project_id"),
            "started_at": s.get("started_at"),
            "ended_at": s.get("ended_at"),
            "duration_seconds": s.get("duration_seconds"),
            "turns": s.get("turns", 0),
            "tokens_io": (s.get("tokens") or {}).get("total", 0),
            "cache_read_tokens": (s.get("tokens") or {}).get("cache_read", 0),
            "cost_usd": s.get("cost_usd"),
            "tool_calls_total": s.get("tool_calls_total", 0),
            "tool_calls_failed": s.get("tool_calls_failed", 0),
            "web_search_requests": s.get("web_search_requests", 0),
            "web_fetch_requests": s.get("web_fetch_requests", 0),
            "mcp_calls": (s.get("by_category") or {}).get("mcp", 0),
            "source_kind": s.get("source_kind"),
        }
        for s in reversed(sessions[-10:])
    ]

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_now_iso(),
        "scope": "all_projects" if all_projects else "single_project",
        "project_id": "all-projects" if all_projects else store.get_project_id(),
        "project_root": None if all_projects else str(store.project_root),
        "measurement_period": {"since": norm_since, "until": norm_until},
        "sources": source_counts,
        "sync_result": sync_result,
        "summary": summary,
        "signals": signals,
        "recent_sessions": recent_sessions,
        "warnings": warnings,
    }


def _fmt_int(val: Optional[int]) -> str:
    if val is None:
        return "n/a"
    return f"{int(val):,}"


def format_usage_markdown(report: Dict[str, Any]) -> str:
    """Format a usage telemetry report as clean, readable GitHub-flavored Markdown."""
    s = report["summary"]
    toks = s["tokens"]
    avg = s["averages_per_session"]
    period = report.get("measurement_period") or {}
    period_str = (
        f"{period.get('since') or 'start'} .. {period.get('until') or 'now'}"
        if (period.get("since") or period.get("until"))
        else "all-time"
    )
    src = report.get("sources") or {}

    lines: List[str] = [
        f"# AI Usage & Tool Telemetry: `{report['project_id']}`",
        "",
        f"- **Scope:** `{report['scope']}` | **Period:** `{period_str}` | **Sessions:** {s['sessions_count']} "
        f"(live={src.get('live_discovered', 0)}, snapshots={src.get('snapshots_loaded', 0)})",
    ]
    if report.get("sync_result"):
        sr = report["sync_result"]
        lines.append(
            f"- **Snapshot sync (`.harness-loop/usage/`):** synced={sr['synced_total']} "
            f"(created={sr['created']}, updated={sr['updated']}, unchanged={sr['unchanged']})"
        )

    if s["sessions_count"] == 0:
        lines.extend(
            [
                "",
                "No Claude Code or Antigravity session logs found for this scope/period.",
                "- Tip: pass `--all-projects` to inspect all repositories on this machine, or `--sync` once sessions exist.",
            ]
        )
        if report.get("warnings"):
            lines.append("")
            for w in report["warnings"]:
                lines.append(f"- **Warning:** {w}")
        return "\n".join(lines) + "\n"

    cost_txt = (
        f"${s['cost_usd_known_total']:.4f} (known on {s['sessions_with_cost']}/{s['sessions_count']} session(s))"
        if s.get("cost_usd_known_total") is not None
        else "n/a (not reported by provider)"
    )
    cache_txt = (
        f"{toks['cache_hit_rate'] * 100:.1f}%"
        if toks.get("cache_hit_rate") is not None
        else "n/a"
    )
    fail_txt = (
        f"{s['tool_calls_failed']}/{s['tool_calls_total']} ({s['tool_failure_rate'] * 100:.1f}%)"
        if s.get("tool_failure_rate") is not None
        else f"{s['tool_calls_failed']}/0"
    )

    lines.extend(
        [
            "",
            "## 1. Totals & Averages",
            f"- **Turns:** {s['turns_total']} assistant turns / {s['user_turns_total']} user turns (avg {avg['turns']}/session)",
            f"- **Tokens (measured):** input={_fmt_int(toks['input'])}, output={_fmt_int(toks['output'])}, "
            f"total_io={_fmt_int(toks['total'])} | cache_read={_fmt_int(toks['cache_read'])} (cache hit={cache_txt}), "
            f"cache_creation={_fmt_int(toks['cache_creation'])}",
            f"- **Cost (USD):** {cost_txt}",
            f"- **Tool calls:** total={_fmt_int(s['tool_calls_total'])} (avg {avg['tool_calls']}/session) | "
            f"failed={fail_txt} | API errors={s['api_errors_total']}",
            f"- **Web & External:** web_search={s['web_search_requests']} (avg {avg['web_search_requests']}/session), "
            f"web_fetch={s['web_fetch_requests']}, **MCP calls={s['mcp_calls_total']}** (avg {avg['mcp_calls']}/session), "
            f"subagent sessions={s['subagent_sessions_total']}",
        ]
    )

    if s.get("by_agent"):
        lines.extend(["", "## 2. Breakdown by Coding Agent"])
        for ag, data in s["by_agent"].items():
            c_part = f", cost=${data['cost_usd']:.4f}" if data.get("cost_usd") is not None else ""
            lines.append(
                f"- `{ag}`: sessions={data['sessions']}, turns={data['turns']}, "
                f"tokens_io={_fmt_int(data['total_tokens'])}, cache_read={_fmt_int(data['cache_read_tokens'])}, "
                f"tools={data['tool_calls']} (fail={data['tool_calls_failed']}), "
                f"web_search={data['web_search_requests']}, mcp={data['mcp_calls']}{c_part}"
            )

    if s.get("by_category"):
        cat_str = ", ".join(f"`{k}`={v}" for k, v in s["by_category"].items())
        lines.extend(["", "## 3. Tool, Web Search & MCP Breakdown", f"- **By category:** {cat_str}"])

    if s.get("top_tools"):
        top_str = ", ".join(
            f"`{t['tool']}`={t['calls']}" + (f" (fail={t['failed']})" if t["failed"] else "")
            for t in s["top_tools"][:10]
        )
        lines.append(f"- **Top tools:** {top_str}")

    if s.get("by_mcp_server"):
        lines.append("- **MCP servers:**")
        for srv in s["by_mcp_server"]:
            f_txt = (
                f", failed={srv['failed']} ({srv['failure_rate'] * 100:.1f}%)"
                if srv.get("failed")
                else ""
            )
            lines.append(f"  - `{srv['server']}`: {srv['calls']} call(s){f_txt}")
        if s.get("top_mcp_tools"):
            mcp_t = ", ".join(f"`{x['mcp_tool']}`={x['calls']}" for x in s["top_mcp_tools"][:8])
            lines.append(f"- **Top MCP tools:** {mcp_t}")
    else:
        lines.append("- **MCP servers:** none recorded in this period.")

    if s.get("skills_invoked"):
        sk_str = ", ".join(f"`{k}` ({v})" for k, v in list(s["skills_invoked"].items())[:10])
        lines.append(f"- **Skills invoked:** {sk_str}")

    if report.get("signals"):
        lines.extend(["", "## 4. Deterministic Usage Signals (Review Before Acting)"])
        for sig in report["signals"]:
            lines.append(
                f"- **[{sig['severity']}] `{sig['signal_type']}`:** {sig['observation']} — {sig['suggested_check']}"
            )

    if report.get("recent_sessions"):
        lines.extend(["", "## 5. Recent Sessions"])
        for rs in report["recent_sessions"][:5]:
            ts = str(rs.get("ended_at") or rs.get("started_at") or "unknown")[:19]
            cost_s = f" | ${rs['cost_usd']:.4f}" if rs.get("cost_usd") is not None else ""
            lines.append(
                f"- `{rs['usage_id']}` [{rs['coding_agent']}] {ts} | turns={rs['turns']} | "
                f"tokens={_fmt_int(rs['tokens_io'])} | tools={rs['tool_calls_total']} "
                f"(web={rs['web_search_requests']}, mcp={rs['mcp_calls']}){cost_s}"
            )

    if report.get("warnings"):
        lines.extend(["", "## Warnings"])
        for w in report["warnings"]:
            lines.append(f"- {w}")

    return "\n".join(lines) + "\n"

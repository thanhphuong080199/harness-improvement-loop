"""Deterministic secret and sensitive-data detection and redaction."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

SECRET_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("anthropic_or_openai_key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    (
        "url_credentials",
        re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@"),
    ),
    (
        "secret_assignment",
        re.compile(
            r"(?i)\b(password|passwd|secret|api_key|apikey|access_token|auth_token|client_secret)"
            r"(\s*[:=]\s*['\"]?)([^\s'\",;]{6,})(['\"]?)"
        ),
    ),
]


def scan_text(text: str) -> List[str]:
    """Return distinct secret pattern names detected in text."""
    found: List[str] = []
    for name, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            if name not in found:
                found.append(name)
    return found


def redact_text(text: str) -> Tuple[str, List[str]]:
    """Replace detected secrets with typed redaction placeholders."""
    redacted = text
    applied: List[str] = []

    for name, pattern in SECRET_PATTERNS:
        if not pattern.search(redacted):
            continue
        if name == "url_credentials":
            redacted = pattern.sub(r"\1[REDACTED:url_credentials]@", redacted)
        elif name == "secret_assignment":
            redacted = pattern.sub(r"\1\2[REDACTED:secret_assignment]\4", redacted)
        else:
            redacted = pattern.sub(f"[REDACTED:{name}]", redacted)
        if name not in applied:
            applied.append(name)

    return redacted, applied


def scan_object(obj: Any, path: str = "") -> List[Dict[str, str]]:
    """Recursively scan nested dict/list/str data for secrets without returning values."""
    findings: List[Dict[str, str]] = []
    if isinstance(obj, str):
        for kind in scan_text(obj):
            findings.append({"field": path or "<root>", "type": kind})
    elif isinstance(obj, dict):
        for k, v in obj.items():
            sub_path = f"{path}.{k}" if path else str(k)
            findings.extend(scan_object(v, sub_path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            sub_path = f"{path}[{idx}]"
            findings.extend(scan_object(item, sub_path))
    return findings


def redact_object(obj: Any, path: str = "") -> Tuple[Any, List[str]]:
    """Recursively redact secrets in nested dict/list/str structures."""
    notes: List[str] = []

    def _walk(val: Any, cur_path: str) -> Any:
        if isinstance(val, str):
            cleaned, kinds = redact_text(val)
            for k in kinds:
                note = f"{cur_path}:{k}" if cur_path else k
                if note not in notes:
                    notes.append(note)
            return cleaned
        if isinstance(val, dict):
            return {k: _walk(v, f"{cur_path}.{k}" if cur_path else str(k)) for k, v in val.items()}
        if isinstance(val, list):
            return [_walk(item, f"{cur_path}[{i}]") for i, item in enumerate(val)]
        return val

    return _walk(obj, path), notes

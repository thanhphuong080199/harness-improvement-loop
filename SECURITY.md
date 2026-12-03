# Security Policy

## Supported Versions

Security fixes are provided for the latest minor release series on `main`:

| Version | Supported |
| :--- | :---: |
| `0.4.x` | :white_check_mark: |
| `< 0.4.0` | :x: |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues,
pull requests, or discussions.

Instead, report vulnerabilities privately via GitHub's built-in Private
Vulnerability Reporting:

- **Report privately:** [Open a GitHub Security Advisory](https://github.com/thanhphuong080199/harness-improvement-loop/security/advisories/new)

When reporting, please include as much of the following as possible:

- A clear description of the vulnerability and its potential impact.
- Affected files, CLI commands (`bin/hil`), hooks, or skills.
- Step-by-step reproduction instructions or a minimal proof of concept.
- Environment details (OS, Python version, and agent CLI if relevant).

### Response Timeline

- **Acknowledgment:** Within 3–5 business days.
- **Triage & Assessment:** Within 10 business days, including severity and expected fix plan.
- **Coordinated Disclosure:** Please allow time for a fix to be verified and released before public disclosure.

## Security Scope

Issues of particular interest for `harness-improvement-loop` include:

- **Secret & PII leakage:** Bypassing secret detection or sanitization in `src/harness_loop/redact.py`, `hil capture`, `hil export-lesson`, `hil impact --sanitize`, or `hil case-study --sanitize`.
- **Storage & boundary escapes:** Path traversal, unsafe symlink handling, unexpected writes outside `<project_root>/.harness-loop/`, bypass of plugin-cache write guards, or failure to keep `.harness-loop/` excluded from Git.
- **Command / hook execution safety:** Arbitrary command execution or argument injection via `bin/hil`, `hooks/`, or adapter installation/rollback scripts.
- **Guardrail bypasses:** Circumventing deterministic human-approval gates or modifying global agent configuration files without explicit approval.

### Out of Scope

- Vulnerabilities in third-party AI coding-agent CLIs themselves (report those directly to their respective vendors).
- Prompt-level behavior when no deterministic guardrail in `hil` is bypassed (feel free to open a regular issue for prompt/skill improvements).

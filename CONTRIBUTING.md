# Contributing to Harness Improvement Loop

Thank you for your interest in contributing to **Harness Improvement Loop (`hil`)**!
This project aims to keep AI coding-agent harnesses disciplined, evidence-driven,
lightweight, and portable across Claude Code, OpenAI Codex, and Gemini CLI.

By participating in this project, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).

## Core Design Principles

Before making a change, please keep these repository invariants in mind:

1. **Zero external runtime dependencies:** `bin/hil` and `src/harness_loop/` must stay pure Python `3.9+` standard library.
2. **Minimal startup context overhead:** Only `skills/observe` is auto-eligible. `audit`, `improve`, and `inventory` must remain manual-only (`disable-model-invocation: true`), and `.harness-loop/` data must never be auto-injected into normal coding sessions.
3. **Smallest-intervention & deterministic guardrails:** Prefer enforcing invariants in code (`src/harness_loop/`) over adding brittle prose instructions.
4. **Private & lazy project storage:** Do not create `.harness-loop/` unnecessarily on read-only commands, and never write runtime data inside plugin caches.
5. **Cross-agent portability:** Keep canonical skills and CLI behavior working cleanly across Claude Code, Codex, and Gemini CLI unless a feature is explicitly scoped to a single provider and documented as such.

## Development Setup

No package manager or virtual environment is required — only Python `3.9+` and `git`:

```bash
git clone https://github.com/thanhphuong080199/harness-improvement-loop.git
cd harness-improvement-loop
python3 --version
```

## Running Verification

Run the full unit test suite before opening a pull request:

```bash
python3 -m unittest discover -s tests -v
```

*(On macOS, `/usr/bin/python3 -m unittest discover -s tests -v` verifies compatibility with the baseline Python 3.9 runtime.)*

Check context overhead and repo health:

```bash
./bin/hil measure --target .
./bin/hil doctor --target .
```

If you have the Claude Code CLI installed and modified plugin manifests, hooks, or skills, also validate the plugin bundle:

```bash
claude plugin validate .
```

## How to Contribute

### Reporting Bugs

Use the [Bug Report](.github/ISSUE_TEMPLATE/bug_report.yml) template and include reproduction steps, expected vs. actual behavior, Python/OS versions, and relevant CLI output.

For security vulnerabilities, **do not** open a public issue — follow [SECURITY.md](SECURITY.md) instead.

### Proposing Features or Taxonomy Changes

Use the [Feature Request](.github/ISSUE_TEMPLATE/feature_request.yml) template. Good proposals explain:

- The real recurring coding-agent failure or workflow gap being solved.
- Why a simpler or smaller intervention is insufficient.
- Expected impact on startup context overhead, storage privacy, and multi-agent compatibility.

### Submitting Pull Requests

1. Fork the repository and create a branch from `main` (e.g., `fix/redaction-edge-case` or `feat/new-metric`).
2. Keep each PR focused on a single logical change.
3. Add or update unit tests under `tests/` covering both happy paths and failure/guardrail cases.
4. Update `README.md` or relevant guides in `docs/` when changing CLI options, schemas, guardrails, or plugin packaging.
5. Verify that no personal machine paths, secrets, or `.harness-loop/` artifacts are committed.
6. Follow Conventional Commits for commit messages and PR titles where practical (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`).
7. Fill out the [Pull Request Template](.github/PULL_REQUEST_TEMPLATE.md).

## License

By contributing to this repository, you agree that your contributions will be licensed under the [MIT License](LICENSE).

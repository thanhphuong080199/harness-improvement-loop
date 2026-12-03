<!-- HIL:BEGIN -->
## Harness Improvement Loop (On-Demand)
- Primary development comes first. Only on meaningful coding-agent workflow failures, human corrections, or verification gaps (never TDD red tests, product AI agent runtime/design, urgent incidents, or read-only reviews), capture via `./bin/hil capture` (skills: `/harness-improvement-loop:observe` (capture), `/harness-improvement-loop:audit` (audit), `/harness-improvement-loop:improve`).
- Never auto-run audits or inject `.harness-loop/` history upfront; run `./bin/hil audit` only when explicitly requested.
- Never modify global instructions, skills, or workflows without explicit user approval.
<!-- HIL:END -->

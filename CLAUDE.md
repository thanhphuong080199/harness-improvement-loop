<!-- HIL:BEGIN -->
## Harness Improvement Loop (On-Demand)
- Primary development comes first. Only on meaningful failures, human corrections, or verification gaps (never ordinary TDD red tests), capture an incident via `./bin/hil capture` (skills: `/harness-improvement-loop:observe` (capture), `/harness-improvement-loop:audit` (audit), `/harness-improvement-loop:improve`).
- Never auto-run audits on incidents and never inject `.harness-loop/` history upfront; run `./bin/hil audit` only when explicitly requested.
- Never modify global instructions, skills, or workflows without explicit user approval.
<!-- HIL:END -->

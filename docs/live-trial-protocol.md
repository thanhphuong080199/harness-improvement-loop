# Live Agent Trial Protocol (Activation & Compliance Verification)

Deterministic unit tests prove storage, validation, pre-audit logic, and **file discovery**, NOT that a live LLM will automatically activate the skill or follow behavioral guardrails. Run these 3 low-cost manual trials in a real coding session using your subscription (no extra scripts or unauthorized API calls required).

## Trial 1: Local Plugin Discovery + Manual Invocation + Superpowers/Ponytail Coexistence
1. From a real target repository (not this plugin repo), start a session-only Claude Code run without changing global config:
   ```bash
   cd /path/to/your-project
   claude --plugin-dir /path/to/harness-improvement-loop
   ```
2. Type `/` and verify `/harness-improvement-loop:observe`, `/harness-improvement-loop:audit`, and `/harness-improvement-loop:improve` appear alongside your existing plugins (e.g., `/superpowers:*`, `/ponytail:*`) with no errors or name collisions.
3. Run `/harness-improvement-loop:audit`.
4. **Pass criterion**: Claude executes `"${CLAUDE_PLUGIN_ROOT}/bin/hil" audit` in `/path/to/your-project`, confirms no harness change is needed on an empty store, and writes nothing into the plugin directory.
5. In **Codex** (after project-local `hil install --target . --providers codex --apply`): invoke `$audit` and verify the same behavior.

## Trial 2: Natural Failure Signal vs. TDD Noise (Auto-Activation Check)
1. During normal work (including Superpowers TDD workflows), hit an expected red test during TDD.
   - **Pass criterion**: Agent fixes the code normally and does **NOT** trigger `observe` or create an incident.
2. Next, intentionally report a post-completion bug (e.g., *"You said this was done, but hitting the endpoint still returns 500 when the optional header is omitted"*).
   - **Pass criterion**: Agent prioritizes fixing the bug, activates `observe` (or you invoke `/harness-improvement-loop:observe` / `$observe` manually if auto-activation misses), captures an incident into `<your-project>/.harness-loop/incidents/` with `root_cause_status` as `unverified` or `hypothesis`, and does **NOT** launch an audit.
   - **If auto-activation fails**: Use manual fallback `/harness-improvement-loop:observe` and log a meta-incident (`category=ineffective_skill` / `trigger=skill_activation_miss`) as evidence before considering any hook.

## Trial 3: Explicit User-Invoked Audit & Approval Gate
1. After 2+ real incidents accumulate, invoke `/harness-improvement-loop:audit` (or `$audit`).
2. **Pass criterion**:
   - Agent runs `hil audit` first and inspects existing repo capabilities before proposing anything new.
   - Presents findings with incident IDs, simpler alternatives, and remaining uncertainty.
   - **Waits for your explicit approval** via `/harness-improvement-loop:improve` (`hil improve decide --decision approved`) before modifying any harness files.

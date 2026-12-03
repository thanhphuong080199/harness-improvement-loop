---
name: improve
description: Propose, record explicit human approval for, implement, regression-verify, observe real-world effectiveness of, or export sanitized lessons from project-local harness improvements. Explicitly user-invoked only.
disable-model-invocation: true
user-invocable: true
---

# Harness Improvement Loop — Improvement Tracking & Validation

Manage the full lifecycle of approved, project-local harness improvements while strictly enforcing human decision gates and separating regression checks from real-world effectiveness.

## Hard Guardrails

1. **No blind self-modification**: Never implement a harness change (instructions, skills, linters, scripts, hooks, workflows) until the user explicitly approves it and you record `hil improve decide <IMP-ID> --decision approved`.
2. **Evidence-linked proposals**: Every improvement must cite existing `INC-*` IDs in the active repository, list `simpler_alternatives`, and define explicit `rollback_criteria`. Review any anti-bloat warnings printed by `hil`.
3. **Two-stage validation**:
   - `verify-regression` (`regression_verified`): proves a specific failure is detected under tested conditions.
   - `observe` (`observed_effective`): records reduced recurrence/rework in subsequent real coding sessions. Never conflate the two.
4. **Project-local & sanitized export**: Never write project records into `${CLAUDE_PLUGIN_ROOT}`. Exported Harness Lab lessons (`hil export-lesson`) are sanitized by default and never infer human competency.

## Improvement Lifecycle Commands

Resolve the CLI as `"${CLAUDE_PLUGIN_ROOT}/bin/hil"` in Claude Code plugin sessions (or `hil` when on PATH). Load `references/cli-reference.md` for full flag lists and allowed enums.

1. **Propose** (after audit or user request; consult `hil recall` and `hil taxonomy --interventions` first):
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" improve propose \
     --incidents <INC-ID...> \
     --outcome <improve_existing_capability|add_new_capability|replace_capability|consolidate_or_simplify|remove_ineffective_capability|fix_defect_only|experiment_first|gather_more_evidence|defer|reject> \
     --intervention-type <regression_test|executable_architecture_constraint|software_architecture_improvement|consolidate_or_simplify_capabilities|custom:<slug>|...> \
     --problem "<concrete problem>" \
     --baseline "<baseline evidence>" \
     --existing-capability "<existing repo capability>" \
     --simpler-alt "<simpler alternative considered>" \
     --why-not-noop "<why doing nothing is insufficient>" \
     --intervention "<proposed smallest effective change>" \
     --expected-outcome "<expected effect>" \
     --success-criteria "<pre-defined real-world success criteria>" \
     --verify "<verification procedure>" \
     --rollback "<removal/rollback criteria>" \
     --diagnosis-confidence <low|medium|high|unknown> \
     --time-horizon <immediate_remediation|preventive_improvement|long_term_capability|investigation_or_noop> \
     --provider-scope <portable|provider_specific|unknown> \
     --cost <low|medium|high> --priority <low|medium|high>
   ```
   *(Pass `--prior-experience <IMP-ID>` whenever reusing or differentiating from historical interventions, `--provider-note` for provider-specific limitations, and `--applicability "<condition>"` so future sessions can detect staleness.)*
2. **Present proposal and wait for explicit human decision**, then record:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" improve decide <IMP-ID> --decision <approved|deferred|rejected> --rationale "<why>"
   ```
3. **Implement (ONLY if `approved`)** and mark implemented:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" improve mark-implemented <IMP-ID>
   ```
4. **Stage 1 validation (regression check)** and optional inventory refresh/update:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" improve verify-regression <IMP-ID> \
     --evidence "<command & observed output>" \
     --results "<what the regression check proved>"
   # If the repo maintains a Harness Inventory, refresh or update the affected capability:
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" inventory refresh
   ```
5. **Stage 2 validation (later, after real subsequent sessions)**:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" improve observe <IMP-ID> \
     --observation "<observed impact across subsequent sessions>" \
     --verdict <continue_observing|effective|partially_effective|ineffective|harmful|adapted|removed>
   ```
6. **Optional Harness Lab export**:
   ```bash
   "${CLAUDE_PLUGIN_ROOT:-.}/bin/hil" export-lesson <IMP-ID> --save
   ```

## Level 3 Reference (Load Only When Needed)

- Full CLI flags, examples & allowed enum values: `references/cli-reference.md`

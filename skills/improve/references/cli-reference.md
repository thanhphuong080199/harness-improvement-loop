# `hil` CLI Quick Reference

Load this reference when invoking the `hil` CLI directly.

## Project-Scoped Observe Mode & Session Status

```bash
# Inspect current project's observe mode (read-only; defaults to 'auto'/ON without creating .harness-loop/)
hil mode
hil mode status

# Toggle project-scoped observe mode (persisted in <project_root>/.harness-loop/project.json)
hil mode on       # alias for 'auto': auto-eligible observation ON + manual capture
hil mode manual   # auto-eligible observation OFF; only explicit user-requested captures allowed
hil mode off      # observation OFF for this project (audit/inventory/improve stay available)

# Preview SessionStart banner
hil session-start --plain
```

## Incident Commands

```bash
# Capture a new incident (default root-cause-status is 'unverified')
hil capture \
  --agent claude-code \
  --trigger user_reported_runtime_bug \
  --category verification_gap \
  --classification deficient_existing_harness \
  --severity medium \
  --symptom "Login endpoint returns 500 with missing optional header" \
  --expected "HTTP 200 when optional X-Trace-Id header is omitted" \
  --actual "Unhandled KeyError -> HTTP 500 in manual curl check" \
  --component src/api/auth.py \
  --evidence "pytest unit suite: 18 passed; manual curl /login -> 500" \
  --existing-harness "pytest unit suite (mocks middleware)" \
  --hypothesis "Unit tests bypass HTTP middleware layer" \
  --gap inadequate_runtime_verification \
  --root-cause-status hypothesis

# Append additional evidence to an existing incident (instead of duplicating)
hil append INC-20261202-a1b2 --evidence "Reproduced with curl -i localhost:8000/login"

# Mark root cause verified ONLY with concrete evidence
hil update INC-20261202-a1b2 \
  --root-cause-status verified \
  --root-cause "Auth middleware indexes headers['X-Trace-Id'] directly; unit tests mock middleware" \
  --root-cause-evidence "tests/integration/test_auth.py reproduces KeyError at src/api/auth.py:42"

# Compact progressive-disclosure list & detail inspect
hil list --status open
hil show INC-20261202-a1b2
```

## Audit & Improvement Commands

```bash
# Deterministic pre-audit (clusters, existing harness inventory, anti-bloat checks)
hil audit

# Deterministic repo harness & HIL self-effectiveness metrics (0 LLM calls, read-only)
hil metrics
hil metrics --json

# Propose improvement (always linked to INC-* IDs)
hil improve propose \
  --incidents INC-20261202-a1b2 INC-20261202-c3d4 \
  --outcome improve_existing_capability \
  --intervention-type regression_test \
  --problem "Unit tests mock HTTP middleware and miss runtime header bugs" \
  --baseline "2 post-completion HTTP 500 bugs despite green unit tests" \
  --existing-capability "pytest suite under tests/" \
  --simpler-alt "Add CLAUDE.md reminder (weaker: soft prose, not deterministic)" \
  --why-not-noop "Recurred twice across auth endpoints" \
  --intervention "Add lightweight FastAPI TestClient smoke test exercising real middleware stack" \
  --expected-outcome "Catch unhandled middleware exceptions before task completion" \
  --verify "Run pytest tests/integration/test_middleware_smoke.py; confirm it fails before fix and passes after" \
  --rollback "Remove if runtime exceeds 3s or causes flaky failures" \
  --cost low --priority high

# Human decision (required before implementation!)
hil improve decide IMP-20261202-9f01 --decision approved --rationale "Low cost, deterministic check"
hil improve mark-implemented IMP-20261202-9f01

# Stage 1 validation: regression verification
hil improve verify-regression IMP-20261202-9f01 \
  --evidence "pytest tests/integration/test_middleware_smoke.py (1 failed pre-fix, 1 passed post-fix)" \
  --results "Regression test catches missing header KeyError deterministically in 0.4s"

# Stage 2 validation: real-world observation (later, after subsequent sessions)
hil improve observe IMP-20261202-9f01 \
  --observation "Zero middleware regressions across next 5 auth/endpoint PRs"

# Export sanitized Harness Lab lesson (private `.harness-loop/lessons/` or explicit tracked `--out`)
hil export-lesson IMP-20261202-9f01 --save
hil export-lesson IMP-20261202-9f01 --out docs/harness-lessons/lesson.json
```

## Harness Inventory Commands (Works Before Any Incidents Exist)

```bash
# Initialize project-local Harness Inventory baseline (read-only discovery; 12 categories incl. resource_management)
hil inventory init
# Optional: explicitly authorize inspecting user-level/global capabilities
hil inventory init --include-user

# Show, filter, inspect, refresh (preserves stable CAP-* IDs), and record verification updates
hil inventory show [--category resource_management] [--concern context_management] [--status present]
hil inventory inspect CAP-res-1234abcd
hil inventory refresh
hil inventory update CAP-tool-1234abcd --exec-status verified_passing --add-concern tool_and_environment_contracts --effectiveness "Caught lint errors in 3 PRs"
```

## Progressive Taxonomy Lookup & Agent Degradation Capture

```bash
# Progressive taxonomy lookup (zero startup overhead)
hil taxonomy
hil taxonomy --concerns
hil taxonomy --failure-modes --concern context_management
hil taxonomy --degradation
hil taxonomy --interventions [--family verification_and_feedback]

# Selective progressive retrieval of historical interventions & lessons (with freshness status)
hil recall --concern verification_and_evaluation_integrity
hil recall --failure-mode architectural_or_convention_erosion --outcome-group unsuccessful
hil recall --component src/api/auth.py --query "middleware"

# Capture an agent performance degradation incident (facts separate from root causes; manual proposals only)
hil capture \
  --agent claude-code --trigger human_correction_post_compaction \
  --category agent_degradation --classification unverified_hypothesis \
  --concern context_management --concern behavioral_and_execution_reliability \
  --failure-mode compaction_loss --failure-mode requirement_omission_or_override \
  --symptom "After compaction, agent re-introduced deprecated v1 field we explicitly excluded" \
  --expected "Preserve excluded-field constraint across compaction boundary" \
  --actual "Re-added field and repeated an earlier rejected migration attempt" \
  --degradation-behavior post_compaction_information_loss \
  --degradation-behavior repeatedly_ignoring_requirements \
  --session-stage post_compaction --compaction-occurred true \
  --alt-explanation "context:Compaction summary dropped earlier constraint from turn 6" \
  --alt-explanation "instructions:Constraint existed only in chat, not in a durable checkpoint file" \
  --candidate-intervention checkpointing --candidate-intervention fresh_session \
  --hypothesis "Auto-compaction omitted chat-only constraint" \
  --gap compaction_or_context_rot --root-cause-status hypothesis

# Capture an ambiguous/unclassified incident without forcing a predefined bucket
hil capture \
  --agent codex --trigger manual \
  --category unclassified --classification unclassified --gap unclassified \
  --concern unclassified --failure-mode unknown --taxonomy-confidence uncertain \
  --taxonomy-note "Ambiguous flaky failure during concurrent test run; needs another observation" \
  --symptom "Intermittent failure with no clear reproduction" \
  --expected "Consistent test outcome" --actual "Failed once then passed"
```

## Resource Incident Evidence Flags (Optional on `hil capture`)

```bash
# Use with --category resource_inefficiency (requires --value-vs-cost; measured tokens require --measured-source)
hil capture \
  --agent claude-code --trigger user_reported_quota_spike \
  --category resource_inefficiency --gap expensive_verification_workflow \
  --symptom "Full E2E suite ran 4 times for a 10-line helper tweak" \
  --expected "Fast scoped unit test during iteration, full E2E once at end" \
  --actual "4 full Docker E2E runs burned quota" \
  --model claude-sonnet-4-6 --reasoning-effort high \
  --task-type bugfix --task-complexity low --task-outcome completed_with_rework \
  --measured-total-tokens 142000 --measured-source "claude /cost output" \
  --observed-quota "5h window jumped ~30% (user-reported, distinct from tokens)" \
  --overhead-source "Repeated full E2E rebuilds" \
  --value-vs-cost "Low-complexity helper edit did not justify 4 full E2E runs"
```

## Allowed Enums

- `--category`: `runtime_bug`, `architectural_correction`, `requirement_misunderstanding`, `significant_rework`, `verification_gap`, `convention_violation`, `missing_tool_or_inspection`, `recurring_env_issue`, `repeated_knowledge`, `context_loss`, `excessive_complexity_or_cost`, `resource_inefficiency`, `agent_degradation`, `unclassified`, `other`
- `--classification`: `ordinary_software_defect`, `coding_agent_mistake`, `missing_harness_capability`, `deficient_existing_harness`, `environmental_limitation`, `model_capability_limitation`, `unclear_or_changing_requirement`, `unverified_hypothesis`, `unclassified`
- `--gap`: `none`, `missing_project_knowledge`, `poor_context_discovery`, `missing_developer_tool`, `missing_architectural_constraint`, `insufficient_test_coverage`, `inadequate_runtime_verification`, `poor_error_feedback`, `ineffective_skill`, `missing_checkpoint_or_handoff`, `excessive_context_consumption`, `conflicting_instructions`, `inappropriate_model_selection`, `redundant_context_or_research`, `unnecessary_skill_activation`, `excessive_subagent_usage`, `unbounded_retry_loop`, `expensive_verification_workflow`, `missing_resource_visibility`, `compaction_or_context_rot`, `tool_or_env_contract_gap`, `evaluation_integrity_gap`, `coordination_gap`, `security_or_permission_gap`, `stale_or_poisoned_memory`, `unclassified`, `unknown`
- `--concern` / `--failure-mode`: repeatable; see `hil taxonomy --concerns` / `hil taxonomy --failure-modes` (plus `unclassified`, `unknown`, `custom:<slug>`)
- `--degradation-behavior`: `repeatedly_ignoring_requirements`, `losing_original_objective`, `repeating_unsuccessful_approaches`, `increasingly_inconsistent_decisions`, `repair_induced_regressions`, `claiming_completion_without_verification`, `excessive_complexity_without_progress`, `post_compaction_information_loss`, `other_observable_degradation`
- `--candidate-intervention`: `checkpointing`, `context_refresh`, `fresh_session`, `strategy_change`, `independent_verification`, `model_escalation`, `none` *(manual proposals only in MVP)*
- `--outcome`: `fix_defect_only`, `improve_existing_capability`, `add_new_capability`, `replace_capability`, `consolidate_or_simplify`, `remove_ineffective_capability`, `experiment_first`, `gather_more_evidence`, `defer`, `reject`
- `--intervention-type`: `clarify_requirements`, `improve_documentation`, `knowledge_or_decision_record`, `stale_knowledge_cleanup`, `regression_test`, `project_cli_tool`, `runtime_diagnostic_or_inspection_tool`, `improve_error_messages`, `executable_architecture_constraint`, `provider_hook_or_scoped_rule`, `software_architecture_improvement`, `improve_existing_skill`, `consolidate_or_simplify_capabilities`, `remove_conflicting_instructions`, `improve_context_discovery`, `reusable_workflow`, `approval_or_permission_boundary`, `dev_environment_setup`, `remove_harness_complexity`, `targeted_verification_workflow`, `context_or_skill_pruning`, `retry_or_stopping_guardrail`, `checkpoint_or_handoff_workflow`, `context_refresh_workflow`, `fresh_session_protocol`, `strategy_change_guardrail`, `independent_verification_gate`, `model_escalation_guidance`, `model_or_effort_guidance`, `targeted_investigation`, `none`, `other`, or extensible `custom:<slug>`
- `--verdict` (`hil improve observe`): `effective`, `partially_effective`, `ineffective`, `harmful`, `continue_observing`, `insufficient_evidence`, `adapted`, `removed`

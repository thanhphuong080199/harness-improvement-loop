# Future Harness Lab Export Boundary

This document defines the clean data contract between **Harness Improvement Loop** (project-local harness evolution) and **Harness Lab** (personal engineering knowledge & mentorship). No direct integration or modification of Harness Lab is performed in this MVP.

## 1. Design Principles

- **One-way export boundary**:
  - `hil export-lesson <IMP-ID> --save` saves a self-contained JSON document under private `.harness-loop/lessons/LES-YYYYMMDD-xxxx.json` (git-excluded by default).
  - `hil export-lesson <IMP-ID> --out <tracked-path>` writes a **sanitized** lesson JSON to an explicit path (e.g. `docs/harness-lessons/LES-....json`) when you intentionally want to version-control a reusable artifact (`--out` rejects `--no-sanitize`).
- **Project observation vs. generalized lesson**:
  - `validation_scope == "unvalidated_observation"` or `"regression_checked"` -> `lesson_scope = "project_specific_observation"`.
  - `validation_scope == "locally_validated"` (ONLY reachable when `status == "observed_effective"` with recorded `real_world_observations`) -> `lesson_scope = "generalizable_candidate"`.
- **No competency inference**: Every exported record includes `"competency_inference_disallowed": true`. Successful coding-agent execution or passing a regression test must **never** be interpreted as human mastery in Harness Lab.
- **Sanitized by default**: Export strips absolute filesystem paths (`<REDACTED_PATH>`), project identifiers (`<REDACTED_PROJECT>`), and any detected secrets while preserving opaque provenance IDs (`source_incident_ids`, `source_improvement_id`). Pass `--no-sanitize` only for private local review.

## 2. Export Record Fields (`schema_version: "1.0"`)

| Field | Description |
| :--- | :--- |
| `lesson_id`, `exported_at`, `export_target` | Stable lesson identifier (`LES-...`), UTC timestamp, `"harness-lab"`. |
| `lesson_scope` | `"project_specific_observation"` or `"generalizable_candidate"`. |
| `validation_scope` | `"unvalidated_observation"` \| `"regression_checked"` \| `"locally_validated"`. |
| `competency_inference_disallowed` | Always `true`. |
| `engineering_problem` | Concrete failure or friction addressed. |
| `harness_engineering_concepts` | Relevant Harness Engineering concepts (e.g., `feedback_sensors`, `feedforward_guides`). |
| `original_hypothesis` | Motivating hypotheses before intervention. |
| `project_context` | Abstracted project context (override with `--context`). |
| `alternatives_considered` | Simpler alternatives evaluated before choosing the intervention. |
| `intervention` | `{outcome_type, intervention_type, description, rollback_criteria}`. |
| `verification_evidence` | Combined regression and real-world evidence references. |
| `actual_outcome` | Observed regression and real-world outcomes. |
| `applicability_conditions` | Conditions under which this lesson applies (override with `--applicability`). |
| `limitations` | Remaining uncertainty, caveats, and non-validation warnings. |
| `confidence` | Deterministically derived (`low`, `low_to_medium`, `medium`, `high`). |
| `provenance` | `{source_project_id, source_incident_ids, source_improvement_id, sanitized}`. |
| `redactions_applied` | List of any secret patterns redacted during export. |

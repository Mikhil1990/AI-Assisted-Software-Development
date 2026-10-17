# Data Contracts — producers, consumers, schemas

Every shared shape, with who writes it and who reads it. **A field with two consumers cannot be
renamed unilaterally.**

---

## 1. `ContextBus` — the in-process bus

`agent_core/context/context_bus.py`. Serialized with `to_json()` / `from_json()`; the serialized
form is persisted in `context_snapshots` and returned by `GET /api/runs/{id}/context`, so it is a
**stored** contract, not just an in-memory one.

| Field | Type | Written by | Read by |
|---|---|---|---|
| `git_diff` | `str` | `agent_core/cli/` (via `git_context.resolve_impact_diff`), `pipeline.build_context_from_pr` | F3, F4, F7-review |
| `modified_files` | `List[str]` | same | F1, F2, F6, F7-review |
| `product_understanding` | `ProductUnderstandingContext?` | **F1** | F2, F3, F5, F6 |
| `past_incidents` | `List[IncidentRecord]` (now with `.enrichment: Optional[dict]` — unit A8, [ADR 0124](../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md); and `.match_basis: Dict[str, str]` — unit A9, [ADR 0125](../../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md)) | **F2** | F3, F4, F6 |
| `change_impact_report` | `str?` | **F3** | F4, F6, `api.py::_stages`, report file |
| `audit_findings` | `List[Dict[str, Any]]` | `agent_core/cli/audit.py::cmd_audit` (Task 01's `run_deterministic_pass` output, serialized) | **F18** (`ArchitectureAuditAgent`) |
| `audit_narrative` | `str?` | **F18** | `agent_core/cli/audit.py::cmd_audit` output, `audit_reports.narrative` |
| `code_correction` | `CodeCorrectionResult?` | **F4** | `agent_core/cli/` output, `api.py::_stages` |
| `feature_request` | `str` | `agent_core/cli/plan_build.py::cmd_plan` | F5 |
| `feature_plan` | `FeaturePlanResult?` | **F5** | `agent_core/cli/` output, human |
| `task_file_content` | `str` | `agent_core/cli/plan_build.py::cmd_build` | F6 |
| `feature_build` | `FeatureBuildResult?` | **F6** | `agent_core/cli/` output |
| `llm_cost_usd` / `llm_input_tokens` / `llm_output_tokens` | `float?` / `int?` / `int?` | each LLM-calling agent, via `accumulate_llm_usage(client.last_usage)` after every `call()` (phase-b/11 P6 task 02 — the four LLM-calling primaries F3/F4/F5/F6; F1/Product Understanding's **pipeline path** (`execute()`) is deterministic and makes no LLM call — its separate `compute_required_personas` persona-set pass (unit D10, ADR 0100, workload class A) is not on the primary path and accumulates no usage here) | `finish_run_record` → `runs.cost_usd` / `input_tokens` / `output_tokens` |
| `prompt_hash` | `str?` | the run's **primary** agent, last-writer-wins — F3/F4/F5/F6 stamp `effective_prompt_hash(system_prompt, user_content)` before the call; a PR-review run (F7) inherits F3's; **not** F1. F6 re-asserts its own hash after the self-check's F3 call | `finish_run_record` → `runs.prompt_hash` |
| `infra_inventory` | `List[Dict[str, Any]]` (`{symbolic_name, resource_type}`) | `agent_core/cli/infra.py::_cmd_infra_audit_inventory` (from `infra_audit.run_live_inventory` → `cloud_query.query_live_resources`) | **Infrastructure agent** (spec phase-b/21 R6) |
| `infra_drift` | `Dict[str, Any]?` (`{missing: [...], undeclared: [...]}`) | `agent_core/cli/infra.py::_cmd_infra_audit_inventory` (from `run_live_drift_check`, Azure + Bicep only) | **Infrastructure agent** |
| `infra_question` | `str?` | `agent_core/cli/` (`--question`) | **Infrastructure agent** (answered grounded only in `infra_inventory`/`infra_drift`) |
| `infra_change_intent` | `str?` | `agent_core/cli/infra.py::cmd_infra_propose` (`--change`) | **Infrastructure agent** `propose_change` (spec phase-b/22 R7) |
| `infra_iac_declared` | `bool` (default `False`) | `agent_core/cli/infra.py::cmd_infra_propose` (from `cloud_ops/iac.find_declaring_template`) | `propose_change` — drives whether an `iac_patch` is wanted (VD3) |
| `infra_change_proposal` | `Dict[str, Any]?` | `propose_change` writes `ChangeProposal.to_dict()` back | `agent_core/cli/` output / `post_cloud_proposal` |
| `pipelines` / `pipeline_runs` | `List[Dict[str, Any]]` | `agent_core/cli/` pipeline verbs (from `pipeline_query`, spec phase-b/23 R8) | **DevOps agent**, **SRE** signal collector |
| `pipeline_question` | `str?` | `agent_core/cli/` (`--question` on `pipeline-audit`) | **DevOps agent** |
| `sre_signal_bundle` | `Dict[str, Any]?` | `agent_core/sre_digest.collect_signals` (spec phase-b/25 R10) | **SRE agent** |
| `metadata` | `Dict[str, Any]` | everyone | everyone — see §2 |

**Rules.** New fields must have a default (old snapshots must still deserialize). Never make a
field required after the fact. Adding a nested model is fine; renaming one breaks stored
snapshots and the SPA's run-detail view.

### Nested shapes

- `ProductUnderstandingContext`: `modified_files`, `related_files`, `edges`, `endpoints`, `entities`, `rules`, `synced_docs`, `session_digests` (phase-d/09 task 02 — `List[Dict]`, each carrying a real `reviewed: bool`, unlike `synced_docs`'s `Dict[str, str]`), `blast_radius_score`, `required_personas` / `required_personas_over_inclusive` / `required_personas_note` (unit D10, ADR 0100 §1, spec phase-d/19 `tasks/05` — the over-inclusive per-feature persona set from `compute_required_personas`; each entry `{persona, reason, confidence_note}`, vocabulary = `DOSSIER_PERSONAS` + `ux_designer` + `sre_ops`, an empty list is legal. **Computed from documents only** — feature description + product profile (D6) + mirrored docs (D7) + repo profile (D9), never a diff or the codebase map. **Unit D10 `tasks/06`:** `cmd_open_dossier` now populates these fields and stores the set on the dossier (`claims_json.__dossier_meta__`); `api_open_level_1_decision` merges it into `patch_data.dispatch.required_personas`, and the architect ratifies it at the `level_1_decision` gate — which is then the only place a persona gate opens), `edges_omitted` ([ADR 0121](../../../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md) — how many incident edges the 400-edge cap dropped; `0` means the list is complete). **`edges`/`endpoints`/`entities` are the one-hop projection; `related_files` (and so `blast_radius`) stays the two-hop walk** — the depths are deliberately different, and `rules`/`synced_docs`/`session_digests` keep the two-hop scan set so no relevant document is dropped. `render_for_prompt()` is the prompt rendering for all four agent sites (edges + endpoints as tab-separated tables, the rest JSON); the `agent-cli context` / `plan-context` JSON surfaces keep `model_dump()`
- `BlastRadiusScore`: `blast_radius` (files reachable within `trace_dependencies` depth), `severity_score` (highest whole-map in+out degree among modified files), `severity_label` (`🟢/🟡/🔴`), `keystones_touched`, `confidence_notes` (**blind spots — files the graph has no data for**)
- `IncidentRecord`: `title`, `date`, `severity`, `summary`, `files`, `commit`, `postmortem_path`, `matched_files`, `match_basis` (`Dict[str, str]`, default `{}`, keyed by each entry in `matched_files`, valued `"exact_path"` | `"basename"` | `"graph_neighbor"` — unit A9, [ADR 0125](../../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md); a one-hop `CodebaseMap.trace_dependencies` check, surfaced for a human/LLM to judge, never a second `correct` gate), `enrichment` (`Optional[dict]`, default `None` — unit A8, [ADR 0124](../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md); `ObservabilitySignal.to_postmortem_dict()` output, consumed by a human, never an agent — ADR 0123)
- `CodeCorrectionResult` / `FeatureBuildResult`: `status`, `branch`, `patch`, `explanation`, `test_command`, `tests_passed`, `test_output`, `pr_url`, `detail` (+ `self_check_report` and `self_check_error` on build — [ADR 0122](../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §4: `self_check_error` is non-empty **exactly when** `_self_check` raised, carrying the exception text, so an empty `self_check_report` no longer reads as a clean check. Defaulted `""`, never required). **Unit U18 ([ADR 0202](../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md), 2026-09-24) removed `test_plan_error` from `FeatureBuildResult`** — the QE draft no longer runs inside Feature Build's self-check; its fail-open marker is now the hosted `qe-draft` run's own `error` column, read back by `_test_coverage_test_plan` (joined on `dossier_id`, not a PR-number join)
- `FeaturePlanResult`: `status`, `questions`, `spec_plan`, `task_file`, `raw_output` (also `plain_summary`/`alternatives`/`risks`/`terms`/`constraints`/`ux_intent`/`decisions_required` (`List[Dict[str, Any]]` since spec phase-b/98 — a row may carry `options`)/`decisions_closed_claims`, and, since unit U34 (ADR 0217 §3, spec phase-b/77), `acceptance_criteria: List[str]` — populated from an Analysis-phase `## Acceptance Criteria` heading, empty for every other phase's format; each `risks` row may carry an optional 1-based int `criterion`, since unit U46 / ADR 0240 — kept only when within `1..len(acceptance_criteria)`)

### Status vocabularies (string enums by convention — keep them exhaustive here)

| Model | Values |
|---|---|
| `CodeCorrectionResult.status` | `skipped_no_incident` · `no_patch_proposed` · `dry_run` · `pending_patch_approval` · `apply_failed` · `tests_failed` · `proposed` — plus `profile_command_uninvokable: str` (unit D9 `tasks/06`, ADR 0098 §2/§3), set only on `tests_failed` when `classify_invocation` returned `uninvokable`; empty otherwise, never for an ordinary test failure |
| `FeatureBuildResult.status` | `no_patch_proposed` · `dry_run` · `apply_failed` · `tests_failed` · `proposed` — carries `profile_command_uninvokable` too (same field, `apply_and_propose_patch` is shared), and `self_check_error` ([ADR 0122](../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §4). A failed self-check does **not** change `status`: the build's own outcome is what `status` reports |
| `FeaturePlanResult.status` | `needs_clarification` · `planned` |
| `GuardrailWriteResult.status` (phase-3/05 task 02; write path retargeted unit D9 `tasks/06`, ADR 0097 §1) | `write_failed` · `proposed` — **no longer** carries a `branch`/`pr_url` for this path (those fields are left in the model, now dead — `code_correction_pr`, the only other type that populated that shape, was retired by ADR 0180); `write_failed` now means a genuine repo-profile store failure or a missing `repo_connection_id` on the candidate, never a branch/commit/push/PR failure (none of those steps exist any more) |
| `runs.status` | `running` · `succeeded` · `failed` · `rejected` |
| `approvals.status` | `pending` · `approved` · `rejected` · `apply_failed` · `enqueue_failed` (phase-2/04 task 02 — `_approve_pr_review`'s failure status when `enqueue_job` raises; distinct from `apply_failed`, which is `code_correction_patch`'s own failure status) · `write_failed` (phase-3/05 task 02, retargeted unit D9 `tasks/06` — `_approve_guardrail_approval`'s failure status when the guarded write path doesn't produce a new repo-profile version; the approval is never resolved `approved` when nothing was written). **`policy_guardrail_pr` gets no new rows since `tasks/06`** (ADR 0097 §2) — the type is unchanged and still resolves/renders/notifies for any row created before this change |
| `jobs.status` | `queued` · `running` · `paused` · `cancel_requested` · `timed_out` · `succeeded` · `failed` · `cancelled` |
| `db.list_activity`'s `unified_status` (phase-d/05 task 01) | `queued` · `running` · `waiting_on_human` · `paused` · `succeeded` · `failed` · `cancelled` · `rejected` — collapses `jobs.status`/`runs.status` above into one vocabulary for `GET /api/activity`; `cancel_requested`/`timed_out` fold into `running`/`failed` respectively (a caller never needs the job-side transient distinction), and `waiting_on_human` is derived (a `running` run with an unresolved `approvals` row), not stored anywhere |

---

## 2. `metadata` keys — the untyped side door

Untyped by design, which makes it the easiest thing to break. Known keys:

| Key | Written by | Read by |
|---|---|---|
| `repo_root` | `agent_core/cli/`, `pipeline.py` | F2 (incidents dir), F4/F6 (apply path) |
| `diff` / `diff_source` | `git_context.resolve_impact_diff` | `agent_core/cli/` output, run record |
| `repo`, `owner`, `number`, `url`, `title`, `author` | PR resolution (`integrations/github_pr.py`) | run record, PR comment |
| `is_fork`, `fork_parent`, `auto_selected_head`, `branches_ahead`, `current_branch` | `git_context` | no-diff help text, diagnostics |
| `incident_blind_spots` | F2 | F3's deterministic section |
| `clarifying_answers` | `agent_core/cli/plan_build.py::cmd_plan` | F5 |
| `pr_review_report` | F7-review | `agent_core/cli/` output |
| `produced_by` (`Dict[str, str]`, phase-d/03 D3) | `agent_core/cli/`'s five `cmd_*` functions, one entry per `ContextBus` field they compute this run, keyed by the same field names `RunDetail.tsx`'s `AGENT_SECTIONS` uses | `RunDetail.tsx` — labels each agent-timeline section with what produced it; unset means the field was carried forward, not produced this run |

**Rule:** if a key gets a second consumer, promote it to a typed `ContextBus` field.

---

## 3. Relational schema

`agent_monitoring/db_sqlite.py::init_db` (mirrored in `db_postgres.py`). **Alembic owns the
schema** (`agent_monitoring/migrations/`, `alembic.ini` at repo root — [ADR 0019](../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)).
`init_db` upgrades to head rather than authoring DDL; a pre-Alembic database is detected and
stamped at `0001_baseline` rather than re-run. `alembic` lives in the `monitoring` extra, imported
lazily inside `init_db` so the base install (`agent-cli` with no extras) stays import-clean
([ADR 0016](../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)).
Schema changes are now revisions, one per logical change, never edits to `init_db`.

**Every store helper named below is paired across `db_sqlite.py`/`db_postgres.py` and re-exported
from `db.py` unless stated otherwise.**

Revision `0067` (2026-09-29, [ADR 0227](../../../decisions/0227-the-send-direction-gets-a-stateless-ping-and-append-only-session-notes-a-report-channel-never-a-decision-channel.md))
adds `dossier_notes (id, tenant_id, dossier_id, author_user_id, author_email, auth_source, kind, text,
created_at)` + `idx_dossier_notes_dossier (tenant_id, dossier_id, created_at)` — append-only session
notes, `kind ∈ progress｜blocker｜note`. Store helpers `db.create_dossier_note` / `list_dossier_notes`
(oldest first). Display-only: no gate, approval or sign-off reads it; `GET /api/dossiers/{id}` returns
the list as `session_notes`.

Revision `0066` (live-feed-session-1, 2026-09-25) adds four indexes serving
`_ACTIVITY_CTE`/`list_activity` (`GET /api/activity` + `GET /api/activity/stream`, the latter
polled every 2.5s per open tab): `idx_runs_tenant_started (runs.tenant_id, started_at)`,
`idx_jobs_run_id (jobs.run_id)`, `idx_approvals_run_status (approvals.run_id, status)`, and
`idx_approvals_tenant_status (approvals.tenant_id, status)` — the last also serves the unbounded
`list_approvals` callers (`/api/stats`, `/api/dossiers/{id}`, `annotate_request`). Before this
revision a fresh database planned the activity query as `SCAN runs` (every org),
`AUTOMATIC COVERING INDEX` on `jobs` (rebuilt per query), and a correlated `SCAN approvals`.

**`runs`** — `run_id` PK · `tenant_id` · `repo` · `pr_number` · `action` · `deployment_model` ·
`status` · `started_at` · `completed_at` · `error` · `report_chars` · `comment_action` ·
`initiated_by` (added by revision `0005`, nullable text — phase-d/03 D5; a `users.id` for a
hosted/signed-in run, a free-text label such as a git email or the literal `"unknown"` for a
local/anonymous one. Set once by `record_run_start`, **never rewritten** — D4, append-only; a
resumed run keeps its original initiator, the resumer is captured separately on the approval it
resolves) · `cost_usd` (`REAL`/`DOUBLE PRECISION`, nullable), `input_tokens` / `output_tokens`
(`INTEGER`, nullable), `prompt_hash` (`TEXT`, nullable) — all added by revision `0016`
([phase-b/11](../../specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md) unit P6,
[ADR 0046](../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md)).
Written from the `ContextBus` totals by `finish_run_record` → `record_run_complete`.
**`NULL` means "not captured for this engine", never `$0` / `0 tokens`:** SDK engine → cost +
tokens; legacy HTTP engine → tokens only (`cost_usd` `NULL`, no rate table); native-skill and
pre-`0016` runs → all four `NULL`. `POST /api/runs` (`RunIngestRequest`) takes optional `cost_usd` /
`input_tokens` / `output_tokens` passthrough (task 03; no `prompt_hash` — a native run has no single
effective prompt our code composed; `agent-cli report-run` has no flags to populate them yet).
`GET /api/stats` returns `total_cost_usd` = `SUM(cost_usd)` over the org's runs, `NULL`
skipped, `None`/`null` when every row is `NULL` (the UI shows "—", never "$0")

`dossier_id` / `packet_id` (`TEXT`, nullable, added by revision `0048`) — unit D14
([ADR 0107](../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §1/§2):
the Feature Dossier / packet a native run was admitted against at Step 0
(`agent-cli admit-packet`). Both optional end to end — `agent-cli report-run --dossier-id` /
`--packet-id`, `RunIngestRequest`'s matching fields — so a run with no work request
(`change-impact`, `incident-learning`) is unaffected; **never backfilled**. `POST /api/runs`
verifies a supplied id belongs to the authenticated org via `db.get_dossier`/`get_packet`
(already tenant-scoped) before storing it — `404` on a cross-org or nonexistent id, same shape
the dossier/packet read routes already use. `GET /api/runs` / `GET /api/runs/{run_id}` return
both via `SELECT *`, no extra plumbing needed.

`build_record` (optional `RunIngestRequest` field, no column, no migration) — spec phase-b/93 VD3
([ADR 0252](../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §7):
`_helpers.BuildRecord` = `tech_answers [{question, answer}]`, `evidence_results [{id, result:
confirmed|wrong|not_testable, code_ref, note}]`, `changed [{file, what}]`, `routed_questions [approval id]`.
Each list ≤ 200, each text ≤ 2,000 chars; over a bound, or a `wrong` result with no `code_ref`, is a `422`
naming the field. Stored whole at `context_snapshots.feature_build.build_record` only when `action` is in
`FEATURE_BUILD_ACTIONS` (ignored otherwise); a body without it stores exactly what it did before. A report
([ADR 0227](../../../decisions/0227-the-send-direction-gets-a-stateless-ping-and-append-only-session-notes-a-report-channel-never-a-decision-channel.md)):
only the digest's decision record reads it (and spec 95's close, not built). `agent-cli report-run --build-record <file>` sends it.

**`model_pass_telemetry`** — **✅ built, revision `0036`, unit R15** ([phase-b/33](../../specs/phase-b/33-connector-remediation-pass/spec-plan.md) `tasks/01`,
[ADR 0083](../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md) §Consequences / Review Note 10).
`id` PK · `tenant_id` (nullable) · `pass_kind` (`NOT NULL`; `'connector_remediation'`, and since [ADR 0169](../../../decisions/0169-baseline-section-12-is-drafted-as-an-anchored-change-list-applied-by-code.md) §5 (2026-09-19, no migration) `'baseline_draft:<section>'` for each section `product_import._derive_one` drafts and `'baseline_ops_repair:12'` for §12's shape repair — since [ADR 0170](../../../decisions/0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md) every agent-drafted section (01/03/05/11/12, §05 from `derive_section_05_from_roster`) writes `baseline_draft:<section>` with `applied｜repaired｜unusable` and `baseline_ops_repair:<section>`; `drafted` is no longer written — dispositions `drafted｜applied｜repaired｜unusable` and `repaired｜rejected`, with `tenant_id` = the org and `pass_version` = the prompt version) ·
`cloud` · `failure_class` · `disposition` (`NOT NULL`; `kb_hit｜model_proposal｜cache_hit｜lookup_disabled｜failed_open｜unclassified` — the last two of six added by `tasks/02`) ·
`model` · `pass_version` · `pass_hash` · `kb_version` · `input_tokens` / `output_tokens` (`INTEGER`,
nullable) · `cost_usd` (`REAL`/`DOUBLE PRECISION`, nullable) · `created_at` (`NOT NULL`). One
append-only row per completed model pass, written by `agent_monitoring/api/` via
`db.record_model_pass_telemetry` — **the pass in `agent_core/connector_remediation.py` holds no DB
handle** (ADR 0083 §2), it returns a `PassTelemetry` whose `.as_row()` supplies the columns with
model-neutral names so `agent_monitoring/` gains no model-pass vocabulary. **This is the first LLM
call outside a `runs` record** — unit P6's run-keyed telemetry cannot reach it, and emitting nothing
would be a P6 regression (Review Note 10). Every metric is nullable and `NULL` means "not captured"
(a KB hit or a cache hit makes no model call — no tokens, no cost), never `0`. **Deliberately not
folded into `runs`** (ADR 0083: the pass is not an agent and has no run history); `GET /api/stats` is
untouched — aggregating pass cost alongside run cost is a later additive step.

**`connector_remediation_cache`** — **✅ built, revision `0037`, unit R15** ([phase-b/33](../../specs/phase-b/33-connector-remediation-pass/spec-plan.md) `tasks/02`,
[ADR 0083](../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md) §4, VD8).
PK `(failure_class, signature)` — **no `tenant_id`**, deliberately: this table is org-wide, not
per-org. `explanation` (`NOT NULL`) · `command` (nullable) · `retry` (`BOOLEAN NOT NULL`) ·
`redacted_query` (nullable — the same already-redacted text `signature` was computed from, kept only
so a wrong entry can be found and deleted) · `learned_from` (nullable) · `learned_at` (`NOT NULL`).
Read/written only through `db.get/set/delete/list_remediation_cache_entry(ies)`, wrapped by
`agent_monitoring/api.py::_DbRemediationCache` into the `RemediationCache` protocol
`agent_core/connector_remediation.py` depends on — the pass holds no DB handle here either. **Every
column is either the pass's own curated output or text that has already passed `redact_text` /
`_redact_document`** — nothing reaches this table unredacted, which is what makes a row safe to
serve to a different org than the one whose failure populated it (Criterion 6). `set_remediation_cache_entry`
upserts (`ON CONFLICT(failure_class, signature) DO UPDATE`), so a re-learned entry replaces the stale
one rather than accumulating rows. No scheduled write reaches this table (ADR 0068) — it is written
only from inside `ConnectorRemediationPass.run()` on a live kb-miss lookup.

**`context_snapshots`** — `run_id` PK → `runs(run_id)` · `context_json` (a whole `ContextBus`) · `created_at`

**`approvals`** — `id` PK · `run_id` → `runs` · `type` · `status` (default `pending`) · `pr_url` ·
`reason` · `patch_data` (JSON blob, see §4) · `created_at` · `resolved_at` · `resolved_by` (added by
revision `0005`, nullable text, phase-d/03 D6; set by
`approve_approval`/`reject_approval`/`_approve_patch_approval`, all three threaded from the
resolving `identity.email` — continues to be the record of *who* resolved a gate for every type,
including the persona-labeled ones below; no separate `decided_by` column was added, per
phase-d/06 task 02's Before-you-start #2) · `persona` (added by revision `0007`, nullable text,
[ADR 0022](../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) —
populated on `policy_guardrail_pr` (`tech_lead` — phase-3/05 task 02, 2026-08-24; `code_correction_pr` was `tech_lead` too until ADR 0180 retired it), the dossier gate types
`feature_scope`/`feature_spec`/`test_coverage`/`ux_intent`/`security_review` (`business_stakeholder`/`product_manager`/
`qa_test_owner`/`ux_designer`/`security_compliance` — `ux_intent` added by unit D10, [ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) and `security_review` by unit D17, [ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §1 — both section-less persona gates), `level_1_decision` (`product_manager` since ADR 0151 §1, 2026-09-17 — was `architect`; resolving it is the PM or the org-admin substitute alone, superseding unit D15's set: unit D15, [ADR 0104](../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §5 grants any ONE of `architect｜product_manager｜tech_lead`, plus the org-admin substitute, via `_require_level_1_eligible_or_substitute` — not a persona value the `patch_data`/`persona` column itself carries), `feature_spec_build` (`tech_lead` since ADR 0151 §1 / spec phase-d/30 VD7, 2026-09-17 — was `product_manager`; `assigned_to` = dossier Tech Lead claim → org `tech_lead` slot → earliest admin, with `patch_data.assignee_is_substitute`; phase-2/04, task 01 done
2026-08-24), `planning_question` (`product_manager｜domain_expert｜NULL` — unit D16, [ADR 0108](../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md); one row per target persona, `assigned_to` resolved down VD4's fallback chain so it may be a *different* persona's claim or `NULL`) — **not** the same type as the dossier's `feature_spec`, despite the identical
persona; see §4's `feature_spec_build` payload note — and `ui_review` (`ux_designer` — unit D17, [ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §3/§4; opened by `cmd_build` after the draft PR when `ux_designer` is ratified **and** the diff is UI-touching by the frozen `agent_core.ui_touching` rule; `assigned_to` = the dossier's `ux_designer` claim; store helper `create_ui_review_approval`; **not** in `DOSSIER_GATE_TYPES` — it opens at build time, dispatched by `_approve_ui_review`/`_reject_ui_review`); `NULL` on every other type) · `assigned_to`
(added by revision `0015`, nullable free text — no FK, matches `resolved_by`;
[phase-b/14](../../specs/phase-b/14-per-person-approval-queue/spec-plan.md) unit S2 / ADR 0035 —
the specific person a gate is assigned to, resolved from `dossiers.claims_json` at gate-creation
time and backfilled by `POST /api/dossiers/{id}/assignments` (phase-b/15 unit S3 — admin assignment
replaced the self-service claim route); set **only** on the dossier gate types
`feature_scope`/`feature_spec`/`test_coverage`/`ux_intent`/`security_review` (and `level_1_decision`), `NULL` on every other type) · `tenant_id` · **`level_1_decision` `patch_data`** = `{dossier_id, dispatch, brief_repos?, brief_repos_unmatched?}` — the last two (spec phase-b/90, [ADR 0241](../../../decisions/0241-the-brief-pre-ticks-level-1s-repo-checkboxes-the-keyword-join-stays-the-ceiling.md)) are top-level, optional (absent = no brief yet or the brief failed; never an empty list for a failed brief), connection ids / names from the brief's `touches.repos`
(added by revision `0003`, `NOT NULL`,
backfilled from the parent run — set at insert time by `create_approval`/`create_patch_approval`,
which look up the run's `tenant_id` themselves rather than taking it as a caller-supplied argument
— `create_pr_review_approval` (unit R11, below) follows the same rule)
· `job_id` (added by revision `0011`, nullable text, phase-2/04 task 02 — the `jobs.job_id` a
`feature_spec_build` approval's build was submitted as; `resolve_approval` accepts it as an
optional kwarg; also set on a `pr_review` approval when **approve**
enqueues its `impact-pr-publish` job (unit R11); `NULL` for every other type today, since
`code_correction_patch` still acts inline via `apply_and_propose_patch` rather than through
`enqueue_job`)
· `urgency_raised_by` / `urgency_reason` / `urgency_raised_at` (all three added by revision
`0022`, nullable text, [phase-b/27](../../specs/phase-b/27-queue-aging-and-urgency/spec-plan.md)
unit S5 / [ADR 0035](../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
amendment — a stakeholder **other than the item's `assigned_to`** marks a pending decision
urgent *with a written reason*; `POST /api/approvals/{id}/urgency` sets all three via
`set_approval_urgency`. Missing reason → `400`, self-raise → `403`,
resolved decision → `409`. There is **no** `priority` column — urgency is always another
stakeholder + a reason. **Age is not stored**: `GET /api/approvals` derives `age_days` from
`created_at` on read (`api._age_days`); the SPA maps it to a colour band. No LLM in this path
([ADR 0006](../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)))
· `decision` / `conditions` (both added by revision `0045`, nullable text, unit D12
[ADR 0102](../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§1 — `decision` is the verb the reviewer actually invoked (`approve`｜`approve_with_conditions`｜
`reject`｜`kill`｜`hold`｜`recycle`); `status` itself keeps exactly its three values and none of its
~14 existing dispatch branches changed. Written by the new `resolve_approval_decision`
(`agent_monitoring/api/_helpers.py`) via the column-only `db.set_approval_decision` — never by
`approve_approval`/`reject_approval` themselves, which stay exactly as they were for the plain
approve/reject case. `POST /api/approvals/{id}/decision` is the one route that knows about this
column; `/approve` and `/reject` are unchanged. `conditions` is a JSON array, set only by
`approve_with_conditions` and — when the caller names a `packet_id` — copied onto that packet's
`payload_json` via `db.attach_conditions_to_packet`; nothing verifies a condition, deliberately.
`hold` is the one verb that writes `decision` without calling either resolve path: `status` stays
`pending`, the row stays in the queue and keeps ageing (unit S5), no `expires_at` (ADR 0102 §3).
**`stale` (2026-09-19, [ADR 0168](../../../decisions/0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md))
is the one value no person writes:** `upsert_baseline_section` sets it, always with
`status='withdrawn'`, `resolved_by=NULL` and a reason naming both versions, on a pending
`section_ratification` whose section it has just bumped past the request's `target_version`. The
Inbox labels it *Out of date* and says *Closed automatically*.)

**`type='section_ratification'`** (unit D1 `tasks/02`, [ADR 0047](../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §5,
built 2026-08-29) — the gate that ratifies one `baseline_sections` row. **No new column, no new
migration** (the `approvals.type` set is an app-level constant, not schema-enforced). A `Section`
row — not a run — is the subject, so `run_id` is `NULL` and `tenant_id` is the org directly;
`patch_data` carries `{baseline_section_id, arc42_section, target_version}` (the section's `version`
at gate-open time), plus `assignee_is_substitute` (2026-09-19) — `true` when `assigned_to` is the
earliest admin standing in because the persona's org slot is empty, `false` when it is the slot
holder (`_resolve_org_persona_assignee`); a D3 fresh gate copies it from the gate it supersedes, and a
row opened before 2026-09-19 has no key (the SPA then makes no stand-in claim). `persona` is recorded, **not** permission-checked — the `_require_assigned_or_substitute` check
(phase-b/15 unit S3) stays confined to the dossier gate types.
Opened by `POST /api/baseline/sections/{id}/ratification`; resolved through the existing
`POST /api/approvals/{id}/approve|reject` — approve calls `db.ratify_baseline_section` (the sole
writer of `status='ratified'`) after asserting `version` still equals `target_version` (a stale
gate is refused with `409`, never silently ratified against the old version); reject closes the
approval and leaves the section `observed`.

**`type='profile_ratification'`** (unit D6 `tasks/02`, [ADR 0071](../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) §5,
built 2026-09-01) — the gate that ratifies one **category** of `product_profile_answers` rows at
once (a category has several independently-versioned fields, unlike one `baseline_sections` row).
No new column, no new migration. `patch_data` carries `{product_profile_id, category,
target_versions}` — `target_versions` is `{field_key: version}` at gate-open time, not a single
shared version. Opened automatically by `api_ingest_profile_answer` (`_maybe_open_profile_ratification_gates`,
best-effort, idempotent via `db.find_open_profile_ratification`) once every required field in that
category is answered — there is no separate "open ratification" route, unlike `section_ratification`.
Unassigned by default, admin-resolvable — no persona/approver restriction (spec Step 5). Resolved
through the existing `POST /api/approvals/{id}/approve|reject`: approve calls
`db.ratify_profile_answers` (the sole writer of `status='ratified'` on this table) once per
`target_versions` entry, refusing (silently skipping) any field whose `version` has moved since the
gate opened; reject leaves every row `observed`.

**Staleness columns** (added by revision `0025`, unit D3 / spec [phase-d/12](../../specs/phase-d/12-staleness-propagation/spec-plan.md),
set **only** on `section_ratification` rows): `section_text_snapshot` (text NULL — the section body
as signed, written by `db.set_ratification_snapshot` right after `ratify_baseline_section`) ·
`section_snapshot_version` (integer NULL — the `version` signed against, self-contained record;
`baseline_sections` overwrites `text` in place so the row must carry its own copy, VD3) · `stale`
(integer NOT NULL default `0` — **monotonic `0 → 1`**, set by `agent_monitoring/staleness.py::recompute_section_staleness`
and by **nothing else, ever**; ADR 0039 — nothing quietly clears a decision) · `stale_against_version`
(integer NULL — the section `version` that staled the row). `recompute_section_staleness` is
**deterministic platform logic, not an agent** (VD7): called from `api_ingest_baseline_section`
**only** when `upsert_baseline_section` bumped the version (best-effort — a recompute exception never
500s the ingest), it flags each resolved ratification signed against an older version and opens **one**
fresh `section_ratification` gate per staled persona (`persona`/`assigned_to` copied, `supersedes` =
the staled approval id in `patch_data`; idempotent via `db.find_open_section_ratification`). The
resolved row is **flagged, never reopened** (ADR 0035 — it is the persona's record); re-ratification
is a new approval. `GET /api/approvals?stale=true` surfaces the flagged rows;
`GET /api/approvals/{id}/delta` returns a `difflib` prose diff of the snapshot vs current text plus
D2's `get_section_artifacts`. **No enforcement anywhere** — surfaced, not blocked (ADR 0039).
`db.set_ratification_snapshot` / `mark_ratification_stale` / `list_resolved_section_ratifications` /
`find_open_section_ratification`, `list_approvals` gains a `stale` filter.

**`section_ratification`, `persona='sre_ops'`** (unit D4, spec [phase-d/14](../../specs/phase-d/14-release-signoff/spec-plan.md),
[ADR 0073](../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md) /
[ADR 0074](../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md)) —
the only `section_ratification` persona that narrows the otherwise-self-service rule above. On open
(`POST /api/baseline/sections/{id}/ratification {persona: "sre_ops"}`), `api_open_section_ratification`
resolves `assigned_to` via `_resolve_org_persona_assignee(conn, org_id, "sre_ops")` (the same
`org_personas` + admin-substitute lookup `cloud_change` uses, generalized from
`_resolve_cloud_change_assignee`). On resolve, `_require_section_ratification_approver` — called from
`approve_approval`/`reject_approval` before dispatch, mirroring `_require_cloud_change_approver` —
refuses (`403`) any caller who is neither the assignee nor an org admin; it branches on
`approval["persona"]`, so every other `section_ratification` persona (01/03/12/10, and 11 under any
non-`sre_ops` persona) stays exactly as self-service as D1 built it.

Opening a gate on **section 11** additionally attaches the org's latest repo-scoped
`audit_reports(kind="reliability")` row (`db.get_latest_audit_report(..., repo_connection_id=...)`,
which the D4 migration made filterable) into `patch_data` as `audit_report_id` +
`audit_report_narrative` — evidence for the signer, rendered read-only in `Approvals.tsx`. This is an
**attach, never a merge** (ADR 0073): it never calls `upsert_baseline_section` and never changes
section 11's own `text`/`version`/`content_hash`. Section 07 reaches `baseline_sections` at all only
via `agent-cli infra-audit --report-baseline` posting `InfrastructureAgent`'s existing narrative
straight through `report-baseline`, gated by a hand-computed `input_digest` over `{cloud, inventory,
drift}` (never the narrative) — it does **not** join `baseline_deriver.BASELINE_SECTIONS`, so it
never gets a second LLM pass. A later version bump to 07 or 11 stales the resolved `sre_ops`
ratification through D3's **unmodified** `recompute_section_staleness` — no D4-specific staleness code.

**`type='cloud_change'`** (unit R7, spec phase-b/22 VD4/VD6 + [ADR 0063](../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md))
— the Track C proposal gate. **No new `approvals` column** (the `type` set is an app constant).
`run_id` → a `pending_approval` run created by `POST /api/cloud-proposals`; `persona = 'sre_ops'`;
`assigned_to` resolved from `org_personas` (earliest org admin as substitute). `patch_data` carries
`{summary, proposal: <ChangeProposal.to_dict()>, pr_url?, assignee_is_substitute, verification?}` —
`verification` is added by `POST /api/cloud-proposals/{id}/verification` (the read-only
`expected_check` `CheckResult`) and never resolves the gate. Approve/reject go through
`_require_cloud_change_approver` (assigned user or any org admin — **not** the dossier-bound
`_require_assigned_or_substitute`); approve records sanction and runs nothing (no on-approve hook,
ADR 0057).

**`type='planning_question'`** (unit D16, spec [phase-d/25](../../specs/phase-d/25-the-clarifying-question-is-a-routed-gate/spec-plan.md), [ADR 0108](../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md))
— the clarifying-question gate. **No new `approvals` column, no migration** (the `type` set is an app
constant — same pattern as `section_ratification` / `cloud_change` / `pr_review` / `seam_change` /
`drift_check`). `run_id` → the dossier-bound `agent-cli plan` run that asked; **one row per distinct
target persona** among the questions (`FeaturePlanningAgent` tags each; vocabulary
`{product_manager, domain_expert}`, an untagged question keeps `persona=NULL`). `persona` records the
*question's* target; `assigned_to` is resolved down VD4's chain — the ratified persona's
`dossiers.claims_json` claim → a `level_1_decision`-eligible signer's claim → `NULL` (org-admin
substitute). `patch_data` carries `{round, stage, questions: [{question, persona, kind?, target_stage?, origin?, why_blocks?, options?: [{text, recommended, flow?, users?, trade_off?}]}], planning_replay_action, planning_replay_argv, answers?: [...], answer_sources?: ["recommendation"|"other_option"|"own_words"], answered_as_substitute?: true}` — `stage` (`"plan"`|`"level-2"`|`"intake"`|`"build"`, unit U16/U19, absent on a legacy row = `"plan"`, never backfilled) is the producing command. ADR 0204 §4's per-question `blocking` flag is retired: every question blocks ([ADR 0218](../../../decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §6). `answers` (one per question, same order) is written on resolve, with `answer_sources` beside it (spec phase-b/88 VD3, [ADR 0239](../../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md) §2) — set by the server by exact text match against that question's options, by all three writers (`_approve_planning_question`, `_reject_planning_question` with the reason as the answer, and `_resolve_duplicate_questions` against the sibling's own questions) — and `answered_as_substitute: true` only when the resolver's **user id** (not the email `resolved_by` stores, fixed 2026-10-01) is neither `assigned_to` nor the dossier's claim holder for the persona (the ADR 0045 admin branch). `questions[].question` is the one key every producer writes — `agent-cli ask` included since 2026-10-01 (it sent `text` before). The approve body stays `{answers}`; no migration. A row answered before 2026-10-01 carries no `answer_sources` (no backfill, VD6). Before any row is created, a question whose persona AND kind are both present is validated as `(stage, persona, kind)` against `agent_monitoring.personas.GATE_QUESTION_ROUTING[stage]` — a triple the row does not admit raises `422` and creates nothing (`_open_planning_question_gates`). Resolved through `POST /api/approvals/{id}/approve` (body `{answers}` — **422 without it**)
or `POST /api/approvals/{id}/decision`: `approve`/`approve_with_conditions` record the answers,
`reject` records `[reason]` as the answer of record and re-runs planning, `kill` abandons the run,
**`recycle` → 422** (VD11). When the run's **last** pending `planning_question` resolves,
`_maybe_resume_planning` writes the merged Q&A to `feature-plans/clarifying-answers/<run_id>.md` and
re-enqueues `plan … --clarifying-answers <file>` via `agent_core.orchestrator.enqueue_job`. Rounds
are surfaced (`patch_data.round`, one past the highest already opened for the dossier), never capped
(VD8). Every `approve`/`reject` also appends one deterministic entry to the dossier's Feature Brief (unit U16, `_append_gate_question_brief` — the same `append_dossier_feature_brief` mechanism unit U15 built, never a parallel ledger); a resolved row with no stashed replay action/argv is a legitimate no-re-run shape — `_maybe_resume_planning` enqueues nothing unless at least one resolved row on the run stashed a replay, and the local-`--repo-path` refusal is unchanged. Store helpers `create_planning_question_approval` / `find_planning_question_approvals`.

**Unit A7 ([ADR 0114](../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§4, spec [phase-3/07](../../specs/phase-3/07-plain-language-layer-and-agent-proposed-options/spec-plan.md)
`tasks/03`–`04`):** a question entry MAY additionally carry `options: [{text, recommended}]` —
`FeaturePlanningAgent`'s Format A may offer two to four plausible answers per question, marker `*
<option>` (never `-`, which the parser already reads as a new question — Review Note 2), at most one
suffixed `(recommended)`. A question with no option lines keeps exactly `{question, persona}`, no
`options` key (VD9). `_open_planning_question_gates` passes `questions` through unchanged — options
ride `patch_data` for free. **The resolve contract is completely unchanged**: `answers`/the two 422s/
`recycle`'s refusal are untouched by this addition. The SPA (`Approvals.tsx`'s `planning_question`
branch) renders each option as a control beneath that question's answer box; clicking one **fills**
`answerDraft[i]` and nothing else — the box still starts empty, `approveBlocked` is unaffected, and
the reviewer may edit before approving. Since [ADR 0239](../../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md) §1 (spec phase-b/88) every question carries one
recommendation: a choice question two to four options with exactly one marked, an open-ended
question exactly one option — the proposed answer, marked. The rule lives once in
`GATE_QUESTION_RULES_TEXT`; intake's `decisions_needed` uses the same `{text, recommended}` shape. A
question that arrives without one still opens.

**Spec phase-b/98 ([ADR 0263](../../../decisions/0263-each-question-option-carries-its-workflow-diagram-and-two-lines-written-by-the-same-call-that-writes-the-question.md), 2026-10-12) — the option's diagram:** an option MAY also carry
`flow` (a plain-text workflow diagram, ≤48 wide asked, stored as written — never cut, wrapped or
stripped), `users` (one line, "Before: … After: …") and `trade_off` (one line) — asked on every
option since [ADR 0269](../../../decisions/0269-every-question-option-carries-its-workflow-diagram-the-only-when-rule-is-reversed.md) (2026-10-15), still optional when parsed (rules in `GATE_QUESTION_RULES_TEXT`). Writers: intake (JSON keys; a non-string is dropped with a
warning, `""` dropped), Feature Planning (line format: `users:` / `trade_off:` lines and a
```` ```flow ```` fence indented under the option; inside a fence no line is a question, option or
heading), `agent-cli ask --questions-file`. An option without them keeps exactly `{text,
recommended}`. Nothing on the server reads them; the panel (`DecisionPanel.tsx`) draws them.

**`type='ui_review'`** (unit D17, spec [phase-d/26](../../specs/phase-d/26-ui-review-and-security-compliance-gates/spec-plan.md) `tasks/02`+`tasks/03`, [ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §3/§4)
— the UX Designer's sign-off on the diff a Feature Build **produced** (distinct from `ux_intent`,
which is a packet ratifying the *input* intent — VD4). **No new `approvals` column, no migration, no
packet type** — same app-constant `type` pattern. `run_id` → the **build** run (not the dossier's
`primary_run_id`, so `_ui_review_dossier` reads `patch_data.dossier_id` to locate the dossier).
`persona` is always `ux_designer`; `assigned_to` = the dossier's `ux_designer` claim, or `NULL`
(org-admin tier-1b substitute). `patch_data` carries `{dossier_id, pr_url, matched_paths}` — the
UI-touching paths the frozen `agent_core.ui_touching` rule matched, so the reviewer sees why they
were asked. Opened by `cmd_build` (`db.create_ui_review_approval`) after the draft PR,
**only when** `ux_designer` is ratified **and** `diff_is_ui_touching(changed_paths_in_patch(result.patch))`;
`cmd_build` then returns non-zero. Resolved through
`/approve` or `/decision`: `approve`/`approve_with_conditions` (`_approve_ui_review`, gated by
`_require_ui_review_approver`) record the sign-off and pass Implementation — **no merge gate since
[ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)** (`feature_build_pr` rows are historical only; the GET dossier `merge_gate_ledger`
field is removed);
`reject`/`kill` (`_reject_ui_review`) create none, leave the PR draft, and post the reason to the PR
as an ADR 0013 blocker via `_post_pr_rejection_blocker` (the one poster, shared with
`reject_approval`'s generic path); **`recycle` → 422** (no independently re-invokable producer for
the held diff — the `planning_question` precedent). **Not** in `DOSSIER_GATE_TYPES` and **not** in
`RATIFIED_PERSONA_APPROVAL_GATE`, so `_maybe_open_closing_gate`'s pending-gate set is unchanged (VD5
— no cross-gate blocking).

**`org_personas`** (added by revision `0023`, unit R7 / ADR 0063) — one row per `(org_id, persona)`
(composite PK): the org-scoped persona slot the SRE/Ops `cloud_change` approver lives in.
`org_id` · `persona` (`'sre_ops'` in v1; since ADR 0151 §2 / spec phase-d/30 VD3 also `'tech_lead'`, `'product_manager'`, `'architect'` — the owner of a gate with no dossier; no migration, the column is untyped) ·
`user_id` (a current member of `org_id`) · `assigned_by` · `assigned_at`. Written by
`POST /api/orgs/{id}/personas` (admin-only; upsert; an `sre_ops` assignment re-points pending `cloud_change` gates), read by
`GET /api/orgs/{id}/personas`. Store helpers `set_org_persona` / `get_org_persona` /
`list_org_personas` / `reassign_pending_cloud_change_approvals`.

**`org_runtime_config`** (added by revision `0026`, unit P7 / [ADR 0065](../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md))
— one row per `org_id` (`org_id ≡ tenant_id`): the hosted-DB per-org runtime routing config that
replaces a hand-edited `config/tenants.json` entry on the hosted path. `org_id` PK · `deployment_model`
dropped by revision `0057` (unit R19, [ADR 0149](../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md), spec phase-d/30 `tasks/04`, 2026-09-17) — there is no more
company-wide deployment-mode switch · `cloud_provider`
(`azure｜aws｜gcp`, nullable, DB `CHECK`) · `key_vault_uri` / `secrets_manager_arn` /
`secret_manager_project` — the per-cloud secret-store **binding reference** (an
[ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) reference
resolved by `agent_core/secrets.py::SecretResolver` at run time, **never** a plaintext credential;
exactly one is non-null and matches `cloud_provider`, enforced in the write path) ·
`github_installation_id` (nullable int) · `ado_organization` / `ado_project` (nullable — the Settings **Azure Pipelines** connection, read by the hosted pipeline audit; no longer a ticket lookup key, [ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)) ·
`updated_at` / `updated_by`. Deliberately **no** `codebase_map_uri` / `constitution_uri` — a hosted
org's artifacts come from the per-run cache (ADR 0015). Written by
`PUT /api/orgs/{id}/runtime-config` (admin-only, ADR 0045; validates the `cloud_provider` literal
set, the binding↔provider match, and rejects a token-looking binding value), read by
`GET /api/orgs/{id}/runtime-config` (any member — display open, ADR 0037 — the SPA settings view).
Store helpers `get_org_runtime_config` / `upsert_org_runtime_config`.

`expected_repo_count` (added by revision `0054`, unit U3 / [ADR 0139](../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md)
VD1) — nullable `INTEGER`, DB `CHECK (expected_repo_count IS NULL OR expected_repo_count >= 1)`.
`NULL` until an admin answers "how many repositories make up your product?"; no cap, no maximum.
Written **only** by its own dedicated `PUT /api/orgs/{id}/expected-repo-count` (admin-only) through
`set_org_expected_repo_count` — deliberately not folded into `upsert_org_runtime_config`'s
full-replace shape, since the cloud runtime-config form submits its whole body without this field
and a full replace would null it out on every unrelated save. `GET .../runtime-config` returns it
alongside a server-computed `repos: {declared, connected, read, all_read}` (VD2, `repos_readiness`
in `agent_monitoring/api/_helpers.py`) — one pure function, so Settings and the Product page can
never disagree on the count.

**`org_cloud_grants`** — **✅ built, revisions `0031` + `0032` + `0033` + `0034` + `0035` + `0038`, units R12 + R13 + R14 + R16**
(R12 `tasks/01`, `tasks/04`, 2026-09-03; R13 `tasks/01`, 2026-09-03; R14 `tasks/01` + `tasks/02`, 2026-09-04;
R14 `tasks/03` adds response-only derived evidence fields, no migration, 2026-09-04;
R16 `tasks/01`, revision `0038`, 2026-09-04 — see below)
([phase-b/30](../../specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) VD1,
[ADR 0078](../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md))
— one row per `(org_id, cloud)`, the record of a customer's **federated, read-only** grant into
their own Azure / AWS / GCP account. `org_id` + `cloud` (`azure｜aws｜gcp`, DB `CHECK`) composite PK ·
`audience` (opaque, unique, **nullable**) / `external_id` (opaque, nullable) — for **aws and gcp**
grants both are minted server-side from a CSPRNG at creation and **never derived from `org_id` or
anything else guessable**, since a predictable external id reopens the confused-deputy problem they
exist to close (VD6); for an **azure** grant both are `NULL` (VD6a,
[ADR 0080](../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§3) — an Entra managed-identity federated credential takes the fixed audience
`api://AzureADTokenExchange` and can carry no per-org claim at all, so storing a minted-but-inert
value would leave a security-shaped field that does nothing. Azure isolation is instead the customer
tenant boundary, their admin consent, and their own role assignments · `feature_scopes` (the
granted subset of `infra_read` / `observability_read` / `pipeline_read`; `pipeline_read` is
**AWS-only** — Azure Pipelines is ADO+PAT and GitHub Actions is an App token, neither on a cloud IAM
plane) · the per-cloud binding **references** `aws_role_arn`, `gcp_workload_identity_provider`,
`gcp_service_account_email`, `azure_tenant_id`, `azure_consent_status`, and — revision `0032`,
`tasks/04` — `azure_subscription_id`, `azure_resource_group`,
`azure_log_analytics_workspace_id`, the scope the customer's admin assigned the granted roles
at. `0031` gave the azure grant enough to *mint a token* in the customer's tenant but not
enough to *read anything with it*: an ARM read needs a subscription + resource group and a
Log Analytics read needs a workspace, so without them the validator had no scope to probe and
the consent artifact had nothing to interpolate into `--scope`. They are the Azure equivalent
of `aws_role_arn` — values the admin pastes back, all nullable until they do · `status`
(`pending｜active｜invalid｜check_failed｜revoked`, DB `CHECK`, `check_failed` added by
revision `0033`, unit R13, ADR 0081 §2) · `last_validated_at` / `last_error` ·
`created_at` / `updated_at` / `updated_by`.

**Revision `0033` (unit R13, ADR 0081 §1) — durable validation evidence.** Four JSON-text
columns carry the full `validate_*_grant` outcome, not just its lifecycle summary:
`validation_checks` (array of `{check, ok, checked, detail}` — and, on a **failing** check,
`failure_class` and, for `service_disabled` only, `remediation`; unit R13 `tasks/02`; plus a
`region` key on each AWS `read:<scope>` entry since unit R16 `tasks/01`, ADR 0087 §3), NOT
NULL default `[]`), `validation_warnings` (array of strings, NOT NULL default `[]`),
`write_capable_roles` (array of strings, NOT NULL default `[]` — Azure-only in practice,
but the column is generic), and `validation_failure_class` (nullable — the one top-level
[connector failure class](#connector-failure-taxonomy) for the outcome: `NULL` on a clean
`active` grant, `over_privileged` when a grant activated but grants more than asked,
otherwise the class of the decisive failure; written by `tasks/02`, `NULL` on
`check_failed` because a platform-side failure is not typed into the connector taxonomy).
Plus `validation_raw_error` (the provider's unedited text, or our own platform-error text
on `check_failed`) and
`validated_by` (the actor). Two timestamps: `last_validated_at` keeps its pre-`0033`
meaning — the last time real evidence was recorded, i.e. the customer's cloud actually
answered (`active`/`invalid`/`pending`) — and the new `last_check_attempted_at` moves on
**every** validate call, `check_failed` included. `set_org_cloud_grant_validation`'s
`checks=None` (the `check_failed` write) is what tells the store to advance
`last_check_attempted_at` alone and leave the evidence columns and `last_validated_at`
untouched (VD3 — a `check_failed` never clears prior evidence); any other call passes
`checks=[...]` (real, possibly empty) and overwrites all of it. `get_org_cloud_grant` /
`list_org_cloud_grants` deserialize the three JSON-array columns and return `[]`, never
`None`, for a grant validated before `0033` or never validated.

**Revision `0034` (unit R14, ADR 0082 §2) — the pre-flight readiness declaration.** One
nullable text column `preflight_can_create_identity` (`yes｜no｜unknown`, or `NULL` = not
declared — the scripted API path never asks, and *I don't know* is the deliberate
first-class `unknown`). Self-reported and **unverifiable at connect time by design** —
there is no access to the customer's cloud yet — so it is a routing input (self-serve vs
delegated, `tasks/02`), never a gate: a wrong `yes` lands in the ordinary
`principal_not_found` failure path. Set by `POST …/cloud-grants` (before the audience is
minted) and mutable by a later `PATCH …/cloud-grants/{cloud}` — an admin who answered
`unknown` and then learns they can create the identity must not have to delete the grant
(which re-mints the audience, VD2) to move to the self-serve flow. `upsert_org_cloud_grant`
takes it keyword-only and writes it on both INSERT and the `ON CONFLICT` update.

**Revision `0035` (unit R14, ADR 0082 §3, spec phase-b/32 `tasks/02`) — the delegated cloud
step.** Seven nullable text columns holding the one active delegation link per grant:
`delegation_jti` (the link's id, matched against the token's `jti` every request — `NULL` =
no active link), `delegation_recipient` (who the admin says they sent it to — free text, we
do not mail it), `delegation_issued_by` (the admin's user id — but actions under the link
are attributed to `delegation:<jti>`, not to them), `delegation_issued_at` /
`delegation_expires_at` (the 14-day window), `delegation_opened_at` (`NULL` until the
recipient first loads the grant under the link — first-open, not last), `delegation_revoked_at`
(set on an immediate revoke, which also clears `delegation_jti`). Written **only** by three
new keyword-only helpers — `set_org_cloud_grant_delegation` (issue / re-issue: fresh `jti`,
resets `opened_at`/`revoked_at`), `mark_org_cloud_grant_delegation_opened` (idempotent),
`revoke_org_cloud_grant_delegation`. **`audience` and `external_id` are in none of those statements**, so issuing or
re-issuing a link never re-mints them (VD2). `_cloud_grant_body` exposes the wait state as
`grant.delegation` (`recipient｜issued_by｜issued_at｜expires_at｜opened_at｜revoked_at｜active`,
or `null` — never the `jti` or the token). Enforced server-side by
`api.py::_authorize_cloud_grant_action`: the capability reaches exactly the single-grant
read, `…/template`, paste-back `PATCH` (scope/pre-flight changes refused with `403`) and
`…/validate` for its own `(org, cloud)`, checked against the row every request so a revoke
or re-issue lands within the same cycle; a delegation JWT on any other route is a `401`
(`get_identity` — it is not a PAT hash). `POST｜DELETE …/cloud-grants/{cloud}/delegation`
issue and revoke it (admin-only + CSRF).

**Evidence-panel derived fields (unit R14 `tasks/03`, 2026-09-04, ADR 0081 §5) — response
only, no new column.** `_cloud_grant_body` adds `validation_denial_is_evidence` (top-level
bool) and a `denial_is_evidence` bool on every entry of `checks[]`, both computed by
`agent_core.connector_failures.is_evidence_of_least_privilege` (the [failure
taxonomy](#connector-failure-taxonomy) owns the rule). This is the single place that judgment is
made: the evidence panel in `components/ConnectCloud/` reads the booleans and never
re-derives the rule or matches a provider message. `CloudGrant` / `CloudGrantCheck` in
`frontend/src/types.ts` declare them. `CloudGrantCheck` also carries an optional `region`
(unit R16 `tasks/03`) — the panel groups the AWS check list by it.

**Revision `0038` (unit R16, ADR 0087 §1/§2/§3, spec phase-b/34 `tasks/01`) — the AWS
region list.** One nullable text column, `aws_regions` (comma-separated, matching
`feature_scopes`'s existing storage convention on this table) — AWS-only in practice, NULL
for `azure`/`gcp` rows, no `CHECK` constraint needed. Written through the same
read-merge-write PATCH path as `aws_role_arn` (`CloudGrantUpdateRequest.aws_regions:
Optional[List[str]]`), with its own list<->comma-string merge in `api_update_cloud_grant`
since it is not a scalar reference field: `None` keeps the stored value, an empty list (or
one containing only blanks) explicitly clears it back to `NULL`. `_cloud_grant_body`
exposes it as `aws_regions: string[]`, `[]` when unconfigured. `CloudCredential` (unit R12,
`agent_core/cloud_credentials/`) gains a matching `regions: tuple` field, populated only
by `_aws_adapter` via the new `parse_aws_regions` helper — empty and unused for GCP/Azure,
neither of which is region-partitioned (ADR 0087 §*Consequences*).

**An empty/unconfigured `aws_regions` blocks, on both validate and read — never a silent
fallback** (VD2). `validate_aws_grant`'s signature moved from `region: str` to
`regions: List[str]`; an empty list short-circuits to a single `region_configured` check
(`ok: false`) before any exchange is attempted, and `AGENT_AWS_REGION`/`"us-east-1"` are
never consulted anywhere on this path — that fallback chain is fully removed from
`agent_monitoring/api/`'s three read-region call sites
(`_remediation_reference_fields`, the CloudFormation quick-create URL builder, and
`api_validate_cloud_grant`), all three now reading the grant's own `aws_regions` instead
(the quick-create URL, which needs *a* region to open the console in, `400`s with a
named-fix message when none is configured — matching the route's existing
`CloudCredentialError` -> `400` pattern). `AGENT_AWS_REGION` is unchanged and keeps
resolving one region for the **non-federated** `SecretResolver` path only
(`aws_resource_query.py` / `pipeline_query_aws.py` / `cloudwatch.py`'s `else:` branches,
untouched by this revision — that fan-out is `tasks/02`).

**`validate_aws_grant` probes every `(scope, region)` pair independently** (VD3): the (b)
per-scope read loop now iterates every configured region for each granted scope, appending
one `read:<scope>` check per pair (each carrying a `"region"` key, additive to migration
`0033`'s existing `validation_checks` shape — no new column). Checks (a) exchange, (c)
`trust_policy_bound_to_this_grant`, and (d) `least_privilege` stay exactly as they were —
single checks regardless of region count, since they are properties of the role, not of a
region (IAM being global, the first configured region reaches it for (c)/(d)). **Activation
(VD4) is decided only after the full probe loop**: the grant reaches `active` once every
granted scope has succeeded in at least one region — a scope with zero passing regions is a
hard failure, one with a mix of passing/failing regions still activates, its failing
region's check recorded as `ok: false` evidence (the same spirit as VD5(d)'s existing
over-privilege-still-activates precedent).

**A pre-`0038` AWS grant is not automatically usable** — `aws_regions` is `NULL` on every
grant created before this revision, and there is deliberately no backfill from the old
`AGENT_AWS_REGION`/`us-east-1` default (that default may have been silently wrong all
along). It reads as unconfigured, and validate blocks, until an admin sets a region.

**The read path fans out across `CloudCredential.regions`, and every row/run carries its
source region** (unit R16, ADR 0087 §4, spec phase-b/34 `tasks/02`) — response shape only,
no new column. `LiveResource` (`agent_core/integrations/cloud_query.py`, shared by all
three clouds' resource adapters) and `Pipeline`/`PipelineRun`
(`agent_core/integrations/pipeline_query.py`, shared by all three CI systems) each gain a
`region: Optional[str] = None` field — `None` for Azure/GCP and for GitHub Actions/Azure
Pipelines, which stay entirely out of scope. On a federated grant, `aws_resource_query.py`
and `pipeline_query_aws.py` loop sequentially over `federated.regions`, tag every returned
item with its region, and continue past a single region's failure — the call raises only
if every configured region failed (mirroring `validate_aws_grant`'s VD3/VD4 aggregation
shape). The non-federated `SecretResolver` branch in both files is untouched: still one
region, one client, `region=None` on every returned item (the field's own default, not a
behavior change). `cloud_query.py`'s and `observability/base.py`'s frozen dispatch
signatures (`query_live_resources`, `query_observability`) gained no parameter — the
fan-out lives inside each adapter (ADR 0079 §3).

`observability/cloudwatch.py::query_cloudwatch` does **not** fan out — ADR 0068 bounds an
incident-enrichment query to one call per alert. `alert_ref` today is a bare CloudWatch
Logs log-group-name string (no inbound receiver exists yet to carry a region-bearing alert
payload — A2/phase-3/03 is not built), so on a federated grant it uses
`federated.regions[0]`, with a code comment naming `AlarmArn` as the field a future payload
object would thread a real region through. `ObservabilitySignal`/`ErrorEvent`
(`observability/base.py`) gained no field — one call, one region, nothing to tag per-row.

**The connect panel writes `aws_regions` and reads the `region`-tagged checks** (unit R16,
ADR 0087 §2/§3, spec phase-b/34 `tasks/03` — **UNIT R16 COMPLETE**). No contract change:
`CloudGrantUpdateRequest.aws_regions` and the `region` key on `validation_checks` entries
both already exist server-side (`tasks/01`). `frontend/src/types.ts` adds an optional
`region` to `CloudGrantCheck`; `components/ConnectCloud/`'s AWS card renders a
closed-list region multi-select (`AWS_REGION_CHOICES`) that PATCHes `{ aws_regions }`,
blocks the Verify step until ≥1 region is saved (via `grantStep`), and groups
`ValidationReport`'s check list by `region`. `AWS_REGION_LIMITATION_COPY` is deleted.

**`check_failed` is reachable only from an exception raised inside our own process**
(ADR 0081 §2, VD2) — never from anything the customer's cloud answered. The discriminator
is structural, enforced in `agent_core/cloud_credentials/`: each `validate_*_grant`'s
`except ImportError: raise` guards (around the exchange step and each scope read) let a
missing optional SDK propagate instead of being swallowed into `invalid`; every other
exception a cloud SDK can raise is still caught internally and turned into a normal
`invalid`/`pending` outcome with its own evidence. `POST …/cloud-grants/{cloud}/validate`
wraps the call to `cloud_credentials.validate_*_grant` in its own `try/except` — anything
that escapes that call is, by construction, a platform-side failure, and is persisted as
`check_failed` with `checks=None`.

**No column holds a credential, on any cloud** — `0032`'s three Azure columns included: a
subscription GUID is not a secret and authorizes nothing without the consent and role
assignments that live in the customer's own tenant. The same
[ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) rule
`org_runtime_config`'s binding columns carry, but stronger: under ADR 0078 there is no customer
credential in existence to store. Every cloud call runs on a token minted at use time by
`agent_core/cloud_credentials/` and expiring within the hour.

**A new table, not columns on `org_runtime_config`** (VD1): `upsert_org_runtime_config` is a
documented **full-replace** upsert, so a partial write from the settings panel would silently clobber
grant fields; a grant has a lifecycle (`pending → active｜invalid → revoked`) a static routing row has
no concept of; and columns would force one cloud per org against
[ADR 0036](../../../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md).
The two stores stay side by side —
[ADR 0078](../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§6 keeps `org_runtime_config`'s secret-store bindings in use for everything outside cloud IAM.

`status == "active"` is set **only** by a passing `POST …/cloud-grants/{cloud}/validate` — never by
an admin's claim that they consented, and never by a scheduled sweep (VD4: validation is at connect
and on first use per run; a periodic re-check is the poller
[ADR 0068](../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
forbids). **`DELETE /api/orgs/{org_id}/cloud-grants/{cloud}` *is* the org's cloud disconnect — there
is no cascade off a repo disconnect** (VD9): this table is org-scoped while `delete_repo_connection`
is repo-scoped, so cascading there would destroy a multi-repo org's grant as a side effect of
disconnecting one repository. Deleting the row removes **our** record and revokes nothing in the
customer's account; only they can do that, and the delete response says which action is still theirs
(VD7).
Store helpers `get_org_cloud_grant` / `list_org_cloud_grants` / `upsert_org_cloud_grant` /
`delete_org_cloud_grant` / `set_org_cloud_grant_validation` / `set_org_cloud_grant_delegation`
/ `mark_org_cloud_grant_delegation_opened` / `revoke_org_cloud_grant_delegation`, paired
across both backends (the SQLite implementation lives in `db_sqlite.py`, not `db.py` —
`db.py` is only the backend router, ADR 0007). `set_org_cloud_grant_validation`'s signature grew keyword-only
in `0033`: `checks` / `warnings` / `write_capable_roles` / `failure_class` / `raw_error` /
`actor`, all optional — `checks=None` is the `check_failed` sentinel described above.

**The AWS artifact carries per-grant names, and its template has a signed public URL**
(unit R13 `tasks/03`, [ADR 0084](../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)).
`render_aws_combined_template` (unit R17, `tasks/01`, [ADR 0090](../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
§1, replaces the former single `render_aws_cloudformation_template`) names the IAM role
`VyomGridFederatedReadRole-<first 8 chars of external_id>` (and the quick-create stack the
same) — derived from the grant, never customer-chosen, and **never read back as a key**:
`validate_aws_grant` parses whatever ARN the customer pasted (`aws_role_arn`), so a grant
deployed under the old bare name keeps validating (no schema change, no column, no
migration — the name is not stored anywhere it is looked up). `GET …/cloud-grants/aws/template`
requires `?account_state=new|existing` (no silent default, `400` if omitted): `new` returns
`render_aws_combined_template`'s single-stack artifact plus a `quick_create` block
(`console_url`, `template_url`, `stack_name`, `expires_in_seconds`); `existing` returns
`render_aws_role_template`'s role-only artifact (the account's OIDC provider ARN as a template
`Parameter`, since IAM permits exactly one provider per URL per account) plus
`add_client_id_command`/`list_providers_command` instead of `quick_create`. The combined
template itself is served at `GET /api/cloud-grant-templates/aws`,
a **public** route gated by a signed `token` query param (`auth.create_cloud_template_token`,
HS256 over `session_secret`, `purpose`-scoped, ~30 min, **no audience in it** — that stays in
the body). Re-issuing mints a new token only; `audience` and `external_id` on the grant row
are untouched (ADR 0082 §1). A CloudFormation `AlreadyExistsException` still classifies
`resource_conflict` (the taxonomy row above), presented as ours to resolve.

The **execution runtime** reads this store over a separate path, `GET /api/runtime/tenant-config`
(unit P7 task 02, ADR 0065 §3) — scoped-PAT via `get_identity`, a `TenantConfig`-shaped body
(`agent_core/models/tenant.py`), `repos` derived from the org's `repo_connections`, `environment`
carrying the binding **reference** only. **`repo_connection_ids`** (unit R19 tasks/05, VD11) is a
new parallel array, same order as `repos`, built from the same `repo_connections` loop (its one
reader, the ADO webhook, was retired by [ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md); the field stays on the wire, currently unread).
`?tenant_id=`｜`?repo=`｜`?installation_id=` selectors resolve another key to an org via
`db.find_org_id_by_repo_full_name` / `find_org_id_by_installation_id` (both cross-org), which must still
be the caller's own org (else `403`/`404`). The `?ado_project=` selector and the `TenantConfig`
`ado_organization` / `ado_project` fields were removed with the ticket chain. `TenantConfig` is otherwise
unchanged on disk and stays the wire shape; `TenantRegistry` resolves through this endpoint when
`AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` are set (cached per process), the JSON file
otherwise — behind its **unchanged** `lookup_by_*` signatures, no caller changed.

The SPA-facing `GET /api/tenants` (unit P7 task 04, spec § API Contract) is a **deliberately
narrower projection** of the same source — `[{tenant_id, repos[], cloud_provider}]` (`deployment_model`
dropped, unit R19, 2026-09-17) and nothing else. It carries **no** secret-store binding
(`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project`) and no credential:
the list has no per-tenant isolation and `tenant_id` is not an authorization decision
(ADR 0065 §6). It resolves through `TenantRegistry.list_tenants()`, so it is the file
entries on the local-dev / self-hosted path and `[]` on the hosted path, where the SPA's
org switcher (`org_id ≡ tenant_id`, VD1) is the tenant switcher instead.

`TenantRegistry` **fails loudly on a contradictory or broken config** (unit P7 task 03,
ADR 0065 §5), raising `TenantRegistryError` and naming the offending entry: file path — an
unreadable/invalid JSON registry, a malformed entry, or a repo / `github_installation_id` /
`tenant_id` mapped to more than one tenant, all at construction, not at first webhook; hosted
path — `lookup_by_tenant_id` (an identity already asserted on the job argv) that the API will
not confirm. A genuine discovery miss (unknown repo/installation against a valid, possibly-empty
registry) still returns `None` → caller `404`. `tenant_id` is never an authorization decision
(ADR 0065 §6) — this only makes the scope value trustworthy; enforcement is phase-b/10.

<a id="connector-failure-taxonomy"></a>
**Connector failure taxonomy** (`agent_core/connector_failures.py`, unit R13 / spec
[phase-b/31](../../specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md)
`tasks/02`, [ADR 0081](../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
§3–§5) — a **frozen, connector-generic** enum, `FailureClass`, of exactly ten members:
`not_propagated`, `service_disabled`, `permission_denied`, `principal_not_found`,
`resource_conflict`, `scope_mismatch`, `over_privileged`, `input_invalid`, `platform_error`,
`unclassified`. Nothing in the enum or its docstrings names a cloud — the ticketing, docs
and observability connector families adopt it unchanged. Adding a member later is ADR-free;
**changing what a member means is not** (VD4 — R15's remediation behaviour and customer copy
both key on it). One deterministic `classify(FailureObservation) -> FailureClass` maps a
structured observation (provider key, operation, the provider's own structured error code,
HTTP status, message text) to a class, **matching the provider's structured code before any
message-text fallback**; per-cloud code/text tables are registered from
`cloud_credentials/` via `register_provider_failures` and are the only place a cloud is
named. `classify` never runs in `validate_*_grant` — each validator builds a
`FailureObservation` at its existing failure sites (`classify_cloud_failure(cloud, op, exc)`)
and records the class on the failing check. **`is_evidence_of_least_privilege(x) -> bool` is
the security-gating predicate**: `True` for `permission_denied` **only** — never for
`service_disabled` (byte-identical on an over-privileged account, so it proves nothing —
ADR 0081 §5), never for `unclassified`. Deterministic and unit-testable; **no `LLMClient`,
no model** (VD5 — R15 explains, this unit adjudicates). `unclassified` stays reachable by
construction (no default-to-nearest-match); the surface then shows the provider's exact
text, unedited. Exposed on the wire as `CloudGrantValidation.failure_class` (validate
response) and `CloudGrant.validation_failure_class` (stored, the grant row) plus per-check
`failure_class` / `remediation` inside `validation_checks`.

<a id="connector-remediation-guide"></a>
**T1 Guide** (`CloudGrantValidation.remediation`, unit R15 / spec
[phase-b/33](../../specs/phase-b/33-connector-remediation-pass/spec-plan.md) `tasks/01`,
[ADR 0083](../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)) —
present on a `POST …/cloud-grants/{cloud}/validate` response for a **non-`active`,
non-`check_failed`** outcome, else `null`. **Not stored** (no column): a per-attempt aid tied
to clicking Verify — R13's classified evidence on the grant row is what persists. Shape
(`CloudRemediationGuide`, all fields server-set): `failure_class` (echoed from R13, never the
model's), `explanation` (plain text — a bounded slot the model may fill; for `unclassified`
it is the provider's raw text **byte-equal**), `command` (`string｜null` — from the KB, or a
guarded one-line model proposal, or none; a template/policy-shaped string is dropped),
`retry_offered` (`bool`), `provenance` (`knowledge_base｜model_proposal｜unavailable`),
`unrecognised` (`bool` — `true` only for `unclassified`), `steps` (`string[]` — a
deterministic per-class list, never model-authored — VD11). Produced by
`agent_core.connector_remediation.guide(...)`, input-gated to ADR 0083 §2's six fields;
telemetry lands in `model_pass_telemetry` (above).

<a id="connector-remediation-t2-t3"></a>
**T2 re-render + T3 escalation** (`CloudGrantValidation.t2`/`.t3`, unit R15 / spec
[phase-b/33](../../specs/phase-b/33-connector-remediation-pass/spec-plan.md) `tasks/03`,
ADR 0083 §1/§3/§5) — same presence gate as `remediation` above (else `null`). **`t2`**
(`CloudRendererCorrection`): `corrected_artifact` (`string｜null` — **always** the return value
of `render_aws_combined_template`/`render_gcp_grant_template`/`render_azure_grant_template`,
never model text), `diff` (a unified diff against the artifact the customer ran — may be
empty), `message` (a fixed, deterministic demotion statement, never model-authored). Triggers
deterministically for `scope_mismatch`/`resource_conflict`/`input_invalid` (no model call), or
for any other class when `judge_escalation` returns `verdict == "rerender"`. The grant's
`status` drops to `pending` (`db.set_org_cloud_grant_status` — a lifecycle-only write, distinct
from `set_org_cloud_grant_validation`); `audience`/`external_id` are **never** re-minted.
**`t3`** (`CloudRemediationEscalation`, **ops-facing, no customer action**): `status`
(`escalated｜already_open｜rate_limited｜disabled｜pr_open_failed`), `pr_url` (`string｜null`). Triggers
only on `judge_escalation`'s `verdict == "renderer_bug"` — the model may judge that the
platform's own renderer is wrong, never that a `FailureClass` is wrong (Review Note 2), and
never authors the fix itself (Review Note 3): the PR carries one evidence-only markdown commit
(`docs/status/connector-remediation-escalations/<signature>.md`), never a renderer code diff.
The git/`gh` publish is behind `api.py::ConnectorEscalationPublisher`, **off unless
`AGENT_PLATFORM_ESCALATION_PUBLISH` is set** ([ADR 0089](../../../decisions/0089-the-t3-escalation-git-gh-side-effects-are-an-injectable-publisher-off-by-default.md)):
with it off, `status == "disabled"`, the evidence and dedup/rate-limit run but nothing is
pushed and no approval row is created. The enabled publisher writes in a throwaway `git
worktree` and path-scoped-adds the one file — never this checkout's own HEAD/index.
Dedup + rate-limit live in two additive, migration-free query functions —
`db.find_open_connector_escalation` / `db.count_recent_connector_escalations` — that scan
`approvals.patch_data` for the `"source": "connector_remediation_escalation"` marker, the
**only** cross-org (non-`tenant_id`-scoped) queries against that table. The escalation itself
is a **second producer of R11's existing `pr_review` approval type** (`db.create_pr_review_approval`,
now accepting optional `persona`/`assigned_to`) — `persona="sre_ops"`, `assigned_to` resolved
via `_resolve_org_persona_assignee` (ADR 0063/0074's org-persona-slot pattern; falls back to the
org's earliest admin as substitute). **No new approval type, no migration.**
`_require_pr_review_escalation_approver` gates `approve_approval`/`reject_approval` to the
assignee-or-admin only when `persona == "sre_ops"`; R11's own (unassigned) `pr_review` rows are
untouched. Approving writes one `connector_remediation_cache` entry (Step 8, Criterion 10) via
the same `RemediationCache` protocol `tasks/02` built — the shared cache **is** the knowledge
base ADR 0083 §4.2 describes as growing over time — and **never merges or deploys the PR**
(ADR 0064): a human does that in GitHub, entirely outside the platform.

**`dossiers`** (added by revision `0007`, phase-d/06 task 02, D5; **re-scoped to the product by
revision `0042`, unit D8 / [ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §2**)
— `id` PK · `tenant_id` (`NOT NULL`) · `product_id` (`NOT NULL`, index; `product_profiles.id`,
resolved via `get_or_create_org_product_profile` — a dossier is a change proposal against **the
product's** baseline, not one repo's. `repo_connection_id` is **dropped**; `POST
/api/orgs/{org_id}/dossiers` (no `repo_id` in the path since ADR 0176; a `pr_url` resolves to its own
connection by `owner/repo`, passed to the job as `--pr-connection-id`). Migration `0042`
backfills each dossier's `product_id` from its old `repo_connection_id → org → product_profiles.id`;
`dossiers` has no unique constraint so — unlike `0040` — **there is no collision pass**, two
dossiers landing on one `product_id` is the intended end state) · `pr_url` (nullable) · `status`
(`open` → `closed`, default `open`) · `primary_run_id` → `runs` (nullable — set once
`cmd_open_dossier`'s Product Understanding/Change Impact/Incident Learning sequencing job has
actually started a run; `NULL` while the job is still queued) · `sections_json` (JSON text, five
fixed keys `01`/`03`/`12`/`11`/`10` per D5's arc42-section scope, each `unstarted` →
`drafted`/`pending_review` → `ratified`, or the partial states `waiting_for_pr`/`waiting_for_build`
when there's no PR yet or no matching Feature Build run found; **unit D10 ([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3)** adds `not_required` — a section whose persona is not in the ratified set, so the close condition stays reachable) · `claims_json` (JSON text,
`{persona: user_id}` — written by admin assignment (`POST /api/dossiers/{id}/assignments`,
phase-b/15 unit S3 / [ADR 0050](../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)),
not self-claim; a value may repeat across personas. **Unit D10** stores the computed + ratified required-persona set under the reserved key `__dossier_meta__` → `{required_personas: {proposed, over_inclusive, over_inclusive_note, ratified, ratified_at, ratified_by, history}}` — no migration was available for a column; every other reader uses `.get(persona)`, and `api_get_dossier` strips the key. **Unit D15 (spec phase-d/23 `tasks/03` step 7)** adds a sibling sub-key, `__dossier_meta__.work_kind` → `{history: [{from, corrected_by, corrected_at}]}` — written by `_record_work_kind_correction` only when the level-1 signer corrects the kind on approve; the corrected value itself lands on the `work_kind` column below, not in this meta blob. `_helpers.split_dossier_claims` / `dossier_persona_claims` / `dossier_required_personas` are the accessors) · `opened_at` · `closed_at` (nullable) · **`work_kind`, `request_text`, `requested_by`** (all nullable, added by revision `0047`, unit D15 / [ADR 0104](../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §1/§2 — the work request. `work_kind ∈ _helpers.WORK_KINDS` (nine values, `other` included, validated in the route, not the Pydantic model); `NULL` on every dossier opened before this task and never backfilled — a pre-D15 dossier has no write-up and inventing one would be a fabricated record. `requested_by` is the acting `Identity` at open time, never a body field. **`tasks/03`:** the level-1 signer may correct `work_kind` on approve — `db.update_dossier_work_kind` writes it directly, never re-running `compute_required_personas`, ADR 0015). **`feature_brief_json`** (nullable `TEXT`,
added by revision `0065`, unit U15 / [ADR 0194](../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md) §1)
— the living, dossier-scoped context document: `{version, drafted_at, drafted_run_id, meaning,
touches: {block_keys, seam_keys, repos, note}, decisions_needed: [{question, options?: [{text, recommended, flow?, users?, trade_off?}], for}],
sources: [{arc42_section, version_read}], appends: [{gate, text, appended_at}]}`. Drafted at intake
by widening `ProductUnderstandingAgent.compute_required_personas`'s single class-A call (no second
LLM call) — the reply's `brief`/`brief_error` keys parse and store **independently** of the persona
set ([ADR 0194](../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md) §2); a
failure leaves the column `NULL` and records `brief_error` in `__dossier_meta__` (the
`suggestion_error`/`heading_error` shape), never blocking intake. `db.get_dossier_feature_brief` /
`set_dossier_feature_brief` (intake, v1) / `append_dossier_feature_brief` (guarded read-modify-write:
bumps `version`, retries once on a lost race, else logs and returns `None` — never raises into a
resolve path, [ADR 0195](../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §1).
`_approve_level_1_decision` appends one deterministic entry on approval (ratified personas, kind
correction, ratified repos, signer) — level-1 stays LLM-free. `GET /api/dossiers/{id}` returns it
verbatim as `feature_brief` (+ `feature_brief_error`); no resolve path reads it (ADR 0039). Never a
packet, never signed, never backfilled. Not a `Section`/correspondence-graph
table — D5 explicitly excludes that fuller [vision/spec-ontology.md](../../../vision/spec-ontology.md)
mechanism; five known, fixed sections live as JSON, not a generic entity table. **Session B (2026-09-23,
tasks/03):** `agent_monitoring.plan_submissions.submit_plan` appends a second, same-call entry inside
the branch that creates a `feature_spec` packet (`gate: "feature_spec"|"level_2"`, prose composed from
the packet's own `summary`/open `decisions_required` rows plus, for level-2, `repo_connection_id` and
the new optional `handoff_packet_id` body field) — the one other producing call ADR 0195 §1's table
names besides level-1's. `GET /api/dossiers/{id}` and `GET /api/runtime/context` (dossier half) both
gained `feature_brief_log` — `_helpers._compose_feature_brief_log(conn, org_id, dossier)`, a read-time
join of `appends[]` + `db.list_dossier_learnings` + `dossier_gate_approvals`'s resolved rows in
timestamp order, one degraded-read `"notice"` entry replacing a silent empty list on partial failure;
writes nothing anywhere (ADR 0195 §2 — no fourth ledger). `runtime_context.build_runtime_context`
carries `feature_brief`/`feature_brief_log` on the `dossier` half and a `["feature_brief", dossier_id,
version]` `context_version` item, only when a brief exists — the no-`dossier_id` bundle shape is
unchanged (ADR 0196 §3).

**`dossier_touches`** (added by revision `0042`, unit D8 / [ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §2/§5)
— one row per (block｜seam｜section) a dossier touches. `id` PK · `tenant_id` · `dossier_id` ·
`target_type` (`block`｜`seam`｜`section`, validated) · `target_key` · `kind` (`predicted`｜`actual`,
validated) · `source` (nullable — e.g. `level_1`, `close`) · `created_at`.
`UNIQUE(dossier_id, target_type, target_key, kind)`; index on `dossier_id`. **`predicted` and
`actual` are separate rows and neither overwrites the other** — the callback benchmark (B5) is
exactly the comparison between them (ADR 0094 §5). `db.add_dossier_touches` (idempotent insert on
the unique key — inserts only, never updates across `kind`) / `db.list_dossier_touches(dossier_id,
kind=None)`. Writers land in `tasks/07` (`predicted`, at level 1) and `tasks/09`
(`actual`, at close); `GET /api/dossiers/{id}/touches` reads.

**`experience_entries`** (added by revision `0049`, unit D18 / [ADR 0112](../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §2/§3,
spec [phase-d/27](../../specs/phase-d/27-skills-compiled-from-completed-work/spec-plan.md) `tasks/01`)
— the **outcome half** of a completed work execution (VD2: not a second digest, not a seventh
packet type — the narrative half stays in `sessions`). One row per terminal dossier close, per
`kill` whose subject is a dossier, and per `recycle` *at the moment it fires* (before
`_regenerate_recycled_packet` destroys the refused packet — spec Review Note 1). `id` PK ·
`tenant_id` (**the only scope column** — `org_id ≡ tenant_id`, VD1/VD12; no agent partition, VD10 no
signature) · `dossier_id` · `work_kind` (copied from `dossiers.work_kind` at write time, the ADR 0104
vocabulary, not a new one — VD4) · `event` (`closed`｜`killed`｜`recycled`) · `decision` (nullable —
the `approvals.decision` verb) · `reason` (nullable — the mandatory reason for `killed`/`recycled`) ·
`conditions_json` (nullable JSON array, from `approvals.conditions`) · `payload_json` (the derived
deterministic snapshot — work kind, request text, ratified sections, resolved gates + verbs, runs,
D8 drift classifications; and for `recycled` a `recycled_packet` digest) · `sequence` (monotonic per
`(tenant_id, dossier_id)` so recycles keep order) · `occurred_at`. Indexes
`(tenant_id, work_kind, occurred_at)` and `(tenant_id, dossier_id, sequence)`. `db.write_experience_entry`
/ `db.list_experience_entries(work_kind=, since_sequence=, limit=)` / `db.next_experience_sequence`.
**Every write is best-effort** — `_record_experience_entry` in
`agent_monitoring/api/_helpers.py` wraps the write in a log-and-continue `try`/`except`; a recording
failure never fails a close, a kill, or a recycle (spec Review Note 5). **`tasks/03` wired:**
`_record_experience_entry` also `db.create_job(action="compile-skills", argv=["--tenant", org,
"--work-kind", kind])` on `event='closed'`/`'killed'` (never `'recycled'` — VD6/VD8), best-effort.
`agent_core/cli/skills.py::cmd_compile_skills` (the `compile-skills` job) is the first reader —
`db.list_experience_entries(work_kind=)`; an empty result is a no-op (Review Note 7).

**`wiki_pages`** (added by revision `0050`, unit D18 / [ADR 0112](../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §6/§7/§8,
spec [phase-d/27](../../specs/phase-d/27-skills-compiled-from-completed-work/spec-plan.md) `tasks/02`)
— **one product how-to wiki per tenant** (VD3 — no agent-partitioned wiki). `id` PK · `tenant_id`
(**the only scope column**, `org_id ≡ tenant_id`, VD12) · `scope` (`product` for the six page kinds;
`agent:<agent_key>` for a compiled skill *view*) · `page_key`
(`who_signs｜always_ask_never｜feature_lifecycle｜recurring_skills｜brain_pointer` for the five authored
pages · `learned:<work_kind>` for the compiled page 6 · `skill` when `scope` is `agent:<key>`) ·
`origin` (`authored｜compiled`) · `body_md` · `version` (bumped every write) · `input_digest`
(nullable — the compile's no-op gate, `sessions.input_digest` shape) · `updated_at` · `updated_by`.
Unique index `(tenant_id, scope, page_key)`; index `(tenant_id, origin)`. **No `signed_by` /
`signed_at` / `signed_against` / `stale` column** — a compiled skill is `observed` and unsignable
(VD10, ADR 0035). **Pages 1–5 are always `authored`**: `agent_monitoring/wiki.py::AUTHORED_PAGE_KEYS`
+ `guard_wiki_write` (called by `db.upsert_wiki_page`) **raise `WikiPageOriginError`**
if `origin='compiled'` targets one of the five — a structural guard, not a prompt instruction (spec
Review Note 2). `db.upsert_wiki_page` / `db.get_wiki_page` /
`db.list_wiki_pages(scope=, origin=)` / `db.delete_wiki_page`.
`wiki.ensure_wiki_seeded(conn, org_id)` first-use-seeds the five authored pages (short starter text)
+ nine `agent:<key>` skill rows (`body_md` byte-identical to `claude_plugin/skills/*/SKILL.md`) — the
**nine skill rows are overwritable seeds, not a protected floor** (VD10/D-7); **no `learned:` page is
seeded** (a kind never observed has no page, VD9). **`tasks/03` wired:** `cmd_compile_skills` writes
`learned:<kind>` (page 6) and each `agent:<key>` view with `origin='compiled'` + `input_digest`
(equal digest on the next run ⇒ skipped, no `version` bump). **`tasks/04` — runtime:** the compiled
`agent:<key>` bodies are fetched (`GET /api/wiki/pages?scope=agent:*&origin=compiled` /
`hosted_client.get_compiled_skills`) and materialized to `<repo-profile-dir>/skills/<key>/SKILL.md`
(git-ignored, never committed — `agent_core/skill_materializer.py`); per-agent fallback to the nine
shipped files.

**`packets`** (added by revision `0044`, unit D10 / [ADR 0099](../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §1/§2/§3,
spec [phase-d/19](../../specs/phase-d/19-typed-handoff-packets/spec-plan.md)) — **one table with a
`type` discriminator is the unit of every agent-to-agent hand-off**, replacing the single-purpose
`dossier_handoffs` (revision `0042`, dropped by this migration). `id` PK · `tenant_id` ·
`type` (exactly six: `feature_intent｜feature_spec｜ux_intent｜test_plan｜repo_handoff｜deployment_view`
— `packet_types.PACKET_TYPES`, frozen dispatch, no `security`/go-live/marketing type) · `version`
(`INTEGER NOT NULL`, monotonic per `(tenant_id, subject_id, type)`) · `producer`
(`agent｜customer_upload｜absent` — the provenance triple, ADR 0099 §4; `absent` is a first-class
declarable value, never a missing row) · `produced_by` (nullable — the agent key or uploading
user id; `NULL` when `producer='absent'`) · `signed_by` / `signed_at` (nullable — **only a human
signature sets these**, ADR 0035) · `signed_against` (`INTEGER` nullable — the content version the
signature was made against; for `repo_handoff` this is the `baseline_sections` version of `"05"` it
was cut from, verbatim from D8) · `subject_type` / `subject_id` (what the packet is about — `dossier`
today) · `repo_connection_ids` (`TEXT` JSON array) · `payload_json` (`TEXT` JSON — the typed body) ·
`supersedes` (nullable, another packet's id) · `status` (`draft｜signed｜superseded｜withdrawn`) ·
`created_at`. Indexes `(tenant_id, subject_type, subject_id, type)` and `(tenant_id, type, status)`.

`db.create_packet` **enforces write-once for `repo_handoff`** — a second packet of that type for the
same `(subject_id, repo_connection_id)` raises `ValueError` with D8's message intact, carried forward
verbatim; every other type may have several versions, each an integer bump. `db.get_packet` /
`db.list_packets(subject_type=, subject_id=, type=, repo_connection_id=)` / `db.sign_packet` (the
**only** path that moves a packet to `signed` — always the calling identity, no agent key reaches it,
ADR 0035/ADR 0099 §5) / `db.supersede_packet` (new draft version, `supersedes` set, old row flips to
`superseded`, **no cascade** — nothing derived is regenerated) / `db.withdraw_packet` / **`db.mark_packet_superseded`** (unit D12, spec [phase-d/21](../../specs/phase-d/21-decision-verbs-and-feature-scoring/spec-plan.md) `tasks/02` — a column-only status flip, no new packet row; `recycle` calls this the moment regeneration is requested, before the job runs, so a failed regeneration job leaves the old packet inert and the failure visible rather than silently reauthoritative). A packet is
**not** an approval row (ADR 0099 §2) — it sits beside one; an approval may reference it by
`patch_data.packet_id`, nothing about `approvals` changes here.

**`producer` is validated on write** (`tasks/03`): `db.create_packet` rejects any value ∉
`{agent, customer_upload, absent}` (`PACKET_PRODUCERS`). A packet is declared
**absent** through `POST /api/packets/absent` `{type, subject_id, reason}` — `producer='absent'`,
`produced_by=NULL`, `payload_json={"reason": …}`, `status='signed'` (the declaration is the
signature). Blank reason ⇒ `400`. `GET /api/dossiers/{id}/required-packets` publishes, per required
type, the declared shape + owing persona + assignee + the current packet or `null`.

**`payload_json` carries two private, non-schema keys on `feature_spec`/`test_plan`/`deployment_view`
packets** (unit D12, spec [phase-d/21](../../specs/phase-d/21-decision-verbs-and-feature-scoring/spec-plan.md)
`tasks/02`): `_recycle_action` (the `agent-cli <action>` that produced it) and `_recycle_argv` (the
exact argv to replay it), stashed by the producer on every write, recycle or not. `recycle` reads
them off the packet being regenerated to enqueue the replay job — nothing else reads them, and they
are not part of any type's declared `required_fields`/`optional_fields` shape (`packet_types.py`),
so the bounded shape-review pass never sees or scores them (it only ever runs against
`producer='customer_upload'` packets, and these three types are agent-produced).

**Unit A7 ([ADR 0114](../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md), spec [phase-3/07](../../specs/phase-3/07-plain-language-layer-and-agent-proposed-options/spec-plan.md) `tasks/01`–`02`):**
`PACKET_TYPES["feature_spec"].optional_fields` gains `plain_summary` (a few plain-language sentences)
and `alternatives_considered` (a list of `{"alternative", "why_not"}`), both written by Feature
Planning in the same call that produces `spec_markdown`, from two new Format B headings placed
*before* `## Spec Plan`/`## Task File`. `PACKET_TYPES["deployment_view"].optional_fields` gains
`plain_summary` — the Infrastructure narration's already-produced `## Summary` section body,
attached by `_cmd_infra_audit_inventory`, no new call. All three keys are **omitted, never `""`/`[]`**,
when the producer wrote nothing — a signed field is a real obligation (the signer attests the text
matches the detail), so an absent key, not an empty one, is what "none given" means. Both keys are
mirrored on the `feature_spec_build` approval's `patch_data` (`FeatureSpecBuildApproval`, serialised
with `exclude_none=True` so an unset field is likewise an absent key, not `null`) — the Inbox card
reads `patch_data`, not the packet. `test_plan` carried neither field at the time of ADR 0114 (no LLM
call backed it yet); the Infrastructure agent's prompt is unedited. No migration, no new route, no new
packet type, no new agent, no new LLM call. **Superseded for `test_plan` by unit U17
([ADR 0200](../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)/
[0201](../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md),
2026-09-23):** `PACKET_TYPES["test_plan"].optional_fields` now carries `coverage_notes`/`plain_summary`
too, written by the new QE agent's one class-D call at Feature Build's self-check (`required_fields`
stays `("cases",)`, unchanged). No migration, no new packet type, no new route — see `map/03` R4 step
7a.

**Unit U21 ([ADR 0208](../../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §2,
2026-09-24) — a feature's own risks, two layers, never the product §11:**
`PACKET_TYPES["feature_spec"].optional_fields` gains `risks` — a list of `{risk, why,
source}` (plus an optional 1-based `criterion` — the acceptance criterion that checks it, Analysis prompt only, [ADR 0240](../../../decisions/0240-a-named-risk-is-checked-by-an-acceptance-criterion-written-in-the-same-analysis-reply.md); an out-of-range number is dropped with a warning, the risk kept), parsed from Feature Planning's optional `## Risks` reply section
(`feature_planning.py::_parse_risks`), omitted (never `[]`) when the model named none. A
row missing `source` is dropped at parse time with a warning, never raised. Signed with
the spec, since it rides the same packet. The after-build layer is **not** a packet
field: the hosted `qe-draft` job (unit U18) writes its own `risks` (same shape, from the
QE agent's JSON reply) onto the existing `test_coverage` `appends[]` entry on the
dossier's `feature_brief_json` (`FeatureBrief.appends[].risks`, `types.ts`) — informational
only, never signed (ADR 0196), omitted when the QE call named none. `qe_draft.py` reads
the product's baseline §11 text (`db.get_baseline_section(..., "11")`) as a new prompt
input so the QE call has something to ground a risk in. `baseline_deriver.py` is
untouched — a feature's risks never reach the product §11 (VD3/VD7). The Dossier §11
card reads both layers straight off data already on the GET response (the current
`feature_spec` packet and `feature_brief.appends`) — no new route, no new field.

**Rendering (`tasks/03`–`04`):** `PacketContents`' `FIELD_MAP` puts `plain_summary` first on both
types (`alternatives_considered` after `spec_markdown`, the detail it explains); a missing
`plain_summary` renders one stated line (`copy.ts` `PACKET_CONTENTS.noSummaryProduced`), the one
field-level exception to "undefined ⇒ skip" — every other optional field stays silently omitted when
absent. One layout for every viewer, no toggle, no stored preference (VD6). `alternatives_considered`
also reaches `DecisionActions` as `suggestedReasons` on both surfaces that show a `feature_spec` (the
Inbox `feature_spec_build` card and the Dossier section-03 gate) — each renders as a button that only
calls `setReason(alternative)`; it never opens the recycle confirmation, never calls `resolveDecision`,
and never chooses a verb (VD10).

**Unit U24 ([ADR 0212](../../../decisions/0212-a-sign-off-shows-what-that-gate-decides-in-the-words-of-its-owner-a-gate-with-nothing-to-show-cannot-be-approved.md) §4, [ADR 0213](../../../decisions/0213-a-dossier-is-about-one-feature-product-information-appears-on-it-only-under-its-own-labelled-heading.md) §2, spec phase-b/73 `tasks/01`/`tasks/02`, 2026-09-25) — a feature's own terms, two layers, same shape as the risks pair above:**
`PACKET_TYPES["feature_spec"].optional_fields` gains `terms` — a list of `{term, meaning,
source}`, parsed from Feature Planning's optional `## Terms` reply section
(`feature_planning.py::_parse_terms`), omitted (never `[]`) when the model named none. A
row missing `source` is dropped at parse time, never raised — same discipline as `risks`.
The intake layer is **not** a packet field: `ProductUnderstandingAgent.compute_required_personas`'s
third independent output half (`terms`/`terms_error`) is stored on the dossier's
`__dossier_meta__` (beside `brief_error`) and surfaced verbatim as `terms`/`terms_error` on
`GET /api/dossiers/{id}` — never merged with the spec-layer list. §12's card reads both: the
spec-layer list leads when a `feature_spec` packet exists, the intake-layer list sits beneath
it as history (or alone, before planning); an entry whose `source` names the product's §12
glossary (anything other than the literal `"new to this product"`) carries a "From the
product's §12 — version N" line reading `section_artifacts["12"].version`, with a link to
Product — the product's full §12 baseline text is never rendered on this card any more
(ADR 0213 §2, replacing the prior `BaselineArtifact` render for §12 only; §01/§11 keep it
unchanged).

**Unit U24 (ADR 0212 §4, `tasks/01`) — the direct-ratify signature:** `api_ratify_dossier_section`
merges `__dossier_meta__.section_signatures[section] = {artifact_kind, artifact_id, version,
signed_by, signed_at}` in the same call as the `sections[section] = "ratified"` flip (no
migration — rides the existing meta blob). Surfaced as `section_signatures` on
`GET /api/dossiers/{id}`. `version` is the product's `baseline_sections` row version at
sign time when the dossier has a `product_id`, else a write-timestamp placeholder.

**Unit U36 (ADR 0218 §2/§3, spec phase-b/79 `tasks/02`) — the deferred-question queue:**
`__dossier_meta__.pending_stage_questions[target_stage] = [{questions, replay_action,
replay_argv, stage, asked_by}, ...]` (no migration — the same free-form meta blob
`intake_question_error` etc. already use). Written by `_helpers.queue_pending_stage_questions`
whenever a question's `target_stage` is strictly ahead of the dossier's current live stage
(`_helpers.split_questions_by_target_stage`, called by every `_open_planning_question_gates`
caller before it opens anything); read and cleared by `_helpers.flush_pending_stage_questions`,
called once from `_open_next_sequence_step` for whichever `target_stage` just went live. Never
surfaced on `GET /api/dossiers/{id}` — internal queue state, not a reader-facing field.

**ADR 0242 (2026-10-01) — held Analysis jobs:** `__dossier_meta__.held_level_2 = [{packet_id,
repo_connection_id}, ...]` (same meta blob, no migration). Written by `_approve_level_1_decision`
while an intake question is pending; cleared and enqueued by `_helpers._release_held_level_2`.
Internal state, never served.

**ADR 0246 (2026-10-02) — question flow:** `__dossier_meta__.held_design_run = {analysis_packet_id,
dossier_id, repo_connection_id}` (cleared by `_release_held_design_run`; internal, never served). A brief
`decisions_needed` item and the `planning_question` `questions[]` entry made from it carry
`decision_id` (sha1[:10] of the normalized text, minted in `_clean_decision_needed`). A resolved row may
carry `reused_answer: true` + `resolved_via`, and an open row `closes_spec_rows: [{question, index}]`
(read by `_close_spec_decisions`). `answer_sources[i]` gains `delegated_to_ai` (answer text "AI can
decide"); a `decisions_verified` row for such an answer gains `delegated_to_ai: true` and `ai_choice`
(the model's `## AI choices` line, `""` if none). `FeaturePlanResult.ai_choices` is optional; each item is
`{question, origin_id, ai_choice}` (`origin_id` `""` when the line cites none — 2026-10-04). The close's
`decisions/request-<id8>` repo-docs page writes such a row as `- Decided: <ai_choice>` and
`- Decided by: AI (delegated by <persona>)`, or `- Decided: not stated — the AI recorded no pick`.

**[ADR 0248](../../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md) (2026-10-03):** `plan_submissions.submit_plan` keeps `delegated_to_ai` (only when true) and `ai_choice` on the stored `decisions_verified` rows and on the `feature_spec_build` approval's copy (before, `_ledger_rows` dropped them). A typed delegation's answer line keeps the person's words: `A (delegated to the AI by {who}): {answer} — the AI picks and states which option it chose`; a bare "AI can decide" keeps the VD5 line.

**ADR 0243 (2026-10-01) — spec-decision questions:** a `planning_question`'s `questions[]` entry
may carry `origin: "decisions_required"` — opened by `plan_submissions._ask_spec_decisions` from a
`feature_spec` submission's open ledger rows (`target_stage` `analysis` | `design`, `persona` =
`owner_persona`, `None` for `unassigned`; since spec phase-b/98 also `why_blocks` and, when the row has
them, the row's `options`). Read by `_helpers.open_spec_decisions` (the sign holds)
and `_close_spec_decisions` (the answer moves the row to `decisions_verified` on every draft
`feature_spec` of the dossier via `db.close_packet_decision`, both backends, in place).

**Unit U36 (ADR 0218 §5/VD6, spec phase-b/79 `tasks/02`) — `blocking_target_stages`:**
`GET /api/dossiers/{id}/required-packets` also returns `blocking_target_stages: [<REQUEST_STAGES
key>, ...]` — every stage strictly before `"implementation"` named by a still-**pending**
`planning_question` on this dossier (`_helpers._pending_planning_question_target_stages`,
filtered by stage order). `cmd_build` reads it through this same channel, right after its
`require_admitted_packet` check, and refuses (exit 1, no run record) when the list is
non-empty; a `verification`/`release_readiness`-tagged pending question is filtered out
server-side and never appears here, so it never blocks a build.

**Unit D13 ([ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §1, spec phase-d/22 `tasks/01`):** `GET /api/dossiers/{id}/required-packets` is
**narrowed to the ratified persona set** (`_helpers.dossier_required_personas(dossier)["ratified"]`) —
no longer the full six. The response gains `required_set_state` ∈ `no_ratified_set` (level 1 not
approved — `ratified is None`) · `empty_ratified_set` (approved, no personas — ADR 0100 §3's
dependency-bump path) · `ratified` (a set). The first two return `required_types: []` and
`entries: []` and are **distinct answers** (VD3, Review Note 3): a consumer refuses on
`no_ratified_set`, proceeds on `empty_ratified_set`. `required_types` is derived from
`_helpers.required_packet_types_for_personas` — `{persona → type}` read off `PACKET_TYPES`, so
`feature_spec` (produced by the `feature_planning` agent) is never in it and stays unconditional
(Review Note 5). The route grows **no refusal** — narrowing a read is not enforcement (Review Note
11, ADR 0015). `ratified_personas` is echoed back (or `null`). Full shape:
`{dossier_id, required_set_state, required_set_source, ratified_personas, required_types,
entries: [{type, shape, owing_persona, assignee, packet｜null}], yellow}`.

**Yellow is derived from `producer` and shape-review verdicts, never a column on this table** —
`agent_monitoring/yellow.py::compute_yellow` (unit D10 `tasks/04`, extended by `tasks/07`), a pure
read issuing only `SELECT`s, carried in the `GET /api/dossiers/{id}`, `GET /api/runs/{id}` and
`GET /api/dossiers/{id}/required-packets` responses. Reason conditions: `absent` · `unsigned` ·
`shape_review_thin_or_missing` (an unsigned `customer_upload` whose bounded review said `thin`/
`missing_fields`) · `unreviewed_upload` (`tasks/07` — an unsigned `customer_upload` carrying no
verdict because the bounded pass raised or timed out). A `status='signed'` packet clears, whatever
the verdict was (ADR 0099 §4). It gates nothing (ADR 0039); it clears when the condition clears, on
the next read; there is no stored flag and no "clear yellow" action. No column in either backend or
any migration contains `yellow`. The `customer_upload` verdict is written by `POST
/api/packets/upload` under `payload_json.shape_review` (`{verdict, fields}`).

**`repo_handoff` keeps D8's dedicated route and shape**: `_helpers._approve_level_1_decision` cuts
one packet per affected repo via `level_1.build_repo_handoff` on the `level_1_decision` gate's
approval (`status='signed'` set directly, since the human approval **is** the signing act), and a
**re-opened** gate skips a repo that already has one (`db.list_packets(..., type="repo_handoff",
repo_connection_id=...)`) rather than letting `create_packet` raise. `GET
/api/dossiers/{id}/handoffs/{connection_id}` and `GET /api/dossiers/{id}`'s `handoffs` field stay
**byte-identical** to D8's response shape — `_helpers._handoff_view` reshapes the packet row back
into `{id, tenant_id, dossier_id, repo_connection_id, document_json, section_05_version, created_at,
document}`. The five other types are additive: `POST /api/packets` (`draft`, `subject_type` fixed per
type by the registry — never client-supplied), `GET /api/packets/{id}`, `GET /api/packets?subject_
type=&subject_id=&type=`, `POST /api/packets/{id}/sign`, `GET /api/packet-types(/{type})` (map/05).

**`feature_scores`** (added by revision `0046`, unit D12 `tasks/03`, [ADR 0102](../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§4/§5, spec [phase-d/21](../../specs/phase-d/21-decision-verbs-and-feature-scoring/spec-plan.md)) —
the advisory **RICE** row shown at the `feature_scope` gate, kept a deliberately separate object from
Change Impact's `BlastRadiusScore` risk score. `{id, tenant_id, dossier_id, version, reach, impact,
confidence, effort, rice, reach_source, impact_source, confidence_source, effort_source,
risk_snapshot_json, created_by, created_at}`, `UNIQUE(dossier_id, version)`. **Insert-only** — a
re-score or an edit always writes the next version; there is no `UPDATE` path, so the score a
decision was made against stays fetchable by version forever (VD6). `reach`/`reach_source` are the
only nullable score columns: **Reach is human-only** — nothing derives, defaults, or falls back to a
value for it — and `rice` is `NULL` whenever `reach` is (`agent_monitoring/feature_score.py::
compute_rice`). `impact`/`confidence`/`effort` are always populated (agent-derived by default,
`*_source='derived'`), and independently human-editable — editing one flips only that column's
`*_source` to `'human'`, the rest carry forward unchanged (VD8). `risk_snapshot_json` is the
`BlastRadiusScore` dict Impact was partly derived from, at the version it was read — informational,
read-only, **never** folded into `rice` or any other numeric column; `BlastRadiusScore` itself is
untouched by this unit. `agent_monitoring.feature_score.rescore` (deterministic — no `LLMClient`,
[ADR 0006](../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)) derives
Effort from the dossier's `feature_spec` packet's task-breakdown shape, Confidence from the same
packet-provenance signals `yellow.py` reads (without importing `yellow`), and Impact partly from
`BlastRadiusScore`; it runs once automatically at dossier-open (`agent_core/cli/dossier.py`, right
where CIA's blast radius is computed), again on demand via `POST
/api/dossiers/{id}/feature-score/rescore`, and — since spec [phase-b/63](../../specs/phase-b/63-the-rice-estimate-is-go-no-go-advice/spec-plan.md)
(unit U14, [ADR 0192](../../../decisions/0192-the-rice-value-estimate-is-gonogo-advice-it-renders-only-at-the-closing-gonogo-never-at-intake.md)
§2) — a third time in `_maybe_open_closing_gate` (`created_by="system:closing_gate"`), the version
the go/no-go card reads; this is also what guarantees a no-PR request (whose only prior trigger,
the dossier-open one, never fires — CIA doesn't run without a PR) has a score row by go/no-go time.
`agent_monitoring.feature_score.edit_feature_score` backs
`PATCH /api/dossiers/{id}/feature-score` (any subset of `reach｜impact｜confidence｜effort`).
`GET /api/dossiers/{id}/feature-score` and `GET /api/dossiers/{id}` both return
`agent_monitoring.feature_score.as_response(latest)` — always the two top-level keys
`feature_score` and `risk_score`, never blended (Review Note 8). **No threshold anywhere reads
`rice`** — it is rendered, never gated on (ADR 0039); shown at `feature_scope`
(business_stakeholder), never `level_1_decision` (VD7). **Since spec phase-b/63 (ADR 0192 §1):**
the SPA renders the block only at the *closing* `feature_scope` gate (§01 not `pending_review`) or
on a closed dossier — never at the opening/intake `feature_scope` gate, where every input would be
at its floor. `Dossier.tsx`'s `showFeatureScore` const is the render condition (map/05).

**`dossier_persona_delegations`** (added by revision `0020`, phase-b/17 unit S6 / [ADR 0053](../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) §2)
— one row per `(dossier_id, persona)` (composite PK), the standing "this persona is on **auto** for
this feature" delegation an admin signs. `dossier_id` (FK-shaped, matches `dossiers.id`) · `persona`
(`business_stakeholder`｜`product_manager`｜`qa_test_owner` — the three approvals-backed gates only;
sections 11/12 have no `approvals` row to carry the payload, so auto is out of scope for them) ·
`enabled_by` (`org_members.user_id` of the admin) · `enabled_at` (ISO8601) · `model_ref` (nullable —
`NULL` ⇒ the org's configured default model at decision time). **Not** a `claims_json` sentinel
(ADR 0053 rejected alt): every reader of `claims_json` expects a bare `user_id`. Deleting the row
(admin turns auto off) does **not** un-resolve a past auto decision — the durable record is the
approval's `patch_data` (§4). Store helpers `set_persona_delegation` / `delete_persona_delegation` /
`list_persona_delegations`.
`GET /api/dossiers/{id}` surfaces it as `auto_delegations` (`{persona: {enabled_by, enabled_at,
model_ref}}`), member-open.

**`recommendations`** (added by revision `0021`, phase-b/26 unit S4 / [ADR 0037](../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
/ [ADR 0062](../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md))
— advice any org member attaches to a **pending** `approvals` row: input, never a signature. `id` PK ·
`approval_id` (FK-shaped, matches `approvals.id`; index `ix_recommendations_approval_id`) · `tenant_id`
(`NOT NULL`, denormalised from the approval's org) · `author_user_id` (`NOT NULL`, `org_members.user_id`) ·
`author_email` (nullable, display-only) · `body` (`NOT NULL`) · `created_at` (ISO8601). **Its own table,
not an `approvals.type`** (ADR 0062 rejected alt): every gate-resolution path scans `approvals`, so a
recommendation is kept structurally unable to close a decision — no filter to forget. `approvals.patch_data`
and every existing route contract are untouched. Store helpers `create_recommendation` / `list_recommendations`. Surfaced by `GET｜POST /api/approvals/{id}/recommendations`
and as `recommendations` (`{approval_id: [...]}`) on `GET /api/dossiers/{id}`, member-open. A `POST` against
a non-`pending` approval is `409`.

**`dossier_learnings`** (added by revision `0063`, phase-b/60 unit U12 / [ADR 0189](../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md) §1)
— a request's append-only learning ledger: `id` PK · `dossier_id` · `tenant_id` · `origin_kind` (`gate｜section｜recommendation`) ·
`origin_type` (gate type or section key) · `origin_id` (the approvals / recommendations / dossier row it came from — a reference, never prose,
ADR 0024) · `event` (`sent_back｜approved_with_conditions｜rejected｜recommendation_promoted`) · `text` (verbatim) · `author_persona` ·
`author_user_id` · `created_at` · `visibility` (default `org`); index `idx_dossier_learnings_dossier (tenant_id, dossier_id)`. **No update or delete path exists.**
Store helpers `create_dossier_learning` / `list_dossier_learnings` (newest first), both backends, re-exported from `db.py`. Written best-effort at
resolution time (send-back route, the resolve dispatch for dossier-bound gates, the promotion route) — a failed write never fails the resolution.
Read as `learnings` on `GET /api/dossiers/{id}`; composed into the `--dossier-learnings` file on `plan` replays (oldest first, ids in per-entry
front-matter); and copied by `plan_submissions.submit_plan` into the `feature_spec` packet payload as `dossier_learnings`
`[{event, text, origin_type, origin_id, author_persona, created_at}]` — an **optional** field (declared in `packet_types.py`), **absent** when the
ledger is empty, never `null`/`[]`. `cmd_build` surfaces it in the build's task-file input. No admission change; no seventh packet type.

**Decision ledger on `feature_spec` (unit U13, phase-b/61, [ADR 0190](../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md), 2026-09-22).**
Two more **optional** payload keys, declared in `packet_types.py`, omitted (never `null`/`[]`) when empty, no migration: `decisions_required`
`[{question, owner_persona, why_blocks, options?}]` (`options` since spec phase-b/98 VD3 — the same option shape as a question's, kept beside the required keys on submit and on the supersede carry) and `decisions_verified` `[{question, answer, closed_by_persona, origin_id}]`. Planning (`feature_planning`) emits the
open rows and *cites* closures; `resolve_decision_claims` builds each verified row from the recorded answer it cites (`[persona · approval-id]` labels in the
`--clarifying-answers` file, or a learning's `origin_id`) — an uncited/unfound citation stays open. **Design-phase counterpart (unit U34, 2026-09-28 fix):** the
Design prompt is never asked to emit ledger citations (ADR 0217 §3 — it must not re-author what the signed Analysis packet already settled), so a
`decisions_required` row carried forward from the admitted Analysis packet is instead resolved by `resolve_carried_decisions`, which matches the row's
question text (normalized) against the recorded `--clarifying-answers` text — the answer/persona/origin id still come only from the record, never the model;
an unmatched row stays open the same way an uncited claim does. `submit_plan` validates row shapes, carries a superseded packet's
uncited open rows forward, and copies both keys onto the `feature_spec_build` approval's `patch_data` for display. Nothing on the resolve path reads them
(ADR 0039); no `dossier_learnings` write; no admission change.

**`baseline_sections`** (added by revision `0017`, unit D1 / [ADR 0047](../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md);
re-keyed to product scope by revision `0040`, unit D8 / [ADR 0092](../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §1/§2/§6)
— the Baseline Object as one versioned row per arc42 section a *built* agent derives for a
**product**. `id` PK · `tenant_id` (`NOT NULL`, index) · `product_id` (`NOT NULL`, index;
`product_profiles.id`, resolved only through `get_or_create_org_product_profile` — ADR 0077;
`UNIQUE(product_id, arc42_section)` — **one baseline per product**, not per repo connection) ·
`arc42_section` (`"01"`…`"12"`) · `version` (integer, starts at 1, monotonic per row) · `content_hash`
(`"sha256:"` + hex of `agent_monitoring/baseline_sections.py::normalize_section_text`) · `text`
(derived arc42 **prose**, never a source dump — ADR 0047 §3) · `status` (`observed` → `ratified`,
default `observed` — the **only** transition D1 builds; no `stale`/`superseded`) ·
`ratified_against_version` / `ratified_by` / `ratified_at` (all nullable — set **only** by
`db.ratify_baseline_section`, called **only** from the `section_ratification` approval-resolve path
`api._approve_section_ratification`; unit D1 `tasks/02`, built 2026-08-29) · `produced_by`
(nullable — `baseline-deriver:<source-agent(s)>`) · `input_digest` (nullable, revision `0018`,
unit D1 / [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
— `"sha256:"` + hex of `canonical_json(input_document) + "\n" + prompt_version`; the input-gate)
· `code_checked_at` (nullable text, ISO-8601 UTC, revision `0072`, spec [phase-b/95](../../specs/phase-b/95-the-close-writes-brain-cards-only-from-code-and-dates-each-check/spec-plan.md) VD5–VD7 / [ADR 0253](../../../decisions/0253-the-close-writes-a-brain-card-only-for-a-code-backed-behaviour-change-or-a-wrong-claim-and-each-section-shows-when-it-was-last-checked-against-code.md) §5 — when the close last tested a statement of this section against code; `NULL` = never. Set **only** by `db.set_section_code_checked_at` (both backends, one `UPDATE` of this column), called **only** from `cli/close_update.py` at a shipped close for every brain section that is the `ref` of any `evidence_results` entry, confirmed or wrong; never the upsert, so `version`, `content_hash`, `status`, `ratified_*` and `updated_at` do not move) · `created_at` / `updated_at`. Written only via a runtime → backend ingest call
(`POST /api/baseline/sections`, from `agent-cli report-baseline`) — or, on the hosted worker (no PAT,
an `org_id`), in-process through `api/_helpers.py::ingest_baseline_section`, the one function that route
calls (product-id resolution + upsert + staleness recompute; [ADR 0131](../../../decisions/0131-the-hosted-worker-stores-runtime-ingest-in-process-through-the-routes-own-function.md)); a re-derivation bumps
`version` **iff** `content_hash` changed and never touches `status` (staleness is unit D3 — ADR 0039:
nothing quietly clears a decision). **The one exception ([ADR 0168](../../../decisions/0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md), 2026-09-19):**
the same write that bumps `version` withdraws every still-`pending` `section_ratification` for that
section whose `target_version` is below the new version (`_withdraw_stale_section_ratifications`, both
backends, same transaction, `tenant_id`-scoped, idempotent). It never touches an `approved` row, so
D3's recompute, which runs after it, is unchanged, and D3's fresh gate at the new version survives
the bump that opened it. **Input-gate (ADR 0048 §2):** `upsert_baseline_section` no-ops
when the stored `input_digest` equals the incoming one (no version bump, any `text`); the runtime
skips the LLM pass entirely on a `GET /api/baseline/sections/digest` match. A null digest falls
through to the content-hash rule. `db.upsert_baseline_section` (with a `product_id` kwarg — no
second resolver, no `repo_connections → product_profiles` FK — an `input_digest` kwarg, plus a
`status` kwarg that **raises `ValueError`** for anything but `observed` — the unit D1 invariant guard) /
`get_baseline_sections` / `get_baseline_section` / `get_baseline_section_by_id` / `ratify_baseline_section`
(`org_id` a required positional — D10). **Not** a
`Section`/staleness graph — a flat table of the 3–6 sections an agent can derive
(01/03/12 **and 11** product-scoped — units G4/G4b, see below; **05 from the block/seam roster** —
unit D8 `tasks/05`; **10 hand-authored only**), no placeholder rows for the rest.
**§05 (unit D8, [ADR 0092](../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §4):**
`BASELINE_SECTIONS` gains `"05"` (`produced_by = "baseline-deriver:product-roster"`); its input
document is the roster (`product_blocks` + `product_seams` with their `seam_consumers` + `block_realizations`,
projected and key-sorted so row order can't move the digest), assembled by
`baseline_deriver.assemble_input_document("05", roster=…)` and drafted through the **unmodified**
ADR 0048 input gate. **Each realization names its repository by `(remote_url, scan_root)`, resolved
at `_load_roster` from the `block_realizations` row's `repo_connection_id`** — that UUID is
re-minted on every delete + re-add and no longer reaches the document or the digest ([ADR 0143](../../../decisions/0143-baseline-input-documents-identify-a-repository-by-remote-url-and-scan-root-never-by-connection-id.md) §4).
§01/03/12 embed this projection, so the UUID moved five sections' digests, not one.
`prompt_version` for `05` is **2**.
`agent_core.agents.product_import.derive_section_05_from_roster(conn, org_id,
product_id)` is the DB-direct orchestrator — the ordered import calls it once at the end,
the `seam_change` resolve calls it again, and since 2026-09-19 `cli/onboard.py::run_understanding`
calls it (through the same best-effort `_maybe_derive_section_05` wrapper) on both the `cross_repo`
and `new_repo` moments, after `sync_roster_from_parts` and **before**
`derive_product_sections_from_inputs`, because §01/03/12 embed §05's projection. Until then the
Product-tab understand path drafted 01/03/12/11 and left §05 undrafted forever; it re-runs D3's **unmodified**
`recompute_section_staleness` after a version bump (no second staleness path — ADR 0092 §3).
**§01/03/12's input document (gap G4, [ADR 0135](../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §1/§4; spec [phase-d/28](../../specs/phase-d/28-product-scoped-baseline-derivation/spec-plan.md) `tasks/01`, 2026-09-15):**
the three sections a product's description is drafted from are **product-scoped stored inputs**, not
one clone — `{section, product_profile, repositories, blocks, seams, realizations}`, assembled by
`baseline_deriver.assemble_input_document(section, roster=…, connections=…, profile_answers=…)` from
`product_import._load_product_inputs(conn, org_id, product_id)`: the roster (projected by calling
`_roster_input_document`, so §05's projection is the single implementation), every
`repo_connections` row in the org with **every** `doc_mirror_files` row it holds, whole files
under a character budget (unit D7; [ADR 0158](../../../decisions/0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md)
widened this from top-level `README*` alone — that filter dropped `CLAUDE.md` and every `docs/*.md`,
and is why a product with 54,803 characters of its owner's documentation mirrored described itself as
having none), and `product_profile_answers` (unit D6). **Every collection is sorted by a stable key**
(`(remote_url, scan_root)` via `baseline_deriver._repo_identity`, `file_path`,
`block_key`/`seam_key`) — row order out of the database must not move the `input_digest`, or the
gate never holds, and **neither may a re-minted `repo_connection_id`**: it was the repository key
until [ADR 0143](../../../decisions/0143-baseline-input-documents-identify-a-repository-by-remote-url-and-scan-root-never-by-connection-id.md), which dropped it from
the document entirely (it stays in `_load_product_inputs`' returned shape for
`cli/onboard.py::run_understanding`, which reads the loader rather than the document). A delete +
re-add — the only supported reset ([ADR 0139](../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) VD3)
— used to redraft 01/03/05/11/12 and reopen every `section_ratification` for an unchanged repo.
`remote_url` alone is not unique (no `UNIQUE(org_id, remote_url)`; the same remote under two
`scan_root`s is a legitimate monorepo split), so the key carries `scan_root`, then the entry's own
mirrored files as a total tiebreak. **A connection that mirrored nothing is a named
entry with an empty `doc_files`, never an omitted one.** The old keys — `product_rules`, `readme`,
the `codebase_map` summary and §03's map-derived `dependencies` — are **gone**: no codebase map is
stored hosted-side (ADR 0015 §5, ADR 0135 §4; migration `0026`), so §03 leans on the roster's seams and the mirror
instead (ADR 0135 §4).

**The corpus and its budget (ADR 0158, 2026-09-18; order fixed by ADR 0161, 2026-09-18).**
`readme_files` is now `doc_files`, and each repository entry also carries `omitted_doc_paths` — what
the budget cut, named rather than silently gone, so the prompt can forbid the model asserting an
absence it cannot know. Selection is `agent_core/doc_corpus.py` (pure; no DB, no clone, no model call),
shared with the clone-side interview evidence via `product_import.select_doc_corpus` — **with one
accepted asymmetry**: the clone-side `_repo_evidence` evaluates one repository in isolation, so it
applies the per-repo cap only, never the product-wide one (only the DB-side `_load_product_inputs`
does, via `apply_product_budget`); both apply the same fixed order and the same `incidents/**`
exclusion, so the two can never disagree on *which* documents a given repository offers, only on how
much of the product-wide total survives. `DOC_CORPUS_MAX_CHARS_PER_REPO` 120,000 (fairness — one
9.2 MB tree must not starve a sibling repo) and `DOC_CORPUS_MAX_CHARS_PRODUCT` 200,000 (a bound on the
total — ~50k tokens, ~5% of GLM-5.3-flash's 1,040k window, so a focus/latency/cost choice, not a
window limit), the product cap filled **round-robin by rank position**. **Whole files only** — a file
that does not fit is skipped and the next tried, never truncated. The order is always
`doc_corpus.selection_order` — a fixed, deterministic rule (ADR 0161 §2: ticked parts first, then
root `README`/`AGENTS`/`CLAUDE`/`CONTRIBUTING`/`CHANGELOG` in that priority, then `docs/**`
shallowest-first, then everything else), with `incidents/**` excluded entirely. No model call, no
cache, no `doc_selection_orders` table — it was dropped by migration `0059` (below): a ranked order
needed a cache to stay stable across runs, a pure function of path strings does not.
Documents under a **ticked part's `path`** (ADR 0142) sort first.
`scan_root` is **no longer emitted** (ADR 0158 §5): it filters nothing, defaults to `"src"` for every
connection, and made §03 report "(note the scan root `src`)" about a repo with no `src/`; it stays
inside `_repo_identity`, which still sorts on it. `prompt_version` for `01`/`03` is **5** and `12` is
**4** (§05 is **2**, §11 is **4**) — bumped by ADR 0158 for the key rename, the dropped `scan_root`
and the copy-identifiers-verbatim rule (ADR 0158 §6, after a derived §03 shipped
`github.com/Mikhel1990/...` for a stored `Mikhil1990`). Each bump redraws 01/03/12 once, per product. The gate, the version rule and D3's recompute are **unmodified** (ADR 0135 §3).
`structural_artifacts` still takes the old kwargs and is unchanged, but **no production caller
reaches it any more**: no 01/03/12 call did after G4's `tasks/02` (§05's template writes no
`structural_paths`, and with no stored map there are none to write), and gap G4b `tasks/02` deleted
its last callers — `cli/dossier.py`'s 11/10. Kept, not deleted; removing it is a separate cleanup
with its own reach check.

**§11's input document (gap G4b, [ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §1; spec [phase-d/29](../../specs/phase-d/29-product-scoped-risk-section/spec-plan.md) `tasks/01`+`tasks/02`, 2026-09-15):**
§11 is **no longer derived from a dossier**. Its input is product-scoped and stored:
`{section: "11", connections: [{remote_url, scan_root, incident_files: [{path, text}]}]}`,
assembled by `baseline_deriver.assemble_input_document("11", incident_connections=…)` from
`product_import._load_product_incident_inputs(conn, org_id, product_id)` — **every** `repo_connections`
row in the org paired with **every** `doc_mirror_files` row under `incidents/` (unit D7, ADR 0075).
`incidents` is already one of `docs_bridge.DEFAULT_DOC_ROOTS`, so the corpus is mirrored on every
onboard and nothing is collected or cloned. **The whole corpus — never filtered to one PR's modified
files, never read through `IncidentLearningAgent`** (VD2). **Every collection is sorted by a stable
key at the loader** (`(remote_url, scan_root)`, then `file_path`) — `list_repo_connections` orders by
`created_at DESC`, and unsorted rows would move the `input_digest` and make the gate never hold,
which is the whole bug arriving by another route; keying on `repo_connection_id`, as this did until
[ADR 0143](../../../decisions/0143-baseline-input-documents-identify-a-repository-by-remote-url-and-scan-root-never-by-connection-id.md), was that bug arriving by a
third. **A connection that mirrored no incident is a named
entry with an empty `incident_files`, never an omitted one.** A *product* with no incident file
anywhere derives **no §11 row at all** (`reason="empty_corpus"`, distinct from
`reason="digest_matched"`) — a truthful absence, rendered as not-yet-drafted. `prompt_version` for
`11` is **4** (ADR 0143) and `PRODUCED_BY["11"]` is `baseline-deriver:product-incidents` (VD7). The
**reliability digest is not an input** — it attaches to the §11 ratification gate (VD3,
[ADR 0073](../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
stands). The gate, the version rule and D3's recompute are **unmodified**. **No migration** —
`baseline_sections` was already `UNIQUE(product_id, arc42_section)`; that product scope against a
dossier-scoped input document was the defect (VD8).

**§10 has no producer ([ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §2/§4, VD5/VD7):** `"10"` stays a valid `BASELINE_SECTIONS`
key — the ingest and hand-authoring paths use it — but `PRODUCED_BY` no longer carries it and
`assemble_input_document("10", …)` **raises**, naming ADR 0136 §2. §10 is authored through
`POST /api/baseline/sections`, which stamps `authored:<email>`
([ADR 0076](../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md) §1).
A Feature Build's test-run evidence **attaches** to the `test_coverage` gate's `patch_data` instead
(spec phase-d/29 `tasks/03`, **built 2026-09-15** — see the `test_coverage` payload in §4). **The trigger (`tasks/02`, 2026-09-15 — ADR 0135 §2):** `product_import.derive_product_sections_from_inputs(conn,
org_id, product_id)` is the DB-direct orchestrator, `derive_section_05_from_roster`'s sibling in the
same shape. `cli/onboard.py::_derive_onboarding_baseline_sections` and the `derive_baseline`
onboarding callback are **deleted** — nothing derives these three from a clone any more. **One
derivation path, always, including a single-repository org** (VD3), reached from the end of
`run_product_import` (beside `_maybe_derive_section_05`) and from `cli/onboard.py::run_understanding`
(unit U3 `tasks/04`), which is what `cmd_onboard_repo`'s DB-direct `org_id`+`connection_id` branch
and the Product tab's *Re-run understanding* both reach — covering a lone onboard, a re-index (the
same `onboard-repo` invocation with `--reindex`) and an on-demand re-run. The D11 credential **hard-fail moved
with it** — `_product_baseline_llm_client` raises, and `onboard-repo` exits 1 while the onboard itself
is still recorded `succeeded`, because onboarding no longer needs a model.
**Persona validation on `POST /api/baseline/sections/{id}/ratification` (unit D8, ADR 0092 §5):**
`api_open_section_ratification` now rejects `422` unless `body.persona` equals
`_helpers.SECTION_ACCOUNTABLE_PERSONA[arc42_section]` (transcribed from
[spec-ontology.md](../../../vision/spec-ontology.md) § *Section ownership* — `05 → architect`,
`07 → sre_ops`, …); the route validated nothing before. The **resolve** path
(`_require_section_ratification_approver`) is unchanged — `sre_ops`-only, self-service for every
other persona including `architect`.
**Migration `0040`'s backfill** maps every pre-existing per-connection row to its org's product
profile (creating one if absent) and, on a `(product_id, arc42_section)` collision, keeps the single
`ratified` row (else the highest `version`) and **fails the migration outright** if two or more
colliding rows are `ratified` — nothing may quietly clear a human signature (ADR 0039).
`GET /api/approvals/{id}/delta` and the
`arc42_section == "11"` release-sign-off attach (`api_open_section_ratification`) join through
`product_blocks.describing_section` instead of merging every connection in the org — Realization
lives in `block_realizations` (below; ADR 0093 §4, which retired the connection-scoped
`section_correspondence_edges`).

**`product_blocks`** / **`product_seams`** / **`seam_consumers`** / **`block_realizations`**
(added by revision `0041`, unit D8 / [ADR 0093](../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md),
spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/spec-plan.md) `tasks/03`)
— the product-scoped block/seam roster. All four are **unsigned rows**: no `status`, no `version`, no
`ratified_by`/`ratified_against_version` (ADR 0092 §3) — each belongs to exactly one arc42 section
(`describing_section`, `"05"` today) and inherits that section's owner and staleness for free; moving
a roster row stales §05 through the **unmodified** D3 path once `tasks/05` lands.

- **`product_blocks`** — `id` PK · `tenant_id` · `product_id` · `block_key` · `name` · `purpose` ·
  `kind` (`service｜app｜library｜datastore｜job｜external｜infra｜docs｜test｜config` — widened from six to
  ten by ADR 0141's 2026-09-18 amendment, alongside the parts-tree label set) · `owner_persona` · `describing_section` ·
  `created_at`/`updated_at`. `UNIQUE(product_id, block_key)`. Grain ("one deployable thing, or one
  datastore, or one external system") is a module-docstring rule of thumb, **never enforced** — no
  cap, no warning (ADR 0093 §2, ADR 0039).
- **`product_seams`** — a **node**, not an edge: `id` PK · `tenant_id` · `product_id` · `seam_key` ·
  `provider_block_key` (`NOT NULL` — **exactly one** provider) · `contract_kind` · `identifier` ·
  `owner_persona` · `stability` · `relationship` · `describing_section` · `created_at`/`updated_at`.
  `UNIQUE(product_id, seam_key)`. Two writers: `import-product` (repo grain, `{repo_block_key}:{METHOD}:{route}`) and, since spec phase-b/91
  (ADR 0244 §3), `understand-product`'s `sync_roster_from_parts` (part grain, `{part_block_key}:{METHOD}:{path}`, one `unknown` consumer row, never a delete) — the two key shapes do not collide. Only Start fresh deletes (spec phase-b/91 VD10): `clear_product_roster(conn, org_id, product_id)` (db.py, db_sqlite.py, db_postgres.py) empties `seam_consumers`, `product_seams`, `block_realizations`, `product_blocks` of one product and tenant in one transaction, nothing else. The platform stores identity, ownership and the consumer list —
  **never the contract schema** (ADR 0093 §1).
- **`seam_consumers`** — (spec phase-b/91 VD7: `upsert_seam_consumer(replace_unknown=True)` — a `declared` row deletes the seam's `unknown` row in the same commit) `id` PK · `tenant_id` · `product_id` · `seam_key` · `consumer_block_key` ·
  `evidence` (`derived｜declared｜unknown`, `NOT NULL`) · `created_at`/`updated_at`.
  `UNIQUE(product_id, seam_key, consumer_block_key)`. **The unknown rule (ADR 0093 §5), implemented
  once** in `db.list_seams_with_consumers`: a seam with any `evidence == 'unknown'` consumer row
  serializes `consumers_state == "unknown"` and `consumers_message ==
  "unknown consumers — human check"` — **never** rendered as "no consumers". Only an all-`derived`/
  `declared`, empty list may report "no consumers".
- **`block_realizations`** — `id` PK · `tenant_id` · `product_id` · `repo_connection_id` · `block_key` ·
  `path` · `source` · `created_at`/`updated_at`. `UNIQUE(product_id, repo_connection_id, block_key,
  path)`. **Replaces `section_correspondence_edges`**, generalizing Realization from one repo to many —
  one block may span repos, one repo may own several blocks (ADR 0093 §4). Populated by unit D8
  `tasks/04`'s ordered import — see [map/03](03-runtime-flows.md#r14--the-ordered-first-import-that-populates-the-product-roster) R14.

Store functions (`org_id`/`product_id` required positionals, plain CRUD — `tasks/04`'s
import decides conflicts, not the store): `list_product_blocks`/`get_product_block`/
`upsert_product_block`/`delete_product_block`, `list_product_seams`/`get_product_seam`/
`upsert_product_seam`/`delete_product_seam`, `list_seam_consumers`/`upsert_seam_consumer`/
`delete_seam_consumer`, `list_block_realizations`/`upsert_block_realization`/
`delete_block_realization`, and `list_seams_with_consumers` — every seam joined with its consumer
rows, the single implementation of the unknown-consumer serialization rule.

**`product_profiles`** + **`product_profile_answers`** (added by revision `0029`, unit D6 /
[ADR 0071](../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md),
spec [phase-d/13](../../specs/phase-d/13-product-ontology-and-onboarding-interview/spec-plan.md) `tasks/01`)
— the onboarding interview's answer store, against the authored ontology
`agent_core/ontology/product_ontology.v{1,2,3}.json` (`agent_core.ontology.load_ontology(version)`,
cached per version, fails loudly on a malformed artifact). **v2** (unit D8, [ADR 0095](../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md),
spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/spec-plan.md) `tasks/02`)
added a `record_list` field type (a list of objects with a declared per-item schema, `_ALLOWED_ITEM_TYPES`
— no nested `record_list`) and one field, `repositories` (`url`/`role` [`backend｜frontend｜database｜other`]
/`build_command`/`test_command` per item). **v3** (unit U3, [ADR 0140](../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)
§1, spec [phase-b/41](../../specs/phase-b/41-repos-in-settings-ai-led-understanding-on-product/spec-plan.md)
`tasks/02`) shrinks the ontology to **17 fields some code reads — 6 required, 11 optional**
(unit R19, spec phase-d/30 `tasks/04`, 2026-09-17 dropped `deployment_model`, the field ADR 0147
derived rather than asked — there is no more deployment-mode switch to derive it for; was 18/7/11) —
and drops every other v2 field, including the whole `build_and_test`/`cicd_pipelines`/`environments`/
`data_stores`/`compliance_and_constraints` categories and `persona_owners` ([ADR 0037](../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)/[0050](../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
own persona ownership now). `repositories` is replaced by `parts` (`repo_url`/`path` [`""` = whole
repo]/`role`/`build_command`/`test_command` per item, the last two now optional). `Field` gained two
attributes: `option_labels` (a `{enum value: label}` map the loader validates is a subset of
`enum_values`, read by the SPA's `copy.ts::optionLabel` instead of its old hard-coded map) and
`asked` (default `true`; `false` for the connect-flow fields — `repo_access_model`,
`cloud_secret_binding`, `github_installation_id`, `ado_organization`, `ado_project`).
**[ADR 0148](../../../decisions/0148-every-asked-enum-field-offers-other-and-free-text-matching-is-whole-word.md)
(2026-09-17):** **every asked enum field carries an `"other"` member**
(`observability_provider`/`ticketing_system`/`notification_channel` gained it; the connect-flow
fields are exempt — `asked: false`, never typed into), guarded by
`tests/agent_core/test_product_ontology.py::test_every_asked_enum_field_in_v3_offers_other`.
**[ADR 0150](../../../decisions/0150-a-typed-other-answer-is-matched-to-an-option-by-one-small-llm-call.md)
(2026-09-17):** `ingest_profile_answer`'s free-text normalization (`_normalize_enum_free_text`)
stores an exact code/label match with no model call; anything else goes to one class-C call
(`agent_core/enum_answer_match.py::match_enum_answer`, `glm-5p3-flash` pinned in code, reply
`{"value": "<code>"}`). No match or a model failure lands on `"other"` (ADR 0148's `warning`
comes back on the row). ADR 0148's `aliases` attribute is removed.
Drafting (`agent_core.agents.product_import._load_product_inputs`) filters
`profile_answers` to keys in the **profile's own `ontology_version`**'s field set ([ADR 0137](../../../decisions/0137-profile-questionnaire-v3-drops-persona-owners-and-asks-only-what-something-uses.md)
§4, kept) — a dropped key's rows stay in the table (never deleted) and simply stop reaching
`_product_input_document` the same way any future drop would, with no per-key special case.
`agent_core.ontology.CURRENT_ONTOLOGY_VERSION` (`3`) is what a *new* profile pins to
(`get_or_create_org_product_profile`'s callers). **All profiles are v3 from revision `0055` on**
(unit U3, ADR 0140, 2026-09-16): a data migration moves every `product_profiles.ontology_version`
to 3 and, for each stored `repositories` answer, writes a `parts` answer with one whole-repo item
per entry (`path=""`, `role`/`build_command`/`test_command` copied) — idempotent (skips a profile
that already has a `parts` row) and reversible (`parts` is a field no version before v3 defines, so
every `parts` row was written by this migration; downgrade deletes them all and moves
`ontology_version` back to 2). `product_ontology.v1.json`/`v2.json` stay on disk unchanged.
**Unit U4 (spec [phase-b/42](../../specs/phase-b/42-the-parts-tree-is-a-real-tree/spec-plan.md)
`tasks/01`, 2026-09-16, [ADR 0142](../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
§2/VD3/VD4):** `parts.item_fields` gains **`produced_by`** (`enum`, `"auto"｜"human"`, not
required — item field keys are now `repo_url`/`path`/`role`/`build_command`/`test_command`/
`produced_by`, still 6, still no migration). Every `parts` item the interview proposes
(`onboarding_interview.py`'s `_run_loop`) is tagged `produced_by: "auto"`; `Product.tsx`'s
`ProductPartsTree` per-node Confirm (unit U4 `tasks/02`, built 2026-09-16) flips one item's field
to `"human"`, leaving every other item untouched. This is an **item-level** flag,
distinct from the **answer row's** own `produced_by` column above (still `"auto"` until any item
is confirmed) — `agent_core.ontology.compute_completeness` still keys off the row-level column
only and is untouched, so a freshly-proposed `parts` answer still counts as unanswered no matter
what its items carry (ADR 0035, Review Note 1).

**`product_profile_answers.produced_by` is now ranked, not just recorded** ([ADR 0157](../../../decisions/0157-an-auto-proposal-never-overwrites-a-confirmed-answer-and-a-proposal-is-confirmable-in-the-ui.md)
§1, 2026-09-18). `db.upsert_profile_answer` (both backends, ADR 0007 parity) refuses a
`produced_by='auto'` write whose value differs from an existing row whose `produced_by` is anything
other than `'auto'`: the call is a no-op and returns the existing row unchanged. Previously the
content-hash-differs UPDATE overwrote the value **and** reset `produced_by`, so an understanding
re-run proposing a different value silently replaced a person's confirmed answer and sent the step
that had gone green back to blocked. **A confirmed answer now outranks a proposal, permanently.**
Unchanged: `auto` over `auto` still updates, any non-`auto` write still updates whatever is there,
and the same-value-different-producer branch (the confirm-a-proposal flip, no version bump) is
untouched. The rejected proposal is **dropped** — not stored, not re-asked as a question (ADR 0157
§2 names the deferred alternative). The guard lives in the store rather than in
`api/_helpers.py::ingest_profile_answer` so a direct store call cannot bypass it. No migration.

`agent_core.ontology.derive_repo_import_order` is a pure helper (next to the loader, no DB, no API)
turning a role-bearing item list into the suggested multi-repo import order — backends, then
database, then frontend, then other, stable by answer order (it reads only each item's `role`, so it
is shape-agnostic between `repositories` and `parts`) — consumed by unit D8 `tasks/04`'s import,
never enforced. **Closed 2026-09-16** (unit U3 `tasks/03`, same session as the interview rewrite,
user-flagged): `product_import._repositories_answer` and `agent_core/cli/onboard.py`'s repo-profile
draft step now read the **`parts`** answer (every profile is v3 since migration `0055`), projecting
each item's `repo_url`→`url` (dropping `path` — this module's per-repo grain has no sub-path concept
yet) so every downstream `url`-keyed match (`suggested_urls`/`by_url`/`resolve_seeded_commands`) is
unchanged. `product_profiles`: `id` PK ·
`tenant_id`/`org_id` (`NOT NULL`,
index) · `name` · `ontology_version` (which artifact version this profile answers against) ·
`created_at`/`updated_at`. `product_profile_answers` mirrors `baseline_sections`' shape deliberately:
`id` PK · `tenant_id` (index) · `product_profile_id` (`NOT NULL`, index; `UNIQUE(product_profile_id,
field_key)`) · `field_key` (stable forever — a rename orphans answers) · `value_json` · `version`
(monotonic, content-hash-diffed) · `content_hash` · `status` (`observed` → `ratified`, default
`observed`) · `ratified_against_version`/`ratified_by`/`ratified_at` (nullable, set **only** by
`ratify_profile_answers`) · `produced_by` · `created_at`/`updated_at`. `db.upsert_profile_answer`
(`org_id` a required positional; a `status` kwarg **raises `ValueError`** for anything
but `observed` — the same unit-invariant guard `upsert_baseline_section` uses) looks up the field's
`type` via the profile's own `ontology_version` and, for a `secret_ref` field, rejects a
token-looking value through `agent_monitoring.secret_refs.reject_if_credential_shaped` (`HTTPException`
422, same message class as `api._validate_binding_reference`). `db.compute_completeness`-equivalent
logic lives in `agent_core.ontology.compute_completeness` — pure, no DB, never stored (`grep
completeness agent_monitoring/migrations/` is empty by design). A `record_list` field (`repositories`
in v2, `parts` in v3) counts as answered when its value is a list with ≥1 item and every item answers
every `required` item-field;
an incomplete item is reported per-item as `"<field_key>[<index>].<item_key>"` in `missing_required`
rather than the bare field key. **ADR 0155 (2026-09-18):** `UNKNOWN_ANSWER` (and, for a fact-bound
`product_questions` row, a dismiss — `answer_product_question` now posts `unknown=True` through
`ingest_profile_answer` for its field before marking the question `dismissed`) always counts as
answered, never landing in `missing_required`, for any field. A field carrying the new ontology flag
`critical: true` (11 fields that feed a live integration or `org_runtime_config` — see
`product_ontology.v3.json`) resolved this way is instead listed in a fourth return key,
`unresolved_critical: [field_key, ...]` — a non-blocking warning, never a completeness gate. A
good-to-have (non-critical) field resolved the same way produces no signal anywhere. No
`record_list` field is critical today, so this does not change the per-item `missing_required`
behavior described above. A field whose authoritative home is
`org_runtime_config`/`repo_connections` still gets an answer row here (`writes_through_to` in the
ontology) — the row records that it was asked; the authoritative value stays where P7/phase-d/01 put
it. Read via `GET /api/ontology[?version=]` (membership-gated on a required `org_id` query param),
`GET /api/orgs/{org_id}/products/{product_id}/profile`,
`GET /api/orgs/{org_id}/products/{product_id}/profile/completeness`,
`POST /api/orgs/{org_id}/products/{product_id}/profile/clarify-critical` (ADR 0155 — proposes
answers for `unresolved_critical` fields from one free-text note via
`agent_core.critical_field_clarification`, never writes). `POST /api/profile/answers`
(unit D6 `tasks/02`, built 2026-09-01) ingests one interview answer through
`api/_helpers.py::ingest_profile_answer` (ontology check → upsert → write-through), which the hosted
worker also calls in-process when it has no PAT ([ADR 0131](../../../decisions/0131-the-hosted-worker-stores-runtime-ingest-in-process-through-the-routes-own-function.md)).
**No per-category `profile_ratification` gate opens any more** (unit U3, ADR 0140 §5, spec
phase-b/41 `tasks/02`, 2026-09-16): `_maybe_open_profile_ratification_gates` and its call site are
deleted — answering a field is itself the person's decision, the same rule ADR 0134 §3 already gave
a *confirmed* guess. `db.create_profile_ratification_approval`/`find_open_profile_ratification` and
the resolve-path handler (`_approve_profile_ratification`, §*Approvals patch_data*
`type='profile_ratification'`) stay: an already-open or previously-approved gate is neither deleted
nor auto-resolved, only never opened again. See `agent_core/onboarding_interview.py`
for the LLM turn loop + deterministic `detect_answers`. `tasks/03` (built 2026-09-01) closed the
wiring gap (Product shows a parts tree and a question queue instead of the former admin checklist —
see `map/05`):
**[ADR 0077](../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)**
— **one product profile per org, auto-provisioned** (org ≡ tenant, ADR 0067); a conceptually separate
second product is a separate org. `db.get_or_create_org_product_profile(conn, org_id, *, name,
ontology_version)` returns the org's single row, creating it named after the org;
`POST /api/orgs/{org_id}/product-profile` exposes the same get-or-create (membership- or
scoped-PAT-gated, idempotent). `cmd_onboard_repo` still builds a `run_interview` callback
(`cli._resolve_org_product_profile_id` — DB on the hosted worker,
`hosted_client.ensure_org_product_profile` over HTTP — → `run_and_report_onboarding_interview`) — a
**known gap** left by `tasks/03` (below): that function's lazy import of the now-deleted
`OnboardingInterview` class breaks the moment a live onboard actually reaches it (no `--trigger` flag
exists yet to route to the new three-pass API), closed by `tasks/04` (VD12) which rewires this call
site onto `run_repo_pass`/`run_cross_repo_pass`/`run_fit_pass`. No new migration for the profile
tables themselves — `0029` already had them.

**`product_questions`** (added by revision `0056`, unit U3 / [ADR 0140](../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)
§2/§4, spec [phase-b/41](../../specs/phase-b/41-repos-in-settings-ai-led-understanding-on-product/spec-plan.md)
`tasks/03`, 2026-09-16) — the AI-led interview's clarifying questions, replacing the fixed-questionnaire
turn loop `agent_core/onboarding_interview.py` shipped for unit D6. `id` PK · `tenant_id`/`product_id`
(`NOT NULL`, index; `product_profiles.id`) · `moment` (`repo｜cross_repo｜new_repo`, ADR 0140 §2) ·
`question` · `options_json` (2–5 strings, truncated/dropped by the interview module itself before
storage — VD11, not DB-enforced) · `fact_key` (nullable — a v3 ontology key when the question answers
one, `NULL` for a free-form question) · `source_repo_ids_json` · `evidence` · `status`
(`open｜answered｜dismissed`, default `open`) · `answer_option`/`answer_text` (nullable — both `NULL`
for an "I don't know" answer) · `answered_by` (nullable — `NULL` for a system action, e.g. VD3's
cascade dismiss) · `prompt_version` · `created_at`/`answered_at`. `product_profiles` gains
`last_understood_at` (nullable, same migration) — stamped by every interview pass
(`db.set_product_last_understood_at`), compared against each repo's `last_reindexed_at` for the
"code changed since we last understood" banner (VD14, `tasks/04`'s job, not built here).

Store (`db.create_product_questions`/`get_product_question`/`list_product_questions`/
`resolve_product_question`/`dismiss_product_questions_for_repo`/`set_product_last_understood_at`):
`answer_product_question` (`api/_helpers.py`) is the one write path for a person's
answer or dismiss — a `fact_key`-bearing question writes through `ingest_profile_answer` **first**
(`produced_by='interview'`, never `'auto'` — Review Note 2), so its existing admin-only write-through
check still fires and, on a `PermissionError`, leaves the question `open` rather than half-resolved;
only then is the question itself marked `answered`. Dismiss never touches
`product_profile_answers`. `dismiss_product_questions_for_repo` is VD3's repo-removal cascade,
wired into `delete_repo_connection`: a question naming **only** the removed repo is
deleted outright, one naming it **and** others is `dismissed` (`answered_by=NULL`, a system action) —
other repos' parts and answered cross-repo questions are never touched.

**A note is the same row, a different `moment`** (unit U5, [ADR 0145](../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
§2, spec [phase-b/43](../../specs/phase-b/43-the-guided-product-flow/spec-plan.md) `tasks/01`,
2026-09-17): `moment='note'`, `question='Note on section NN — <label>'` (the text the model reads),
`evidence='arc42_section:NN'`, `options_json='[]'`, `source_repo_ids_json='[]'`, `fact_key` `NULL`,
`status='answered'` **from the insert** (never `open` then answered in a second call — a note must
never appear in `?status=open`), `answer_text` = the note, `answered_by` = the writer,
`answered_at` = now, `prompt_version='note-v1'`. Only `01`/`03`/`12` — the sections whose input
document reads `clarifications`. No new column, no migration; `db.create_product_note` is the one
insert path, `db.withdraw_product_notes` (`moment='note' AND status='answered'`
→ `dismissed`, filtered so it never touches a real answered question) the one withdraw path — called
either directly (`POST /api/products/{product_id}/notes/{note_id}/withdraw`) or from the
`section_ratification` reject branch (`map/05` § `POST /api/approvals/{id}/reject`) for every active
note on the rejected section.

Routes: `GET /api/products/{product_id}/questions[?status=open]` (any member, ADR 0037),
`POST /api/products/{product_id}/questions/{qid}/answer` (`{option?, text?, unknown?, dismiss?}`,
`require_org_csrf_header`) → `answer_product_question`, `POST /api/products/{product_id}/understand`
(admin-only, same gate as `POST .../import`) — **501s with a plain message**, not a silent no-op:
the job command (`agent-cli understand-product`) is `tasks/04`'s to build.

The interview itself (`agent_core/onboarding_interview.py`, fully rewritten) is three entry points —
`run_repo_pass`/`run_cross_repo_pass`/`run_fit_pass` — sharing one turn loop, network-free (an
`LLMClient` in, `InterviewResult{proposals, questions, stats}` out; `detect_answers` unchanged from
unit D6). Each turn loads only the skill files (`agent_core/prompts/onboarding_interview/skills/*.md`,
nine files, one per ADR 0140 §3 topic, each `<!-- prompt_version -->`-marked) whose topic still has an
unmet required field or is offered at that pass's moment; guards (VD11) drop a proposal/question
naming a `fact_key` outside the loaded v3 ontology (logged, never stored), truncate >5 options to 5,
and drop a question with <2. The model reply is parsed through the same fenced-```json tolerance
`agents/infrastructure.py::_extract_json` uses — models routinely wrap "JSON only" output in a
fence despite instructions not to. `system.md`/`user_template.md` (`prompt_version` 2) drive the
strict `{"proposals":[...], "questions":[...]}` output; agent key `onboarding_interview` joined class
D in `config/local.json`/`config.example.json` (`glm-5p3-flash`, `max_tokens` 12000 — above class D's
usual 8000, deliberately, ADR 0140 §4) — ADR 0069/0116's class table itself is not edited (append-only;
see the implementation log's 2026-09-16 U3 session C entry instead). `baseline_deriver
.assemble_input_document`/`_product_input_document` gained a `clarifications` kwarg — every
**answered, non-fact** `product_questions` row, loaded by `product_import._load_product_inputs`
(a fourth source alongside roster/connections/profile_answers) and folded into the 01/03/12 input
document as its own sorted `clarifications` list (never §05 or §11's documents).

**`doc_mirror_files`** (added by revision `0028`, unit D7 / [ADR 0075](../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md),
spec [phase-d/15](../../specs/phase-d/15-documentation-mirror/spec-plan.md)) — a durable, **verbatim**
copy of a connected repo's *documentation* files (never source), the named exception to
[ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)'s custody
clause. `id` PK · `tenant_id` (`NOT NULL`, index) · `repo_connection_id` (`NOT NULL`, index;
`UNIQUE(repo_connection_id, file_path)`) · `file_path` (repo-relative posix) · `version` (integer,
starts at 1, monotonic per row) · `content_hash` (`sha256` of `agent_monitoring/doc_mirror.py::normalize_mirror_text`
— **line-ending normalization only, no boilerplate stripping**, deliberately *not*
`baseline_sections.py::normalize_section_text`) · `text` (the customer's own file, byte-identical modulo
CRLF→LF) · `produced_by` (nullable — `"onboarding"`) · `created_at` / `updated_at`. **Deliberately absent
vs. `baseline_sections`:** `status`, `ratified_*`, `arc42_section`, `input_digest` — no ratification, no
persona, no write guard, no version history (a re-report overwrites `text`/`content_hash` in place —
ADR 0075 Decision 2/3). Written only via runtime → backend ingest (`POST /api/docs-mirror/files`, from
`agent-cli report-docs-mirror`), which **reconciles the connection's full row set** to the reported list
(`db.replace_doc_mirror_files` — upsert each path by content hash, delete any row whose path is not
reported). `db.upsert_doc_mirror_file` / `replace_doc_mirror_files` / `get_doc_mirror_files` /
`get_doc_mirror_file` (`org_id` a required positional). `db.delete_repo_connection`
**cascades** to this table (ADR 0075 Decision 4 — a condition of the custody promise; it does *not*
retroactively fix `baseline_sections`' own missing cascade). Unit U3 (ADR 0139 VD3, spec phase-b/41
`tasks/01`) extends the same cascade — now scoped by an optional `product_id` keyword — to
`block_realizations` (`delete_block_realizations_for_connection`, exact `repo_connection_id` match,
another repo's rows untouched) and to the `parts` profile answer
(`remove_repo_from_parts_answer`, filters out items whose `repo_url` matches; a raw update, not
`upsert_profile_answer`, since this is a structural cascade, not a new observation, and must not
bump `version`). `parts` exists from ontology v3 on (unit U3 `tasks/02`, built 2026-09-16, revision
`0055`) — on a profile with no `parts` answer yet (a fresh v3 profile the interview has not reached
yet, `tasks/03`'s gap) this is a no-op. `product_questions`' own cascade (`source_repo_ids_json`) is `tasks/03`'s — the one
named call site is the comment inside `delete_repo_connection` itself, no stub table access.
**`repo_docs_pages` / `repo_docs_links`** (revision `0068`, unit U41 / [ADR 0232](../../../decisions/0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md),
spec [phase-b/84](../../specs/phase-b/84-repo-docs-from-the-code/spec-plan.md) VD3) — our own AI-written,
code-checked documentation of a connected repo's code (never source, config values or secrets;
`repo_docs.assert_storable` refuses fenced code and verbatim ≥60-char source lines, and
`repo_docs.redact_secrets` masks secret-shaped values as `**•••**`, before any write). `repo_docs_pages`: `id` · `tenant_id` · `repo_connection_id` ·
`page_key` (`UNIQUE` with the connection) · `kind` · `title` · `folder_path` · `summary` ·
`prior_summary` · `body_md` · `origin` (`code｜ai｜flow`) · `content_hash` · `version` (+1 only when the
hash changes) · `commit_sha` · `status` (`current｜stale｜failed`) · `error` · timestamps.
`repo_docs_links`: `page_key` · `line_no` · `target_kind` (`file｜route｜class｜name`) · `target_path` ·
`target_name` (a `route` link's is `"<METHOD> <path>"`; links written before spec phase-b/91 carry the path alone and still match) · `blob_sha` · `status` (`verified｜unverified｜stale`) · `checked_at`. Written through
`db.replace_repo_docs_pages` (one transaction) and `set_repo_docs_link_statuses`; read through
`list_repo_docs_pages` / `get_repo_docs_page` / `list_repo_docs_links`. Spec phase-b/91 (ADR 0244 §1): a folder page under a ticked path
lists every file, one `file` link per line (carrying `blob_sha`) — `` - `path` `` (read), `- Skipped: <path> — <reason>`, `` - `path` — not read: over 1 MiB `` — and those marks, not a column, are what the next write compares blobs with.
`repo_connections.onboarding_state.steps.repo_docs` gains `read_rules` (`2` once a full write used these rules), `ticked_paths` (sorted) and, when the skip check failed, `skip_check_failed` (text). `db.delete_repo_connection`
**cascades** to both tables in the same transaction, beside `doc_mirror_files`.

**`repo_docs_choices`** (revision `0073`, unit U53 / [ADR 0261](../../../decisions/0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md) §5,
spec [phase-b/96](../../specs/phase-b/96-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request/spec-plan.md) VD9) — the repo-docs
pages a planning run chose for one request, per repo. `id` · `tenant_id` · `dossier_id` · `repo_connection_id` ·
`chosen_json` (list of `{key, reason, version}`, keys in VD1's `<repo>:<page_key>` form; default `'[]'`) ·
`skipped_json` (list of keys; default `'[]'`) · `created_at` · `updated_at`. `UNIQUE (tenant_id, dossier_id, repo_connection_id)`
(`uq_repo_docs_choices_key`), index `(tenant_id, dossier_id)`. Written only by `db.save_repo_docs_choice` — one atomic
`INSERT … ON CONFLICT … DO UPDATE` that keeps `created_at` (never read-then-write); read by `db.get_repo_docs_choice`
(`chosen`/`skipped` decoded). Both on both backends. Callers (spec phase-b/96 session B, 2026-10-12), on the DB-direct
path with a request only: `plan_build._prepare_repo_docs_choice` reads it before the plan (a row means no pick call;
a saved key whose page is gone is dropped), and `plan_build._save_repo_docs_choice` writes it right after the plan
returns — after a questions reply and after a spec reply alike. A developer's PAT run never reads or writes it. `db.delete_repo_connection`
**cascades** to it in the same transaction, beside `repo_docs_pages`.

**`change_log`** (revision `0074`, unit U55 / [ADR 0266](../../../decisions/0266-a-change-record-written-by-database-triggers-tells-the-web-app-what-changed.md),
spec [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) `tasks/04`) — the change record that tells
open pages what changed. `seq` (SQLite `INTEGER PRIMARY KEY AUTOINCREMENT`, Postgres `BIGSERIAL`) · `org_id` · `kind`
(`request`｜`repo`｜`job`) · `key` (text, `''` allowed) · `changed_at` (UTC ISO, `…T…Z`, millisecond). Index
`idx_change_log_org_seq (org_id, seq)`. **No Python code writes it**: AFTER INSERT / UPDATE / DELETE triggers on 11 tables
insert one row in the same transaction as the change (DELETE reads `OLD`), so a write from a job subprocess is recorded
the same way as one from the web process. Trigger list (ADR 0266 §3): `dossiers` → request/`id`; `dossier_learnings`,
`dossier_notes`, `feature_scores`, `sessions` (only when `dossier_id IS NOT NULL`, VD12), `dossier_persona_delegations`
(org looked up from `dossiers`, `''` when gone) → request/`dossier_id`; `packets` when `subject_type = 'dossier'` →
request/`subject_id`; `approvals`, `recommendations` → request/`''`; `repo_connections` → repo/`id`; `jobs` → job/`job_id`.
Both dialects are built from one list in the migration (SQLite triggers; Postgres one `plpgsql` function per table).
Read by `db.list_changes_since(conn, org_id, seq)` (oldest first, ≤ 500 rows); `db.prune_changes(conn, older_than_iso)`
deletes rows older than 1 hour (the stream loop calls it at most once a minute per process). Both on both backends.
`seq` is the `id`/`version` of the frame `GET /api/changes/stream` sends (`map/05`): `{"kind", "key", "version"}`, no row
data. **A table added to a page's read needs its trigger in a new migration** (Review Note 7); a later SQLite migration
that recreates one of these 11 tables must re-create its three triggers.

**`section_claim_checks`** (revision `0069`, unit U42) — **dropped by revision `0071`** ([ADR 0254](../../../decisions/0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md) §2, spec [phase-b/94](../../specs/phase-b/94-retire-the-web-apps-brain-claim-check/spec-plan.md) VD2). The marks are lost on purpose; the downgrade recreates the table empty, exactly as `0069` made it. No store function reads or writes it on either backend.

**Unit U43 + D19 additions (no migration; phase-b/86, ADR 0235/0237).** `approvals.patch_data.close_proposal`
on a `section_ratification` card (written by the `close-update` job: `cmd_close_update` → `create_section_ratification_approval`): `dossier_id` ·
`request_title` · `product_id` · `proposed_text` · `before_text` · `diff` (`prose_diff`) · `evidence[]` · `dropped_ops`
· (spec phase-b/95, ADR 0253) `ops[]` = `{label: "behaviour"|"correction", evidence, op, key}`, one per op that took effect,
labelled by where its evidence was found, and `dropped_record_only` (absent on cards opened before spec 95; the SPA then shows `evidence[]` only)
(a card opened before ADR 0254 may still hold a `claim_checks` key; nothing reads it — spec phase-b/94 VD3); the proposal lives only here until approve
(`_approve_close_proposal` then writes `baseline_sections` with `produced_by="close:<dossier>"`). `repo_docs_pages` gains rows with
`origin="close"` and keys `decisions/request-<dossier_id>` (plus the `decisions` index line); they are written with
`only_page_keys` so a partial write never removes them.
The close also appends `{gate: "close_update", text: "Close update could not read the merged code (<reason>). …"}` to
`dossiers.feature_brief_json.appends[]` when a merged PR's code could not be read (spec phase-b/95 VD9). The line is best-effort: a
failed write is named `brief line (…)` in the job's failures (exit 1), never a traceback; a request with no brief is not a failure.
Its build-record read uses `_dossier_build_records` (one `list_runs(..., dossier_id=)` query, not the org's whole history), whose `evidence_results[]` now also carry the evidence item's `source` and `ref`.

Discovery is `agent_core/agents/onboarding.py::discover_doc_mirror_files`
— walks `docs_bridge.DEFAULT_DOC_ROOTS` (minus `EXCLUDED_DOC_DIRS`) + **every** top-level file with a
doc extension ([ADR 0158](../../../decisions/0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md)
§3 retired the README*/CONTRIBUTING*/CHANGELOG*/AGENTS*/CLAUDE* name allowlist — it made a root
document under its own name invisible, and the evidence repo's 26,014-char build brief was one;
`agents`/`claude` survive as `DOC_MIRROR_AGENT_FILE_PREFIXES`, a **statistic** for unit D9's
`stats["agents_claude_files"]`, no longer a filter. The repo-profile folder itself,
`.sdlc-agent*`, is still excluded from the walk explicitly so our own materialized `AGENTS.md` is never
mirrored back as customer documentation),
extension allowlist `.md｜.mdx｜.txt｜.rst`, per-file ceiling 1 MiB (`DOC_MIRROR_MAX_FILE_BYTES`); wired into
`cmd_onboard_repo` via `RepoOnboarder.run/_finish(report_docs_mirror=…)` → `cli._discover_and_report_docs_mirror`
(best-effort — a transport failure spools, never fails the onboard; on the hosted worker — no PAT, an
`org_id` — it reconciles in-process through `api/_helpers.py::ingest_doc_mirror_files`, the function
`POST /api/docs-mirror/files` itself calls, [ADR 0131](../../../decisions/0131-the-hosted-worker-stores-runtime-ingest-in-process-through-the-routes-own-function.md); a step whose files were only spooled reports `error`, not
`done`; standalone CLI use with no
`--org-id`/`--connection-id` skips it, same as the baseline step). Read via
`GET /api/orgs/{id}/repos/{repo_id}/docs-mirror` (list, no `text`) and
`GET …/docs-mirror/{file_path:path}` (one file, with `text`).

**`doc_selection_orders`** — **dropped** by revision `0059` ([ADR 0161](../../../decisions/0161-document-selection-order-is-a-fixed-rule-not-a-model-ranking.md)
§6), 2026-09-18. Added by revision `0058` ([ADR 0158](../../../decisions/0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md)
§2) as the cached ranking of one connection's mirrored documents (`id` PK, `tenant_id`,
`repo_connection_id` `UNIQUE`, `tree_hash`, `ordered_paths_json`, `created_at`/`updated_at`) — it
existed so a *model* could choose which documents an over-budget repository contributes without
breaking the `input_digest` gate. ADR 0161 replaced the model-ranked order with
`doc_corpus.selection_order`, a fixed, deterministic rule that needs no cache to stay stable, and
retired the `doc_ranker` agent key with it — the table is kept in this record for history, not
because anything still reads or writes it.

**`incident_records` + `signal_records`** — added by revision `0060` ([ADR 0174](../../../decisions/0174-known-log-noise-is-remembered-per-product-and-only-a-new-or-returned-signal-becomes-an-incident-candidate.md)
§10, spec phase-b/48 `tasks/01`), one migration, both tables, both backends (`db.upsert_signal_shown` / `list_signal_records` /
`list_incident_records`; `db_sqlite` + `db_postgres`). Both `tenant_id` (`org_id ≡ tenant_id`, ADR 0067) and `product_id`
scoped. **`incident_records`** — a plain log, **never machine-written** (only tasks/02's "Record incident" POST will write it):
`id` PK · `tenant_id` · `product_id` · `title` · `incident_date` · `severity` · `files_json` · `summary` · `root_cause` ·
`fix_reference` · `source` (`app｜mirror`) · `body_md` (incidents frontmatter shape) · `created_by` · `created_at`; index on
`(tenant_id, product_id)`. **`signal_records`** — the digest's only cross-run memory, one row per (product, signature):
`id` PK · `tenant_id` · `product_id` · `signature_hash` (sha256 of masked template + service + exception type + top frame,
`agent_core/logs/signature.py`) · `masked_template` · `service` · `exception_type` · `top_frame` · `state`
(`shown｜known｜fixed`, default `shown`) · `first_seen` · `last_seen` · `last_shown_at` · `marked_by` · `fixed_reference` ·
`created_at`/`updated_at`; `UNIQUE (tenant_id, product_id, signature_hash)`. `upsert_signal_shown` (the digest run) inserts
`shown`, bumps `last_seen`/`last_shown_at` on conflict and **never writes `known`/`fixed`** — those move only through the
marking route (tasks/02). The product's log profile is not a table: a `wiki_pages` row, `scope="log-profile"`,
`page_key = product_id`, body = JSON (`watch_terms`, `line_start_regex`, `json_keys`, `severity_map`); read-only in tasks/01.
One loader for every reader: `agent_core/logs/store.py` (`load_signals`, `upsert_shown`, `load_incidents` — mirror
`incidents/**` + app rows, deduped on title+date).

**`jobs`** — `job_id` PK · `tenant_id` (`NOT NULL`, **no default** as of revision `0003` — D10;
`create_job`'s Python-level `tenant_id="local"` default is gone too, replaced by a required `org_id`
argument) · `action` · `args_json` · `status` · `priority` · `timeout_seconds` · `run_id` → `runs` ·
`pid` · `error` · `submitted_at` · `started_at` · `completed_at` · `initiated_by` (added by revision
`0005`, nullable text — the carrier `api_create_job` fills from `identity.email` and
`JobWorkerPool._run_job` reads back to pass `agent-cli <action> --initiated-by <value>` to the
subprocess it spawns, since that subprocess has no live `Identity` of its own) · indexes on `status`
and `tenant_id`

**`schedules`** (added by revision `0012`, [phase-4/03 task 01](../../specs/phase-4/03-scheduled-audit-runner/tasks/01-schedules-table.md)) —
`schedule_id` PK · `tenant_id` (`NOT NULL`, default `'local'`) · `name` · `cron` · `action` ·
`args_json` · `overlap_policy` (`NOT NULL`, default `'skip'` — `skip` \| `queue` \|
`cancel_previous`, spec-plan.md Verified Decision 2's overlap-policy table) · `timeout_seconds`
(`NOT NULL`, default `1800`) · `enabled` (bool, `NOT NULL`, default `true`) · `last_fired_at`
(nullable text — an audit field only, **not** a catch-up cursor: a schedule missed while the
process was down fires at its next future slot rather than being replayed, Verified Decision 2) ·
`last_job_id` (nullable) → `jobs(job_id)` · `created_at` · indexes on `enabled` and `tenant_id`. No
execution path bypasses `enqueue_job()` — a schedule's only side effect is a `jobs` row, submitted
by `agent_core/scheduler.py`'s `SchedulerLoop` (phase-4/03 task 02, not yet built), a daemon thread
on the same FastAPI lifespan as `JobWorkerPool` per [ADR 0023](../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md).

**`audit_reports`** (added by revision `0013`, [phase-4/01 task 02](../../specs/phase-4/01-architecture-compliance-audit/tasks/02-llm-narration-and-report.md)) —
`report_id` PK · `tenant_id` (`NOT NULL`, default `'local'`) · `run_id` (nullable) → `runs(run_id)` ·
`kind` (`NOT NULL` — `'compliance'` is the only kind Task 02 writes; `'infra'`/`'ux_errors'` are
future audit types sharing this table's shape) · `findings_json` (`NOT NULL` — Task 01's
deterministic findings, stable ordering) · `narrative` (nullable — the LLM pass's output; null
when that pass fails or wasn't run, the report degrades rather than disappearing) · `fingerprint`
(`NOT NULL` — hashes the deterministic findings only, never the narrative, so "nothing changed
this week" is a computable claim) · `created_at` · `repo_connection_id` (nullable text, added by
revision `0030`, unit D4, ADR 0073 — existing rows stay `NULL`; only `infra-audit`/`pipeline-audit`/
`sre-digest` callers that were given `--repo-connection-id` populate it going forward) · index on
`(kind, created_at)`. Written by `agent_core/cli/audit.py::cmd_audit` via `db.create_audit_report`; the delta view
reads the previous row of the same `kind` via `db.get_latest_audit_report` before writing the new
one. **Unit R20 (2026-09-19, no DDL):** `kind="pipeline"` findings carry `pipelines[].trigger` and `runs[].branch`; the hosted §07 run writes `infra`/`pipeline` rows with `tenant_id=<org>` and one shared `run_id` (the eligibility helper recomputes §07's `input_digest` from them); `kind="pipeline_status"` rows carry the checked build run's `run_id` and `{pr_number, pr_url, merged, merge_commit_sha, checked_at, lines[]}`. `get_latest_audit_report` takes an optional `repo_connection_id` filter (default `None` = the
original tenant-only behavior every pre-D4 caller keeps); D4's section-11 ratification-open attach
is the only caller that passes it.

**Identity tables** (revision `0002`, Phase D spec 01 — accounts, orgs & repo connections):

- **`users`** — `id` PK · `email` (unique) · `first_name` · `last_name` · `job_title` (nullable text — migration 0061, ADR 0181; **the display name is derived** as `trim(first_name + " " + last_name)` by `derive_display_name`, never stored — `display_name` was dropped) · `oidc_subject` (unique) · `created_at`. First/last are seeded from Auth0 `given_name`/`family_name` on the create path only; the user's edit (`PUT /api/me/profile`) is final.
  `email` is stored as received from the identity provider, not lowercased at write (VD12: no
  backfill) — `db.get_user_by_email` matches case-insensitively (`LOWER(email) = LOWER(?)`, unit P8
  `tasks/03`, VD11), so lookup, not storage, is what makes account linking and invite resolution
  case-invariant
- **`orgs`** — `id` PK · `name` · `created_at`. **`orgs.id` is the value written to
  `runs.tenant_id`/`jobs.tenant_id`/`approvals.tenant_id`** (D8) — no separate tenant table, no
  mapping table. Revision `0003` creates the default org with `id='local'`, matching the only
  `tenant_id` value that existed pre-Phase-D, so the historical rows needed no rewriting.
- **`org_members`** — `(org_id, user_id)` composite PK → `orgs`/`users` · `created_at` · `role`
  (`TEXT NOT NULL DEFAULT 'member'`, DB `CHECK (role IN ('admin','member'))`). Binary org role added
  by revision `0014` (phase-b/10 unit S1,
  [ADR 0045](../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) —
  supersedes the "No role column (D6)" note). **The earliest-joined member of each org is `admin`**
  (`create_org` writes the creator as `admin`; `0014` backfills `MIN(created_at)`, tie-broken by
  `user_id`, per org). `admin` gates org-configuration mutation routes only; reads and approval
  resolve/reject stay member-open. Not a `viewer`/`owner` tier — the `CHECK` can widen later without
  a data migration. **Wire contracts (phase-b/10 task 02):** `GET /api/orgs/{org_id}/members` rows
  carry `role` (`list_org_members` `SELECT`s `m.role`; `OrgMember` TS type gains it);
  `PUT /api/orgs/{org_id}/members/{user_id}` takes `{role: "admin"｜"member"}` and returns
  `{user_id, role}` (`db.set_org_role` / `db.count_org_admins` — the last-admin guard
  refuses to drop an org's `admin` count below 1). **(phase-b/10 task 03):** `GET /api/me` and the
  `POST /api/session/switch-org` response (both built by `_me_payload`) carry `role` = the caller's
  role in the *effective* org (Review Note 7 — per-current-org, not global; the switch-org override
  reports the new org's role), and each `orgs[]` entry carries `{id, name, role}` — the caller's role
  in that org. The `Me` / `OrgSummary` TS types gain `role`; the SPA hides admin-only controls when
  `me.role !== "admin"` (`Settings/`, `CommandPalette.tsx` — cosmetic, server-enforced).
- **`founder_links`** — `token` PK (opaque, CSPRNG, `auth.py::new_founder_token`) · `email`
  (lowercased at write, VD11) · `minted_by` (`users.id`) · `minted_at` · `expires_at`
  (`minted_at` + 7 days) · `consumed_at` (nullable) · `consumed_by_user_id` (nullable, `users.id`).
  Added by revision `0039` (unit P8, [ADR 0091](../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md),
  spec phase-b/36 `tasks/02`) — the only path left to create an `orgs` row (`POST /api/orgs` is
  retired-but-kept: unit P8 `tasks/03` ran; ADR 0091 VD10 kept the route registered but it 403s
  unconditionally for every caller — in-app org creation is retired, the route remains for the
  hosted flow). `db.consume_founder_link`'s
  `UPDATE ... WHERE consumed_at IS NULL` is the single-use guard — a second consume attempt is a
  no-op, not a race. No index beyond the PK: mint/consume both look up by `token` alone.
- **`platform_roles`** — `(user_id, role)` composite PK → `users` · `created_at`. Reserved per
  [ADR 0017](../../../decisions/0017-platform-admin-boundary-reserved-not-built.md): a table
  separate from `org_members`, written and read by nothing in v1 — do not delete as dead schema.
- **`api_tokens`** — `id` PK · `user_id` → `users` · `org_id` → `orgs` · `name` · `token_hash`
  (unique) · `prefix` · `created_at` · `last_used_at` · `expires_at` · `revoked_at`. Backs the
  bearer PAT in [ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md).
- **`repo_connections`** — `id` PK · `org_id` → `orgs` · `provider` · `remote_url` ·
  `default_branch` (set from the connect form's body, or — phase-b/40 VD3, 2026-09-15 — filled once from
  the onboard's `steps.repo_reachable.default_branch` by `set_repo_connection_default_branch_if_empty`,
  called from both `onboarding_state` writers: `cli/onboard.py`'s direct-DB save and `POST
  …/onboarding-state`; an already-set branch is never overwritten) · `cache_mode` (`customer_vpc` \| `our_pods`) · `cache_config` (a
  `agent_core/secrets.py::SecretResolver` reference, never a plaintext credential — no
  `access_token` column, the shape [ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  rejected) · `created_at` · `last_verified_at` · `onboarding_state` (JSON text, added by revision
  `0006` — phase-d/06 task 01: `{"status": ..., "steps": {step_name: {"status", "error"?, ...
  counts}}}`, one blob rather than a column per checklist step, matching `context_snapshots`'
  existing structured-JSON-in-text convention; every `error` string is passed through
  `agent_core.git_redaction.redact_git_output` before it is persisted or returned — unit X3 /
  [ADR 0070](../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
  §3, since the checklist renders it to the UI. **Unit U4 (2026-09-16, [ADR 0142](../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
  §1/VD1/VD2):** the `map_built` step's `folders` list (`agent_core.agents.onboarding.build_folder_report`)
  now walks **breadth-first** — every depth-1 folder listed before any depth-2, every depth-2
  before any depth-3 — to `FOLDER_REPORT_MAX_DEPTH=3` (was 2), capped at
  `FOLDER_REPORT_MAX_ENTRIES=800` (was 200); the skip list is unchanged. The step detail also
  carries `folders_truncated` (bool) and `folders_total` (int, the full breadth-first count within
  depth 3 with no budget) — `build_folder_report_with_totals` is the one function both call sites
  (this `map_built` write and `cli/onboard.py`'s `_repo_evidence` repo-evidence builder) use, so the
  shape cannot drift between them. `build_folder_report` itself keeps its old signature and return
  shape for any other caller. **phase-b/40 VD2 (2026-09-15):** `status` may also be
  `"queued"` with a `job_id` key — written by `enqueue_reindex_job` when a hosted `onboard-repo` job is
  created or reused (existing `steps` kept); the job runner (`orchestrator._fail_queued_onboarding_state`,
  both `complete_job(…"failed"…)` sites) rewrites a checklist still `queued` for that `job_id` to
  `{"status": "failed", "job_id", "error": <redacted, last 500 chars>, "steps"}`, and
  `fail_orphaned_jobs` fails a checklist left `queued` for a job no longer in the queue, in the same pass
  as `running`. The `repo_reachable` step's `done` detail carries `default_branch` (HEAD branch; absent
  when detached). **`tasks/05`/`06` (unit D9, ADR 0096 §7/ADR 0098 §4/§5,
  built 2026-09-06) add two more step keys**, both best-effort and both written by
  `cli._check_repo_profile_quality` at mirror time: `repo_profile_contradiction`
  (`{"contradictions": [{"job", "ours", "theirs"}], "repo_profile_version"}`, a genuine
  build/test command mismatch against the mirrored `AGENTS.md`/`CLAUDE.md`) and
  `repo_profile_growth` (`{"tripwire": "length"｜"heading", "note", "repo_profile_version"}`, the
  >150-line / off-template-heading tripwire). Both are de-duplicated on `repo_profile_version` against
  the prior `onboarding_state` blob — a step already recorded for the connection's current version is
  not repeated — and neither ever creates an `approvals` row) · `repo_profile` (text, added by revision `0006` as
  `product_rules_override`, **renamed and retargeted** by revision `0043` — unit D9, ADR 0096 §1 —
  a repo-profile body, materialized into the working tree at a collision-resolved
  `<folder>/AGENTS.md` on every onboarding/reindex run, including a local checkout, and **never**
  `git add`ed, committed or pushed. Populated one of three ways: the static starter template
  (`repo-profile` action `template`), left empty (`skip`), or — `tasks/03`, ADR 0096 §3, built
  2026-09-06 — drafted once by `agent_core/repo_profile_deriver.py`'s input-gated pass, guarded on
  this column being empty so a customer edit is never overwritten) · `repo_profile_version` (text,
  added by revision `0043` — the content hash of `repo_profile` (`agent_monitoring.baseline_sections.
  section_content_hash`, ADR 0047 §2's rule reused, not a second copy), `null` until the customer's
  first `PUT /api/orgs/{org_id}/repos/{repo_id}/repo-profile` — `tasks/03`'s drafting pass never sets
  it, so a freshly drafted, never-edited profile also reads `version: null` — `tasks/04`, ADR 0096
  §4/§5, built 2026-09-06)
  · `last_push_seen_at`,
  `last_reindexed_at` (text timestamps, added by revision `0008`
  — phase-d/06 task 02, Steps 8-9: stamped by `GitHubWebhookHandler`'s push-event branch and by
  `cmd_onboard_repo` on success respectively; `GET .../onboarding` derives a `stale` boolean from
  the two — `last_push_seen_at` set and newer than (or `last_reindexed_at` still null) — no separate
  scoring column, per D6's "no scheduled cron" / this task's "no new scoring mechanism" instruction)
  · `execution_mode` (text, `NOT NULL DEFAULT 'local'`, added by revision `0027` — unit X3 /
  [ADR 0070](../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
  §4) **dropped by revision `0057`** (unit R19, [ADR 0149](../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md),
  spec phase-d/30 `tasks/04`, 2026-09-17) — there is no more per-repo local/hosted choice, every
  connection is hosted. `agent_monitoring.api.enqueue_reindex_job` — the one onboard/reindex gate
  shared by `/onboard`, `/reindex`, and `cmd_reindex_push` — now always enqueues a hosted
  `onboard-repo` job)
  · `github_installation_id` (bigint, **nullable, no default**, added by revision `0051` — unit X1 /
  [ADR 0127](../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)
  §2: the connection's own install of the VyomGrid GitHub App. `NULL` = use the org's
  `org_runtime_config.github_installation_id`, the state of every pre-`0051` row, so no backfill.
  `agent_core/git_credentials.py::_github_adapter` prefers this column, falls back to the org-level
  id, and returns `None` (ambient git auth) when neither is set. An installation **id**, not a
  credential — ADR 0070 §2's no-credential rule stands. Written only through
  `set_repo_connection_github_installation_id`, whose one intended caller is the
  install callback (spec phase-b/38 `tasks/03`, not yet built); returned read-only on
  `GET /api/orgs/{org_id}/repos[/{id}]`)
  · `scan_root` (text, `NOT NULL DEFAULT 'src'`, added by revision `0052` — G6 Layer 2, ADR 0045.
  Removed from both UI pages 2026-09-15 (ADR 0139). Set on
  `POST /api/orgs/{org_id}/repos` (`RepoConnectionCreateRequest.scan_root`) and correctable via an
  optional body on `POST .../onboard` and `.../reindex` (`update_repo_connection_scan_root`), still
  reachable from the API bodies and `agent-cli --scan-root`, just no longer from
  either page. Read by `enqueue_reindex_job` (into the job argv, replacing the old hardcoded literal;
  `local_onboard_command`, its sibling reader, was dropped with unit R19, spec phase-d/30
  `tasks/04`, 2026-09-17). **Correction to the original G6
  write-up:** passed through to `codebase_map_project.generate_map_file`'s `root` argument, but
  `build_map`'s Cypher query never filters `File` nodes by it — indexing always covers the whole
  checkout. This column is honest per-connection metadata, not a scoping control; a 0-file map
  (`onboarding.py::materialize`'s `map_built` error/warning) means the repository has no mappable
  files at all, never a scan-root mismatch)

- **`org_agent_settings`** — `(org_id, agent_name)` composite PK → `orgs` · `enabled` (bool) ·
  `updated_by` · `updated_at`. Added by revision `0004` (Phase D spec 02 — agent registry &
  capability card). **Org-wide only — no `repo_scope` column** (D2). A missing row for an
  `(org_id, agent_name)` pair means default-enabled, enforced entirely in
  `agent_monitoring/api.py::api_create_job` (D3 — `agent_core/` never queries this table; hosted-only
  enforcement, so `agent-cli` run locally is unaffected by an org's setting).

**Notification preferences + delivery ledger** (revision `0009`, [phase-d/08 task 01](../../specs/phase-d/08-notification-and-async-approval/tasks/01-schema-recipients-email.md)):

- **`notification_preferences`** — `(user_id, org_id, event_type, channel)` composite PK →
  `users`/`orgs` · `frequency` · `created_at`. No row means "use the default" (D4: immediate for
  `event_type="approval"`, digest for everything else) — an empty table is a valid, working state.
  `frequency` is one of `"immediate"`/`"digest"`/`"off"` (`"off"` added in
  [phase-d/08 task 02](../../specs/phase-d/08-notification-and-async-approval/tasks/02-digest-rejection-writeback-preferences-ui.md)
  — no delivery is even queued). Read/written by `GET`/`PUT /api/me/notification-preferences`
  (thin wrappers over `db.list_notification_preferences`/`upsert_notification_preference`, no
  approval logic).
- **`notification_deliveries`** — `id` PK · `approval_id` → `approvals` (nullable) · `run_id` →
  `runs` · `user_id` → `users` · `channel` · `external_ref` (nullable — reserved for a future
  channel that needs a message/thread id to update in place, e.g. Slack once D1's deferred
  interactivity work happens; unused by email in v1) · `status` · `sent_at`. Read by
  `notify_approval_created`'s dedupe check (`find_recent_delivery`): a `run_id`/`user_id`/`channel`
  with an existing `status="sent"` **or `"queued"`** row is not notified again — one run collapses
  to one email per recipient, not one per approval. `status="queued"` (task 02) marks a
  digest-frequency delivery not yet sent — it *is* the digest cursor: `db.list_queued_notification_deliveries`
  (join to `users`/`approvals` for the recipient's email + a label/link) reads every queued row,
  `run_digest_pass` bundles them per user into one email, and `db.mark_notification_delivery_status`
  flips each to `"sent"`/`"failed"` — no separate last-digest-sent timestamp exists.

No separate channel-identity mapping table exists: D3 resolves the email channel identity to the
existing `users.email` (the same OIDC-verified address the user logs in with), and D5 resolves
recipients to "everyone in the org" via the existing `org_members`/`users` join
(`list_org_members`) — no new recipient-resolution schema was needed. Recipient
resolution/email delivery in `notifications.py::notify_approval_created` only runs when a caller
supplies `conn`/`org_id`; the local no-login CLI path never does
([ADR 0016](../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)), so
it is unaffected and keeps getting only the unrouted Slack broadcast it always has.

**Scoping is structural (D10):** every SQL accessor in `db_sqlite.py`/`db_postgres.py` that reads or
writes `runs`/`approvals`/`jobs` takes `org_id` as a **required positional parameter** (no default,
no `Optional`) — `get_run`, `list_runs`, `get_approval`, `list_approvals`, `get_stats`, `list_jobs`,
`create_job`, and — closed in [phase-d/01 task 02](../../specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/02-auth-boundary-and-default-deny-scoping.md),
since task 01 left them unscoped despite being routed — `get_job`, `pause_job`, `resume_job`,
`cancel_job`. Same treatment for the JSONL path's `AgentHistoryEngine.list_runs` (`history.py`) —
its `org_id` filter is no longer optional.

**The auth boundary is built** (task 02): every `/api/*` route, plus `/`, `/runs/{id}`, `/approvals`
and `/ui/approvals/*`, resolves `org_id` from `agent_monitoring/auth.py`'s `get_identity` dependency
— a session cookie or bearer PAT in `hosted` mode, a synthetic local identity in `local` mode. No
route accepts `tenant_id`/`org_id` from the client any more; the `_UNSCOPED_ORG_ID` fallback and
every caller-supplied `tenant_id` query parameter from the interim state task 01 left behind are
gone. New identity-side accessors (`get_user*`, `create_user`, `create_org`, `get_org`,
`add_org_member`, `is_org_member`, `list_orgs_for_user`, `*_repo_connection*`, `*_api_token*`)
follow the same "no default" discipline where they take a caller-controlled id at all.

**Adding a column** means editing `db_sqlite.py`, `db_postgres.py`, and any re-exported accessor in
`db.py` together — see [../skills-handbook.md](../skills-handbook.md) §S5.

**The Settings UI is built** ([phase-d/01 task 03](../../specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/03-sign-in-and-org-screens.md)):
`GET /api/orgs/{org_id}/members` (backed by a new `list_org_members` join) and `PATCH /api/orgs/{org_id}`
(backed by a new `update_org_name`) were added alongside the existing invite/repo/token routes to
power `frontend/src/pages/Settings/` — org rename, member list, invite, connect/disconnect a
repo, and mint/list/revoke API tokens, all client-scoped to `identity.org_id` from `GET /api/me`,
never a client-supplied org. `App.tsx` now resolves identity before rendering anything (`fetchMe()`
→ signed-out screen on 401, else the shell); `frontend/src/identity.tsx` provides it via context.
`frontend/src/api.ts`'s `request()` sends `credentials: "include"` and echoes the non-HttpOnly
`agent_platform_csrf` cookie back as `X-CSRF-Token` (JSON bodies) or a `csrf_token` field (`FormData`
bodies) on every state-changing call — the SPA never stores a token itself (ADR 0020).
`components/ErrorState.tsx` renders 401/403/404 as distinct explained states, not a generic error
banner. **The four-location shell is built** ([phase-d/04 task 02](../../specs/phase-d/04-workspace-shell-and-navigation/tasks/02-entity-model-nav-and-shared-states.md)):
Settings is one of `Nav.tsx`'s top-level links (Inbox / Activity / Product / Agents / Sessions /
Settings — `Product` added unit U1, spec phase-b/39, [ADR 0129](../../../decisions/0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)),
reached at the org-scoped `/orgs/:orgId/settings` — see [05-surface-map.md](05-surface-map.md) §
*SPA client-side routing*.

**The Agent Registry is built** ([phase-d/02 task 01](../../specs/phase-d/02-agent-registry-and-capability-card/tasks/01-registry-routes-and-agents-screen.md)):
`GET /api/agents` and `GET /api/agents/{name}` join `agent_core/agents/registry.py::get_agent_registry`'s
derived inventory (D1 — walks `agent_core/agents/`, no hand-listed names; adding/removing a module
changes the registry with no other code touched) with the caller's org's `org_agent_settings` rows.
`PATCH /api/orgs/{org_id}/agents/{name}` is the only writable state (`{enabled: bool}`, D2).
`api_create_job` rejects a disabled agent's job with 403 before a job row exists. The SPA's
`frontend/src/pages/Agents.tsx` renders one card per registry entry — name, model/provider (D5, via
the existing `cli_config.py::load_config` override path), links to the architecture-blocks page and
HITL doc rows (no prose description, D1), an enable/disable toggle, and a "recent runs" link that
deep-links to `/runs?action=<name>` (`RunList.tsx` now reads an `action` query param and filters
client-side — no second backend query path).

**Actor chain & attribution is built** ([phase-d/03 task 01](../../specs/phase-d/03-actor-chain-and-attribution/tasks/01-run-and-approval-attribution.md)):
`runs.initiated_by`/`jobs.initiated_by`/`approvals.resolved_by` (revision `0005`). `identity.email`
— previously always `None` regardless of `auth_source`, a gap found and fixed this session — is now
populated in both of `get_identity`'s branches via `db.get_user` (the third, `local`, branch was
deleted by phase-b/12 — `auth_source` is now `"cookie" | "bearer"`; `get_identity` /
`require_csrf_header` are module-level in `api.py`; `GET /api/me` no longer returns `auth_mode`).
Chain depth is run → agent
only (D3) — no `agent_core/` module was touched; `agent_core/cli/`'s five `cmd_*` functions stamp
`ContextBus.metadata["produced_by"]` themselves after each `ContextBus` field they compute.
Attribution stays internal-only (D2) — no PR-comment/outward-artifact code path changed. `GET
/api/runs` gained an optional `actor` query param, threaded into `db.list_runs`'s `AND initiated_by =
?`; `RunList.tsx`'s actor dropdown is sourced from the currently-loaded runs, not a new
distinct-actors endpoint.

**Native-skill run ingest is built** ([phase-b/13 task 01](../../specs/phase-b/13-native-skill-runs-reach-history/tasks/01-run-ingest-endpoint.md), ADR 0044):
`POST /api/runs` (`RunIngestRequest`) — bearer PAT. Body: `action`, `repo`, `status`
(`succeeded`/`failed`/`pending_approval` — terminal only, `422` otherwise), `started_at`,
`completed_at` (all required), `pr_number` (default `0`), `report`, `error`, `context_snapshot`,
and — added by [phase-b/11 task 03](../../specs/phase-b/11-cost-and-prompt-telemetry/tasks/03-surfaces.md) —
`cost_usd` / `input_tokens` / `output_tokens` (all optional; copied straight onto the `AgentRunRecord`;
no `prompt_hash`). **Server-controlled, ignored if sent in the body:** `run_id` (generated),
`initiated_by` (= `identity.email or identity.user_id`), `tenant_id` (= `identity.org_id`),
`deployment_model` (`"native"` — a third value on `AgentRunRecord` alongside `"A"`/`"B"`).
Persisted via `AgentHistoryEngine.record_terminal_run` (JSONL start+complete events + one
`INSERT OR REPLACE` SQLite row); `context_snapshot` via `db.save_context_snapshot`, readable at
`GET /api/runs/{id}/context`. No schema change (`runs.deployment_model` is free text).

**Session & org context memory is built** ([phase-d/09](../../specs/phase-d/09-session-and-org-context-memory/spec-plan.md), tasks 01+02 done 2026-08-24; task 03 — the dossier-binding trigger + two-stage digest — done 2026-08-30, [ADR 0049](../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)):

**`sessions`** (added by revision `0010`; `dossier_id`/`input_digest` by `0019`) — `id` PK · `org_id` ·
`repo` · `title` · `opened_by` · `opened_at` · `closed_at` (null while open) · `digest_markdown` (null
until closed) · `digest_path` (repo-relative, e.g. `session-digests/<id>.md`) · `expires_at` (D6,
computed at close time by `session_digest.compute_expires_at`) · `reviewed_by` / `reviewed_at` (null
until a human `PATCH`es the digest, D3: optional, not a gate) · **`dossier_id`** (nullable, unique via
`idx_sessions_dossier_id` — the Feature Dossier a session binds 1:1 to, D7/ADR 0049; null for
pre-task-03 or standalone sessions) · **`input_digest`** (nullable — `"sha256:" +
sha256(canonical_json(input_document) + "\n" + prompt_version)`, the Stage-2 gate D9; the
`write-session-digest` job no-ops on a match).

**`session_runs`** — `session_id` → `sessions`, `run_id` → `runs`, a run belongs to at most one
session (`add_run_to_session` no-ops rather than moving a run already claimed elsewhere). D8: a v1
session holds the bound dossier's runs (one or two) — linked in `agent_core/cli/dossier.py::cmd_open_dossier`
next to `set_dossier_primary_run_id`.

**Binding & the two-stage digest (task 03, ADR 0049):** `api_open_dossier` opens a session alongside
`create_dossier`; approving the dossier's closing go/no-go gate (`api_approve` → dossier `status ==
"closed"`) closes the session and writes the **Stage-1** deterministic digest inline
(`_close_bound_session_for_dossier` — never blocks or fails the gate; if `AGENT_REPO_ROOT` is unset it
skips materialisation with a logged warning) and enqueues a **`write-session-digest`** job.
**Stage 2** (`agent_core/cli/docs_ops.py::cmd_write_session_digest`) assembles a deterministic input document
from the linked runs' `ContextBus` + the dossier's ratified sections, computes `input_digest`, and
**no-ops on a stored-digest match** (zero LLM calls); otherwise it re-drafts the four narrative
sections with an `LLMClient` (`load_config(repo_root, agent="session_digest")`), keeps the
deterministic frontmatter (`session_digest.splice_llm_body`), re-materialises, and stores the new
`input_digest`. Fail-open: no credentials / draft error / ingest error all leave the Stage-1 digest
standing. `reviewed` stays false throughout (a re-draft is not a review). Prompt:
`agent_core/prompts/session_digest/{system,user}.md` with a `<!-- prompt_version: 1 -->` marker.

**The decision record (spec phase-b/59, [ADR 0188](../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md) §1):**
the digest body gains a fifth heading `## The decision record` after `Still open` — subsections *Close*
(terminal event `shipped`/`killed by hand`, who, when, reason), *Sign-offs* (every resolved gate: verb, resolver,
standing-in / agent-decided labels, reason for reject/kill, conditions), *Sent back* (`claims_json` meta
`section_sent_back`), *Not met at close* — only on a shipped close ([ADR 0250](../../../decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md) §2;
record key `not_met = {unpredicted, unreached, pr_review}`: the `benchmark.touch_difference` sets as "Changed but not planned" /
"Planned but not changed", plus every criterion not `met` from each current PR link's finished `pr_reviews` entry; `_none recorded_`
when all are empty) — and, only when the close carried an owed list, *Owed at close* + the acknowledgment.
Last, one `### Build record — <repo>` per repo (spec phase-b/93 VD4; record key `build_records`, absent when none):
`_helpers._dossier_build_records` takes, per `runs.repo`, the latest `succeeded` `FEATURE_BUILD_ACTIONS` run with
`runs.dossier_id` = this dossier whose snapshot holds `feature_build.build_record`; each evidence result gains its
`quote` from the run's own signed `feature_spec` packet's `evidence.items`, else the dossier's latest signed one. Parts:
*Answered by the developer*, *Evidence checked against code* (id — result — quote — `code_ref` — note), *What changed*.
A run reported with only `--packet-id` has no `dossier_id` and is not matched (owner, 2026-10-04: the skill passes
`--dossier-id`). A request with no build record renders byte-identical to before.
Deterministic and storage-free: `_helpers._assemble_decision_record(conn, org_id, dossier, closed_by)` reads existing
rows and `_write_session_digest_stage1` passes the dict to `render_digest(…, decision_record=None)` (optional — the
standalone close and PATCH paths still work). `splice_llm_body` re-appends the stored block byte-identical after the LLM
draft in both branches (`extract_decision_record`); Stage 2 reads it back from the stored digest and adds it to the input
document as top-level `decision_record` (a string), so the input gate covers it. Prompts and `prompt_version` unchanged.

The digest itself is **not** a DB blob's whole story — `db.save_session_digest`/`review_session_digest`
write `sessions.digest_markdown` (the source of record), and `docs_bridge.materialize_session_digests`
projects every session with a non-null digest onto `<repo>/session-digests/<id>.md` so `build_index()`
can index it like any other doc (one retrieval path — spec-plan.md Contracts). `POST
/api/sessions/{id}/close` and `PATCH /api/sessions/{id}/digest` (`agent_monitoring/api/`) both
re-run materialize+index after writing the DB row; retrieval only ever reads the projected file, via
`agent_core/agents/product_understanding.py::_load_session_digests` (D5: Product Understanding only).
See [05-surface-map.md](05-surface-map.md) §2/§5 for the routes and the `AGENT_REPO_ROOT` env var
those three routes need.

---

## 4. `approvals.patch_data` — a serialized resume point

The JSON that lets `_approve_patch_approval` finish a run started by a different process:

```json
{"repo_root": "...", "patch": "...", "explanation": "...", "test_command": ["..."],
 "incident_titles": ["..."], "change_impact_report": "...", "branch_prefix": "code-correction"}
```

Its keys are read positionally into `apply_and_propose_patch(**)`. **Renaming a key here breaks
approvals already sitting in the inbox** — old rows carry the old shape. Treat it as versioned data.

**`artifact_refs` (units U28/U30, [ADR 0214](../../../decisions/0214-what-a-signer-sees-is-the-artifact-as-it-stands-now-currency-comes-from-re-producing-never-from-summarising-at-render.md) §1, spec phase-b/73 `tasks/07`/`tasks/08`, 2026-09-25) — a sibling key any gate's `patch_data` may carry, orthogonal to its own shape above:**

```json
{"artifact_refs": [{"kind": "test_plan", "id": "<packet id>", "version": 3}]}
```

Written at gate-open on `test_coverage` (`build_evidence`/`test_plan` refs), `ui_review` (a
self-referential, inert `ui_review_evidence` ref) and `feature_spec_build` (`feature_spec`). Never
copied from — the "version at open" — the approve-time check
(`_helpers.py::_require_current_gate_artifact`) and the GET-time read
(`_helpers.py::current_artifact_versions`, attached to every approval the same way `age_days` is)
both re-read the artifact's **current** version through this pointer. `feature_spec`/`test_plan`
refs version off the packet's own monotonic `version` (the newest of the same `(subject_id, type)`
family, since a re-cut spec/plan mints a new packet id, never bumping the old one in place);
`build_evidence` has none, so its version is a sha256 of the report text. Absent on a gate opened
`ux_intent`/`security_review` gates carry no ref (they open before the spec exists); `GET /api/approvals`, `/api/approvals/{id}` and the dossier's gate list instead attach `linked_spec` ({packet_id, version, markdown}, `_helpers.py::gate_linked_spec`, S4 P9) — read-only, null until the spec exists, never checked at approve time.
before this shipped — never a false 409, never a false banner.

**`type='feature_spec_build'` payload** (phase-2/04 task 01, 2026-08-24) — a second, unrelated
shape in the same free-text `patch_data` column, `FeatureSpecBuildApproval.model_dump_json()`
(`agent_core/context/context_bus.py`), created by `cmd_plan` on every successful plan:

```json
{"spec_markdown": "...", "task_file_content": "...", "repo_root": "...",
 "request_summary": "...", "build_argv_extra": ["--repo-path", "..."],
 "feature_spec_packet_id": "<packet id>",
 "plain_summary": "...", "alternatives_considered": [{"alternative": "...", "why_not": "..."}]}
```

**Unit A7 ([ADR 0114](../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)):**
`plain_summary`/`alternatives_considered` are optional fields on this model (`Optional[...] = None`),
mirroring the same two keys on the `feature_spec` packet payload above; the model is always
serialised with `model_dump_json(exclude_none=True)`, so an unset field is an absent key in
`patch_data`, never `null`.

Deliberately excludes `--task-file` from `build_argv_extra` — the on-disk `task.md` can't be
trusted to still hold this exact content by approval time (another `plan` run, or a human edit,
could overwrite it). `_approve_feature_spec_build_approval` writes `task_file_content` fresh at
approve time and prepends `--task-file <that path>` before calling `enqueue_job("build", ...)`.
**Unit D11 ([ADR 0101](../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md), spec phase-d/20 `tasks/01`, 2026-09-06):** `cmd_plan` also
creates a `draft` `feature_spec` **packet** (`db.create_packet`, `subject_type='run'`,
`subject_id=<run_id>`) and stores its id here. On approval the handler **signs that packet**
(`db.sign_packet`, `signed_by=resolved_by` — the PM's approval is the human signing act, ADR 0035,
mirroring `_approve_level_1_decision`'s `repo_handoff` cut) and inserts `--packet-id <id>` into the
build argv, so `cmd_build`'s fail-closed admission check (`agent_core.packet_admission`) can pass. **Type is
`feature_spec_build`, not `feature_spec`** — see §3's `approvals.persona` note below for the
collision this avoided.

**Unit D13 ([ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §2/§3, spec phase-d/22 `tasks/02`, 2026-09-06):** `cmd_plan`'s human path
now **consumes** a signed `feature_intent` first (`--packet-id`, `require_admitted_packet`,
fail-closed, no run record on refusal). `--dossier-id` on `cmd_plan` / `cmd_build` ⇒ the `feature_spec`
packet is `subject_type='dossier'`, `subject_id=<dossier>` (so yellow and `required-packets` see it),
and the dossier's whole ratified set is admission-checked too; absent ⇒ `subject_type='run'`, unchanged.
(The ADO ticket worker path that *produced* a `feature_intent` — `plan --from-ticket`, ADR 0103 §3 —
was retired by [ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md); every `plan` run is admission-checked.)

**`type='test_coverage'` build-evidence payload** (gap **G4b** / [ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §2/§3,
spec [phase-d/29](../../specs/phase-d/29-product-scoped-risk-section/spec-plan.md) `tasks/03`, built
2026-09-15) — [ADR 0073](../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)'s
attach shape, the second user of it after D4's `audit_report_id`. **No migration, no new column, no
new route.** Written by `_helpers._open_ratified_persona_gates` at gate-open (level-1 approval), via
a new optional `extra_patch_data` argument on `db.create_approval` — the same argument
`create_section_ratification_approval` already had, mirrored in **both** backends (ADR 0007):

```json
{"build_evidence": {"run_id": "<run id>", "status": "succeeded",
                    "pr_number": 101, "report": "<test-run evidence text>"}}
```

The lookup is the one `cmd_open_dossier` already does for the dossier's own
`sections_json["10"]` — the most recent succeeded Feature Build run (`action` in `FEATURE_BUILD_ACTIONS` = hosted `build` or native `feature-build`, correction 2026-09-30 (b) of ADR 0216) for this org and PR number
(`runs.repo` is not a consistent identifier across call sites, so `pr_number` is the only reliable
join key without a schema change). The number comes from the **existing**
`agent_core.integrations.github_pr.parse_pr_url` on the dossier's `pr_url`, not a second parser and
not a new column. `report` is assembled from that run's `context_snapshots` row (the `feature_build`
block — `runs` stores only `report_chars`), best-effort: an unreadable snapshot yields `""` and never
blocks the gate. **No matched run attaches nothing at all** — `patch_data` stays `NULL`, not an empty
object that reads like evidence; the dossier already models that state as
`sections_json["10"] = "waiting_for_build"`. Read by `Approvals.tsx` (the gate card's evidence panel,
no route needed) and by `cli/dossier.py::_auto_persona_gate_context`, which **raises** when the key is
absent — fail-closed exactly as `_parse_auto_verdict` does (ADR 0053 §4), never "no evidence,
therefore approve".

**Correction 2026-09-30 (c) (ADR 0216) / [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md):** the lookup is now
`_helpers.request_build_evidence(conn, org_id, dossier)` — only succeeded build runs **of this request**
(`runs.dossier_id` = the request, or `runs.packet_id` among its packets) whose repo (the packet's repo
connection, else a tail match on `runs.repo`) + PR number match one of the request's PR links; a hosted
`build` run naming neither keeps the org + PR-number match. It returns `{build_evidence, builds}` —
`builds` is the newest build per link, each entry also carrying `pr_url`; `build_evidence` is the newest
overall. A native report's text is now stored — `POST /api/runs` writes it into the run's
`context_snapshots` row as `feature_build.{status, self_check_report}`. The auto-decision reader of this
key is gone (QA is never auto-decided).

**request PR links** (`claims_json` meta key `pr_links`, [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) §1–§2, no migration) — oldest first,
`[{"url", "repo": "owner/name", "number", "source": "build_report"|"build"|"manual"|"request", "added_at"}]`.
Read only through `_helpers.request_pr_links` (a pre-0229 row with only `dossiers.pr_url` reads as one
link); written only through `_helpers.set_request_pr_links`, which keeps `dossiers.pr_url` = the newest
link (or `NULL` when none). Returned on `GET /api/dossiers/{id}` as `pr_links`.

**request PR goal reviews** (`claims_json` meta key `pr_reviews`, [ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) §3, no migration) — keyed
by the link URL; **never written inside `pr_links`**. One entry per reviewed link:
`{"status": "queued"|"running"|"done"|"failed", "trigger": "release_readiness"|"review_again",
"requested_at", "reviewed_at", "failed_at", "error", "recommendation": "ready"|"not_ready",
"summary", "criteria": [{"criterion", "verdict": "met"|"partly_met"|"not_met"|"cant_tell",
"evidence"}], "changes": [...], "criteria_source": "signed"|"draft"|"none", "not_read": [paths],
"build_run_id", "comment": {"action": "created"|"updated"|null, "url", "error"}}`. Written only
through `_helpers.set_pr_review` (merges one link's entry into a fresh read). Served on
`GET /api/dossiers/{id}` as `pr_reviews` by `_helpers.pr_reviews_view`: current links only (a
removed link's entry stays stored but is not shown), and a queued/running entry with no
`pr-goal-review` job in flight reads as `failed`. Advisory: no gate or stage reads it.

**auto-resolved dossier gate payload** (phase-b/17 unit S6 / [ADR 0053](../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) §5)
— written onto a `feature_scope`/`feature_spec`/`test_coverage` approval by the
`auto-persona-decision` job, **before** it resolves the approval. Since gap G4b it is **merged into**
the existing `patch_data`, never written over it — a `test_coverage` gate's `build_evidence` key must
survive the auto decision that read it:

```json
{"auto": true, "enabled_by": "<admin uid>", "model": "<model id used>",
 "verdict": "approve" | "reject", "rationale": "<text>", "recommended_at": "<iso>"}
```

`resolved_by` on the row is the enabling admin (ADR 0038 consequence 1); auto-ness is read from
`patch_data.auto === true`, never from "resolver is an admin" (that is S3's tier-1b substitute). No
`resolved_via` column — S6 only *displays* the distinction (S3 VD5's rule).

**`type='pr_review'` payload** (unit R11 / [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md))
— a third shape in the same column, written by `cli.cmd_impact_pr` via
`create_pr_review_approval` when the hosted `impact-pr` job finishes PU → CIA and parks instead of
commenting:

```json
{"repo_full_name": "owner/repo", "pr_number": 7, "tenant_id": "...", "action": "opened",
 "run_id": "...", "report": "<the full Change Impact assessment>"}
```

Read by `cli.cmd_impact_pr_publish` (the `impact-pr-publish` worker job the approve/reject handlers
enqueue): it re-derives the tenant from `tenant_id`, exchanges a GitHub App token, and posts one
sticky comment via `pipeline.run_model_b_pr_publish` — approve = `report` under an approved header;
reject = the ADR 0013 blocking comment + `approvals.reason` + `report`. No merge-blocking signal is
ever created (ADR 0064 §3). `persona`/`assigned_to` are `NULL` on this producer's rows — R11's gate
is unassigned by construction (ADR 0064 §4).

**`type='pr_review'` payload, second shape** (unit R15 `tasks/03`, ADR 0083 §5 — a T3 escalation).
Same `type` and `patch_data` column, a **different** producer
(`api.py::_maybe_escalate_connector_failure`), distinguished by a `source` marker rather than a
separate approval type:

```json
{"source": "connector_remediation_escalation", "signature": "<40-hex>",
 "failure_class": "<a FailureClass value>", "provider": "aws|gcp|azure", "evidence": "<sanitised text>",
 "redacted_provider_text": "<already-redacted>", "branch": "connector-remediation-escalation/...",
 "assignee_is_substitute": true}
```

`persona="sre_ops"`, `assigned_to` resolved via `_resolve_org_persona_assignee` — **not** `NULL`,
which is exactly how `approve_approval`/`reject_approval` tell the two producers apart
(`_require_pr_review_escalation_approver` is a no-op when `persona` is `NULL`). Read on **approve**
by `_approve_connector_escalation`, which writes one `connector_remediation_cache` entry keyed on
`(failure_class, signature)` — `signature` here is computed by
`connector_remediation.cache_signature_and_redacted_text`, the exact function T1's own cache lookup
uses, so the two never disagree. `find_open_connector_escalation` / `count_recent_connector_escalations`
scan this same column for the `source` marker (+ `signature`, for dedup) — the only cross-org
queries against `approvals` in this codebase, because a provider change breaks every org
simultaneously (Review Note 7).

---

## 5. JSONL audit record

`data/agent_history.jsonl` (override: `AGENT_HISTORY_PATH`), written by
`history.AgentHistoryEngine` from `AgentRunRecord`. **Source of truth for `list_runs`**; the SQL
write is a secondary index and a SQL failure is logged and swallowed
([ADR 0009](../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)). Append-only — never rewrite a line.

---

## 6. `codebase-map.json`

Produced by `agent_core/context/codebase_map_project.py` from the `codebase-memory-mcp` graph (CLI shim: `scripts/codebase_memory_to_codebase_map.py`);
consumed by `agent_core/context/codebase_map.py`.

**Onboarding indexes the target repo into the ambient `codebase-memory-mcp` store** as its own
project, then `delete_project`s that row once the map is written ([ADR 0111](../../../decisions/0111-cbm-0-10-x-account-daemon-retires-onboarding-cache-isolation.md);
`generate_map_file(..., cleanup_project=True)`). phase-d/06 D2's isolated-`HOME` mechanism is
retired — cbm 0.10.x's exclusive account daemon is the sole write-coordinator and refuses any
other cache dir. `codebase_map_project.main()` (the CLI shim, which regenerates *this* repo's
own map) keeps a `server_running()` / `--force` guard so a live session's project is not
re-indexed from the CLI (guardrails N2).

**Two paths, by whether the checkout is kept** (2026-09-15, `agent-context.md`):

- **Throwaway clone** (`cleanup_project=True` — the onboarding clone, `dossier` clone): a
  60 s `index_status` check that cbm answers at all (any reply counts), then `index_repository`;
  the project name comes from that result; the map queries run; exactly that project is deleted.
  **`list_projects` is never called** — every concurrent onboard is its own project, so the listing
  grows with them, and cbm can hang on it (#1195) or omit indexed projects from it (#1115).
- **Kept checkout** (`onboard-repo --repo-path`, `bootstrap_repo.py`, `main()`): `find_project`
  (every page of `list_projects`, 60 s per call) reuses an existing project, indexes only if none,
  and **never deletes** — it may be the project a live Claude session serves.

Any `cli` timeout raises `GeneratorError` naming the stuck daemon, which the `map_built` step
shows; the delete is skipped after a timeout. **A refused accept is not a timeout and is retried**
(2026-09-16): cbm exits 1 with `could not accept this client` when its daemon is starting or is
already serving one, having touched nothing, so `run_tool` retries twice at 60 s
(`DAEMON_BUSY_MARKER` / `DAEMON_BUSY_BACKOFF`) before raising. Every other non-JSON exit still
raises on the first attempt, so a project that does not exist or a query cbm rejects fails fast
rather than waiting out two backoffs. **60 s is load-bearing:** on the hosted box no daemon is
running, so each call starts a one-shot one that claims the whole `budget_mb` — a minute lets the
previous call's process exit and its memory come back (`agent-context.md` § 2026-09-16).

One map is **four** `query_graph` calls — files, edges, routes, classes — each a separate process
the daemon has to accept, and on the hosted box each one is a fresh daemon start. The edge call
asks for `CALLS|IMPORTS|USAGE` in one query and reads `type(r)` (2026-09-16); it was three calls,
one per type. A pair coupled by more than one type is still labelled by the first in `EDGE_TYPES`,
so graph row order cannot change the projection.

A healthy call answers in ~1.5–2.5 s against a warm daemon. Starting one costs ~4–7 s on a machine
with headroom — but **~25–30 s on the hosted B1**, where `available` memory (364 MB) is below cbm's
own `budget_mb` (463 MB): a `list_projects` against an *empty* store there measured 29.9 s, against
cbm's 30 s accept limit (2026-09-16). That is why the hosted path fails at `map_built` and a
developer machine does not.

`CodebaseMapData` = `files` + `edges` (`Edge`) + `endpoints` (`Endpoint`, with a `_coerce_route`
validator; `handler_file` is the Route node's own file, else — cbm 0.10.8 leaves it empty — the non-test file of a Function/Method with an edge into the Route, shortest path then alphabetical, `""` if none: `codebase_map_project.build_map`, spec phase-b/91 VD1) + `entities` (`Entity`). API: `trace_dependencies(files, max_depth=2)`,
`get_relevant_{endpoints,entities}`, `get_relevant_edges(files, nearest=None, limit=None)`,
`compute_degrees`, `get_keystones(min_degree=8, limit=10)`. **`nearest`/`limit` bound what a prompt
carries without changing which files are related** ([ADR 0121](../../../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)):
edges touching a `nearest` file come first, map order is preserved within each tier so the projection
stays deterministic, and the result is cut to `limit`. With both omitted the behaviour is unchanged.

**Every deterministic number in a report traces back to this file.** Regenerating it can change
scores without any code change — note that when comparing runs across dates.

---

## 7. `product-rules.md` (the target repo's)

Parsed by `codebase_map.ProductRules`: keyword-slices by heading, **falls back to the whole
Guardrails section** when nothing matches. Practical constraints on that file:
headings stable · no `#`-prefixed subheadings inside the Guardrails section (the parser stops at
the next `#`) · rules as self-contained lines · literal file paths · output capped at 100 lines.

---

## 8. Incident postmortems

`<target-repo>/incidents/*.md`, YAML frontmatter: `title`, `date`, `severity`, `files`, `commit`.
A postmortem with no `files` is reported as a **blind spot** rather than silently dropped.

### Run inputs and the context manifest (unit U44, spec phase-b/87, [ADR 0238](../../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md))

- **Bundle** (`GET /api/runtime/context`, `runtime_context.build_runtime_context`): gains top-level `repo_docs` (the connection's pages: `page_key`, `kind`, `title`, `version`, `body_md`) and, in the `dossier` half, `intake_answers`, `dossier_learnings`, `session_digests`; `context_version` gains one item per page, digest, answer and learning. Old keys unchanged; the docs mirror, compiled skills, the section digest and `work_kind` stay out.
- **Bundle, ADR 0247** (additive): top-level `build_commands` (`[{file_path, version, content_hash, text}]` — the mirrored root `CLAUDE.md`/`AGENTS.md` and the mirrored pages they name that carry a run command, whatever their size — the ≤ 12,000-character filter is removed by [ADR 0248](../../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md); the only part of the docs mirror the bundle returns) and `dossier.gate_conditions` (`{constraints, ux_intent}` from the request's stored intake halves); `context_version` gains one `build_command_page` item per page.
- **`feature_spec.payload.design_risks`** (ADR 0247, additive; `packet_types.feature_spec.optional_fields`, `plan_submissions.submit_plan`): `{risk, why, source}` rows from the Design run's `## Design risks`, omitted when empty; the carried Analysis `risks` are separate. `FeaturePlanResult.design_risks` is the in-run field. `context_manifest.inputs` gains rows `build_commands` and `gate_conditions` (9 rows now) and an optional `pass_chars` on a trimmed row (characters read in the separate reading pass).
- **`feature_spec.payload.evidence`** (spec phase-b/92 `tasks/01`, [ADR 0252](../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §1; additive; `packet_types.feature_spec.optional_fields`, carried by `plan_submissions.submit_plan` only when it is a dict): the Design run's evidence page `{status: written｜empty｜failed, items: [{id: E1…, quote, source: brain｜repo_docs, ref: <section number>｜<page_key>, why, also_in?: [{source, ref}], check: "not checked against code"}], calls, error? (failed only)}`. Items are one per whitespace-normalised quote (2026-10-04, spec phase-b/92 VD3 note): the same quote on another brain section or page goes into the item's optional `also_in`, in source order; `_dossier_build_records` passes `also_in` onto each build record's `evidence_results`, and `close_update._build_record_findings` routes a `wrong` result to every place in it. Written by `agent_core/evidence_page.py::draft_evidence_page` in a separate step after a Design Format B reply — never on Analysis, `full` or a Format A reply, and never carried from the Analysis packet. A quote is kept only when it is a whitespace-normalised substring of its `ref`'s text. `context_manifest.inputs` gains a row `evidence` (count = items, plus `calls`, `chars_kept` = source characters read; `reason` = the error when failed). **2026-10-05, [ADR 0259](../../../decisions/0259-the-evidence-page-keeps-every-good-batch-retries-a-failed-one-and-spends-the-design-runs-remaining-time.md):** `status` adds `partial` (≥ 1 batch read, ≥ 1 failed or not read; items may be 0) and `failed` means no batch read; optional `failed_batches: [{batch, of, sources: ["brain 04"｜"repo_docs <page_key>", …], error}]` on `partial`/`failed`; `error` is one summary line on both; `calls` counts every attempt, retries included. Ids stay `E1…En` over kept items in source order. Readers: `native._evidence_lines` (work file), `PacketContents.tsx::EvidencePage`, the job line, `feature-build` SKILL.md Step 2; `close_update` routes by each result's own source/ref and is unchanged.
- **`feature_spec.payload.context_manifest`** (additive; `packet_types.feature_spec.optional_fields`): `{phase, source, context_version, inputs: [7 rows in order: brief, intake_answers, learnings, session_digests, repo_docs, repo_profile, code_facts]}`, each row `{key, label, state: included|trimmed|none, count, chars_kept, chars_total, version, reason}`. Built by `run_inputs.render_run_inputs` (loader: `agent_core/cli/run_inputs.py` — `run_inputs`); read by the request page's "What this run read" panel. A run that ends in clarifying questions stores no packet, so no manifest.
- **The `repo_docs` manifest row on a planning run** (spec phase-b/96 VD12, session B, additive): level-2, Design and a local `plan` replace the render's row through `run_inputs.apply_repo_docs_choice` with `{key, label, state: included, count (chosen pages read), chars_kept (bodies in the 100,000-character slot), chars_total (bodies of every page of every repo in the table of contents), version: null, reason: null, pass_chars (characters sent to the reading pass — the chosen pages that did not fit, whole, with their headings), chosen: [{key, reason: fixed｜block｜link｜picker｜plan asked}], skipped: [key], gone: [key], ignored_asks: [{key, note: not in the table of contents｜already read｜second ask}], toc_chars, pick_calls: 0｜1, plan_calls: 1｜2}`; keys are `<repo>:<page_key>`. The slots gain `REPO_DOCS_TOC`. `plan-context`/`context` keep the old row (VD13). With no repo-docs pages the row stays `none: not generated yet`.
- **`PlanSubmissionRequest.context_manifest`** (`Optional[dict]`): the same object on the `plan-submissions` body; `plan_submissions.submit_plan` copies it to the packet payload.
- **Dossier meta `run_inputs_error`** (`{phase, reason, at}`, no migration): written by `plan_build._set_run_inputs_error` when a planning run cannot read its inputs (DB-direct path), cleared by the next successful load of the same phase; exposed on `GET /api/dossiers/{id}` as `run_inputs_error`.
- **`plan-context` / `context` output** gains `repo_docs`, `repo_docs_pages`, `feature_brief`, `intake_answers`, `dossier_learnings`, `session_digests`, `context_version`, `context_manifest` only when a bundle was read. [ADR 0248](../../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md) adds `build_commands` (string), `gate_conditions` (string) and `not_in_slots` (`[{key, text}]` — the text past each cap, the same items the hosted reading pass reads), also only with a bundle. The reading pass gains the key `repo_profile` (the profile past `CAPS["repo_profile"]`), with `pass_chars` on its manifest row.

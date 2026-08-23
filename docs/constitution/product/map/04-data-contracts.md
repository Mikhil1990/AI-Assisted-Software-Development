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
| `git_diff` | `str` | `cli.py` (via `git_context.resolve_impact_diff`), `pipeline.build_context_from_pr` | F3, F4, F7-review |
| `modified_files` | `List[str]` | same | F1, F2, F6, F7-review |
| `product_understanding` | `ProductUnderstandingContext?` | **F1** | F2, F3, F5, F6 |
| `past_incidents` | `List[IncidentRecord]` | **F2** | F3, F4, F6 |
| `change_impact_report` | `str?` | **F3** | F4, F6, `api.py::_stages`, report file |
| `code_correction` | `CodeCorrectionResult?` | **F4** | `cli.py` output, `api.py::_stages` |
| `feature_request` | `str` | `cli.py::cmd_plan` | F5 |
| `feature_plan` | `FeaturePlanResult?` | **F5** | `cli.py` output, human |
| `task_file_content` | `str` | `cli.py::cmd_build` | F6 |
| `feature_build` | `FeatureBuildResult?` | **F6** | `cli.py` output |
| `metadata` | `Dict[str, Any]` | everyone | everyone — see §2 |

**Rules.** New fields must have a default (old snapshots must still deserialize). Never make a
field required after the fact. Adding a nested model is fine; renaming one breaks stored
snapshots and the SPA's run-detail view.

### Nested shapes

- `ProductUnderstandingContext`: `modified_files`, `related_files`, `edges`, `endpoints`, `entities`, `rules`, `synced_docs`, `blast_radius_score`
- `BlastRadiusScore`: `blast_radius` (files reachable within `trace_dependencies` depth), `severity_score` (highest whole-map in+out degree among modified files), `severity_label` (`🟢/🟡/🔴`), `keystones_touched`, `confidence_notes` (**blind spots — files the graph has no data for**)
- `IncidentRecord`: `title`, `date`, `severity`, `summary`, `files`, `commit`, `postmortem_path`, `matched_files`
- `CodeCorrectionResult` / `FeatureBuildResult`: `status`, `branch`, `patch`, `explanation`, `test_command`, `tests_passed`, `test_output`, `pr_url`, `detail` (+ `self_check_report` on build)
- `FeaturePlanResult`: `status`, `questions`, `spec_plan`, `task_file`, `raw_output`

### Status vocabularies (string enums by convention — keep them exhaustive here)

| Model | Values |
|---|---|
| `CodeCorrectionResult.status` | `skipped_no_incident` · `no_patch_proposed` · `dry_run` · `pending_patch_approval` · `apply_failed` · `tests_failed` · `proposed` |
| `FeatureBuildResult.status` | `no_patch_proposed` · `dry_run` · `apply_failed` · `tests_failed` · `proposed` |
| `FeaturePlanResult.status` | `needs_clarification` · `planned` |
| `runs.status` | `running` · `succeeded` · `failed` · `rejected` |
| `approvals.status` | `pending` · `approved` · `rejected` · `apply_failed` |
| `jobs.status` | `queued` · `running` · `paused` · `succeeded` · `failed` · `cancelled` |

---

## 2. `metadata` keys — the untyped side door

Untyped by design, which makes it the easiest thing to break. Known keys:

| Key | Written by | Read by |
|---|---|---|
| `repo_root` | `cli.py`, `pipeline.py` | F2 (incidents dir), F4/F6 (apply path) |
| `diff` / `diff_source` | `git_context.resolve_impact_diff` | `cli.py` output, run record |
| `repo`, `owner`, `number`, `url`, `title`, `author` | PR resolution (`integrations/github_pr.py`) | run record, PR comment |
| `is_fork`, `fork_parent`, `auto_selected_head`, `branches_ahead`, `current_branch` | `git_context` | no-diff help text, diagnostics |
| `incident_blind_spots` | F2 | F3's deterministic section |
| `clarifying_answers` | `cli.py::cmd_plan` | F5 |
| `pr_review_report` | F7-review | `cli.py` output |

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

**`runs`** — `run_id` PK · `tenant_id` · `repo` · `pr_number` · `action` · `deployment_model` ·
`status` · `started_at` · `completed_at` · `error` · `report_chars` · `comment_action`

**`context_snapshots`** — `run_id` PK → `runs(run_id)` · `context_json` (a whole `ContextBus`) · `created_at`

**`approvals`** — `id` PK · `run_id` → `runs` · `type` · `status` (default `pending`) · `pr_url` ·
`reason` · `patch_data` (JSON blob, see §4) · `created_at` · `resolved_at` · `tenant_id` (added by
revision `0003`, `NOT NULL`, backfilled from the parent run — set at insert time by
`create_approval`/`create_patch_approval`, which look up the run's `tenant_id` themselves rather
than taking it as a caller-supplied argument)

**`jobs`** — `job_id` PK · `tenant_id` (`NOT NULL`, **no default** as of revision `0003` — D10;
`create_job`'s Python-level `tenant_id="local"` default is gone too, replaced by a required `org_id`
argument) · `action` · `args_json` · `status` · `priority` · `timeout_seconds` · `run_id` → `runs` ·
`pid` · `error` · `submitted_at` · `started_at` · `completed_at` · indexes on `status` and `tenant_id`

**Identity tables** (revision `0002`, Phase D spec 01 — accounts, orgs & repo connections):

- **`users`** — `id` PK · `email` (unique) · `display_name` · `oidc_subject` (unique) · `created_at`
- **`orgs`** — `id` PK · `name` · `created_at`. **`orgs.id` is the value written to
  `runs.tenant_id`/`jobs.tenant_id`/`approvals.tenant_id`** (D8) — no separate tenant table, no
  mapping table. Revision `0003` creates the default org with `id='local'`, matching the only
  `tenant_id` value that existed pre-Phase-D, so the historical rows needed no rewriting.
- **`org_members`** — `(org_id, user_id)` composite PK → `orgs`/`users` · `created_at`. No role
  column (D6).
- **`platform_roles`** — `(user_id, role)` composite PK → `users` · `created_at`. Reserved per
  [ADR 0017](../../../decisions/0017-platform-admin-boundary-reserved-not-built.md): a table
  separate from `org_members`, written and read by nothing in v1 — do not delete as dead schema.
- **`api_tokens`** — `id` PK · `user_id` → `users` · `org_id` → `orgs` · `name` · `token_hash`
  (unique) · `prefix` · `created_at` · `last_used_at` · `expires_at` · `revoked_at`. Backs the
  bearer PAT in [ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md).
- **`repo_connections`** — `id` PK · `org_id` → `orgs` · `provider` · `remote_url` ·
  `default_branch` · `cache_mode` (`customer_vpc` \| `our_pods`) · `cache_config` (a
  `agent_core/secrets.py::SecretResolver` reference, never a plaintext credential — no
  `access_token` column, the shape [ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  rejected) · `created_at` · `last_verified_at`

**Scoping is structural (D10):** every SQL accessor in `db_sqlite.py`/`db_postgres.py` that reads or
writes `runs`/`approvals`/`jobs` takes `org_id` as a **required positional parameter** (no default,
no `Optional`) — `get_run`, `list_runs`, `get_approval`, `list_approvals`, `get_stats`, `list_jobs`,
`create_job`. Same treatment for the JSONL path's `AgentHistoryEngine.list_runs` (`history.py`) —
its `org_id` filter is no longer optional. `agent_monitoring/api.py` has **no auth boundary yet**
(that's [phase-d/01 task 02](../../specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/02-auth-boundary-and-default-deny-scoping.md)):
its routes still take a caller-supplied `tenant_id` query param and fall back to the default org
(`"local"`) when it's absent, rather than deriving `org_id` from a verified credential.

**Adding a column** means editing `db_sqlite.py`, `db_postgres.py`, and any re-exported accessor in
`db.py` together — see [../skills-handbook.md](../skills-handbook.md) §S5.

---

## 4. `approvals.patch_data` — a serialized resume point

The JSON that lets `_approve_patch_approval` finish a run started by a different process:

```json
{"repo_root": "...", "patch": "...", "explanation": "...", "test_command": ["..."],
 "incident_titles": ["..."], "change_impact_report": "...", "branch_prefix": "code-correction"}
```

Its keys are read positionally into `apply_and_propose_patch(**)`. **Renaming a key here breaks
approvals already sitting in the inbox** — old rows carry the old shape. Treat it as versioned data.

---

## 5. JSONL audit record

`data/agent_history.jsonl` (override: `AGENT_HISTORY_PATH`), written by
`history.AgentHistoryEngine` from `AgentRunRecord`. **Source of truth for `list_runs`**; the SQL
write is a secondary index and a SQL failure is logged and swallowed
([ADR 0009](../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)). Append-only — never rewrite a line.

---

## 6. `codebase-map.json`

Produced by `scripts/codebase_memory_to_codebase_map.py` from the `codebase-memory-mcp` graph;
consumed by `agent_core/context/codebase_map.py`.

`CodebaseMapData` = `files` + `edges` (`Edge`) + `endpoints` (`Endpoint`, with a `_coerce_route`
validator) + `entities` (`Entity`). API: `trace_dependencies(files, max_depth=2)`,
`get_relevant_{endpoints,entities,edges}`, `compute_degrees`, `get_keystones(min_degree=8, limit=10)`.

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

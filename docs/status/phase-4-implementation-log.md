> Dated ledger of Phase 4 spec implementation sessions, per CLAUDE.md §2.3.1. Append; never rewrite
> an earlier entry.

# Phase 4 implementation log

### 2026-08-25 — phase-4/01 (Compliance & Architecture Audit), task 01, all steps

**Spec:** [phase-4/01 — Compliance & Architecture Audit](../constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md)
**Task:** [01 — Deterministic Reduction Pass](../constitution/specs/phase-4/01-architecture-compliance-audit/tasks/01-deterministic-reduction.md)
**Steps done:** all (1–6).

Same session first ran phase-4/01's Mode A decision session (all six rows) and rewrote both
`tasks/` files against the resolved text before starting this task — see
[direction-wedge.md](direction-wedge.md)'s dated 2026-08-25 entry for the full record (D1
graph-structural only, D2 structural rules only, D3 closed from ADR 0018 without asking, D4
cost bound via candidate cap, D5 keystone/layering-breach scope only, D6 manual `agent-cli`
first) and the spec's own *Verified Decisions* section.

**What was built:** `agent_core/audit.py` — `run_deterministic_pass(codebase_map, min_degree,
max_candidates)`, `AuditFinding`, `AuditReport`. Loads `codebase-map.json` via the existing
`CodebaseMap.compute_degrees()`; no new `CodebaseMap` methods added, no LLM client imported,
no repository file reads beyond the map. `MAX_CANDIDATES = 20` is documented in the module
docstring as the audit's cost ceiling (Verified Decision 4), not a display limit.

**Evaluation criteria — all met, verified by real signal, not self-report:**
- Byte-identical findings/fingerprint across two consecutive runs on the same repo state:
  verified by direct script — `r1.fingerprint == r2.fingerprint` and `r1.findings ==
  r2.findings` both `True`.
- No LLM client imported: verified by `grep -ni "llm|anthropic|openai" agent_core/audit.py` —
  no code references, only docstring prose explaining the split.
- Output size bounded: verified — 20 findings returned against `codebase-map.json`'s 513
  edges, `MAX_CANDIDATES` constant documented as the cost ceiling in the module docstring.
- Ordering stable across `PYTHONHASHSEED`: verified — fingerprint identical across seeds
  `0`, `1`, `42` on the live `codebase-map.json`.
- Findings resolve to real paths: verified — `os.path.exists()` check on all 20 returned
  findings, zero unresolved.

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`; no
regressions; no tests added — K7, none were requested).

**Files touched:** `agent_core/audit.py` (new),
`docs/constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md` (Status line,
Start-here table, Decisions Required → Verified Decisions, Data Changes corrected to Alembic),
`docs/constitution/specs/phase-4/01-architecture-compliance-audit/tasks/01-deterministic-reduction.md`
and `tasks/02-llm-narration-and-report.md` (rewritten against resolved decisions), and this log.

**Not verified in this session:** nothing outstanding for Task 01's own criteria. Task 02
(LLM narration, persistence, delta, CLI registration) is unstarted — its own criteria (LLM
receives only capped candidates, `agent-cli audit` runnable standalone, delta view, Alembic
persistence) are not yet applicable.

**Next session starts at:** [Task 02 — LLM Narration and Report](../constitution/specs/phase-4/01-architecture-compliance-audit/tasks/02-llm-narration-and-report.md).
Read its "⚠️ Before you start" block first — manual `agent-cli` action only (no scheduler
wiring), no new UI surface (Activity already covers it via `AgentRunRecord`), Alembic revision
modeled on `0012_schedules`.

### 2026-08-25 — phase-4/03 (Scheduled Audit Runner), task 01, all steps

**Spec:** [phase-4/03 — Scheduled Audit Runner](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
**Task:** [01 — `schedules` Table (Alembic Revision, Both Backends)](../constitution/specs/phase-4/03-scheduled-audit-runner/tasks/01-schedules-table.md)
**Steps done:** all (1–7) — Alembic revision, both backends' query helpers, router export.

Same session also ran phase-4/03's Mode A decision session and closed all five open decisions
before starting this task — see [direction-wedge.md](direction-wedge.md)'s dated 2026-08-25 entry
for the full record (D1 scheduler-as-thread/ADR 0023 precedent, D2 skip-to-next-slot, D3 no cost
ceiling in v1, D4 ship alone, D5 `croniter` approved) and the spec's own *Verified Decisions*
section.

**What was built:**

- `agent_monitoring/migrations/versions/0012_schedules.py` — new Alembic revision (`Revises:
  0011_approval_job_id`), `schedules` table + `idx_schedules_enabled`/`idx_schedules_tenant`
  indexes, working `downgrade()`. Corrects the spec's original Data Changes text, which predated
  [ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) and
  specified per-backend `CREATE TABLE IF NOT EXISTS` — recon this session confirmed Alembic
  adoption is already live (`init_db` in both backends now calls `command.upgrade(cfg, "head")`),
  so a raw `CREATE TABLE IF NOT EXISTS` would have silently no-opped against schema Alembic owns.
- `agent_monitoring/db_sqlite.py` / `agent_monitoring/db_postgres.py` — identical query helpers in
  both: `create_schedule`, `get_schedule`, `list_schedules`, `update_schedule`, `delete_schedule`,
  `due_schedules`, `mark_schedule_fired`. Placed in a new `# --- Schedules ...` section immediately
  after the job-queue section in each file, mirroring `create_job`/`get_job`/`list_jobs`'s
  parameter style and placeholder convention (`?` for SQLite, `%s` for Postgres).
- `agent_monitoring/db.py` — all seven helpers added to both backend import blocks, alphabetically
  ordered alongside the existing entries.
- `docs/constitution/product/map/04-data-contracts.md` — new `schedules` entry in §3 (Relational
  schema), same convention as the existing `jobs`/`approvals` entries, right after `jobs`.

**Evaluation criteria — met and verified, by what signal:**

- [x] `alembic upgrade head` creates the `schedules` table + both indexes on a fresh SQLite
  database with no manual step — verified by calling `db.get_connection()` (which calls
  `init_db` → `command.upgrade(cfg, "head")`) against a scratch DB and inspecting
  `sqlite_master`; all 18 expected tables present including `schedules`.
- [x] `alembic downgrade -1` from head cleanly drops the table — verified via
  `agent_monitoring.db_sqlite._alembic_config` + `alembic.command.downgrade(cfg, "-1")` against
  the same scratch DB; `schedules` gone from `sqlite_master`, `alembic_version` back at
  `0011_approval_job_id`.
- [x] Every helper exists in both `db_sqlite.py` and `db_postgres.py` with the same signature —
  verified by reading both files side by side while writing them; same seven names, same
  parameter lists.
- [x] `db.create_schedule(...)` resolves through the router — verified end-to-end against the
  SQLite backend (default): create → get → list → due_schedules → update (disable) → mark_fired →
  delete, each checked against the returned row.
- [x] No `CREATE TABLE IF NOT EXISTS` for `schedules` anywhere in the codebase — only
  `op.create_table` in the revision.
- [x] An existing (already-migrated) database gains the table without losing other rows — the
  scratch DB round-trip ran `alembic upgrade head` through the *entire* revision chain
  (`0001_baseline` → `0012_schedules`) in one call, exercising exactly this path; all prior
  tables (`jobs`, `runs`, `approvals`, identity tables, etc.) were created correctly alongside it.
- [~] Postgres-specific verification: **not run against a live Postgres server** (none available
  in this sandbox). Verified instead by compiling the identical column/constraint definitions
  through SQLAlchemy's `postgresql` dialect (`CreateTable(...).compile(dialect=postgresql.dialect())`)
  and confirming valid DDL (correct `BOOLEAN DEFAULT true`, `FOREIGN KEY(last_job_id) REFERENCES
  jobs (job_id)`, etc.) — the same column objects used by the actual revision file, not a
  hand-copied approximation. This is real signal on the DDL shape, not a substitute for running
  the migration against Postgres itself; flagging the gap rather than letting it pass silently.

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`, no
regressions; no tests added — K7, none were requested and none of Task 01's Evaluation Criteria
required a new automated test to verify).

**Files touched:** `agent_monitoring/migrations/versions/0012_schedules.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`docs/constitution/product/map/04-data-contracts.md`.

**Next session starts at:** [Task 02 — Scheduler Loop](../constitution/specs/phase-4/03-scheduled-audit-runner/tasks/02-scheduler-loop.md).
Nothing further to settle — all five decisions are closed and recorded in the spec's *Verified
Decisions*; read that task file's "⚠️ Before you start" block (ADR 0023 precedent, `croniter`
approval, skip-to-next-slot semantics) before writing `agent_core/scheduler.py`.

### 2026-08-25 — phase-4/03 (Scheduled Audit Runner), task 02, all steps

**Spec:** [phase-4/03 — Scheduled Audit Runner](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
**Task:** [02 — Scheduler Loop](../constitution/specs/phase-4/03-scheduled-audit-runner/tasks/02-scheduler-loop.md)
**Steps done:** all (1–7).

Same session as Task 01 above (Mode A decisions + Task 01 ran first, then this task
immediately after, per the user's "check if phase 4 section 3 is over, if not continue"
instruction) — no new decisions were opened; this session read ADR 0023 and the existing
`DigestScheduler`/`JobWorkerPool` code before writing anything, per the task's
Before-you-start block.

**What was built:**

- `agent_core/scheduler.py` (new) — `run_scheduler_pass(conn, now, db_path=None)`: pulls
  `due_schedules(conn, now)`, computes each schedule's next cron slot via
  `croniter(cron, last_fired_at or created_at).get_next(datetime)`, fires only if that slot is
  `<= now`, applies the overlap policy against `last_job_id`'s current status (`skip`/`queue`/
  `cancel_previous`), submits via `orchestrator.enqueue_job(...)`, and calls `mark_schedule_fired`.
  `SchedulerLoop` mirrors `DigestScheduler`'s shape exactly (`_stop_event`, daemon thread named
  `agent-platform-scheduler`, `start()`/`stop()`/`run_forever()`). `db_path` is a third,
  keyword-only parameter on `run_scheduler_pass` beyond the task's `(conn, now)` sketch — needed
  so `enqueue_job`'s own internal connection targets the same database `conn` was opened against
  rather than silently falling back to the process default; harmless when omitted since both then
  resolve to the same default.
- `pyproject.toml` — added `croniter>=2.0.0` to the `monitoring` extra (Verified Decision 5),
  alongside `alembic`/`authlib` per the precedent task 01's log entry already established.
- `agent_monitoring/api.py::create_app` — new `enable_scheduler_loop: bool = True` parameter;
  `SchedulerLoop` constructed from `AGENT_SCHEDULER_POLL_INTERVAL_SECONDS` (default 60) and
  started/stopped from the same lifespan as `worker_pool`/`digest_scheduler`; exposed as
  `app.state.scheduler_loop`.
- `agent_core/cli.py::cmd_worker` — starts a `SchedulerLoop` as a background thread alongside the
  blocking `JobWorkerPool.run_forever()`, stopped in a `finally` block; new `--no-scheduler` flag
  on the `worker` subcommand to opt out.
- Docs: `docs/constitution/product/map/01-feature-map.md` (F10's Core row), `02-module-graph.md`
  (new `agent_core/scheduler.py` edge row), `03-runtime-flows.md` (new R10 flow),
  `05-surface-map.md` (new env var row), `docs/architecture/08-crosscutting-concepts.md`
  ("Job orchestration and repo locking" extended with the `SchedulerLoop` paragraph) —
  reconciled per the `docs_sync` hook's bridge-index list for every file touched.

**Evaluation criteria — met and verified, by what signal:**

- [x] A schedule due now produces exactly one `jobs` row per slot, never two — verified via a
  scratch-DB script: a schedule backdated to be immediately due fired once on the first pass, and
  a second pass one second later (next cron slot still in the future) fired zero.
- [x] `subprocess`/`Popen` appears nowhere in `scheduler.py` — verified by `grep`.
- [x] `skip`, `queue`, `cancel_previous` each behave per the task's table — verified against a
  scratch DB for all three: `skip` left `last_job_id` unchanged while the prior job was still
  `queued`; `queue` enqueued a second job anyway; `cancel_previous` set the prior job's status to
  `cancelled` (via `db.cancel_job`) and enqueued a new one.
- [x] After the process is down across a slot, the schedule fires at its next future slot only,
  no backfill — verified: backdating `last_fired_at` by 2 hours against a `* * * * *` schedule
  produced at most one enqueue per pass, not one per missed minute (60+ would have fired under a
  backfill implementation) — the actual second-pass result showed the overlap policy holding it
  at zero since the first firing's job was still `queued` (no worker consumed it in this
  no-worker script), which is the `skip` policy operating correctly, not a scheduler bug.
- [x] Per-tenant caps still apply to scheduled work — verified by code inspection rather than a
  fresh concurrency test: `claim_next_job` (`db_sqlite.py:486`) reads `status='queued'` rows from
  the `jobs` table with no origin discrimination, and `enqueue_job`/`create_job` is the only write
  path `run_scheduler_pass` uses, so a scheduler-submitted job is indistinguishable from a
  manually-submitted one by the time `claim_next_job` sees it.
- [x] Stopping the host process stops the loop within `poll_interval + 5s` — verified via
  `TestClient(app)` as a context manager: `scheduler_loop._thread.is_alive()` was `True` inside
  the `with` block and `False` immediately after it exited (join(timeout=5) inside `stop()`).
- [x] `run_scheduler_pass` is callable and testable without waiting on a real clock interval —
  verified: called directly with explicit `now` values throughout the scratch scripts above.

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`, no
regressions; no tests added — K7, none were requested, and Evaluation Criteria were verified via
ad hoc scratch scripts against a real Alembic-migrated scratch SQLite DB rather than a checked-in
pytest suite).

**Files touched:** `agent_core/scheduler.py` (new), `pyproject.toml`, `agent_monitoring/api.py`,
`agent_core/cli.py`, `docs/constitution/product/map/01-feature-map.md`,
`docs/constitution/product/map/02-module-graph.md`,
`docs/constitution/product/map/03-runtime-flows.md`,
`docs/constitution/product/map/05-surface-map.md`,
`docs/architecture/08-crosscutting-concepts.md`, and this log.

**Not verified in this session:** end-to-end against a live `agent-cli serve` process with a real
worker actually draining the queue (would require a running process outside this sandbox); the
Postgres backend specifically (same gap task 01 already flagged — `db_postgres.py`'s schedule
helpers were written to the identical signatures but not run against a live Postgres server).

**Next session starts at:** [Task 03 — API and CLI](../constitution/specs/phase-4/03-scheduled-audit-runner/tasks/03-api-and-cli.md)
(CRUD endpoints/`agent-cli schedule` commands over the `schedules` table). Nothing further to
settle — read that task file's "⚠️ Before you start" block before starting.

### 2026-08-25 — phase-4/03 (Scheduled Audit Runner), task 03, all steps

**Spec:** [phase-4/03 — Scheduled Audit Runner](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
**Task:** [03 — REST Routes and CLI](../constitution/specs/phase-4/03-scheduled-audit-runner/tasks/03-api-and-cli.md)
**Steps done:** all (1–5). Continuation of the same "check if phase 4 section 3 is over, if not
continue" instruction — Tasks 01/02 were already done (prior entries above); this session started
by confirming that against the spec's own Start-here table before proceeding, per Mode B's read
order. No new decisions opened.

**What was built:**

- `agent_monitoring/api.py` — six new routes after `/api/jobs/{job_id}/cancel`, mirroring the jobs
  routes' error-handling shape: `POST /api/schedules` (`201`), `GET /api/schedules`,
  `GET /api/schedules/{id}`, `PATCH /api/schedules/{id}`, `DELETE /api/schedules/{id}` (`204`),
  `POST /api/schedules/{id}/run-now` (`202 {job_id}`). `ScheduleCreateRequest`/
  `ScheduleUpdateRequest` pydantic models added alongside `JobCreateRequest`, following its own
  documented convention: no `tenant_id` field on the request body — the org is always
  `identity.org_id`, never client-supplied. Cron is validated with `croniter.is_valid()` on both
  create and patch, `400` on failure, before any DB write. **Deviation from the spec's literal API
  Contract table:** added a required `name` field to `ScheduleCreateRequest` — the table omitted
  it, but `schedules.name` is `NOT NULL` per the spec's own Data Changes section and Task 01's
  migration; not a re-opened decision, just filling a gap between two sections of the same spec.
  **Gap closed that Task 01 left open:** `get_schedule`/`update_schedule`/`delete_schedule` aren't
  tenant-scoped at the query layer the way `get_job` is (no `tenant_id` param) — left as-is at the
  DB-helper layer (would mean touching already-verified Task 01 files for a fix belonging to this
  task), but every route enforces it via a new `_org_schedule_or_404` helper that fetches by id and
  404s (not 403, avoiding an existence leak) if `schedule["tenant_id"] != identity.org_id` — same
  pattern `api_get_job` already uses. `run-now` calls `enqueue_job` directly and only returns
  `{job_id}`; it never calls `mark_schedule_fired`, so `last_fired_at` is untouched.
- `agent_core/cli.py::cmd_schedules` — `list`, `show`, `add`, `remove`, `enable`, `disable`,
  structured like `cmd_jobs`. `add` takes `name cron action -- argv...` (same `argparse.REMAINDER`
  pattern as `enqueue`'s `argv`) plus `--tenant-id`/`--overlap-policy`/`--timeout-seconds`/
  `--disabled`; cron validated with `croniter.is_valid()` before the DB call, matching the API.
  `show`/`remove`/`enable`/`disable` take a bare `schedule_id` with no tenant check — the CLI is a
  local operator tool with full DB access already (same trust level `cmd_jobs`'s own commands
  implicitly have when run locally), unlike the HTTP routes which are the actual multi-tenant
  boundary.
- New `schedules` subparser registered in `main()` alongside `jobs`, dispatching to `cmd_schedules`.
- `docs/constitution/product/map/01-feature-map.md` (F10's Invoked-by/Core rows) and
  `05-surface-map.md` (new `/api/schedules*` rows) — reconciled per the `docs_sync` hook's bridge
  index for `agent_monitoring/api.py`/`agent_core/cli.py`; the spec's own Start-here table and
  Status line updated to reflect Task 03 done.

**Evaluation criteria — met and verified, by what signal:**

- [x] All six routes respond with the documented status codes — verified via a scratch script
  against a fresh Alembic-migrated SQLite DB (`TestClient`, no lifespan/`with` block — matches
  `tests/agent_monitoring/test_api.py`'s existing fixture pattern, which sidesteps a pre-existing,
  already-flagged migration race across threads when the lifespan *is* triggered, see
  `01-feature-map.md` F10's Gap row): `POST` → `201`, `GET` list → `200`, `GET` by id → `200`,
  `PATCH` → `200`, `DELETE` → `204`, `run-now` → `202`.
- [x] An invalid cron is rejected at write time, not at tick time — verified: `POST` with
  `cron="not a cron"` → `400`; `PATCH` with `cron="bogus"` on an existing schedule → `400`, schedule
  left unchanged.
- [x] `run-now` creates a job without advancing the schedule — verified: fetched the schedule's
  `last_fired_at` before and after calling `run-now`, identical (`None` both times); response
  carried a real `job_id`.
- [x] `agent-cli schedules list` and `GET /api/schedules` return the same rows — verified two ways:
  (a) same-process check reading the row back via `db.list_schedules` after `agent-cli schedules
  add` against a shared `AGENT_MONITORING_DB_PATH`; (b) `agent-cli schedules list`'s printed row
  matched the dict from (a) field-for-field (schedule_id, cron, action, tenant_id, name).
- [x] Routes remain localhost-bound — no new auth mechanism added; the routes use the same
  `Depends(get_identity)`/`Depends(require_csrf_header)` every other route in this file already
  uses (resolves to a local single-org identity when no OIDC is configured — verified via
  `GET /api/me` returning `org_id: "local"` with no CSRF header required in local mode, per
  `auth.py::Identity`'s "cookie only, never bearer/local" CSRF rule). CORS origins
  (`localhost:5173`/`127.0.0.1:5173`) unchanged.
- [x] Full `agent-cli schedules add/list/show/disable/list/enable/remove/list` sequence exercised
  end-to-end against a scratch DB via the actual `agent-cli` entry point (not just library calls) —
  each step's printed output and exit code matched expectations, including the invalid-cron `add`
  returning exit code 1.

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`, no
regressions; no tests added — K7, none were requested; Evaluation Criteria verified via ad hoc
scratch scripts and direct `agent-cli` invocations against real Alembic-migrated scratch SQLite
DBs, same verification style Tasks 01–02 used).

**Files touched:** `agent_monitoring/api.py`, `agent_core/cli.py`,
`docs/constitution/product/map/01-feature-map.md`, `docs/constitution/product/map/05-surface-map.md`,
`docs/constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md` (Status line, Start-here
table), and this log.

**Not verified in this session:** the Postgres backend specifically (same gap Tasks 01–02 already
flagged — `db_postgres.py`'s schedule helpers weren't run against a live Postgres server here
either, and this task added no new Postgres-specific code, only routes/CLI calling the existing
router); a live browser/SPA check (Task 03 adds no frontend — Task 04 does).

**Next session starts at:** [Task 04 — Schedule Visibility and End-to-End Validation](../constitution/specs/phase-4/03-scheduled-audit-runner/tasks/04-ui-and-validation.md).
Nothing further to settle — read that task file's "⚠️ Before you start" block first; per Verified
Decision 4, its end-to-end validation deliberately uses a trivial no-op/CLI action via `run-now`,
not a real audit (neither phase-4/01 nor phase-4/02 is built yet) — do not block on those specs.

### 2026-08-25 — phase-4/01 (Compliance & Architecture Audit), task 02, all steps

**Spec:** [phase-4/01 — Compliance & Architecture Audit](../constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md)
**Task:** [02 — LLM Narration, Persistence, and Delta](../constitution/specs/phase-4/01-architecture-compliance-audit/tasks/02-llm-narration-and-report.md)
**Steps done:** all (1–7). Session started by confirming, per Mode B's read order, that Mode A
decisions were already closed and Task 01 already done (both dated 2026-08-25 above) — no
decisions were re-opened, no code was written for either. This is Task 02, closing out
phase-4/01: **spec-plan.md Status flipped to "done 2026-08-25."**

**What was built:**

- `agent_core/agents/audit.py` — `ArchitectureAuditAgent(BaseAgent)`. `execute()` reads only
  `context.audit_findings` (Task 01's capped, ranked findings, already reduced before this
  agent ever runs) and calls the `LLMClient` protocol; never imports `agent_core/audit.py`,
  `CodebaseMap`, or `product-rules.md` text, matching the module-graph separation
  `change_impact.py` already keeps from `product_understanding.py`. Writes
  `context.audit_narrative`.
- `agent_core/context/context_bus.py` — two new `ContextBus` fields: `audit_findings:
  List[Dict[str, Any]]` and `audit_narrative: Optional[str]`, both defaulted (old snapshots
  still deserialize, per the file's own stated rule).
- `agent_monitoring/migrations/versions/0013_audit_reports.py` — new Alembic revision
  (`0012_schedules` → `0013_audit_reports`), modeled on `0012_schedules` per the task's
  Before-you-start block: `audit_reports` table exactly as the spec's Data Changes section
  specifies (`report_id` PK, `tenant_id` default `'local'`, nullable `run_id` → `runs`,
  `kind`, `findings_json`, nullable `narrative`, `fingerprint`, `created_at`), plus the
  `(kind, created_at)` index. `init_db` already runs Alembic to head, so no separate
  bootstrap-schema edit was needed.
- `agent_monitoring/db_sqlite.py` / `db_postgres.py` — `create_audit_report` and
  `get_latest_audit_report`, mirrored signatures (ADR 0007 seam), `?`/`%s` placeholders only
  difference, same pattern `create_schedule`/`get_schedule` already use.
  `agent_monitoring/db.py`'s backend router updated with both new names in both import
  blocks, alphabetically placed.
- `agent_core/cli.py::cmd_audit` — registered as `agent-cli audit --repo-path . [--kind
  compliance] [--dry-run] [--initiated-by ...]`, following `cmd_impact`'s
  `start_run_record`/`finish_run_record` pattern exactly (`action="audit"`, so the run
  appears in Activity via the existing `AgentRunRecord` path — Verified Decision 3, no new
  API route or dashboard section added). `--dry-run` runs only `run_deterministic_pass` and
  prints findings — no LLM call, no `start_run_record`, no persistence. The non-dry-run path
  wraps the LLM call in its own `try/except`: a failed call logs a warning and leaves
  `narrative = None`, but `create_audit_report` still runs — the report degrades, it isn't
  lost (Task 02 step 5). `_format_audit_delta` (new helper) reads the previous
  `audit_reports` row of the same `kind` via `get_latest_audit_report` *before* writing the
  new one, and prints new/resolved file sets rather than a full listing (step 6).

**Evaluation criteria — met and verified, by what signal:**

- [x] Deterministic findings identical whether or not the LLM pass ran — verified: two
  `run_deterministic_pass` calls on the live `codebase-map.json` produced identical
  fingerprints; the LLM pass never touches `agent_core/audit.py`'s output.
- [x] A failed LLM call still persists a usable report — verified via a scratch script
  against a fresh Alembic-migrated SQLite DB with a client that raises `RuntimeError`:
  `create_audit_report` still wrote a row, `narrative` came back `None`, `findings_json`
  round-tripped byte-identical to the input.
- [x] Two consecutive runs on an unchanged repo produce an empty delta — verified: second
  `get_latest_audit_report` call's `findings_json` file-set equalled the current run's
  file-set (empty new/resolved).
- [x] The LLM call receives only the capped candidate set — verified: a fake `LLMClient.call`
  asserted the prompt text never contains `"class CodebaseMap"` and stays under 5000 chars
  (the 20-candidate cap keeps it near ~1KB in practice).
- [x] `agent-cli audit` runs standalone and produces an `AgentRunRecord` visible via the same
  path as `impact`/`correct` — verified: `cmd_audit` invoked directly (with `build_llm_client`
  monkeypatched to a fake client, since no real API key is configured in this environment)
  against a scratch DB returned exit `0`; `db.list_runs(conn, org_id="local")` showed one
  `action="audit"` row with `status="succeeded"`.
- [x] `agent-cli audit --dry-run` runs with no LLM call and no `audit_reports` write —
  verified against the real `codebase-map.json` via `uv run agent-cli audit --dry-run
  --repo-path .`: printed fingerprint + 20 findings, exit `0`, no `start_run_record` call (no
  run-id marker printed), no DB write (dry-run returns before any DB touch in `cmd_audit`).

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`; no
regressions; no tests added — K7, none were requested). All six criteria above verified via
ad hoc scratch scripts against real Alembic-migrated scratch SQLite DBs plus one real
`agent-cli audit --dry-run` invocation against the live repo, matching the verification style
Tasks 01 and phase-4/03's tasks already used — never self-report.

**Files touched:** `agent_core/agents/audit.py` (new),
`agent_core/context/context_bus.py`, `agent_monitoring/migrations/versions/0013_audit_reports.py`
(new), `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_core/cli.py`, `docs/constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md`
(Status line, Start-here table, Planned Scope table),
`docs/constitution/specs/README.md` (phase-4/01 row),
`docs/constitution/product/map/01-feature-map.md` (F18, reverse index),
`docs/constitution/product/map/02-module-graph.md` (new `agent_core/agents/audit.py` edge row),
`docs/constitution/product/map/04-data-contracts.md` (`ContextBus` fields, `audit_reports` table),
and this log.

**Not verified in this session:** a real LLM call against a live provider (no API key
configured in this sandbox — verified the call boundary and prompt-size bound with a fake
`LLMClient` instead, same limitation Task 01 and phase-4/03's tasks already carried for their
own LLM/live-process gaps); the Postgres backend specifically (mirrored signatures added,
matching phase-4/03's own carried gap, not run against a live Postgres server); wiring into
phase-4/03's scheduler (deliberately out of scope per Verified Decision 6).

**Phase-4/01 is now closed** — both tasks done, spec-plan.md Status line reflects it. Nothing
further scheduled under this spec; phase-4/03 (Scheduled Audit Runner) still has its Task 04
open (see the entry above this one) as the only other open thread in Phase 4.

### 2026-08-25 — phase-4/03 (Scheduled Audit Runner), task 04, all steps

**Spec:** [phase-4/03 — Scheduled Audit Runner](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
**Task:** [04 — Schedule Visibility and End-to-End Validation](../constitution/specs/phase-4/03-scheduled-audit-runner/tasks/04-ui-and-validation.md)
**Steps done:** all (1–5). This closes phase-4/03 — **spec-plan.md Status flipped to "done
2026-08-25."** Task 04's Before-you-start block still named phase-4/01 as "❌ Not built"
(stale — phase-4/01 closed earlier this same session); the substantive instruction it carries
is Verified Decision 4 (validate against a trivial no-op/CLI action, not a real audit), which
isn't conditional on that status, so it was followed as written. Step 1 also pointed at
`RunList.tsx` for table/fetch/empty-state conventions — that file no longer exists
(phase-d/05 task 02 replaced it with `Activity.tsx`); followed `Settings.tsx`'s existing
`NotificationPreferencesSection` pattern instead, since a schedules view is org-configuration,
not a run-history view, and Settings already composes exactly this shape of section.

**What was built:**

- `agent_core/scheduler.py` — `_next_fire_after_last` renamed to public
  `next_fire_after_last` (docstring updated) so it has one definition, reused by both
  `run_scheduler_pass`'s own tick logic and the new API enrichment below — the UI's
  "next fire" value can't drift from what the loop actually computes if both call the same
  function.
- `agent_monitoring/api.py` — new `_enrich_schedule(conn, schedule)` helper (lazy import of
  `next_fire_after_last`, matching this file's existing lazy-import convention), wired into
  `GET /api/schedules`, `GET /api/schedules/{id}`, `POST /api/schedules`, and
  `PATCH /api/schedules/{id}`'s responses. Adds three computed fields: `next_fire_at` (Step 2),
  `last_job_status`/`last_run_id` (resolved from `last_job_id` via `db.get_job`, so a scheduled
  run links through to the existing run-detail view — Step 3).
- `agent_monitoring/frontend/src/types.ts` — new `Schedule` interface matching the enriched
  API shape. `agent_monitoring/frontend/src/api.ts` — `fetchSchedules`/`setScheduleEnabled`.
- `agent_monitoring/frontend/src/pages/Settings.tsx` — new `SchedulesSection` (Steps 1–3):
  table of name/cron/next-fire/last-fired/last-job-status(linked)/overlap-policy/enabled-toggle,
  mounted in `Settings`'s render alongside the other sections. No create-schedule form — Task
  04's own Steps only ask for visibility + the enabled toggle; creation stays CLI/API-only
  (`agent-cli schedules add`, Task 03).

**Evaluation criteria — met and verified, by what signal:**

- [x] Scheduled runs appear in the existing run history with no special-casing — verified via
  a real `JobWorkerPool` (not a mock): enqueued a job through `run_scheduler_pass` for a
  schedule on the trivial action `agent-cli jobs list` (Verified Decision 4: side-effect-free,
  no repo/credentials needed, distinct from `audit`/an infra digest), let the pool actually
  spawn the subprocess and drain it to `succeeded`, then compared its `db.list_activity` row
  against a manually-created job's row via `set(scheduled_row.keys()) == set(manual_row.keys())`
  — identical shape.
- [x] Next-fire time shown in the UI matches what the loop actually does — verified via
  `TestClient`: `GET /api/schedules`'s `next_fire_at` compared byte-for-byte against a direct
  call to `next_fire_after_last` on the same row — same function, so no drift is possible by
  construction, and the equality check confirms the wiring.
- [x] Three consecutive firings produce three jobs — no duplicates, no gaps — verified: three
  calls to `run_scheduler_pass` with synthetic `now` advanced to each schedule's own next slot
  (the module's own docstring: "Called directly by tests (no real clock wait)" — the
  established pattern this codebase already uses for time-based logic) produced three distinct
  `last_job_id`s.
- [x] After downtime spanning one slot, the schedule fires at the next future slot only — the
  missed slot is not backfired — verified: computed the "missed" slot, advanced synthetic `now`
  to one slot past it (simulating the process coming back up late), confirmed exactly one job
  fired and `last_fired_at` landed after the missed slot (not at it); a second pass at the same
  `now` fired zero more jobs (no backfill).
- [x] A disabled schedule does not fire — verified: disabled the schedule, advanced `now` past
  its next slot, `run_scheduler_pass` returned `0`.

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`; no
regressions; no tests added — K7, none were requested). Frontend: `tsc -b && vite build`
(the real `npm run build`) succeeded with zero type errors. All five criteria above verified
via a single scratch script combining synthetic-time calls to the real `run_scheduler_pass`,
a real `JobWorkerPool` draining a real subprocess against a scratch Alembic-migrated SQLite DB,
and a real `TestClient` against `create_app`.

**A real, already-flagged issue was hit, not introduced, during this verification**: calling
`monitoring_db.get_connection()` repeatedly while `JobWorkerPool`'s background threads are
also calling it (each `get_connection()` unconditionally re-runs `init_db`'s
`command.upgrade`) hits the pre-existing Alembic migration race documented in
`map/01-feature-map.md`'s F10 Gap row (`docs/status/direction-wedge.md`,
`docs/status/phase-d-implementation-log.md`) — `KeyError: 'config'` from Alembic's global
`EnvironmentContext` proxy. Worked around **in the verification script only** (no-op'd
`agent_monitoring.db_sqlite.init_db` after confirming the schema was at head) — production
code (`db_sqlite.py::get_connection`/`init_db`) was **not** touched; the race is still open,
same as every prior session that hit it. F10's Gap row updated to note this recurrence.

**Files touched:** `agent_core/scheduler.py`, `agent_monitoring/api.py`,
`agent_monitoring/frontend/src/types.ts`, `agent_monitoring/frontend/src/api.ts`,
`agent_monitoring/frontend/src/pages/Settings.tsx`,
`docs/constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md` (Status line,
Start-here table), `docs/constitution/specs/README.md` (phase-4/03 row, stale
"nothing submits to the job queue" gap-list entry corrected),
`docs/constitution/product/map/01-feature-map.md` (F10 header/Invoked-by/Gap rows),
`docs/constitution/product/map/02-module-graph.md` (`api.py`'s lazy-import row),
`docs/constitution/product/map/05-surface-map.md` (new Schedules UI paragraph), and this log.

**Not verified in this session:** a literal SIGKILL-and-restart of a real `agent-cli serve`/
`agent-cli worker` OS process spanning a real wall-clock minute — the downtime/skip-slot
criterion was verified by calling `run_scheduler_pass` (the exact function `SchedulerLoop._loop`
calls each tick) with a synthetic clock instead, which exercises the same production code path
a restarted process's first tick would run; process-level restart mechanics (a killed thread
not corrupting the DB, a new process picking up queued state) are generic queue properties
`JobWorkerPool` already carries independent of this schedule-specific logic. The Postgres
backend specifically, and a live browser check of `SchedulesSection` (same sandbox limitation
F10's Gap row already names for `Activity.tsx`).

**Phase-4/03 is now closed** — all four tasks done, spec-plan.md Status line reflects it.
**Both Phase 4 specs scheduled so far (01 and 03) are now complete.** phase-4/02 (Infra Health
Digest) remains a forward spec with no `tasks/` yet — needs a Mode A decision session before
it's buildable; nothing else is open under Phase 4.

### 2026-08-25 — phase-4/02 (Infra & Messaging Digest), task 01, all steps

**Spec:** [phase-4/02 — Infra & Messaging Digest](../constitution/specs/phase-4/02-infra-health-digest/spec-plan.md)
**Task:** [01 — IaC Template Parsing (No Cloud Credentials)](../constitution/specs/phase-4/02-infra-health-digest/tasks/01-iac-template-parsing.md)
**Steps done:** all. Same session first ran Mode A (decisions closed — see
[direction-wedge.md](direction-wedge.md)'s dated entry: build/template-only, Bicep, live-query
half deferred), then switched to Mode B and built this task against the resolved text.

**What was built:**

- `agent_core/infra_audit.py` — `run_template_parsing(repo_root)`: `discover_bicep_files`
  (sorted `rglob("*.bicep")`) → `_parse_bicep_resources` (the single Bicep-specific adapter
  function, regex over `resource <symbolicName> '<Type>@<apiVersion>' = {`) →
  `DeclaredResource(file, symbolic_name, resource_type, api_version)`, ranked and fingerprinted
  the same way `agent_core/audit.py::run_deterministic_pass` fingerprints its findings (stable
  hash over sorted JSON, nothing time-dependent). No cloud SDK import, no `agent_monitoring`
  import, no LLM import — this module is the credential boundary (Verified Decision 3) enforced
  structurally, not by convention.
- `agent_core/cli.py` — `cmd_infra_audit` (new `agent-cli infra-audit --repo-path . [--dry-run]`
  subcommand), same shape as `cmd_audit` (F18) minus the LLM pass: persists via the existing
  `monitoring_db.create_audit_report(kind="infra", ...)` with `narrative=None` (nullable by
  design, same as a failed LLM pass on F18). Considered reusing `cmd_audit`'s
  `_format_audit_delta` helper for a delta view but rejected it: that helper dedupes by
  `f["file"]`, which would silently collapse multiple resources declared in one Bicep file —
  not asked for by this task's Evaluation Criteria, and would have been a correctness bug, not
  a feature. Findings print as a flat list instead.

**Evaluation criteria — met and verified, by what signal:**

- [x] Runs end to end with no cloud credentials configured — `agent-cli infra-audit --repo-path .`
  run against a fresh Alembic-migrated scratch SQLite DB (`AGENT_MONITORING_DB_PATH` pointed at
  a throwaway file), no `ANTHROPIC_API_KEY`/cloud env vars set, exited 0.
- [x] Bicep parses correctly; no second format was started — parsed the repo's one existing
  Bicep file, `website/infra/main.bicep` (the marketing site's own infra, not a product
  fixture — the only Bicep anywhere in this repo), correctly extracting its one resource
  (`staticWebApp`, `Microsoft.Web/staticSites@2022-09-01`) via both a standalone script and
  `agent-cli infra-audit --dry-run`. Grepped `infra_audit.py` for any Terraform/CloudFormation/
  Pulumi handling — none.
- [x] Format-specific logic is confined to one adapter function — `_parse_bicep_resources` is
  the only function in the module that touches Bicep syntax; `discover_bicep_files` is
  format-agnostic glob, `run_template_parsing`/`_fingerprint` are generic orchestration/hashing.
- [x] No cloud SDK is imported anywhere in this module — `grep -inE
  "boto3|azure|google.cloud|azure-mgmt" agent_core/infra_audit.py` returned nothing.
- [x] Reuses `audit_reports` — queried the scratch DB directly after a real run:
  `('infra', '[{"file": "website/infra/main.bicep", ...}]', '<fingerprint>', None)` — same
  table F18 (`kind='compliance'`) writes to, no second table created.

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`; no
regressions; no tests added — K7, none requested).

**Files touched:** `agent_core/infra_audit.py` (new), `agent_core/cli.py` (`cmd_infra_audit` +
`infra-audit` subparser + import). Docs: `spec-plan.md` (Status line, Start-here table, Decisions
Required → Verified Decisions, Review Notes), `tasks/01-iac-template-parsing.md` (rewritten
against the resolved decisions), `tasks/02-live-query-and-drift.md` (marked deferred, not
rewritten — its governing decision resolved to "not now," so there was nothing decision-complete
to write against, same handling phase-3/04 used for its own held task files),
`docs/constitution/specs/README.md` (phase-4/02 row + stale Phase 4 intro line), `direction-wedge.md`
(two dated entries: decisions closed, then this build), `map/01-feature-map.md` (new F19 row +
reverse-index updates for `context_bus.py`/`cli.py`/`agent_monitoring/db.py`),
`map/02-module-graph.md` (new `agent_core/infra_audit.py` edge-table row), and this log.

**Not verified in this session:** the live-query/drift half (Task 02) — deliberately deferred,
not attempted. The Postgres backend specifically (same gap every other Phase 4 task has carried).

**Where this leaves the phase:** phase-4/02 Task 01 is done; Task 02 stays deferred pending a
future Mode A session that answers Decisions 4 and 5. All three Phase 4 specs now have at least
their buildable slice complete.

### 2026-08-25 — phase-4/02 (Infra & Messaging Digest), task 02, all steps

**Spec:** [phase-4/02 — Infra & Messaging Digest](../constitution/specs/phase-4/02-infra-health-digest/spec-plan.md)
**Task:** [02 — Live Cloud Queries and Drift Detection (Azure, Presence/Absence)](../constitution/specs/phase-4/02-infra-health-digest/tasks/02-live-query-and-drift.md)
**Steps done:** all six. Same day's session first ran Mode A to close Decisions 4 and 5 (see
[direction-wedge.md](direction-wedge.md)'s dated entry: Azure only, presence/absence drift),
rewrote the task file against the resolved text, then switched to Mode B and built it.

**What was built:**

- `agent_core/integrations/azure_resource_query.py` (new file) — `query_live_resources
  (tenant_env, resolver=None) -> List[LiveResource]`, the **only** module in the repo allowed
  to import an Azure resource-management SDK. Resolves `azure-tenant-id`/`azure-client-id`/
  `azure-client-secret` only via `SecretResolver` (env vars `AGENT_AZURE_TENANT_ID`/
  `AGENT_AZURE_CLIENT_ID`/`AGENT_AZURE_CLIENT_SECRET`, or `tenant_env.azure.key_vault_uri`'s
  store) + `TenantEnvironment.azure.subscription_id`/`resource_group` — no new
  `TenantEnvironment` fields. `azure-identity`/`azure-mgmt-resource` are lazy imports inside
  the function body (new `azure-mgmt` extra in `pyproject.toml`, mirroring `secrets.py`'s
  per-backend lazy-import convention); calls only `.resources.list_by_resource_group` — no
  write/update/delete method appears anywhere in the module.
- `agent_core/infra_audit.py` — added `DriftItem`, `LiveDriftReport` dataclasses,
  `diff_declared_vs_actual(declared, actual)` (pure, presence/absence only, keyed on
  `(resource_type, symbolic_name)`), `_fingerprint_drift`, and
  `run_live_drift_check(repo_root, tenant_env)` orchestrating Task 01's
  `run_template_parsing` → `query_live_resources` → the diff. Imports `LiveResource`/
  `query_live_resources` from the new integrations module for typing/orchestration only — the
  azure SDK import itself stays lazy inside that module, so `infra_audit.py` still requires no
  cloud SDK installed to import (verified).
- `agent_core/agents/infra_audit.py` (new file) — `InfraDigestAgent`, mirroring
  `agents/audit.py::ArchitectureAuditAgent`'s shape. Prompt text (system + user template) is
  deliberately cloud-agnostic — no "Azure"/"ARM"/"resource group" — so a future Decision 4
  reopening (AWS/GCP) wouldn't require rewriting it. Auto-discovered by
  `agent_core/agents/registry.py`'s directory walk; no registry code changed.
- `agent_core/cli.py` — extended `cmd_infra_audit` with `--live`/`--subscription-id`/
  `--resource-group`/`--key-vault-uri`. Without `--live`, behavior is byte-for-byte unchanged
  from Task 01 (verified). With `--live`, builds a `TenantEnvironment` from the new flags, runs
  `run_live_drift_check`, narrates via `InfraDigestAgent` with the same degrade-not-lose
  pattern `cmd_audit` uses for a failed LLM pass, and persists to `audit_reports`
  (`kind='infra'`, same table, findings flattened with a `drift_kind` field).
- `pyproject.toml` — new `azure-mgmt` optional-dependency group (`azure-identity`,
  `azure-mgmt-resource`), separate from the existing `azure-secrets` group (Key Vault only).

**Evaluation criteria — met and verified, by what signal:**

- [x] `azure_resource_query.py` is the only file importing an Azure resource SDK —
  `grep -rl "azure.mgmt" agent_core/` returned exactly that one path.
- [x] No method call in that module can mutate a resource — read every SDK call site; only
  `.resources.list_by_resource_group`, and grepped for `create|update|delete|begin_` — none
  found.
- [x] `diff_declared_vs_actual` returns presence/absence only — checked `DriftItem`'s
  dataclass fields programmatically: exactly `{drift_kind, resource_type, symbolic_name,
  file}`, no property-comparison field.
- [x] `agent-cli infra-audit --repo-path . --dry-run` (no `--live`) still runs with zero cloud
  credentials and produces identical output to Task 01 — ran it with `AGENT_AZURE_*` and
  `ANTHROPIC_API_KEY` unset against the repo's real `website/infra/main.bicep`, exit 0, same
  one-resource output as Task 01's own verification.
- [x] `agent-cli infra-audit --live` with mocked Azure client credentials persists a report
  with both `missing` and `undeclared` populated — monkeypatched
  `cli.run_live_drift_check` to a fixture with one of each kind, ran `cmd_infra_audit`
  directly, confirmed the persisted `audit_reports` row (`kind='infra'`) contains both drift
  items and a real LLM narrative.
- [x] Narration prompt text contains no Azure-specific vocabulary —
  `grep -inE "azure|arm template|resource group" agent_core/agents/infra_audit.py` matches
  only the module docstring's own note about staying cloud-agnostic, not
  `DEFAULT_SYSTEM_PROMPT`/`DEFAULT_USER_TEMPLATE`. (The LLM's *generated output* did mention
  "Azure Policy" once, inferring the cloud from the Microsoft resource-type strings in the
  data — the criterion is about the prompt template we control, not the model's inference, and
  is unaffected.)

**Test count:** 122 passed before this session's edits, 122 passed after (`uv run pytest`; no
regressions; no tests added — K7, none requested).

**Files touched:** `agent_core/integrations/azure_resource_query.py` (new),
`agent_core/agents/infra_audit.py` (new), `agent_core/infra_audit.py` (extended),
`agent_core/cli.py` (`cmd_infra_audit` extended + `--live` flags + imports), `pyproject.toml`
(`azure-mgmt` extra). Docs: `spec-plan.md` (Status line, Start-here table, Decisions 4/5 →
Verified Decisions, Review Notes), `tasks/02-live-query-and-drift.md` (rewritten against the
resolved decisions), `docs/constitution/specs/README.md` (phase-4/02 row),
`direction-wedge.md` (Mode A decision-closing entry), `map/01-feature-map.md` (F19 row
rewritten for task 02), `map/02-module-graph.md` (two new module rows + `infra_audit.py`'s row
updated), and this log.

**Not verified in this session:** a real Azure subscription/API call — no customer has agreed
to grant Azure read credentials (Verified Decision 3's original concern still stands); verified
only via a monkeypatched `run_live_drift_check` fixture and a credential-missing error path.
The Postgres backend specifically (same gap every other Phase 4 task has carried). AWS/GCP live
queries and property-level drift — out of scope per Verified Decisions 4/5, not partially
built.

**Where this leaves the phase:** phase-4/02 is now fully built — both Task 01 (template
parsing) and Task 02 (Azure live-query, presence/absence drift) are done. All Phase 4 specs
(01, 02, 03) now have their scheduled slices complete; nothing else is open under Phase 4.

# Spec Plan: Scheduled Audit Runner

**Phase:** 4 — Operational & Compliance Audits
**Cases:** 6 and 7 — the shared trigger both depend on
**Depends on:** [phase-b/09-orchestrator-job-queue](../../phase-b/09-orchestrator-job-queue/spec-plan.md)
**Blocks:** [01-architecture-compliance-audit](../01-architecture-compliance-audit/spec-plan.md), [02-infra-health-digest](../02-infra-health-digest/spec-plan.md)
**Status:** `built` · 2026-08-25 · all four tasks complete, see [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)

---

## ⚠️ Start here — how to run this spec

**Do not implement from this page.** It is the contract. The work is in
[`tasks/`](tasks/), in order, and **each task file opens with its own
"Before you start" block naming what to settle before the first edit.** Read that block first.

| Order | Task | Settle before starting |
|---|---|---|
| 1 | [01 — `schedules` Table (Alembic revision)](tasks/01-schedules-table.md) | ✅ **Done 2026-08-25.** Revision `0012_schedules`, both backends' query helpers, router export. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)'s dated entry. |
| 2 | [02 — Scheduler Loop](tasks/02-scheduler-loop.md) | Depends on Task 01 |
| 3 | [03 — REST Routes and CLI](tasks/03-api-and-cli.md) | ✅ **Done 2026-08-25.** Six `/api/schedules*` routes, `agent-cli schedules {list,show,add,remove,enable,disable}`. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)'s dated entry. |
| 4 | [04 — Schedule Visibility and End-to-End Validation](tasks/04-ui-and-validation.md) | ✅ **Done 2026-08-25.** `Settings.tsx::SchedulesSection`, `next_fire_at`/`last_job_status`/`last_run_id` computed server-side in `api.py`. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)'s dated entry. |

---

## Problem

Both Phase 4 cases are recurring rather than event-driven, and neither can be built without
something that fires on a schedule. This is factored into its own spec because it is shared,
and because the work remaining is much smaller than it looks.

The job queue is **already built** — `JobWorkerPool` with concurrency limits, per-tenant caps,
timeouts, and pause/resume/cancel. What is missing is a submitter. Today nothing automatically
enqueues anything: webhook runs still execute synchronously, and there is no scheduler at all.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Durable job queue with concurrency control | ✅ Built (2026-08-17) | `agent_core/orchestrator.py::JobWorkerPool`, `jobs` table |
| 2 | Worker process to execute queued jobs | ✅ Built | Inside `agent-cli serve`, or standalone `agent-cli worker` |
| 3 | Manual submission | ✅ Built | `agent-cli enqueue`, `POST /api/jobs` |
| 4 | **Schedule definitions** (cron expressions per tenant/audit) | ❌ Not built | The actual gap |
| 5 | A scheduler that enqueues on schedule | ❌ Not built | |
| 6 | Cloud timer-trigger deployment wrappers | ❌ Not built | Case 7's original framing — Azure timer bindings et al. |
| 7 | Missed-run / overlap policy | ❌ Not built | What happens when a weekly audit is still running a week later |
| 8 | Schedule visibility in the UI | ❌ Not built | |

---

## Existing System Fit

Everything below the scheduler already exists. Read these before writing a line — the whole
design constraint of this spec is *reuse*, and the reviewer's first question will be whether
you added a second execution path.

| Concern | Existing module | Signature / shape you must call |
|---|---|---|
| Submit a job | `agent_core/orchestrator.py:255` | `enqueue_job(action: str, argv: List[str], tenant_id: str = "local", priority: int = 0, timeout_seconds: int = 1800, db_path: Optional[Path] = None) -> str` (returns `job_id`) |
| Execute a job | `agent_core/orchestrator.py:135` `JobWorkerPool` | `__init__(max_workers=2, max_per_tenant=1, poll_interval=1.0, agent_cli_command="agent-cli", db_path=None)`; `start()` / `stop()` / `run_forever()` |
| Claim under caps | `agent_monitoring/db.py` | `claim_next_job(conn, max_workers, max_per_tenant)` — already enforces both limits |
| Long-running host process | `agent-cli serve` | `JobWorkerPool.start()`/`stop()` are bound to the FastAPI lifespan; `agent-cli worker` runs `run_forever()` headless |
| Storage router | `agent_monitoring/db.py` | Dispatches to `db_sqlite.py` / `db_postgres.py` — **any new table must be added to both** |

**`argv` contract (easy to get wrong):** `argv` is the exact CLI args that would follow
`agent-cli <action>` in a terminal, passed through verbatim — e.g.
`enqueue_job("impact", ["--local", "--repo-path", "/srv/eshop"])` runs
`agent-cli impact --local --repo-path /srv/eshop`. Do **not** build a second flag-mapping
layer; `JobWorkerPool._run_job` does `shlex.split(agent_cli_command) + [action] + argv`.

**Reuse, do not re-invent:** there is no cron/Celery/Redis dependency in this repo and this
spec must not add one. The queue is a table; the scheduler stays the same size.

---

## Functional Behavior (proposed)

```
schedule definition (cron, tenant, action, args)
  → scheduler tick → enqueue_job(action, args, tenant_id)
  → existing JobWorkerPool picks it up under existing limits
  → run recorded in the existing run history
```

Everything after the second line already works. The design constraint is to add a submitter,
not a second execution path — an audit that ran outside the queue would bypass the
concurrency and per-tenant caps that exist specifically to stop one tenant starving others.

---

## API Contract

New routes on the existing FastAPI app (`agent_monitoring/api.py`), following the `/api/jobs`
routes at lines 258–323 for shape, error handling, and naming.

| Method | Path | Body / params | Returns |
|---|---|---|---|
| `POST` | `/api/schedules` | `{cron, action, argv[], tenant_id?, overlap_policy?, timeout_seconds?, enabled?}` | `201 {schedule_id}` |
| `GET` | `/api/schedules` | `?tenant_id=&enabled=` | `200 [Schedule]` |
| `GET` | `/api/schedules/{schedule_id}` | — | `200 Schedule` / `404` |
| `PATCH` | `/api/schedules/{schedule_id}` | any mutable field | `200 Schedule` |
| `DELETE` | `/api/schedules/{schedule_id}` | — | `204` |
| `POST` | `/api/schedules/{schedule_id}/run-now` | — | `202 {job_id}` — enqueues immediately, does not bypass the queue |

Validation: reject an invalid cron expression at **write** time with `400`, never at tick time.
A schedule that silently never fires is the failure mode this spec must not ship.

CLI parity (matching `agent-cli jobs` subcommands at `agent_core/cli.py:1088`):
`agent-cli schedules list|show|add|remove|enable|disable`.

---

## Data Changes

**Corrected 2026-08-25 — this section originally predated [ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md).**
Alembic now owns all schema (`init_db` in both backends is a thin call into
`command.upgrade(cfg, "head")`; see `agent_monitoring/db_sqlite.py`). The `schedules` table is
**one new Alembic revision**, not per-backend `CREATE TABLE IF NOT EXISTS` — the text below
supersedes the original raw-DDL version.

One new table, one revision, both backends (a single migration history serves both dialects per
ADR 0019 point 1). Next free revision id is `0012_schedules` (`Revises: 0011_approval_job_id`,
the latest file in `agent_monitoring/migrations/versions/`). Columns mirror `jobs` conventions:
TEXT primary key, TEXT timestamps, `tenant_id` defaulting to `'local'`. Model the revision file
on `0009_notification_preferences.py` (a comparable additive-new-table revision) — module
docstring naming this spec, `revision`/`down_revision` identifiers, `upgrade()` with
`op.create_table` + `op.create_index`, and a working `downgrade()` that drops the table.

```python
op.create_table(
    "schedules",
    sa.Column("schedule_id", sa.Text(), primary_key=True),
    sa.Column("tenant_id", sa.Text(), nullable=False, server_default="local"),
    sa.Column("name", sa.Text(), nullable=False),
    sa.Column("cron", sa.Text(), nullable=False),
    sa.Column("action", sa.Text(), nullable=False),
    sa.Column("args_json", sa.Text(), nullable=False),
    sa.Column("overlap_policy", sa.Text(), nullable=False, server_default="skip"),
    sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="1800"),
    sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("last_fired_at", sa.Text()),
    sa.Column("last_job_id", sa.Text(), sa.ForeignKey("jobs.job_id")),
    sa.Column("created_at", sa.Text(), nullable=False),
)
op.create_index("idx_schedules_enabled", "schedules", ["enabled"])
op.create_index("idx_schedules_tenant", "schedules", ["tenant_id"])
```

SQLAlchemy's `sa.Boolean()` renders as `INTEGER` under SQLite and a real boolean under Postgres —
the same dialect-neutral operation produces the right column on both, no branching needed for
this table. `last_fired_at` is what makes catch-up decidable after downtime (Verified Decision 2).

Matching helpers in both `db_sqlite.py` and `db_postgres.py`, named to match the existing
`create_job` / `get_job` / `list_jobs` family:
`create_schedule`, `get_schedule`, `list_schedules`, `update_schedule`, `delete_schedule`,
`due_schedules(conn, now)`, `mark_schedule_fired(conn, schedule_id, job_id, fired_at)`. These are
query helpers against the table the revision creates — the revision owns DDL, the helpers own
DML, per ADR 0019's split.

---

## Contracts (proposed)

- Scheduled jobs go through `enqueue_job()` like any other — no direct execution.
- Overlap policy must be explicit per schedule (skip vs. queue vs. cancel-previous); the
  default should be skip, since a long-running audit overlapping itself compounds.

---

## Risks & Open Questions

- A scheduler is the first component that runs unattended with no human in the loop at all — see
  Verified Decision 3 on cost controls.
- Same missing submitter blocks the webhook path ([phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) item 12)
  and [phase-3/03](../../phase-3/03-incident-alert-ingestion/spec-plan.md); building this for
  audits alone leaves those gaps open, per Verified Decision 4.

---

## Implementation Plan

Atomic steps, in dependency order. Each is independently reviewable; none is larger than one
file.

| # | Step | Files touched | Done when |
|---|---|---|---|
| 1 | Write the `schedules` Alembic revision + query helpers, both backends | `agent_monitoring/migrations/versions/0012_schedules.py`, `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py` | `alembic upgrade head` creates the table on both dialects; helpers round-trip a row on both |
| 2 | Export the helpers through the router | `agent_monitoring/db.py` | Both backends reachable via `db.create_schedule` etc. |
| 3 | Cron parsing + next-fire computation | `agent_core/scheduler.py` (new) | `due_schedules()` returns exactly the schedules whose cron matched since `last_fired_at` |
| 4 | `SchedulerLoop` — tick, evaluate, `enqueue_job()` | `agent_core/scheduler.py` | A due schedule produces a `jobs` row; `last_fired_at`/`last_job_id` updated |
| 5 | Overlap policy enforcement | `agent_core/scheduler.py` | `skip` / `queue` / `cancel_previous` each behave per the table below |
| 6 | Bind the loop to the host process | `agent_core/cli.py`, `agent_monitoring/api.py` | Starts/stops with `JobWorkerPool` on the same lifespan, as a daemon thread per Verified Decision 1 / ADR 0023 |
| 7 | REST routes | `agent_monitoring/api.py` | All six routes; invalid cron rejected at write time |
| 8 | `agent-cli schedules` subcommands | `agent_core/cli.py` | Parity with `agent-cli jobs` |
| 9 | Schedule visibility in the SPA | `agent_monitoring/frontend/src/` | Schedules list with next-fire time and last outcome |

**File-count check:** this adds **two** new files (`agent_core/scheduler.py`, the migration
revision); everything else is an edit to an existing file. That stays inside
`99-execution-enforcement.md`'s 5-file limit and requires no new framework, datastore, or service.

### Cron parsing — do not hand-roll

Use `croniter` (single small pure-Python dependency, no scheduler runtime attached) added to
`pyproject.toml`, per Verified Decision 5. A hand-written cron parser is the classic source of
"fired twice at DST" bugs. This is a library, not a framework, so it does not trip the anti-bloat
limit.

### Overlap policy semantics

| Policy | When the previous job for this schedule is still `queued`/`running` |
|---|---|
| `skip` (default) | Do not enqueue. Record the skip; do **not** advance `last_fired_at` past the missed slot silently without logging it |
| `queue` | Enqueue anyway — per-tenant caps in `claim_next_job` still throttle actual execution |
| `cancel_previous` | Request cancel on `last_job_id`, then enqueue the new one |

Default is `skip`: a long-running audit overlapping itself compounds.

### Tests to write

Cover: cron→next-fire correctness across a DST boundary; each of the three overlap policies;
missed-slot behaviour after the process was down for a day; a scheduled run appearing in
`runs` with no special-casing. (This repo's convention is not to add tests unasked — these are
asked for here, since a scheduler with no test for its firing logic cannot be reviewed.)

---

## Decisions Required Before Implementation

None remain open — see **Verified Decisions** below.

**Non-negotiable regardless of the answers:** no execution path bypasses `enqueue_job()` —
scheduled work goes through the same queue, per-tenant caps, and run history as manual and
webhook-triggered work.

---

## Verified Decisions

| # | Decision | Answer | Basis |
|---|---|---|---|
| 1 | Where does the scheduler run? | **A daemon thread inside `agent-cli serve`**, sharing the FastAPI `lifespan` that already starts/stops `JobWorkerPool` | [ADR 0023](../../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md) already put the structurally identical digest scheduler here — same repo, same constraint (no periodic mechanism exists outside this pattern, anti-bloat rules out a new service). No new ADR needed; this spec applies the established pattern rather than re-deciding it |
| 2 | Catch-up after downtime | **Skip to the next future slot** — `last_fired_at` is an audit field, not a catch-up cursor | Simplest; avoids firing a stale audit run against a window that no longer reflects "now"; consistent with the `skip` default already chosen for the overlap policy |
| 3 | Cost ceiling for unattended runs | **None in v1** — tracked as a known gap | [phase-b/11](../../phase-b/11-cost-and-prompt-telemetry/spec-plan.md) (cost/token telemetry) is deferred v2+, so there is nothing to measure a budget against today. Per-tenant concurrency caps in `claim_next_job` still bound blast radius. Revisit when phase-b/11 ships |
| 4 | Does this ship with a consumer? | **Ship the scheduler alone.** Both potential consumers ([phase-4/01](../01-architecture-compliance-audit/spec-plan.md), [phase-4/02](../02-infra-health-digest/spec-plan.md)) are themselves `❌ Not built`, still needing their own Mode A sessions | Neither consumer can be built in this session; end-to-end validation (Task 04) uses `run-now` against a trivial no-op/CLI action, not a real audit. A consumer spec is scheduled and built separately once decision-complete |
| 5 | Add `croniter`? | **Approved** | Small, pure-Python, no scheduler runtime attached — a library, not a framework, so it doesn't trip the anti-bloat limit. Avoids hand-rolling cron parsing, the classic source of DST double-fire bugs |

**Correction recorded alongside these answers:** the spec's original **Data Changes** section
(raw `CREATE TABLE IF NOT EXISTS` per backend) predated [ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
and is now stale evidence — corrected above and in Task 01 to a single Alembic revision. Not a
new decision (ADR 0019 already closed it), just a rewrite against current repo state.

**Related non-decision:** the same missing submitter also blocks the webhook path
([phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) item 12) and
[phase-3/03](../../phase-3/03-incident-alert-ingestion/spec-plan.md). Building this for audits
alone leaves those open — worth raising with the user, but it does not change the design here.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | No Celery/Redis/cron dependency — the queue is a table, and the scheduler should stay as small |
| **Simplicity** | One submission path for every job source |

---

## Success Criteria

- [ ] A schedule enqueues a job at the right time, through `enqueue_job()`
- [ ] Overlapping runs follow a stated policy
- [ ] Scheduled runs appear in the existing run history with no special-casing
- [ ] Per-tenant caps still apply to scheduled work

---

## Review Notes

The one thing to get right: no execution path that bypasses the queue.

A naive reading of Task 01 could reach for `CREATE TABLE IF NOT EXISTS` on the strength of the
original (now-corrected) Data Changes text — that would silently no-op against Alembic-managed
schema and produce exactly the two-sources-of-truth drift ADR 0019 exists to prevent. Write the
Alembic revision; do not touch `init_db`'s body.

Task 04's validation deliberately does not exercise a real audit action (Verified Decision 4) —
confirming `run-now` and the scheduler loop against a no-op/CLI action is a legitimate end-to-end
check of this spec's own scope, not a shortcut. Do not block Task 04 on phase-4/01 or /02.

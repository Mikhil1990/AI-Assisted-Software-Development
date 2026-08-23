# Spec Plan: Scheduled Audit Runner

**Phase:** 4 — Operational & Compliance Audits
**Cases:** 6 and 7 — the shared trigger both depend on
**Depends on:** [phase-b/09-orchestrator-job-queue](../../phase-b/09-orchestrator-job-queue/spec-plan.md)
**Blocks:** [01-architecture-compliance-audit](../01-architecture-compliance-audit/spec-plan.md), [02-infra-health-digest](../02-infra-health-digest/spec-plan.md)
**Status:** ❌ Not built — but the hard half already exists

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

One new table, added to **both** backends — `agent_monitoring/db_sqlite.py` (beside `jobs`,
line 73) and `agent_monitoring/db_postgres.py` (line 89). Columns mirror `jobs` conventions:
TEXT primary key, TEXT timestamps, `tenant_id TEXT NOT NULL DEFAULT 'local'`.

```sql
CREATE TABLE IF NOT EXISTS schedules (
    schedule_id      TEXT PRIMARY KEY,
    tenant_id        TEXT NOT NULL DEFAULT 'local',
    name             TEXT NOT NULL,
    cron             TEXT NOT NULL,
    action           TEXT NOT NULL,
    args_json        TEXT NOT NULL,
    overlap_policy   TEXT NOT NULL DEFAULT 'skip',   -- skip | queue | cancel_previous
    timeout_seconds  INTEGER NOT NULL DEFAULT 1800,
    enabled          INTEGER NOT NULL DEFAULT 1,
    last_fired_at    TEXT,
    last_job_id      TEXT REFERENCES jobs(job_id),
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_schedules_enabled ON schedules(enabled);
CREATE INDEX IF NOT EXISTS idx_schedules_tenant  ON schedules(tenant_id);
```

`enabled` is `INTEGER` for SQLite; use `BOOLEAN` in the Postgres DDL as that file already does
for its own types. `last_fired_at` is what makes catch-up decidable after downtime.

Matching helpers in both `db_sqlite.py` and `db_postgres.py`, named to match the existing
`create_job` / `get_job` / `list_jobs` family:
`create_schedule`, `get_schedule`, `list_schedules`, `update_schedule`, `delete_schedule`,
`due_schedules(conn, now)`, `mark_schedule_fired(conn, schedule_id, job_id, fired_at)`.

**No migration framework exists in this repo** — tables are created via
`CREATE TABLE IF NOT EXISTS` at init. Follow that; do not introduce Alembic.

---

## Contracts (proposed)

- Scheduled jobs go through `enqueue_job()` like any other — no direct execution.
- Overlap policy must be explicit per schedule (skip vs. queue vs. cancel-previous); the
  default should be skip, since a long-running audit overlapping itself compounds.

---

## Risks & Open Questions

- Where does the scheduler live? Inside `agent-cli serve` is simplest and matches the worker
  pool's precedent; a cloud timer trigger is what Case 7 originally assumed.
- A scheduler is the first component that runs unattended with no human in the loop at all —
  cost controls matter more here than anywhere else.
- Same missing submitter blocks the webhook path ([phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) item 12);
  building this for audits alone would leave that gap open.

---

## Implementation Plan

Atomic steps, in dependency order. Each is independently reviewable; none is larger than one
file. **Step 0 is mandatory** — see *Decisions Required* below.

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions with the user | — | Answers recorded in this spec |
| 1 | Add the `schedules` DDL + helpers to SQLite | `agent_monitoring/db_sqlite.py` | Table created on init; helpers round-trip a row |
| 2 | Mirror DDL + helpers in Postgres | `agent_monitoring/db_postgres.py` | Same helper names, same semantics |
| 3 | Export the helpers through the router | `agent_monitoring/db.py` | Both backends reachable via `db.create_schedule` etc. |
| 4 | Cron parsing + next-fire computation | `agent_core/scheduler.py` (new) | `due_schedules()` returns exactly the schedules whose cron matched since `last_fired_at` |
| 5 | `SchedulerLoop` — tick, evaluate, `enqueue_job()` | `agent_core/scheduler.py` | A due schedule produces a `jobs` row; `last_fired_at`/`last_job_id` updated |
| 6 | Overlap policy enforcement | `agent_core/scheduler.py` | `skip` / `queue` / `cancel_previous` each behave per the table below |
| 7 | Bind the loop to the host process | `agent_core/cli.py`, `agent_monitoring/api.py` | Starts/stops with `JobWorkerPool` on the same lifespan |
| 8 | REST routes | `agent_monitoring/api.py` | All six routes; invalid cron rejected at write time |
| 9 | `agent-cli schedules` subcommands | `agent_core/cli.py` | Parity with `agent-cli jobs` |
| 10 | Schedule visibility in the SPA | `agent_monitoring/frontend/src/` | Schedules list with next-fire time and last outcome |

**File-count check:** this adds **one** new module (`agent_core/scheduler.py`); everything else
is an edit to an existing file. That stays inside `99-execution-enforcement.md`'s 5-file limit
and requires no new framework, datastore, or service.

### Cron parsing — do not hand-roll

Use `croniter` (single small pure-Python dependency, no scheduler runtime attached) added to
`pyproject.toml`. A hand-written cron parser is the classic source of "fired twice at DST" bugs.
This is a library, not a framework, so it does not trip the anti-bloat limit — but confirm it
in Step 0 anyway.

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

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* These are unresolved by design. A
coding tool reaching this section must ask the user, not choose a default and proceed.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **Where does the scheduler run?** | (a) a thread inside `agent-cli serve`, matching `JobWorkerPool`'s precedent; (b) a cloud timer trigger (Azure Timer binding / EventBridge / Cloud Scheduler), which is what Case 7 originally assumed | Changes whether this is one in-process module or a per-cloud deployment artifact — Step 7 is unwritable until it's settled. Note (a) means no schedule fires unless a long-running process is up, which nothing currently guarantees |
| 2 | **Catch-up after downtime** | Fire once on restart for a missed slot, or skip to the next future slot | Determines whether `last_fired_at` is a catch-up cursor or just an audit field |
| 3 | **Cost ceiling for unattended runs** | Per-schedule budget, global cap, or none | This is the first component that runs with **no human in the loop at all**; the repo has no cost telemetry ([phase-b/11](../../phase-b/11-cost-and-prompt-telemetry/spec-plan.md) is deferred), so there is nothing to enforce a budget against today |
| 4 | **Does this ship with a consumer?** | Build alongside [phase-4/01](../01-architecture-compliance-audit/spec-plan.md), or ship the scheduler alone | A scheduler with nothing scheduled cannot be validated end to end |
| 5 | **Add `croniter`?** | Approve the dependency, or restrict to fixed intervals (hourly/daily/weekly) with no cron syntax | New dependencies need explicit approval under the anti-bloat limits |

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

Nothing to review yet. The one thing to get right: no execution path that bypasses the queue.

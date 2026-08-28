# Task 02: Scheduler Loop

**Spec:** [Scheduled Audit Runner](../spec-plan.md) — Implementation Plan steps 3–6
**Depends on:** Task 01 — all decisions closed 2026-08-25, see the spec's *Verified Decisions*

---

## ⚠️ Before you start

Per Verified Decision 1, the scheduler is a `threading.Thread` daemon bound to the same FastAPI
`lifespan` that already starts/stops `JobWorkerPool` — no cloud timer trigger, no new process.
This mirrors [ADR 0023](../../../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md)'s
digest scheduler exactly; read that ADR before writing `SchedulerLoop` — same `_stop_event` +
sleep-loop shape, same lifespan-binding pattern in `agent_monitoring/api.py`.

Per Verified Decision 2, catch-up after downtime is **skip to the next future slot** —
`last_fired_at` only records when a schedule last fired, it is not a cursor that replays missed
slots. Do not implement fire-once-on-restart logic.

Per Verified Decision 5, `croniter` is approved — add it to `pyproject.toml`'s `monitoring`
extra (alongside `alembic`, per [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
point 6, which sets the precedent for where scheduler-only dependencies belong).

---

## Steps

1. Create `agent_core/scheduler.py`. This is the **only** new Python module this spec adds
   (the Alembic revision from Task 01 is the other new file).
2. Implement next-fire computation using `croniter`, computed from `last_fired_at` (or
   `created_at` if a schedule has never fired), not from process start time, so restarts do not
   shift the schedule. A schedule whose most recent theoretical fire time is in the past (missed
   while the process was down) is **not** backfilled — only the next slot at or after `now`
   counts as due (Verified Decision 2).
3. Implement `SchedulerLoop`, mirroring `JobWorkerPool`'s shape and ADR 0023's digest scheduler
   deliberately — `__init__(poll_interval=..., db_path=None)`, `start()`, `stop()`,
   `run_forever()`, a `threading.Event` stop flag, and a daemon thread named
   `agent-platform-scheduler`. Factor the per-tick body into a standalone, testable
   `run_scheduler_pass(conn, now)` function that `run_forever()` calls in a
   `while not stop_event.is_set(): run_scheduler_pass(conn, now()); stop_event.wait(poll_interval)`
   loop — tests call `run_scheduler_pass` directly rather than waiting on a real interval, per
   ADR 0023's precedent for testing the digest pass.
4. Inside `run_scheduler_pass`: call `due_schedules(conn, now)`, and for each due schedule apply
   the overlap policy from the spec's table below, then call
   `enqueue_job(action, argv, tenant_id, timeout_seconds, db_path)`.
5. On successful enqueue, call `mark_schedule_fired(conn, schedule_id, job_id, fired_at)`.
6. **Never execute a job directly.** The only side effect of a tick is a `jobs` row (or, for
   `skip`, no row at all). An audit that ran outside the queue would bypass the concurrency and
   per-tenant caps that exist specifically to stop one tenant starving others.
7. Bind `start()`/`stop()` to the same FastAPI lifespan that owns `JobWorkerPool`
   (`agent_monitoring/api.py::create_app`, near lines 409–414), gated the same way
   (`enable_worker_pool`-style flag) so `TestClient` callers that don't trigger lifespan aren't
   affected. Add the equivalent start path to `agent-cli worker` (`agent_core/cli.py`) for the
   headless `run_forever()` case, matching how that command already starts `JobWorkerPool`.

### Overlap policy semantics (for step 4)

| Policy | When the previous job for this schedule is still `queued`/`running` |
|---|---|
| `skip` (default) | Do not enqueue. Do not advance `last_fired_at` |
| `queue` | Enqueue anyway — per-tenant caps in `claim_next_job` still throttle actual execution |
| `cancel_previous` | Request cancel on `last_job_id`, then enqueue the new one |

---

## Evaluation Criteria

- [ ] A schedule due now produces exactly one `jobs` row per slot — never two
- [ ] `subprocess`/`Popen` appears nowhere in `scheduler.py`; the only write path is `enqueue_job()`
- [ ] `skip`, `queue`, and `cancel_previous` each behave per the table above
- [ ] After the process is down across a slot, the schedule fires at its next future slot only —
      no backfill of the missed slot (Verified Decision 2)
- [ ] Per-tenant caps still apply to scheduled work (verify via `claim_next_job`)
- [ ] Stopping the host process stops the loop within `poll_interval` + 5s
- [ ] `run_scheduler_pass` is callable and testable without waiting on a real clock interval

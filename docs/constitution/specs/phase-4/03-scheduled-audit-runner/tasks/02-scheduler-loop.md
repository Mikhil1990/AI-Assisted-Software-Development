# Task 02: Scheduler Loop

**Spec:** [Scheduled Audit Runner](../spec-plan.md) — Implementation Plan steps 4–7
**Depends on:** Task 01; **Decision 1 (where the scheduler runs) must be answered first**

---

## Steps

1. Create `agent_core/scheduler.py`. This is the **only** new module this spec adds.
2. Implement next-fire computation using `croniter` (pending Decision 5). Compute from
   `last_fired_at`, not from process start, so restarts do not shift the schedule.
3. Implement `SchedulerLoop`, mirroring `JobWorkerPool`'s shape deliberately —
   `__init__(poll_interval=..., db_path=None)`, `start()`, `stop()`, `run_forever()`,
   a `threading.Event` stop flag and a daemon thread named `agent-platform-scheduler`.
4. On each tick: call `due_schedules(conn, now)`, and for each due schedule apply the overlap
   policy from the spec's table, then call
   `enqueue_job(action, argv, tenant_id, timeout_seconds, db_path)`.
5. On successful enqueue call `mark_schedule_fired(conn, schedule_id, job_id, fired_at)`.
6. **Never execute a job directly.** The only side effect of a tick is a `jobs` row. An audit
   that ran outside the queue would bypass the concurrency and per-tenant caps that exist
   specifically to stop one tenant starving others.
7. Bind `start()`/`stop()` to the same FastAPI lifespan that owns `JobWorkerPool`
   (`agent_monitoring/api.py`), and add a `--with-scheduler` path to `agent-cli worker`
   (`agent_core/cli.py`) — exact binding depends on Decision 1.

---

## Evaluation Criteria

- [ ] A schedule due now produces exactly one `jobs` row per slot — never two
- [ ] `subprocess`/`Popen` appears nowhere in `scheduler.py`; the only write path is `enqueue_job()`
- [ ] `skip`, `queue`, and `cancel_previous` each behave per the spec table
- [ ] After the process is down across a slot, behaviour matches Decision 2 as answered
- [ ] Per-tenant caps still apply to scheduled work (verify via `claim_next_job`)
- [ ] Stopping the host process stops the loop within `poll_interval` + 5s

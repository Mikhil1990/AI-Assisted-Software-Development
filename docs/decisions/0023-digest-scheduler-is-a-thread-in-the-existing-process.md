# 0023. The notification digest scheduler is a daemon thread in the existing API process, not a new service

**Status:** Accepted
**Date:** 2026-08-24

## Context

[Phase D spec 08 — Notification & Async Approval](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md),
D4, resolved digest as the default delivery frequency for non-approval event types. `tasks/02`'s
Step 1 (digest scheduler) requires "gathers `notification_deliveries` rows since their last digest
send and emails one summary," wired into "whatever periodic mechanism `agent_core/orchestrator.py`
already runs on," with an explicit instruction: if no periodic mechanism exists, stop and raise it as
a seam (K1) rather than inventing one.

Recon for this session confirmed there is no periodic/time-based trigger anywhere in the codebase.
`agent_core/orchestrator.py`'s only long-running construct, `JobWorkerPool`, is a work-queue poller
(`claim_next_job` against the `jobs` table) — it dispatches on job availability, not on a wall-clock
interval. `agent_monitoring/notifications.py`'s comment ("digest delivery is handled by the
scheduler, not here") describes not-yet-built functionality. `99-execution-enforcement.md`'s
anti-bloat limits rule out a new queue or a new service without approval — this repo's only durable
process today is `agent-cli serve` (`agent_monitoring/api.py`'s FastAPI app).

## Decision

The digest scheduler is a `threading.Thread` daemon, structurally identical to
`agent_core/orchestrator.py::JobWorkerPool` (a `_stop_event: threading.Event` + a loop that sleeps
between passes), started and stopped from the same FastAPI `lifespan` in
`agent_monitoring/api.py::create_app` that already starts/stops `JobWorkerPool` (api.py:409-414).
It runs in the existing `agent-cli serve` process — no new process, no new dependency (no
APScheduler/Celery/cron/Redis), no new table beyond what `tasks/01` already added.

Interval: the loop wakes once per hour (`time.sleep`-based, matching `JobWorkerPool`'s
`poll_interval` pattern but on a coarser cadence appropriate to a digest rather than a job dispatch).
On each wake, for every user with a `frequency="digest"` preference (or the D4 default, for event
types other than `approval`), it gathers `notification_deliveries` rows recorded since that user's
last digest send and emails one summary via the `agent_core/integrations/email.py` client `tasks/01`
built. A `last_digest_sent_at` timestamp per (user, event_type) is the cursor — read via a new
function in `db_sqlite.py`/`db_postgres.py`/`db.py` mirroring `tasks/01`'s pattern, not a new table
(it can live as a nullable column on `notification_preferences`, or be derived as
`max(notification_deliveries.sent_at)` scoped to deliveries already flagged as digested — the
implementing session picks whichever avoids a schema migration if `tasks/01`'s existing columns
already support it; if neither does, a migration is in scope for `tasks/02` since D4 already
committed to digest as the default and this ADR is what authorizes building it).

For **tests**, the scheduler function is invoked directly (not by waiting on a real interval), per
`tasks/02`'s own Evaluation Criteria — the thread wrapper is a thin `while not stop_event.is_set():
run_digest_pass(); stop_event.wait(interval)` around a testable, side-effect-isolated
`run_digest_pass(conn)` function.

## Consequences

- `agent_core/orchestrator.py` gains a second small dispatcher class (or `agent_monitoring/` gains
  its own, following the same shape) — this is an intentional duplication of a ~20-line pattern, not
  a shared base class forced onto two things with different triggering semantics (queue-availability
  vs. wall-clock).
- `agent_monitoring/api.py::create_app`'s lifespan starts/stops one more thread alongside
  `worker_pool`, gated the same way (`enable_worker_pool`-style flag, so tests and `TestClient`
  callers that don't trigger lifespan aren't affected) — matches the existing seam rather than adding
  a parallel one.
- No new runtime dependency, no new deployment artifact, no new env var beyond what `tasks/01`
  already introduced for SMTP config. If a future spec needs sub-hour digest precision or multi-node
  coordination (this thread has no leader-election — fine for the wedge's single-process deployment,
  wrong for a horizontally-scaled one), that is a new decision, not implied by this one.
- Supersedes nothing; resolves the K1 seam `tasks/02` raised rather than leaving the digest scheduler
  unbuilt.

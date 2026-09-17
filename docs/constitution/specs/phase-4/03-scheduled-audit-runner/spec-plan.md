# Spec Plan: Scheduled Audit Runner



**Status:** `built` · 2026-08-25 · all four tasks complete, see [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)

---

## Start here

Adds a durable `schedules` table and a scheduler that periodically evaluates cron expressions and enqueues jobs via the existing `enqueue_job` path. The scheduler runs as a daemon thread inside `agent-cli serve`, sharing the FastAPI lifespan, so no new service or dependency is introduced. This enables recurring audits (Phase 4 cases 6 & 7) without bypassing the job queue’s concurrency and per‑tenant caps. Cron parsing uses the small `croniter` library. Overlap policies (skip, queue, cancel‑previous) are enforced per‑schedule.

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

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| 2 | Catch-up after downtime | **Skip to the next future slot** — `last_fired_at` is an audit field, not a catch-up cursor |  |
| 3 | Cost ceiling for unattended runs | **None in v1** — tracked as a known gap |  |
| 4 | Does this ship with a consumer? | **Ship the scheduler alone.** Both potential consumers ([phase-4/01](../01-architecture-compliance-audit/spec-plan.md), [phase-4/02](../02-infra-health-digest/spec-plan.md)) are themselves `❌ Not built`, still needing their own Mode A sessions |  |
| 5 | Add `croniter`? | **Approved** |  |

## Success Criteria

- [ ] A schedule enqueues a job at the right time, through `enqueue_job()`
- [ ] Overlapping runs follow a stated policy
- [ ] Scheduled runs appear in the existing run history with no special-casing
- [ ] Per-tenant caps still apply to scheduled work

---

## Governing ADRs

- [0019-alembic-is-the-schema-change-mechanism-for-both-backends](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
- [0023-digest-scheduler-is-a-thread-in-the-existing-process](../../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.

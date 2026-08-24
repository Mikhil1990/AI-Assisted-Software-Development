# Task 04: Schedule Visibility and End-to-End Validation

**Spec:** [Scheduled Audit Runner](../spec-plan.md) — Implementation Plan step 9
**Depends on:** Tasks 01–03 — all decisions closed 2026-08-25, see the spec's *Verified Decisions*

---

## ⚠️ Before you start

Per Verified Decision 4, validate against a trivial no-op/CLI action (e.g. an existing lightweight
`agent-cli` command with no side effects), **not** a real audit — [phase-4/01](../../01-architecture-compliance-audit/spec-plan.md)
and [phase-4/02](../../02-infra-health-digest/spec-plan.md) are both still `❌ Not built` and
outside this spec's scope. That is a legitimate end-to-end check of this spec's own
responsibility (schedule → `enqueue_job()` → `JobWorkerPool` → run history), not a shortcut.

---

## Steps

1. Add a schedules view to the SPA (`agent_monitoring/frontend/src/`), following `RunList.tsx`
   for table, fetch, and empty-state conventions.
2. Show per schedule: name, cron, next fire time, `last_fired_at`, last job status, enabled
   toggle, overlap policy.
3. Link `last_job_id` through to the existing run detail view — a scheduled run must be
   inspectable exactly like a manual one.
4. End-to-end validation: register a schedule firing every minute against a trivial no-op action,
   let it fire three times, then confirm each produced a `jobs` row and a `runs` row.
5. Kill the host process across one slot and restart; confirm the schedule resumes at its next
   future slot and does **not** backfill the missed one (Verified Decision 2 — skip to next
   future slot, `last_fired_at` is an audit field only).

---

## Evaluation Criteria

- [ ] Scheduled runs appear in the existing run history with no special-casing
- [ ] Next-fire time shown in the UI matches what the loop actually does
- [ ] Three consecutive firings produce three jobs — no duplicates, no gaps
- [ ] After downtime spanning one slot, the schedule fires at the next future slot only — the
      missed slot is not backfired
- [ ] A disabled schedule does not fire

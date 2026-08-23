# Task 04: Schedule Visibility and End-to-End Validation

**Spec:** [Scheduled Audit Runner](../spec-plan.md) — Implementation Plan step 10
**Depends on:** Tasks 01–03

---

## Steps

1. Add a schedules view to the SPA (`agent_monitoring/frontend/src/`), following `RunList.tsx`
   for table, fetch, and empty-state conventions.
2. Show per schedule: name, cron, next fire time, `last_fired_at`, last job status, enabled
   toggle, overlap policy.
3. Link `last_job_id` through to the existing run detail view — a scheduled run must be
   inspectable exactly like a manual one.
4. End-to-end validation: register a schedule firing every minute against a cheap action,
   let it fire three times, then confirm each produced a `jobs` row and a `runs` row.
5. Kill the host process across one slot and restart; confirm catch-up behaviour matches
   Decision 2 as answered.

---

## Evaluation Criteria

- [ ] Scheduled runs appear in the existing run history with no special-casing
- [ ] Next-fire time shown in the UI matches what the loop actually does
- [ ] Three consecutive firings produce three jobs — no duplicates, no gaps
- [ ] Downtime behaviour matches the recorded decision
- [ ] A disabled schedule does not fire

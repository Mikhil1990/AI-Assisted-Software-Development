# Task 03: REST Routes and CLI

**Spec:** [Scheduled Audit Runner](../spec-plan.md) — Implementation Plan steps 7–8
**Depends on:** Tasks 01–02 — all decisions closed 2026-08-25, see the spec's *Verified Decisions*

---

## Steps

1. Add the six routes from the spec's **API Contract** to `agent_monitoring/api.py`, directly
   after the `/api/jobs` routes (lines 258–323). Copy their error-handling shape: `LookupError`
   → 404, `ValueError` → 400.
2. Validate the cron expression on `POST` and `PATCH`. An invalid expression returns `400` with
   the parse error. **It must never be possible to persist a schedule that can never fire.**
3. `POST /api/schedules/{id}/run-now` calls `enqueue_job()` directly and returns `202
   {job_id}`. It does not bypass the queue and does not touch `last_fired_at`.
4. Add `agent-cli schedules list|show|add|remove|enable|disable` in `agent_core/cli.py`, using
   the `jobs` subparser block (line ~1088) as the structural template.
5. Register the dispatch entries alongside `cmd_enqueue` / `cmd_worker`.

---

## Evaluation Criteria

- [ ] All six routes respond with the documented status codes
- [ ] An invalid cron is rejected at write time, not at tick time
- [ ] `run-now` creates a job without advancing the schedule
- [ ] `agent-cli schedules list` and `GET /api/schedules` return the same rows
- [ ] Routes remain localhost-bound — this task adds no auth and must not imply any

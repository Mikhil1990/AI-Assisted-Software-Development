# Task 01: `schedules` Table (Both Backends)

**Spec:** [Scheduled Audit Runner](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** Decisions 1–2 in the spec's *Decisions Required* section being answered
**Blocks:** Tasks 02–04

---

## Steps

1. Add the `schedules` DDL from the spec's **Data Changes** section to
   `agent_monitoring/db_sqlite.py`, immediately after the `jobs` table (line ~73), inside the
   same init function so it is created by `CREATE TABLE IF NOT EXISTS` on startup.
2. Add the two indexes (`idx_schedules_enabled`, `idx_schedules_tenant`).
3. Mirror both in `agent_monitoring/db_postgres.py` after its `jobs` table (line ~89). Use
   that file's own type conventions (`BOOLEAN` for `enabled`, not `INTEGER`).
4. Implement in **both** files, with identical names and signatures:
   - `create_schedule(conn, name, cron, action, args_json, tenant_id="local", overlap_policy="skip", timeout_seconds=1800) -> str`
   - `get_schedule(conn, schedule_id) -> Optional[dict]`
   - `list_schedules(conn, tenant_id=None, enabled=None) -> List[dict]`
   - `update_schedule(conn, schedule_id, **fields) -> None`
   - `delete_schedule(conn, schedule_id) -> None`
   - `due_schedules(conn, now: str) -> List[dict]`
   - `mark_schedule_fired(conn, schedule_id, job_id, fired_at) -> None`
5. Follow `create_job` / `create_patch_approval` for the id pattern: `str(uuid.uuid4())`,
   `_now()` for timestamps, `conn.commit()` before returning.
6. Confirm the helpers are reachable through the router in `agent_monitoring/db.py`.

---

## Evaluation Criteria

- [ ] Both backends create the table on a fresh database with no manual step
- [ ] Every helper exists in both `db_sqlite.py` and `db_postgres.py` with the same signature
- [ ] `db.create_schedule(...)` resolves through the router under both backend settings
- [ ] No Alembic or migration framework introduced — `CREATE TABLE IF NOT EXISTS` only
- [ ] An existing database gains the table without losing `jobs` / `runs` / `approvals` rows

# Task 01: `schedules` Table (Alembic Revision, Both Backends)

**Spec:** [Scheduled Audit Runner](../spec-plan.md) — Implementation Plan steps 1–2
**Depends on:** nothing — all decisions closed 2026-08-25, see the spec's *Verified Decisions*
**Blocks:** Tasks 02–04

---

## ⚠️ Before you start

The table is created via **one Alembic revision**, not per-backend
`CREATE TABLE IF NOT EXISTS` — the spec's original text predated [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
and has been corrected. `init_db` in `agent_monitoring/db_sqlite.py` and `db_postgres.py` no
longer creates tables; it calls `command.upgrade(cfg, "head")`. Do not add a
`CREATE TABLE IF NOT EXISTS schedules` anywhere — it would silently no-op against a table the
migration already owns.

Model the revision on `agent_monitoring/migrations/versions/0009_notification_preferences.py`
(a comparable additive-new-table revision): module docstring naming this spec, `revision` /
`down_revision` identifiers, `upgrade()` with `op.create_table` + `op.create_index`, a working
`downgrade()`.

---

## Steps

1. Create `agent_monitoring/migrations/versions/0012_schedules.py`, `Revises: 0011_approval_job_id`
   (the latest file in that directory — confirm this is still true before writing the header;
   another spec may have landed a later revision first).
2. In `upgrade()`, use the exact column set from the spec's **Data Changes** section:
   `schedule_id` (Text, PK), `tenant_id` (Text, not null, `server_default="local"`), `name`,
   `cron`, `action`, `args_json` (all Text, not null), `overlap_policy` (Text, not null,
   `server_default="skip"`), `timeout_seconds` (Integer, not null, `server_default="1800"`),
   `enabled` (Boolean, not null, `server_default=sa.true()`), `last_fired_at` (Text, nullable),
   `last_job_id` (Text, `sa.ForeignKey("jobs.job_id")`, nullable), `created_at` (Text, not null).
3. Add `op.create_index("idx_schedules_enabled", "schedules", ["enabled"])` and
   `op.create_index("idx_schedules_tenant", "schedules", ["tenant_id"])`.
4. Write `downgrade()`: `op.drop_table("schedules")` (indexes drop with the table).
5. Add query helpers to **both** `agent_monitoring/db_sqlite.py` and `agent_monitoring/db_postgres.py`,
   identical names and signatures in each:
   - `create_schedule(conn, name, cron, action, args_json, tenant_id="local", overlap_policy="skip", timeout_seconds=1800) -> str`
   - `get_schedule(conn, schedule_id) -> Optional[dict]`
   - `list_schedules(conn, tenant_id=None, enabled=None) -> List[dict]`
   - `update_schedule(conn, schedule_id, **fields) -> None`
   - `delete_schedule(conn, schedule_id) -> None`
   - `due_schedules(conn, now: str) -> List[dict]`
   - `mark_schedule_fired(conn, schedule_id, job_id, fired_at) -> None`
6. Follow `create_job` / `create_patch_approval` for the id pattern: `str(uuid.uuid4())`,
   `_now()` for timestamps, `conn.commit()` before returning. These are DML helpers against a
   table the migration owns — they must not create or alter schema themselves.
7. Export the helpers through `agent_monitoring/db.py`'s router (Implementation Plan step 2).

---

## Evaluation Criteria

- [ ] `alembic upgrade head` creates the `schedules` table (and both indexes) on a fresh database,
      on both SQLite and Postgres, with no manual step
- [ ] `alembic downgrade -1` from head cleanly drops the table
- [ ] Every helper exists in both `db_sqlite.py` and `db_postgres.py` with the same signature
- [ ] `db.create_schedule(...)` resolves through the router under both backend settings
- [ ] No `CREATE TABLE IF NOT EXISTS` for `schedules` anywhere in the codebase
- [ ] An existing (already-migrated) database gains the table via `alembic upgrade head` without
      losing `jobs` / `runs` / `approvals` rows

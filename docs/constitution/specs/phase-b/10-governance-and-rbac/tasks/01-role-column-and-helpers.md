# Task 01: Role column, migration, backfill, and the auth helpers

**Spec:** [Governance, RBAC & Escalation Routing](../spec-plan.md) — Implementation Plan steps 1–4
**Depends on:** nothing. Column + migration + helpers are testable with `pytest` and
`alembic upgrade head` before any route changes.
**Stream:** `stakeholder-sync`
**Decisions:** all closed — VD1 (binary `admin|member` column on `org_members`), VD2 (backfill
earliest member per org), VD4 (`get_org_role` + `_require_org_admin`), VD7 (`platform_roles`
untouched). [ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md).

---

## ⚠️ Before you start — address these first

1. **Record the test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`.
   phase-b/13 closed at **126 passed** (2026-08-29). If yours differs, say so before starting.
2. **Confirm the new tests with the user (K7).** Step 5 adds migration + helper tests. Ask at the
   top of the session.
3. **The migration must backfill (Review Note 1).** `NOT NULL DEFAULT 'member'` alone leaves every
   existing org with zero admins. `upgrade()` runs an `UPDATE` setting `role='admin'` for the
   `MIN(created_at)` row (tie-broken by `user_id`) per `org_id`.
4. **Both backends, one revision.** The Alembic revision runs on SQLite (needs `batch_alter_table`
   for the `CHECK`) and Postgres. `get_org_role` goes in `db_sqlite.py` **and** `db_postgres.py`
   **and** the `db.py` facade export list.
5. **`_require_org_admin` keeps the 404-vs-403 split (Review Note 3).** It calls
   `_require_org_membership` first (that raises `404` for an absent org, `403` for a non-member),
   then checks the role and raises `403` for a member who is not an admin. Do not reimplement the
   membership check.
6. **Do not touch `platform_roles` (VD7).** No reads, no writes, no migration reference.
7. **No route uses the new helper yet.** This task ends with the column, the migration, and the two
   helpers in place and tested. Enforcement is task 02.

---

## Steps

1. **Migration `agent_monitoring/migrations/versions/0014_org_member_roles.py`:**
   - `revision = "0014_org_member_roles"`, `down_revision = "0013_audit_reports"`.
   - `upgrade()`:
     - add column `role TEXT NOT NULL DEFAULT 'member'` to `org_members`;
     - add `CHECK (role IN ('admin', 'member'))` — on SQLite use
       `op.batch_alter_table("org_members")` to recreate with the constraint; on Postgres
       `op.create_check_constraint("ck_org_members_role", "org_members", "role IN ('admin','member')")`.
       Branch on `op.get_bind().dialect.name` if a single code path will not do both.
     - backfill:
       ```sql
       UPDATE org_members SET role = 'admin'
       WHERE (org_id, created_at, user_id) IN (
         SELECT org_id, MIN(created_at), MIN(user_id)
         FROM org_members GROUP BY org_id
       )
       ```
       (or an equivalent window-free form that picks exactly one row per org deterministically).
   - `downgrade()`: drop the constraint (Postgres) then the column.

2. **`add_org_member` gains a role parameter** (`db_sqlite.py`, `db_postgres.py`):
   `def add_org_member(conn, org_id, user_id, role: str = "member")` — include `role` in the
   `INSERT`. Keep `INSERT OR IGNORE` / `ON CONFLICT DO NOTHING` semantics.

3. **Creator becomes admin at creation time:**
   - `agent_monitoring/api.py::api_create_org` — the `db.add_org_member(conn, org_id, identity.user_id)`
     call passes `role="admin"`.
   - `agent_monitoring/api.py::_auth_callback_impl::_personal_org` — the `db.add_org_member` call
     passes `role="admin"` (a personal org's sole member owns it).
   - Any test seed helper that creates an org + first member (`tests/agent_monitoring/conftest.py::seed_identity_member`,
     `test_auth_boundary.py::_mint_pat`) — leave as `member` by default; tests that need an admin
     pass `role="admin"` explicitly so the admin/non-admin split is visible in the test.

4. **`db.get_org_role(conn, org_id, user_id) -> str | None`** in both backend files + the `db.py`
   facade import lists (both the sqlite and postgres blocks):
   ```python
   def get_org_role(conn, org_id, user_id):
       row = conn.execute(
           "SELECT role FROM org_members WHERE org_id = ? AND user_id = ?",
           (org_id, user_id),
       ).fetchone()
       return row["role"] if row else None
   ```
   (Postgres: `%s` placeholders and its row-access convention, matching `is_org_member` there.)

5. **`agent_monitoring/api.py::_require_org_admin(conn, identity, org_id) -> dict`**, next to
   `_require_org_membership`:
   ```python
   def _require_org_admin(conn, identity, org_id):
       org = _require_org_membership(conn, identity, org_id)  # 404 / 403 as today
       if db.get_org_role(conn, org_id, identity.user_id) != "admin":
           raise HTTPException(status_code=403, detail="Admin role required")
       return org
   ```

6. **Tests** (`tests/agent_monitoring/`, K7-confirmed):
   - **Migration** (`test_migrations.py` or a new `test_role_migration.py`): build a DB at
     `0013`, insert an org with two members at distinct `created_at`, `alembic upgrade head`,
     assert the earlier member is `admin` and the later `member`; assert a single-member org's
     member is `admin`.
   - `get_org_role`: `admin` / `member` / `None` (non-member) / `None` (absent org).
   - `_require_org_admin`: with the dependency override, an admin identity passes; a member
     identity raises `403`; an identity for an absent org raises `404` (membership check first).
   - `add_org_member(..., role="admin")` round-trips.

7. **Map.** No surface changes yet (no route touched). `map/04-data-contracts.md`: add `role` to the
   `org_members` row description with the two allowed values and the "earliest member = admin" note.

---

## Evaluation Criteria

- [ ] `uv run python -c "from alembic.config import Config; ..."` / the repo's migration test: a DB
      seeded at `0013` with a two-member org, after `alembic upgrade head`, has exactly one
      `role='admin'` row for that org and it is the earlier `created_at`
- [ ] `alembic downgrade -1 && alembic upgrade head` is clean (no residual constraint/column error)
- [ ] `get_org_role` returns `'admin' | 'member' | None` for the four cases in step 6
- [ ] `_require_org_admin` raises `403` for a member, `404` for an absent org, returns the org dict
      for an admin
- [ ] `grep -rn platform_roles agent_monitoring/` is unchanged from the baseline
- [ ] `grep -rn "get_org_role" agent_monitoring/db.py` shows it exported in both backend blocks
- [ ] `uv run pytest` passes at ≥ baseline + the new tests
- [ ] `map/04-data-contracts.md` documents the `role` column

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md` per spec-plan §2.3.1: steps by
  number, criteria + signal, test count before/after, files touched, where task 02 starts (enforcing
  `_require_org_admin` on the six config-mutation routes).
- Reconcile every doc section the `docs_sync` hook names.

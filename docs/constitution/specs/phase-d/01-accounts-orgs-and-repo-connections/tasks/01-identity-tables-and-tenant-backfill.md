# Task 01: Alembic Adoption, Identity Tables & Tenant Backfill

**Spec:** [Accounts, Organizations & Repo Connections](../spec-plan.md) — Implementation Plan steps 1–4
**Depends on:** Nothing. Every decision this task needs is answered — D4/[ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) (Alembic), D6 (no roles), D7/[ADR 0017](../../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md) (`platform_roles` reserved), D8 (`orgs.id` **is** `tenant_id`), D9/[ADR 0020](../../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) (`api_tokens`), D10 (required positional `org_id`)

## ⚠️ Before you start — address these first

**1. Split this into two sessions. Do not do all six steps in one pass.**

| Session | Steps | Stop when |
|---|---|---|
| **1a — Alembic adoption only** | 1–3 | Alembic owns the *existing* schema, nothing new added, and the 81-test baseline still passes. Commit here. |
| **1b — Identity tables + scoping** | 4–6 | Tables exist and every accessor takes a required `org_id`. |

Steps 1–3 restructure how the schema is created without changing what it contains — a change you
can verify against a known-good baseline. Steps 4–6 change signatures across both backend modules,
the router, and every caller. Doing both in one pass leaves no point where a failure tells you
which half broke.

**2. Record the baseline before touching anything.** `uv run pytest` → **81 passed** as of
2026-08-23. Any failure after your first edit is yours; do not inherit confusion about it.

**3. There are no forks in this task.** Where a step reads like a choice, it isn't — the
alternative was considered and rejected in the ADR the step links to. In particular: do **not**
"just add the backfill as a script" — [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
rejected that explicitly.

**4. Two traps specific to this task**, both of which look like they're done when they aren't:

- **There are two different `list_runs`.** [db_sqlite.py:176](../../../../../../agent_monitoring/db_sqlite.py)
  is the module function taking `conn` that the API uses. `AgentHistoryEngine.list_runs` at
  [history.py:140](../../../../../../agent_monitoring/history.py) is a *method* reading the JSONL
  trail. They are not the same function. Step 6 covers both.
- **`agent_monitoring/db.py:30-61` re-exports every accessor by name**, once per backend. A
  signature change that misses an import list there breaks at import time for one backend only —
  which the tests may not catch if they exercise the other.

**5. Do not add tests unless asked.** Run the existing suite.

---

## Steps

1. **Adopt Alembic first, before writing any new table.**
   - Add `alembic` to the **`monitoring`** extra in `pyproject.toml` (not the base install — the
     local CLI/plugin path must not gain the dependency, [ADR 0016](../../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)).
   - `alembic.ini` at the repo root; revisions in `agent_monitoring/migrations/`.
   - Revisions use backend-neutral Alembic/SQLAlchemy Core ops (`op.create_table`, `op.add_column`).
     A genuine dialect difference branches on `op.get_bind().dialect.name` **inside one revision** —
     never a second revision tree.
2. **Revision `0001_baseline`: today's shipped schema, exactly.** `runs`, `jobs`, `approvals` and
   everything else `init_db` currently creates, with **no Phase D changes in it**. Adoption must
   detect an existing-but-unstamped database and `alembic stamp` it at `0001_baseline` rather than
   trying to create tables that already exist.
3. **Retire `init_db` as a DDL author.** It keeps its name and every call site; its body becomes
   "run Alembic upgrade to head". Delete every `CREATE TABLE IF NOT EXISTS` from
   `agent_monitoring/db_sqlite.py` and `agent_monitoring/db_postgres.py`, and delete — do not
   qualify — the *"No migration framework for v1"* claim in the docstring. Leaving `IF NOT EXISTS`
   in place alongside Alembic is the specific failure [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
   exists to prevent: it silently no-ops against a table a revision already altered, and SQLite and
   Postgres drift with no error anywhere.
4. **Revision `0002`: identity tables.** `users`, `orgs`, `org_members`, `repo_connections`,
   `api_tokens`, and `platform_roles`. Column lists are in the spec's § Data Changes; three of them
   are load-bearing:
   - `org_members` has **no role column** (D6).
   - `platform_roles` is a **separate table from `org_members`**, written and read by nothing in v1.
     It ships anyway — [ADR 0017](../../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md)
     requires the reservation so a future platform boundary is additive, not a retrofit. Add a code
     comment naming ADR 0017 so it is not deleted later as dead schema.
   - `repo_connections` carries `cache_mode` (`customer_vpc` | `our_pods`) + `cache_config`
     holding a **secret-resolver reference**, per [ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md).
     **No `access_token` or any plaintext credential column** — that is the shape ADR 0015 rejected.
5. **Revision `0003`: tenant columns and the backfill**, as a data migration inside the revision
   (not a standalone script — [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)):
   - Add `approvals.tenant_id`.
   - **Drop `jobs.tenant_id`'s `'local'` default in *both* places.** The SQL `NOT NULL DEFAULT 'local'`
     (`db_sqlite.py:75`) — keep `NOT NULL`, remove the default — **and** the Python-level default on
     `create_job(conn, action, args_json, tenant_id: str = "local", ...)` (`db_sqlite.py:314`,
     mirrored in `db_postgres.py`), which must become a required argument. Dropping only the SQL
     default changes nothing: the Python default still supplies `'local'` on every insert. Root R9
     routes hosted runs through this queue, so a defaulted `'local'` files a hosted tenant's job in
     the local org's queue.
   - Create the default org; map every existing `tenant_id` value (today `'local'`) to
     `orgs.id`; populate `approvals.tenant_id` from each approval's parent run. `orgs.id` **is**
     the tenant id (D8) — no mapping table.
   - Every revision has a working `downgrade()`.
6. **Make scope structural (D10).** Every data accessor takes `org_id` as a **required positional
   parameter** — no default, no `Optional`. Be precise about *which* functions; there are two
   distinct read paths and the earlier draft of this task conflated them:
   - **SQL accessors** (module functions taking `conn`, in **both** `db_sqlite.py` and
     `db_postgres.py`): `list_runs` (`db_sqlite.py:176`) loses its optional `tenant_id` in favour of
     a required `org_id`; and `get_run` (`:171`), `get_approval` (`:238`), `list_approvals` (`:228`),
     `get_stats` (`:253`) currently take **no tenant argument at all** — these are the concrete
     places one org reads another's rows today. `list_jobs` (`:339`) and `create_job` (`:314`) have
     an optional/defaulted `tenant_id` that becomes required.
   - **The JSONL path**, separately: `AgentHistoryEngine.list_runs(self, tenant_id=None, limit=50)`
     at `agent_monitoring/history.py:140` is a **method reading the JSONL trail**, not a module
     function taking `conn`. It gets the same required-argument treatment. No API route calls it
     today — fix it anyway, so it is not a scoped-API-with-unscoped-backdoor later.
   - **`agent_monitoring/db.py:30-61`** re-exports each accessor **by name** from whichever backend
     is active. Every signature change must land in both backend modules *and* both import lists
     there, or the router breaks at import time for one backend only.
   - Update every caller: `api.py`, the CLI, the worker, and the tests.
   **`org_id: Optional[str] = None` is the regression to avoid** — it fails open, which is worse
   than no scoping because it looks scoped.

---

## Evaluation Criteria

- [ ] A fresh SQLite install and a fresh Postgres install reach the **same Alembic head** through
      the same revisions; neither backend is ahead of the other
- [ ] An existing SQLite file is stamped at `0001_baseline` and otherwise untouched by adoption
- [ ] No `CREATE TABLE IF NOT EXISTS` remains in either backend module
- [ ] Existing run history is still visible after the backfill — no row orphaned
- [ ] Every `approvals` row has a `tenant_id` after the backfill
- [ ] `jobs.tenant_id` has no default; an enqueue with no org supplied fails rather than filing to `'local'`
- [ ] `platform_roles` exists at head, separate from `org_members`, with its ADR 0017 comment
- [ ] `repo_connections` has no plaintext credential column
- [ ] Removing the `org_id` argument from any accessor call site raises `TypeError`
- [ ] `db.py`'s router imports resolve for **both** backends after the signature changes
- [ ] The 81 currently-passing tests still pass (that is the pre-change baseline, verified 2026-08-23)
- [ ] `agent-cli` still runs locally with no login and without `alembic` in the base install
- [ ] `uv run pytest` passes

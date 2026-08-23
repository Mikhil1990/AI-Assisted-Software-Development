# Phase D — Implementation Log

Dated entries only, appended after each completed step. Never rewrite an earlier entry —
see [CLAUDE.md](../../CLAUDE.md) §2.3.1 and §9. This is the source of truth for what is
actually done, ahead of any spec's Status line.

---

## 2026-08-23 — phase-d/01, task 01, steps 1–3 (Alembic adoption)

**Session scope:** first of task 01's two required sessions ([spec-plan.md § Start
here](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md),
[task 01 § Before you start](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/01-identity-tables-and-tenant-backfill.md)).
Steps 1–3 only (Alembic adoption over the existing schema) — stopped before step 4
(identity tables) as instructed. No decisions reopened; D4/[ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
governed every choice made.

**Test baseline:** `uv run pytest` → **81 passed** (recorded before the first edit,
matches the spec's recorded baseline). **After:** `uv run pytest` → **81 passed**, no new
tests added (K7 — none requested).

**Steps completed:**

- **Step 1 — Alembic adopted.** `alembic>=1.13.0` added to the `monitoring` extra only
  (`pyproject.toml`) — not the base install. `alembic.ini` at repo root; migrations live in
  `agent_monitoring/migrations/` (`env.py`, `script.py.mako`, `versions/`).
- **Step 2 — Revision `0001_baseline`** (`agent_monitoring/migrations/versions/0001_baseline.py`)
  reflects the schema `init_db` shipped before this change exactly: `runs`,
  `context_snapshots`, `approvals`, `jobs`, plus the `idx_jobs_status`/`idx_jobs_tenant`
  indexes. Backend-neutral SQLAlchemy Core ops only (`op.create_table`); no Phase D tables
  in it. Has a working `downgrade()`.
- **Step 3 — `init_db` retired as a DDL author** in both `agent_monitoring/db_sqlite.py`
  and `agent_monitoring/db_postgres.py`. Every `CREATE TABLE IF NOT EXISTS` /
  `CREATE INDEX IF NOT EXISTS` is gone from both modules; the "No migration framework for
  v1" docstring claim is deleted, not qualified. `init_db` now: detects a pre-Alembic
  database (tables exist, no `alembic_version` table) and calls `alembic stamp
  0001_baseline`; otherwise calls `alembic upgrade head`. Keeps its name, signature
  (`conn` only), and call site (`get_connection`) unchanged.

**Regression caught and fixed mid-session (not in the task file, found by inspecting
`agent_core/cli.py`):** the first draft imported `alembic` at module top-level in both
`db_sqlite.py` and `db_postgres.py`. `agent_core/cli.py:28` imports `agent_monitoring.db`
unconditionally, which imports `db_sqlite.py` by default — so a top-level `alembic` import
there would have broken `agent-cli` for anyone without the `monitoring` extra installed,
violating [ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)
and the task's own "Before you start" item 1. Fixed by moving `from alembic import
command` (and `Config`) inside `init_db`/`_alembic_config`, matching the existing
lazy-import pattern already used for `agent_monitoring/api.py`'s FastAPI import in
`cli.py`. Verified in a base-only venv (see below).

**Evaluation criteria verified this session, with signal:**

- Fresh SQLite install reaches Alembic head through the revision — verified: created a
  fresh SQLite file via `db_sqlite.get_connection`, confirmed tables
  `{alembic_version, approvals, context_snapshots, jobs, runs}` exist and
  `alembic_version.version_num == '0001_baseline'`.
- Fresh Postgres install reaches the **same** head — verified against a throwaway
  `postgres:16-alpine` Docker container (`DATABASE_URL` pointed at it): same table set,
  same `version_num == '0001_baseline'`.
- An existing (pre-Alembic) SQLite file is stamped, not recreated, and existing rows
  survive — verified: hand-built a legacy SQLite file with the old `CREATE TABLE` schema
  and one `runs` row, called `get_connection` on it, confirmed the row was unchanged and
  `alembic_version` was stamped at `0001_baseline` (not re-inserted via `upgrade`).
- Same stamp-not-recreate behavior verified against the Postgres container (dropped
  `alembic_version`, kept the tables, confirmed a second `init_db` call stamps rather than
  attempting `CREATE TABLE` against tables that already exist).
- `init_db` idempotency (already-migrated DB) — verified for both backends: a second
  `get_connection`/`init_db` call is a no-op `upgrade head` and does not raise. This is
  also `tests/agent_monitoring/test_db.py::test_init_db_is_idempotent`, which passed.
- No `CREATE TABLE IF NOT EXISTS` remains in either backend module — verified via
  `grep -n "CREATE TABLE IF NOT EXISTS\|No migration framework" agent_monitoring/db_sqlite.py
  agent_monitoring/db_postgres.py` → no matches.
- `agent-cli` still runs with no login and without `alembic` in the base install —
  verified: built a separate venv with only `pip install -e .` (no extras), confirmed
  `import agent_core.cli` succeeds and `agent-cli context --repo-path . --local` runs to
  completion end-to-end against this repo.
- `db.py`'s router imports resolve for both backends — implied by the full test suite
  passing (`db.py` imports `db_sqlite` by default; `AGENT_MONITORING_DB_BACKEND=postgres`
  path exercised manually against the Docker container above, not by the test suite).
- `uv run pytest` passes — 81 passed, confirmed above.

**Not evaluated this session (steps 4–6, next session's scope):** required positional
`org_id` on every accessor, identity tables, `platform_roles`, `repo_connections`,
`api_tokens`, the tenant backfill migration, `approvals.tenant_id`, dropping
`jobs.tenant_id`'s default. None of this session's changes touch those.

**Files touched:** `pyproject.toml` (monitoring extra), `alembic.ini` (new),
`agent_monitoring/migrations/env.py` (new), `agent_monitoring/migrations/script.py.mako`
(new), `agent_monitoring/migrations/versions/0001_baseline.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`.

**Docs reconciled** (per the `docs_sync` hook's section list for the two edited backend
files): `docs/architecture/05-building-block-view.md` § Level 2b (dropped the "no
migration framework" claim), `docs/constitution/product/map/04-data-contracts.md` § 3.
Relational schema (now describes Alembic ownership + the lazy-import constraint), and
`docs/constitution/product/map/02-module-graph.md` § Layers (added `alembic` to the
monitoring extra's edge list and noted the lazy-import reason). Checked
`docs/architecture/03-context-and-scope.md` § Technical context,
`docs/architecture/07-deployment-view.md` § Today, and
`docs/constitution/product/guardrails.md` § Always Do — none of the three asserted
anything the schema change made false, so left unchanged.

**Nothing was decided by the user this session** — every choice was already closed by
D4/[ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md).
Nothing committed or pushed (K8 — not asked).

**Next session starts:** phase-d/01, task 01, **session 1b — steps 4–6** (identity tables,
tenant backfill, required-positional `org_id` scoping). Read task 01's "Before you start"
item 4 (the two-`list_runs` trap and the `db.py:30-61` re-export trap) before the first
edit — neither was relevant to this session's steps but both are live for the next one.

---

## 2026-08-23 — phase-d/01, task 01, steps 4–6 (identity tables, backfill, org_id scoping)

**Session scope:** second of task 01's two required sessions ([spec-plan.md § Start
here](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md),
[task 01 § Before you start](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/01-identity-tables-and-tenant-backfill.md)).
Steps 4–6 — identity tables, the tenant-scoping backfill, and required-positional
`org_id` on every SQL accessor. This closes out task 01; task 02 (auth boundary, OIDC,
tokens, scoped routes) is next. No decisions reopened — D6 (no role column), D7/ADR 0017
(`platform_roles` reserved), D8 (`orgs.id` is the tenant id), D9/ADR 0020 (`api_tokens`
shape), D10 (required positional `org_id`), and ADR 0015 (no plaintext credential column)
governed every choice.

**Test baseline:** `uv run pytest` → **81 passed** (recorded before the first edit,
matches session 1a's post-change count). **After:** `uv run pytest` → **81 passed**, no
new tests added (K7 — none requested; existing tests updated in place for the new
signatures).

**Steps completed:**

- **Step 4 — Revision `0002_identity_tables`.** `users`, `orgs`, `org_members` (composite
  PK `(org_id, user_id)`, no role column per D6), `platform_roles` (composite PK
  `(user_id, role)`, separate table from `org_members`, code comment naming ADR 0017),
  `api_tokens`, `repo_connections` (`cache_mode`/`cache_config` per ADR 0015, no
  `access_token` column). Backend-neutral `op.create_table` only; working `downgrade()`.
- **Step 5 — Revision `0003_tenant_scoping_backfill`.** Creates the default org with
  `id='local'` (matching the only `tenant_id` value that existed pre-Phase-D, so no
  mapping table and no rewrite of existing `runs`/`jobs` rows was needed — D8). Adds
  `approvals.tenant_id`, backfills it from each approval's parent run via a portable
  scalar-subquery `UPDATE` (falls back to `'local'` for any approval with no matching
  run), then sets it `NOT NULL` via `batch_alter_table`. Drops `jobs.tenant_id`'s SQL
  `server_default='local'` via the same mechanism, keeping `NOT NULL`. Working
  `downgrade()` (restores the default, drops the column, deletes the default org).
- **Step 6 — `org_id` made required-positional** on every SQL accessor named in the task:
  `get_run`, `list_runs`, `get_approval`, `list_approvals`, `get_stats`, `list_jobs`,
  `create_job` (in both `db_sqlite.py` and `db_postgres.py`), and the JSONL path's
  `AgentHistoryEngine.list_runs` (`history.py`). Convention adopted: `org_id` is always
  the first parameter after `conn`, no default, `Optional` nowhere on it. `create_approval`
  and `create_patch_approval` were **not** given a new `org_id` parameter — per the
  pre-existing phase-1/08 task note ("set `tenant_id` in `create_approval` and
  `create_patch_approval`") they instead look up the parent run's `tenant_id` themselves
  at insert time (new `_run_tenant_id` helper in both backends), so a caller can't create
  an approval that's unscoped. Every caller updated: `agent_monitoring/api.py` (all
  routes — `tenant_id` stays a query param for now, defaulting to `_UNSCOPED_ORG_ID =
  "local"` when absent; deleting that param for real auth-derived scoping is task 02's
  job, named explicitly in its own "Before you start"), `agent_core/orchestrator.py`
  (`enqueue_job`'s `tenant_id` param renamed to `org_id`, default `"local"` kept — a
  caller-level convenience, not the banned accessor-level default), `agent_core/cli.py`
  (`cmd_enqueue`, `cmd_jobs`; `jobs list`'s `--tenant-id` now defaults to `"local"`
  instead of leaving org unscoped when omitted), and every test that called one of these
  functions positionally or by the old `tenant_id=` keyword.

**Evaluation criteria verified this session, with signal:**

- Fresh SQLite and fresh Postgres installs reach the **same** head
  (`0003_tenant_scoping_backfill`) through the same three revisions — verified against a
  throwaway `postgres:16-alpine` Docker container: identical table sets (11 tables incl.
  `alembic_version`), identical `version_num`, identical `approvals`/`repo_connections`
  column lists between backends.
- No `access_token` (or any plaintext-credential-shaped) column on `repo_connections` —
  verified via `PRAGMA table_info`/`information_schema.columns` on both backends.
- Existing run history survives, and every `approvals` row has a `tenant_id` after the
  backfill — verified against a hand-built legacy (pre-Alembic) SQLite file with one
  `runs` row and one `approvals` row with no `tenant_id` column at all: first
  `get_connection()` call stamps at `0001_baseline` (existing rows untouched, matching
  session 1a's established stamp-only-on-first-call behavior); a second call runs the
  pending upgrade through `0003`, and the approval's `tenant_id` backfilled to `'local'`
  from its parent run, scoped `get_run`/`get_approval` both found the pre-existing rows.
- `jobs.tenant_id` has no default and enqueuing with no org fails rather than filing to
  `'local'` — verified: `PRAGMA table_info`/`information_schema.columns` show
  `notnull=1`/`is_nullable='NO'` with `dflt_value`/`column_default` both `None` on fresh
  installs of both backends; `create_job(conn, action, args_json)` (org_id omitted)
  raises `TypeError: missing 1 required positional argument`, same for `get_run`.
- `platform_roles` exists at head, separate from `org_members`, with its ADR 0017 comment
  — verified via table listing above and by reading the revision file.
- Removing the `org_id` argument from any of the seven accessor call sites raises
  `TypeError` — verified directly for `get_run`/`create_job`; the other five follow the
  same "no default" construction and are exercised without `org_id` nowhere in the
  updated call sites (confirmed by the full-repo `grep` sweep below).
- `db.py`'s router imports resolve for both backends — implied by `uv run pytest` passing
  (SQLite default path) plus the manual Postgres exercise above using the same
  `db_postgres` module `db.py` would import under `AGENT_MONITORING_DB_BACKEND=postgres`;
  `db.py` itself needed no changes (no re-exported name was added or removed, only
  signatures behind existing names).
- `agent-cli` still runs locally with no login and without `alembic`/`supabase` in the
  base install — verified: fresh venv, `pip install -e .` (no extras), confirmed `import
  agent_core.cli` succeeds, `alembic` is absent, and `agent-cli context --repo-path .
  --local` runs to completion end-to-end against this repo.
- Both Alembic revisions' `downgrade()`s work — verified full downgrade-then-upgrade
  round trips on both SQLite (via `batch_alter_table`'s recreate mode) and Postgres.
- `uv run pytest` passes — 81 passed, confirmed above.
- A full-repo `grep` for every call site of the seven accessors plus `enqueue_job`
  confirmed none were missed (two were caught only by this second sweep after the first
  pass: `tests/agent_monitoring/test_instrumentation.py` and `test_history.py`, both
  calling `db.get_run` positionally).

**Files touched:** `agent_monitoring/migrations/versions/0002_identity_tables.py` (new),
`agent_monitoring/migrations/versions/0003_tenant_scoping_backfill.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`,
`agent_monitoring/history.py`, `agent_monitoring/api.py`, `agent_core/orchestrator.py`,
`agent_core/cli.py`, `tests/agent_monitoring/test_db.py`, `tests/agent_monitoring/test_api.py`,
`tests/agent_monitoring/test_history.py`, `tests/agent_monitoring/test_instrumentation.py`,
`tests/agent_core/test_cli_instrumentation.py`.

**Docs reconciled:** `docs/constitution/product/map/04-data-contracts.md` § 3. Relational
schema (documented all six identity tables, the `approvals.tenant_id`/`jobs.tenant_id`
changes, and the required-positional-`org_id` convention) and
`docs/architecture/05-building-block-view.md` § Level 2b (four tables → ten, "identical
signatures" → "mirrored signatures" + the `org_id` requirement). Checked
`docs/architecture/03-context-and-scope.md` §§ Technical scope/context,
`docs/architecture/07-deployment-view.md` § Today, `docs/architecture/08-crosscutting-concepts.md`
§§ Run history / Job orchestration, `docs/architecture/11-risks-and-technical-debt.md` §
Orchestrator, `docs/constitution/product/guardrails.md` § Always Do, and
`docs/constitution/product/map/01-feature-map.md` §§ F4/F8/F10 — none asserted anything
this session's changes made false (none described exact table counts, signatures, or
the tenant-scoping mechanism), so left unchanged.

**Interim state worth flagging for task 02:** `agent_monitoring/api.py` now has a
module-level `_UNSCOPED_ORG_ID = "local"` used as the fallback everywhere a route
doesn't yet have a real identity to scope by — every route added a `tenant_id` query
param (or, for the approve/reject flow, a hardcoded `"local"` inside
`approve_approval`/`reject_approval`/`_approve_patch_approval`) rather than leaving
`org_id` unscoped, since the accessor layer no longer allows that. This is exactly the
caller-supplied-`tenant_id` shape task 02's own "Before you start" block and the spec's
§ Review Notes regression #1 describe as needing deletion in favor of an
auth/credential-derived org — task 02 should delete `_UNSCOPED_ORG_ID` and every
`tenant_id` query param this session added or left in place, not just the ones session
1a touched.

**Nothing was decided by the user this session** — every choice was already closed by
D6/D7/D8/D9/D10 and ADRs 0015/0017/0019/0020. Nothing committed or pushed (K8 — not
asked).

**Task 01 is now complete** (all three sessions across steps 1–6 verified against the
task file's Evaluation Criteria). **Next session starts:** phase-d/01, task 02 (auth
mode, OIDC, tokens, scoped routes) — read its "Before you start" block first, in
particular "delete the caller-supplied `tenant_id` query params first," which now
applies to every route this session touched, not only the ones already scoped before it.

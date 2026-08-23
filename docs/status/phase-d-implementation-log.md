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

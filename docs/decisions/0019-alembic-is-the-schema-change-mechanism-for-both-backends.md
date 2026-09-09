# 0019. Alembic is the schema-change mechanism for both storage backends; `init_db` stops creating tables

**Status:** Accepted — **adopted** (phase-d/01 `tasks/01`, 2026-08-23: Alembic over the existing schema, baseline stamped)
**Date:** 2026-08-23

## Context

Root decision R6 in [phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md)
answered *"does a migration framework arrive now?"* with **yes, e.g. Alembic**, recorded as
[phase-d/01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D4.
That answer named a tool and stopped. It did not say where migrations live, whether the existing
tables are baselined, what happens to `init_db`, or how one migration history serves two backends
under [ADR 0007](0007-storage-backend-router.md).

Those gaps are not cosmetic. `init_db` in both `agent_monitoring/db_sqlite.py` and
`agent_monitoring/db_postgres.py` currently creates every table with `CREATE TABLE IF NOT EXISTS`,
and its docstring states *"No migration framework for v1 — single SQLite file, single tenant; schema
changes are additive columns."* Adopting Alembic while leaving `init_db` creating tables produces two
sources of schema truth: a fresh SQLite install gets whatever `init_db` writes, a migrated Postgres
install gets whatever the revisions write, and the two silently drift. That drift is invisible until
a query works on one backend and fails on the other — exactly the failure [ADR 0007](0007-storage-backend-router.md)'s
"both backends or neither" rule exists to prevent.

Alembic is also not currently a dependency: it appears nowhere in `pyproject.toml`.

## Decision

**Alembic owns the schema. `init_db` stops creating tables and becomes a thin call into Alembic's
upgrade path.** Concretely:

1. **One migration history, both backends.** Migrations live in `agent_monitoring/migrations/` with
   `alembic.ini` at the repo root. Revisions are written in backend-neutral SQLAlchemy Core / Alembic
   operations (`op.create_table`, `op.add_column`), not raw dialect SQL. Where a genuine dialect
   difference is unavoidable, the revision branches on `op.get_bind().dialect.name` inside a single
   revision — never a second revision tree. The SQLite and Postgres deployments run the *same*
   revision ids.
2. **Revision `0001_baseline` reflects today's shipped schema exactly** — `runs`, `jobs`, `approvals`
   and everything else `init_db` creates now, with no Phase D changes in it. Existing deployments
   are stamped at `0001_baseline` (`alembic stamp`) rather than re-running it, so no live database
   is touched by adoption itself.
3. **Phase D's identity tables are revision `0002` onward**, one revision per logical change, each
   with a working `downgrade()`.
4. **`init_db` is retired as a DDL author.** It keeps its name and call sites (nothing outside
   `agent_monitoring` changes) but its body becomes "run Alembic upgrade to head." No
   `CREATE TABLE IF NOT EXISTS` statement survives in `db_sqlite.py` or `db_postgres.py`. The
   docstring's "no migration framework" claim is deleted, not qualified.
5. **A backfill is a migration, not a script.** The Phase D backfill of existing `tenant_id` values to
   a default org runs as a data migration inside its revision, so it happens exactly once per
   database and in the same ordering as the DDL it depends on.
6. `alembic` is added to the `monitoring` extra in `pyproject.toml`, alongside the existing storage
   dependencies — the local CLI/plugin path must not gain a migration dependency
   ([ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md)).

### Rejected alternatives

- **Keep `CREATE TABLE IF NOT EXISTS` and add Alembic only for new tables.** The smallest diff, and
  the one a coding session naturally reaches for. Rejected because it is precisely the two-sources-of-truth
  state described above: `IF NOT EXISTS` silently no-ops against a table a revision already altered,
  so SQLite and Postgres drift with no error anywhere.
- **A one-off backfill script instead of a framework.** This was the alternative R6 explicitly
  rejected. Recorded here only because it is still the cheap branch the task files used to offer.
- **Separate migration trees per backend.** Honest about dialect differences, but doubles the review
  surface for every schema change and makes "both backends or neither" a manual promise instead of a
  structural one.
- **A different tool (`yoyo`, hand-rolled versioned SQL).** Alembic is the default for a
  SQLAlchemy-shaped Python project, is what R6 named, and nothing about this schema argues for
  anything more exotic.

## Consequences

- [phase-d/01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)'s
  Implementation Plan gains an Alembic-adoption step **before** any identity table is written; its
  task 01 is no longer allowed to choose between a framework and a script.
- The storage-router seam ([ADR 0007](0007-storage-backend-router.md)) is unchanged — `db.py` still
  routes queries. This ADR only moves *DDL* out of the backend modules.
- Every later spec that changes the schema (Phase D 02, 03, 09 at minimum) writes a revision instead
  of editing `init_db`. That is the point: the cost is paid once here.
- A developer running `agent-cli serve` against an existing SQLite file must be stamped, not upgraded
  from empty. Adoption has to detect an existing-but-unstamped database and stamp it at
  `0001_baseline`; failing to do so would try to create tables that already exist.
- Does not decide the async/sync engine question, connection pooling, or whether `agent_monitoring`
  adopts the SQLAlchemy ORM — it does not. Revisions use Core operations only.

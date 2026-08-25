# 0025. `init_db` serializes Alembic with an in-process `threading.Lock`, not a boot-time migration step

**Status:** Accepted
**Date:** 2026-08-26

## Context

[phase-d/05](../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md) task 02's
sessions 2a and 2b both deferred their live-browser verification because `agent-cli serve` fails
intermittently on startup: `GET /api/me` 500s after boot. Recon (this session) traced it to
`agent_monitoring/db_sqlite.py::get_connection` calling `init_db(conn)` on **every** connection —
[ADR 0019](0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)'s "thin call into
Alembic's upgrade path" — with no coordination between callers. `agent_monitoring/api.py::create_app`'s
`lifespan` starts three daemon threads before the app begins serving (`JobWorkerPool`,
`DigestScheduler`, [ADR 0023](0023-digest-scheduler-is-a-thread-in-the-existing-process.md)'s
pattern, and `SchedulerLoop`, phase-4/03's shared trigger); each opens its own DB connection on
first use, and the first inbound request thread does too. All four can call `init_db` — and
therefore Alembic's `command.stamp`/`command.upgrade` — concurrently against the same SQLite file.
Observed failures: `duplicate column name: tenant_id` (a migration re-applied because a second
thread's read of `alembic_version` raced the first thread's write) and a `KeyError` inside
Alembic's own `EnvironmentContext.__exit__` (`_remove_proxy` racing a concurrent context).

This is a bug against ADR 0019's intent (one coherent schema state), not a change to what it
decided — ADR 0019 specified *that* `init_db` calls Alembic, not that concurrent callers were
safe. Recorded as its own ADR anyway because `db_sqlite.py`/`db_postgres.py` are a named seam
(guardrail K1) and the fix changes a concurrency guarantee other code is entitled to rely on:
"is `get_connection` safe to call from any thread at any time" is exactly the kind of question a
future session (or spec) will ask and needs a written answer to.

## Decision

**A module-level `threading.Lock` in each backend module serializes `init_db`, guarding only
against concurrent Alembic execution — nothing else about `get_connection`'s shape changes.**

- `db_sqlite.py` and `db_postgres.py` each gain their own `_INIT_DB_LOCK = threading.Lock()`; the
  body of `init_db()` runs inside `with _INIT_DB_LOCK:`. Two separate locks, not one shared lock —
  the two modules are never both active in one process (`db.py`'s router imports exactly one), so
  a single lock would only add cross-module coupling with no safety benefit.
- Every caller keeps calling `get_connection()` → `init_db(conn)` exactly as today; the lock makes
  the first caller through do the real Alembic work while every other concurrent caller blocks,
  then finds the schema already at head and returns from `command.upgrade(cfg, "head")` as a fast
  no-op (Alembic's own idempotency — it diffs current revision against target and no-ops when
  equal; only the *unsynchronized* concurrent DDL was ever unsafe, not repeated calls per se).
- **Scope: intra-process thread safety only.** This does not add cross-process coordination
  (a Postgres advisory lock, a file lock like `RepoLock`) for multiple `agent-cli serve` instances
  or Postgres connection-pool workers hitting the same database concurrently. That matches the
  existing single-process assumption already baked into `JobWorkerPool`/`DigestScheduler`/
  `SchedulerLoop` (ADR 0023 says outright: "this thread has no leader-election — fine for the
  wedge's single-process deployment, wrong for a horizontally-scaled one, that is a new decision").
  A future horizontal-scaling spec inherits that same gap for all three background threads, not
  a new one introduced here.

### Rejected alternatives

- **Run migrations once at boot, before `lifespan` starts any thread, and drop the per-connection
  Alembic check from `init_db` entirely.** Closer to "migrations run exactly once at process
  start" in the literal sense, but it is a bigger change to ADR 0019's stated contract (`init_db`
  stays "a thin call into Alembic's upgrade path" on every connection, by that ADR's own words) and
  touches every call site's assumption that `get_connection()` alone guarantees an up-to-date
  schema — CLI subcommands (`cmd_onboard_repo`, `cmd_audit`, etc.) call `get_connection()` directly
  with no separate boot step to rely on. The lock preserves that guarantee for all 37 callers
  without asking a second entry point to exist.
- **A cross-process lock (`RepoLock`-style `mkdir`, or a Postgres advisory lock) from the start.**
  Solves a problem this deployment doesn't have yet (this is a single-process wedge deployment) at
  the cost of two different lock implementations per backend. Deferred to whatever spec first adds
  horizontal scaling, alongside the same gap already flagged for the other two background threads.

## Consequences

- `agent_monitoring/db_sqlite.py` and `db_postgres.py` each gain one module-level lock and a
  `with` block around `init_db`'s existing body — no signature change, so ADR 0007's "mirrored
  signatures across both backends" is untouched.
- Fixes the boot race blocking phase-d/05's deferred live-browser verification; does not by itself
  guarantee `GET /api/me` succeeds (that also depends on nothing else 500ing during boot), so the
  fix must still be verified by actually starting `agent-cli serve` and hitting the endpoint.
- Leaves cross-process/horizontal-scale migration safety as a known, explicitly-scoped-out gap —
  the same one ADR 0023 already named for the two other background threads. Closing it is a new
  decision when a horizontal-scaling spec needs it, not implied by this one.

## Amendment (2026-08-26) — lock before `sqlite3.connect`, not only around Alembic

The original lock wrapped `init_db`'s Alembic call only. `get_connection` still did
`sqlite3.connect` *then* waited on the lock, so `JobWorkerPool` / `DigestScheduler` /
`SchedulerLoop` each held an idle SQLite handle while the first thread's SQLAlchemy
connection ran non-transactional DDL (`duplicate column name: tenant_id` on revision
`0003`, half-applied schema, `alembic_version` still at `0002`).

`get_connection` now takes `_INIT_DB_LOCK` (an `RLock`, both backends) **before** opening
a connection, then migrates, then returns. `init_db` stays the public entry for tests that
already hold a connection. Signatures unchanged (ADR 0007).

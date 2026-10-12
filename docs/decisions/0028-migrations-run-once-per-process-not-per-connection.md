# 0028. Migrations run once per process per database, not on every `get_connection`

**Status:** Accepted
**Date:** 2026-08-26
**Amended by:** [ADR 0264](0264-a-refresh-that-fails-keeps-the-page-the-person-is-reading.md) — a failed refresh keeps loaded data; four model buttons carry a 45 s per-call limit.

## Context

Two symptoms, one root area.

1. **The hosted dashboard intermittently "sticks"** — `app.vyomgrid.com` shows the SPA's boot
   spinner and never resolves. `App.tsx` renders `<Loading />` until `fetchMe()` settles, and
   `agent_monitoring/frontend/src/api.ts` used bare `fetch`, which has **no default timeout**. Any
   request that is accepted but never answered leaves the whole SPA spinning with no error and no
   retry.
2. **`JobWorkerPool` re-ran Alembic once a second.** `agent_core/orchestrator.py::_dispatch_loop`
   polls the `jobs` table every second (`poll_interval=1.0`) and opens a fresh connection per poll.
   Because [ADR 0019](0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) made
   `init_db` "a thin call into Alembic's upgrade path" on **every** connection, each poll paid a
   full `command.upgrade(cfg, "head")` — measured at ~5.6 ms vs ~0.03 µs for the query it guarded
   (~110× the cost of the work itself), plus two log lines per poll, forever.

These compound. The hosted deployment keeps the SQLite file on App Service's `/home` mount, which
is **Azure Files over SMB** (`docs/architecture/07-deployment-view.md`) — every Alembic check is a
network round trip, not a local read. And `get_connection` takes a process-wide `RLock`
([ADR 0025](0025-init-db-serializes-alembic-with-a-process-lock.md)), so the 1 s worker poll, the
digest scheduler, the scheduler loop and every inbound request serialize behind one another on it.

The stall's actual mechanism is narrower than the lock, though: `api.py`'s SSE route
`GET /api/activity/stream` and the OIDC `GET /auth/callback` are `async def` and called the
**blocking** `db.get_connection(...)` directly, so they ran on the asyncio event loop. The event
loop is what accepts sockets and dispatches to the threadpool — blocking it stalls *everything*,
including static assets and health checks. The stream does this every 2.5 s **per open browser
tab**, and `EventSource` reconnects automatically, so tabs accumulate.

## Decision

**`get_connection` brings a database to head on this process's *first* connection to it, then skips
Alembic for the life of the process; and no blocking DB call runs on the event loop.**

- `db_sqlite.py` gains `_MIGRATED_PATHS`, `db_postgres.py` gains `_MIGRATED_DSNS` — a
  double-checked set guarded by the existing `_INIT_DB_LOCK`. First caller through migrates and
  records the key; the rest connect straight through. Keyed by path/DSN, not a bare bool, so a test
  suite opening several `tmp_path` databases in one interpreter still migrates each.
- **The guarantee ADR 0025 protected is preserved**: `get_connection()` alone still means an
  up-to-date schema at every one of the ~94 call sites, including CLI subcommands with no boot
  step. A fresh process against a database at an older revision still upgrades it — that is what
  makes deploy-time migration work, and it is verified below.
- The blocking work in `api_activity_stream` and `auth_callback` moves to `asyncio.to_thread`.
- SQLite connections set `PRAGMA busy_timeout = 30000`. **Deliberately not WAL**: WAL needs a
  shared-memory `-shm` file that SQLite cannot mmap on an SMB/NFS mount, so enabling it would break
  the hosted deployment rather than help it.
- The SPA's `request()` applies a 20 s `AbortSignal.timeout`, surfacing a hang as an `ApiError` the
  existing `ErrorState` path already renders instead of an endless spinner.

### Relationship to ADR 0025

ADR 0025 rejected *"run migrations once at boot, before `lifespan` starts any thread, and drop the
per-connection Alembic check from `init_db` entirely"* — because it needs a second entry point and
breaks the 37 (now ~94) direct `get_connection()` callers that rely on no boot step existing.

**This is not that alternative.** No boot step is added and no call site loses its guarantee; the
check simply is not *repeated* after it has already succeeded in this process. ADR 0025's lock and
its connect-before-migrate amendment both stay exactly as they are — they still serialize the one
migration that does run. Its explicitly-scoped-out gap (no cross-process coordination) is unchanged
and is still the same single-process assumption `JobWorkerPool` / `DigestScheduler` /
`SchedulerLoop` already make.

### Rejected alternatives

- **Raise `poll_interval` from 1 s.** Treats the symptom on one of four callers, leaves per-request
  and per-SSE-tick cost untouched, and trades away job pickup latency for nothing.
- **Enable WAL for concurrency.** Actively wrong on the Azure Files mount — see above.

## Consequences

- Alembic runs once per process per database instead of per connection: warm `get_connection` drops
  from ~5.6 ms to ~0.05 ms locally (~110×), and far more on the SMB-mounted hosted file. The
  once-a-second Alembic log spam stops.
- The event loop is no longer blocked by SSE ticks or sign-in, so open dashboard tabs no longer
  degrade the whole server.
- A hung backend now shows an error in the SPA rather than an indefinite spinner.
- **A migration applied to the database by something else while a process is running is not picked
  up by that process.** This is intended and matches the deployment model (the container restarts
  on deploy), but it is a real behaviour change from "every connection re-checks".
- No signature changed in either backend, so ADR 0007's mirrored-signature contract is untouched.

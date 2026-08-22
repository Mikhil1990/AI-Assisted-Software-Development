# 0007. Storage is a backend router: SQLite by default, Postgres by config

**Status:** Accepted (retrofitted 2026-08-22; decided 2026-08-16)
**Date:** 2026-08-22

## Context

Phase B v1 was deliberately single-tenant SQLite — a local file, no server, no setup, right for a
solo operator. Then a real external tester appeared who deploys on Google Cloud + Supabase, and a
shared run/approval history stopped being optional. The options were: force the tester onto SQLite
(testing an environment nobody uses), fork the storage layer, or introduce an ORM.

## Decision

`agent_monitoring/db.py` becomes a **router module** that re-exports one of two backends chosen by
`AGENT_MONITORING_DB_BACKEND`. `db_sqlite.py` (the original content, renamed) stays the default;
`db_postgres.py` mirrors every function signature and the full schema
(`runs`, `context_snapshots`, `approvals`, `jobs`). SQLite's `INSERT OR REPLACE` becomes Postgres
`ON CONFLICT … DO UPDATE`. Callers import `db` and never know which is live.

This is the same shape as [0005](0005-llmclient-protocol-as-model-agnostic-seam.md): a seam at the
boundary, config picks the implementation, zero call-site changes.

## Consequences

- Every caller — `history.py`, `instrumentation.py`, `api.py`, `agent_core/cli.py`,
  `orchestrator.py` — was unchanged.
- Postgres is behind a `supabase` extra; importing without it raises a clear "run `uv sync --extra
  supabase`" message rather than an ImportError.
- **The two backends must be kept in lockstep by hand.** There is no migration framework and no
  shared schema definition — a column added to one and forgotten in the other is a runtime failure
  on whichever backend was missed. Schema changes are additive columns, by convention.
- Local single-operator use is unchanged: no server, no setup.
- Verified against a real throwaway Postgres container across the full function set and the FastAPI
  routes, not import-checked.

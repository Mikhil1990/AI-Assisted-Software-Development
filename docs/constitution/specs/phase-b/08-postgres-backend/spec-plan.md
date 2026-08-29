# Spec Plan: Postgres / Supabase Storage Backend

**Status:** `built` · opt-in behind the storage router ([ADR 0007](../../../../decisions/0007-storage-backend-router.md))

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v2 storage item, pulled forward — ✅ built 2026-08-16
**Driver:** The wedge's first external tester deploying on Google Cloud + Supabase
**Depends on:** [01-run-history-store](../01-run-history-store/spec-plan.md)

---

## Problem

v1's storage plan said "SQLite → a durable multi-tenant store once concurrent multi-tenant
load requires it." A concrete tester on Supabase arrived before that load did, which is a
better reason than a projection.

The design question was never Postgres itself — it was whether adding a second backend would
fork the data layer.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Postgres implementation of the storage layer | ✅ Built | `agent_monitoring/db_postgres.py` |
| 2 | Backend router — one import site for every caller | ✅ Built | `agent_monitoring/db.py`; `AGENT_MONITORING_DB_BACKEND=postgres` |
| 3 | Opt-in — SQLite stays the default | ✅ Built | Nothing changes for existing local users |
| 4 | Feature parity across both backends | ✅ Built | Including `get_stats()` and the `jobs` table, mirrored in both |
| 5 | Lazy driver import behind an extra | ✅ Built | psycopg imported lazily — same pattern the secret backends use |
| 6 | Verified against a real Postgres | ✅ Built | Real container, not a mock |
| 7 | Migration path from an existing SQLite file | ❌ Not built | Choose a backend up front; no data migration tool exists |
| 8 | Connection pooling / production tuning | ❌ Not built | |

---

## Functional Behavior

```
caller → agent_monitoring/db.py  (the only import site)
             ├── db_sqlite.py   (default)
             └── db_postgres.py (AGENT_MONITORING_DB_BACKEND=postgres)
```

No caller knows which backend is active. That router is the whole spec — everything else is
SQL dialect.

---

## Contracts

- **The router is a seam** ([ADR 0007](../../../../decisions/0007-storage-backend-router.md)):
  a change to it requires an ADR.
- Any new capability must land in **both** backends or the router is a lie — `jobs` and
  `get_stats()` both honored this when they were added afterwards.

---

## Risks & Open Questions

- Two implementations of every query is a standing drift risk; parity is maintained by
  discipline, not by a shared test suite running against both.
- No migration tool: a user who starts on SQLite and outgrows it has no supported path.
- `CREATE TABLE IF NOT EXISTS` without a migration framework is more precarious on a shared
  Postgres than on a local file.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Storage seam** | [ADR 0007](../../../../decisions/0007-storage-backend-router.md) |
| **Simplicity** | No ORM adopted; two small explicit implementations behind one router |

---

## Success Criteria

- [x] Every operation works identically on both backends
- [x] Default behavior unchanged for SQLite users
- [x] Missing psycopg degrades with a clear message, not an import crash
- [ ] A supported SQLite → Postgres migration

---

## Review Notes

The check that matters on every change here: did the new query land in **both**
`db_sqlite.py` and `db_postgres.py`? A capability that exists in only one backend is the
failure mode this router exists to prevent, and nothing in CI catches it.

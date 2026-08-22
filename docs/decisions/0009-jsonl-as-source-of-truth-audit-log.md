# 0009. The JSONL log is the audit source of truth; the database is an index over it

**Status:** Accepted (retrofitted 2026-08-22; decided 2026-08-10)
**Date:** 2026-08-22

## Context

The system's first quality goal is that a human stays in control, and the evidence for that is the
audit trail. A database is the right shape for querying run history and driving a dashboard, but it
introduces a failure mode the audit trail must not have: if the DB is unreachable, misconfigured, or
mid-migration, a run that genuinely happened could leave no record.

## Decision

`agent_monitoring/history.py`'s `AgentHistoryEngine` **dual-writes**: an append-only JSONL log and
the SQLite/Postgres store. The JSONL write is the one that must succeed. A DB write failure is
logged and swallowed — it never breaks the JSONL write, which remains the source-of-truth fallback.
The database is treated as a queryable index over that log, not as the record itself.

## Consequences

- A run is never lost to a storage-backend failure; the dashboard may be incomplete while the log is
  not.
- The audit trail survives a backend swap ([0007](0007-storage-backend-router.md)) and a corrupted
  or deleted database file.
- **The two can silently diverge.** Nothing reconciles JSONL against the DB, and nothing surfaces
  that a swallowed write occurred — so a dashboard missing a run looks identical to a run that never
  happened.
- No JSONL rotation, compaction, or retention policy exists.
- Approvals are **not** covered by this: they live only in the database. The control-plane record of
  who decided what has no append-only fallback, which matters more than run history does — see
  [../product/approval-model.md](../product/approval-model.md).

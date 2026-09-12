# 0115. `resolve_db_path` mirrors by name across backends; the Postgres side raises

**Status:** Accepted
**Date:** 2026-09-12

## Context

The `code-docs-align` maintenance skill's mechanical mirror check (`.claude/skills/_shared/repo_audit.py
mirror`) flagged `resolve_db_path` as defined only in `agent_monitoring/db_sqlite.py`, never in
`db_postgres.py` — a violation of [ADR 0007](0007-storage-backend-router.md)'s "mirrors every function
signature" rule, and the router (`db.py`) re-exported it only from the SQLite import block.

The gap was not an oversight: `agent_core/cloud_credentials/resolve.py::_grant_store_exists` used the
function's *absence* on the router as its signal that the Postgres backend is active (`getattr(db,
"resolve_db_path", None) is None` ⇒ "hosted, the store exists"). Adding a literal mirror that returns a
real `Path` would have made that check silently wrong — there is no local file for a Postgres
connection to report the existence of, so a naive mirror would have needed to fabricate one.

## Decision

Two changes, together:

1. `db_postgres.py` gains a `resolve_db_path(path: Optional[Path] = None) -> Path` that **raises
   `NotImplementedError`** naming `_dsn()` as the real backend-resolution path, and `db.py`'s Postgres
   import block re-exports it. This satisfies ADR 0007's mirror rule at the name level — the router
   never `AttributeError`s regardless of backend — without inventing Path semantics Postgres doesn't
   have.
2. `_grant_store_exists` in `resolve.py` no longer probes the router for the function's presence. It
   reads `AGENT_MONITORING_DB_BACKEND` directly (the same variable `db.py` itself reads) and only calls
   `resolve_db_path()` on the SQLite path, where it still means "does the file exist."

## Consequences

- `db.resolve_db_path()` is always a defined attribute; calling it on the Postgres backend now fails
  loudly with a message pointing at the right function, instead of an `AttributeError` a mirror-minded
  caller wouldn't expect.
- `_grant_store_exists`'s backend check is explicit rather than inferred from an implementation detail
  of another module — easier to read, and it no longer breaks if a future Postgres helper happens to be
  named `resolve_db_path` for an unrelated reason.
- `.claude/skills/_shared/repo_audit.py mirror` reports zero findings.
- No schema change, no migration. `uv run pytest`: 653 passed, 12 skipped (unchanged from baseline).

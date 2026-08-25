## Summary

Concurrency bug fix: adds a module-level `threading.RLock` (`_INIT_DB_LOCK`) to both `agent_monitoring/db_sqlite.py` and `agent_monitoring/db_postgres.py` to serialize Alembic schema migrations during process startup. The lock is held across `connect()` + `_run_migrations()` in `get_connection()`, preventing the race where `JobWorkerPool`, `DigestScheduler`, `SchedulerLoop`, and request threads concurrently invoked Alembic DDL against the same SQLite/Postgres file — causing `duplicate column name` errors and 500s on `GET /api/me`. The internal helper `_run_migrations()` was extracted; public function signatures (`init_db`, `get_connection`) are unchanged.

## Severity

🟡 Medium — behavioral fix for a boot-time crash race; no API contract, DTO, or function-signature changes. Existing half-migrated SQLite files must be manually deleted before the fix takes effect.

## Downstream API Impact

- **No endpoint signatures or response shapes changed.**
- All `/api/*` endpoints that call `get_connection()` (via `agent_monitoring/api.py`, `instrumentation.py`, `history.py`) now experience serialized first-connection initialization — eliminates intermittent 500s during boot.
- Contention risk: under heavy concurrent startup, threads will block on `_INIT_DB_LOCK` until the first thread completes all Alembic migrations. Subsequent callers fast-path through Alembic's idempotent `upgrade("head")`.
- **Scope limitation (explicit in ADR 0025):** lock is intra-process only; multi-process deployments against the same Postgres/SQLite remain uncoordinated.

## Database / Schema Impact

- **No new migrations or schema changes.**
- `data/agent_monitoring.db` binary was updated (re-migrated cleanly under the new lock).
- **Action required for existing deployments:** any SQLite DB left half-migrated by the prior race (e.g., `duplicate column name: tenant_id` from revision `0003`) must be deleted before the next `agent-cli serve` — SQLite DDL is non-transactional and won't auto-recover.
- Postgres backend receives the same lock pattern but no schema delta.

## Affected Files

| File | Change |
|---|---|
| `agent_monitoring/db_sqlite.py` | Added `_INIT_DB_LOCK` (RLock); extracted `_run_migrations()`; `get_connection()` holds lock across `connect` + migrate |
| `agent_monitoring/db_postgres.py` | Same pattern: `_INIT_DB_LOCK`, `_run_migrations()`, lock in `get_connection()` |
| `data/agent_monitoring.db` | Binary updated (clean re-migration) |
| `docs/decisions/0025-init-db-serializes-alembic-with-a-process-lock.md` | New ADR documenting decision + amendment |
| `docs/constitution/product/map/01-feature-map.md` | Gap row updated to reflect fix |
| `docs/constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md` | Status corrected: boot race fixed, browser verification still pending |
| `docs/status/backend-ui.md` | Two dated entries documenting the fix and the connect-before-lock amendment |
| `docs/status/phase-d-implementation-log.md` | Implementation log entry with verification evidence (5/5 fresh-DB boots clean) |

**Key downstream callers (via dependency edges):**
- `agent_monitoring/api.py` → `db_sqlite.py` (all API routes)
- `agent_monitoring/instrumentation.py` → `db_sqlite.py` (run recording)
- `agent_monitoring/history.py` → `db_sqlite.py` (activity feed)
- `agent_core/orchestrator.py` → `db_sqlite.py` (job pool)
- `agent_core/cli.py` → `db_sqlite.py` (CLI subcommands)
- `tests/agent_monitoring/test_db.py`, `test_api.py`, `test_history.py`, `test_instrumentation.py`

## Recommended Actions

1. **Delete corrupted SQLite files** in any environment that hit the `duplicate column name` race before deploying — the lock prevents future races but cannot repair a half-migrated file.
2. **Verify `uv run pytest`** passes (reported 122/122 green, no new tests added per K7).
3. **Complete phase-d/05 live-browser verification** — the boot fix unblocks server reachability, but SSE row updates, `window.confirm()` on cancel, scroll/filter persistence, and ⌘K jumps still need manual browser testing.
4. **Monitor for lock contention** in environments with many concurrent CLI invocations against the same DB path — the RLock serializes all `get_connection()` calls during the migration window.
5. **Future work (scoped out):** when horizontal scaling is introduced, replace the in-process `RLock` with a cross-process coordination mechanism (Postgres advisory lock / file lock) — ADR 0025 explicitly defers this.

## Deterministic Blast-Radius Score

- **Blast radius:** 89 related file(s) reachable from the diff
- **Severity:** 🔴 High (max whole-map degree among modified files: 18)
- **Keystones touched:** `codeBaseKnowledgeGraph/src/bridge/restServer.ts` (degree 51), `config/config.example.json` (degree 39), `codebase-map.json` (degree 37), `agent_core/cli.py` (degree 34), `codeBaseKnowledgeGraph/src/extension.ts` (degree 29), `tests/agent_monitoring/test_api.py` (degree 27), `agent_core/context/context_bus.py` (degree 20), `agent_core/secrets.py` (degree 20), `codeBaseKnowledgeGraph/src/graph/store.ts` (degree 20), `agent_monitoring/db_sqlite.py` (degree 18)
- **Confidence notes:**
  - no dependency-graph edges found for 'data/agent_monitoring.db' in codebase-map.json — its blast radius may be undercounted.
  - no dependency-graph edges found for 'docs/constitution/product/map/01-feature-map.md' in codebase-map.json — its blast radius may be undercounted.
  - no dependency-graph edges found for 'docs/constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md' in codebase-map.json — its blast radius may be undercounted.
  - no dependency-graph edges found for 'docs/decisions/0025-init-db-serializes-alembic-with-a-process-lock.md' in codebase-map.json — its blast radius may be undercounted.
  - no dependency-graph edges found for 'docs/status/backend-ui.md' in codebase-map.json — its blast radius may be undercounted.
  - no dependency-graph edges found for 'docs/status/phase-d-implementation-log.md' in codebase-map.json — its blast radius may be undercounted.

# Task 04 — The change record written by triggers; the stream reads it

**Spec:** [phase-b/99](../spec-plan.md) · ADR 0266 · VD3, VD9 · session B · **migration `0074`** (the only one this session)

## ⚠️ Before you start

- Session A is verified and logged (tasks 01–03).
- Read ADR 0266 whole, and Review Notes 4, 5 and 8 now.
- `ls agent_monitoring/migrations/versions | tail -3` — `0073_repo_docs_choices.py` is head; this is `0074`.
  If another migration landed since, take the next number and say so in the log.
- Read before editing: `migrations/versions/0014_org_member_roles.py` (the dialect branch);
  `migrations/versions/0073_repo_docs_choices.py` (header shape); the Postgres column names of every table in
  ADR 0266 §3 (`db_postgres.py` CREATE/ALTER, or the Postgres migration path) — the SQLite names are in
  request 12's evidence and may differ in Postgres.
- K1 seam: carried by ADR 0266. Do not touch `agent_core/orchestrator.py`.

## Steps

1. `0074_change_log.py`: create `change_log` (`seq` INTEGER PRIMARY KEY AUTOINCREMENT / `BIGSERIAL`, `org_id`
   TEXT NOT NULL, `kind` TEXT NOT NULL, `key` TEXT NOT NULL DEFAULT '', `changed_at` TEXT NOT NULL) and index
   `idx_change_log_org_seq (org_id, seq)`.
2. In the same migration, for each table in ADR 0266 §3: AFTER INSERT, AFTER UPDATE, AFTER DELETE triggers.
   SQLite: `CREATE TRIGGER … BEGIN INSERT INTO change_log(org_id, kind, key, changed_at) VALUES (…NEW/OLD…, strftime('%Y-%m-%dT%H:%M:%fZ','now')); END;`.
   Postgres: one `plpgsql` function per table (or one with `TG_ARGV`), `FOR EACH ROW`. `packets` fires only when
   `subject_type = 'dossier'` (a `WHEN` clause). `dossier_persona_delegations` reads `org_id` from `dossiers`.
   `downgrade()` drops every trigger, function and the table.
3. Store functions, both backends, same signatures: `list_changes_since(conn, org_id, seq) -> List[dict]`
   (ordered by `seq`, limit 500) and `prune_changes(conn, older_than_iso) -> int`. `db.py` re-exports them.
4. `_ChangeStreamLoop`: replace VD4's interim source with `list_changes_since` from the last seen `seq`
   (start = current max `seq` on loop start); one frame per row, de-duplicated per `(kind, key)` per tick,
   `version` = `seq`, `id:` = `seq`. `reset` when `Last-Event-ID` < the oldest kept `seq`. Once a minute,
   `prune_changes(now − 1 h)` inside `asyncio.to_thread`. Delete the interim hashing code whole.
5. Run the related tests (VD10). Append the implementation-log entry.

## Evaluation Criteria

1. Scratch SQLite: `alembic upgrade head` then `downgrade -1` then `upgrade head` exit 0;
   `sqlite3 <db> "SELECT count(*) FROM sqlite_master WHERE type='trigger'"` equals 3 × (number of tables in ADR 0266 §3).
2. **(A5)** A subprocess write — `uv run agent-cli` or `uv run python -c` in a separate process calling
   `update_repo_connection_onboarding_state` — adds exactly 1 `change_log` row (`kind repo`, its id) and the
   open `curl -N` stream prints one `event: change` with that `seq` ≤ 2 s later.
3. **(A6)** Adding a dossier note (status unchanged) prints one `event: change` with `kind request`, `key <dossier id>`.
4. Deleting a row writes a row from `OLD` (one scratch delete on `dossier_notes`).
5. Pruning: a row back-dated 2 h is gone after one prune cycle; a `Last-Event-ID` below the oldest kept `seq` gets `event: reset`.
6. Lockstep (Review Note 5): `grep -c "def list_changes_since\|def prune_changes" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py`
   prints 2 for each; the migration's Postgres branch names every table the SQLite branch names (a scratch script
   diffing the two lists prints nothing).
7. Review Note 8: `grep -n "list_open_dossiers\|hashlib" agent_monitoring/api/_app.py` shows nothing inside `_ChangeStreamLoop`.
8. Task 03's criteria 3–5 still pass on the new source.
9. **Not verified, say so:** a live Postgres run of the triggers; SMB timing; more than one instance.

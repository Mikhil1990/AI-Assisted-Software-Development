# X1 · tasks/02 — The installation id belongs to the connection

**Session A, part 2 of 2.** This task owns the session's **one migration** (`0051`).

## ⚠️ Before you start

- `tasks/01` must be complete and its criteria met. An id has nowhere useful to go otherwise.
- Read [ADR 0127](../../../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)
  **§2**, and this spec's [§Review Notes](../spec-plan.md#review-notes) 2.
- Read [`agent_core/git_credentials.py`](../../../../../../agent_core/git_credentials.py) —
  `_github_adapter` and `_AdapterContext` — and
  [`agent_monitoring/migrations/versions/0026_org_runtime_config.py`](../../../../../../agent_monitoring/migrations/versions/0026_org_runtime_config.py).
  Understand how the org-level value reaches the adapter today before adding a second source.
- **VD4 is closed.** Per-connection column with an org-level fallback. "Refuse the second install"
  and "last write wins" are both named and rejected in the ADR — neither is available.
- Both store backends change together. `db_sqlite.py` and `db_postgres.py` are mirrored by
  convention and a change to one alone is a known way to pass tests and break production.
- K7: ask before adding tests.

## Steps

1. **Migration `0051`** — `repo_connections.github_installation_id`, nullable integer, no server
   default. Nullable is the whole design: `NULL` means "this connection has no install of its own,
   use the org's", which is the state every existing row is in and must keep working in.

2. **Store layer.** `create_repo_connection` accepts an optional `github_installation_id`; add a
   mirrored setter for the callback to use (`set_repo_installation_id` or the name that matches the
   surrounding convention — read the neighbours first). Both backends, identical semantics.

3. **Resolution order in `_github_adapter`.** Prefer the connection's value; fall back to
   `org_runtime_config.github_installation_id`; `None` when neither is set, which already means
   "fall back to ambient git auth" and must keep meaning that. The fallback is the compatibility
   guarantee for every row that exists today — Review Note 2.

4. **Thread the per-connection value into `_AdapterContext`.** It currently carries
   `runtime_config`, `tenant_env` and `repo_full_name`. The connection's id has to reach it without
   the adapter reaching back into the database itself — resolution stays a pure function of its
   context, as it is now.

5. **Expose it read-only on the repo read path** so `tasks/03` can render whether a connection has
   its own install. Read-only here: the only writer is the callback, which `tasks/03` builds.

## Evaluation Criteria

- [ ] `uv run alembic upgrade head` succeeds from the current head, and `alembic downgrade -1`
      then `upgrade head` round-trips. Paste both exit codes.
- [ ] The column exists and is nullable in both backends. Signal: `PRAGMA table_info(repo_connections)`
      for SQLite and the equivalent `information_schema.columns` query for Postgres, real output.
- [ ] **The fallback path is exercised, not just written** (Review Note 2). A connection with
      `github_installation_id IS NULL` and an org-level id set resolves to the org-level id.
      If no existing test covers this, **say so in the log and state how you verified it instead**
      — do not add a test unasked (K7).
- [ ] A connection with its own id resolves to *that* id even when the org-level value differs.
      Same standard of signal.
- [ ] Both store backends have the setter, with matching signatures. Signal: `grep -n` for the new
      function in `db_sqlite.py` and `db_postgres.py`, both hits shown.
- [ ] `uv run pytest` — report before and after counts. No new failures.
- [ ] `map/04-data-contracts.md`'s `repo_connections` row reflects the new column, and
      `map/02-module-graph.md` still describes `git_credentials`' dependencies correctly.

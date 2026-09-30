# Task 01 — the two tables, the delete cascade, and the storable-text guard

**Spec:** [phase-b/84](../spec-plan.md) · ADR 0232 §1–§3 · VD3, VD4, VD5 · session A · **migration `0068_repo_docs`**

## ⚠️ Before you start

- This is session A's one migration. `tasks/02` adds none.
- The profile does **not** move (VD17). `repo_connections` is not altered.
- The one new test, `tests/test_repo_docs_storable.py`, is owner-approved (statement #27). **No other
  test** is added (K7).
- No commit or push (K8). No model call anywhere in this task.
- Confirm `0067_dossier_notes` is still the head migration (`ls agent_monitoring/migrations/versions/`).
  If a later one exists, stop and renumber this migration in the spec before writing it.

## Steps

1. **Migration.** `agent_monitoring/migrations/versions/0068_repo_docs.py`, `revision = "0068_repo_docs"`,
   `down_revision = "0067_dossier_notes"`. Create `repo_docs_pages` and `repo_docs_links` with exactly
   VD3's columns, the unique key `(repo_connection_id, page_key)` on pages, and the indexes
   `(tenant_id, repo_connection_id)` on pages and `(repo_connection_id, target_path)` on links.
   `downgrade()` drops both indexes and both tables.
2. **Store functions, all three files together (A7).** In `db_sqlite.py` and `db_postgres.py`, and
   re-exported by `db.py`:
   - `replace_repo_docs_pages(conn, org_id, repo_connection_id, pages, links, *, only_page_keys=None)` —
     one transaction. For each page: insert, or update when `content_hash` differs (`version + 1`,
     `prior_summary = old summary`), or no-op when equal. With `only_page_keys=None`, pages not in
     `pages` are deleted; with a list, only those keys are touched. Links of every touched page are
     replaced wholesale. Any exception rolls back everything.
   - `list_repo_docs_pages(conn, org_id, repo_connection_id)` (no `body_md`),
     `get_repo_docs_page(conn, org_id, repo_connection_id, page_key)` (with `body_md` and its links).
   - `list_repo_docs_links(conn, org_id, repo_connection_id)`,
     `set_repo_docs_link_statuses(conn, org_id, repo_connection_id, updates)` (updates = list of
     `(link_id, status)`; recomputes each affected page's `status`: `stale` if any link is `stale`, else
     `current`), `set_repo_docs_step_error(conn, org_id, repo_connection_id, page_key, error)`.
   Every statement filters on `tenant_id = org_id`.
3. **Delete cascade (VD5).** In both backends' `delete_repo_connection` (`db_sqlite.py:1668`,
   `db_postgres.py:1631`), delete `repo_docs_links` then `repo_docs_pages` for the connection and
   tenant, in the same transaction and next to the `doc_mirror_files` delete, with a comment citing
   ADR 0232 §3.
4. **The guard (VD4).** Create `agent_core/repo_docs.py` with `UnstorableText(ValueError)`,
   `assert_storable(text: str, read_files: dict[str, str]) -> None` implementing VD4's three refusals
   exactly, and `is_readable_path(path: str) -> bool` implementing VD4's never-open list plus VD9's
   suffix and build-file allowlist. Module docstring cites ADR 0232 §2 and ADR 0233.
5. **The test.** `tests/test_repo_docs_storable.py`: four tests — a fenced block raises; a 60+
   character line copied from a read file raises; `API_KEY=abc123` raises; a clean folder-page body
   with a file path, a class name and an env var **name** passes.

## Evaluation Criteria

1. `ls agent_monitoring/migrations/versions | grep -c 0068_repo_docs` prints `1`; `db_sqlite.init_db` on a fresh SQLite file (it runs alembic `upgrade head`) creates both tables — `sqlite3 <db> ".schema repo_docs_pages"` and `".schema repo_docs_links"` each print a `CREATE TABLE`. The Postgres path is `db_postgres.init_db` (same `upgrade head`); if no Postgres is available, say so in the log rather than marking it verified.
2. `grep -c "def replace_repo_docs_pages\|def list_repo_docs_pages\|def get_repo_docs_page(\|def list_repo_docs_links\|def set_repo_docs_link_statuses\|def set_repo_docs_step_error" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py` prints `6` for each file, and each name is re-exported by `agent_monitoring/db.py`.
3. `grep -n "repo_docs_links\|repo_docs_pages" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py` shows both `DELETE`s inside each file's `delete_repo_connection`.
4. A scratch script against a temp SQLite DB (not committed): insert a connection, write 2 pages + 3 links, call `delete_repo_connection`, and both tables return 0 rows for that connection. Paste the output into the log.
5. A scratch script: `replace_repo_docs_pages` with an identical body twice leaves `version = 1`; a changed body gives `version = 2` and `prior_summary` = the first summary; a body that raises mid-write (inject a bad row) leaves the table exactly as before.
6. `uv run pytest tests/test_repo_docs_storable.py -q` prints `4 passed`.
7. `grep -rn "repo_docs" agent_core agent_monitoring --include=*.py | grep -v "repo_docs.py\|db_sqlite\|db_postgres\|db.py\|0068_repo_docs"` prints nothing (nothing else wired yet).

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (stream `agent-context`) per
CLAUDE.md §2.3.1. `map/04-data-contracts.md` gains the two tables in `tasks/06`, not here. Start
`tasks/02` in the same session only after all seven criteria are verified.

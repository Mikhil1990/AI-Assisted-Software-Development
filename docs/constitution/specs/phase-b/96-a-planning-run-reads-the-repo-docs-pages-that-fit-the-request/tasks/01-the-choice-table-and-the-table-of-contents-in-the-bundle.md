# Task 01 — The choice table and the table of contents in the bundle

**Spec:** [phase-b/96](../spec-plan.md) · VD1, VD2, VD9, VD13, VD15 · session A · migration `0073`

## ⚠️ Before you start

- Read the spec's VD1, VD2, VD9, VD13, VD15, *What stays unchanged* and Review Notes 9–10.
- Read [ADR 0261](../../../../../decisions/0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md) §2 and §5.
- Read `agent_monitoring/runtime_context.py` in full, and the `repo_docs_*` store functions in `db_sqlite.py`
  (3893–4080) and `db_postgres.py` (2812–2990), before editing.
- The fixture is a read-only prod snapshot: `uv run python scripts/proddb.py --keep-db ~/.cache/vyomgrid-spec96/snap.db`
  (operator-only, ADR 0255; your own `az login`; never write to the remote DB). Copy it to
  `~/.cache/vyomgrid-spec96/s96.db` and point `AGENT_MONITORING_DB_PATH` at the copy. It holds two repos of org `21fb7204…`:
  personalAgent (`e5f6cc06-24e2-4c6e-8d6b-10de05d89f8d`, 31 pages) and agentWhatsAppInterface (`8e67a085-…`, 10
  pages), and request `baa206d2-0b63-444d-9377-6ef5ac828a43`. If the snapshot's counts differ, record the new counts
  in the log and use them in every criterion below.
- Graph first; no CLI re-index (N2). No new test (K7). No commit (K8). No code in `agent_core/` this session.

## Steps

1. **Baseline, before any edit.** On the scratch copy (still at `0072`), write to `~/.cache/vyomgrid-spec96/`:
   `base_bundle_version.txt` = `build_runtime_context(conn, <org>, <personalAgent>, dossier_id=<baa206d2>)["context_version"]`,
   and `base_plan_context.json` = `json.dumps(native._run_inputs_output(<that bundle>), sort_keys=True)`. This is a
   data capture, not a test run.
2. `agent_monitoring/migrations/versions/0073_repo_docs_choices.py`: `down_revision = "0072_section_code_checked_at"`;
   create `repo_docs_choices` with VD9's columns (`chosen_json`, `skipped_json` as `Text`, not null, default `'[]'`),
   unique `(tenant_id, dossier_id, repo_connection_id)` named `uq_repo_docs_choices_key`, index on
   `(tenant_id, dossier_id)`. `downgrade` drops both.
3. Store functions, in `db_sqlite.py` **and** `db_postgres.py`, re-exported in **both** branches of `db.py` (A7):
   `get_repo_docs_choice(conn, org_id, dossier_id, repo_connection_id) -> Optional[dict]` (JSON columns decoded to
   `chosen`, `skipped`) and `save_repo_docs_choice(conn, org_id, dossier_id, repo_connection_id, chosen, skipped) -> dict`
   — one `INSERT … ON CONFLICT (tenant_id, dossier_id, repo_connection_id) DO UPDATE` statement that keeps
   `created_at` and sets `updated_at`. Every query filters `tenant_id`.
4. Add `DELETE FROM repo_docs_choices WHERE repo_connection_id = ? AND tenant_id = ?` to the disconnect cascade
   beside the `repo_docs_pages` delete (`db_sqlite.py:1776-1780`, `db_postgres.py:1723-1727`).
5. `runtime_context.build_runtime_context`: add `result["repo_docs_toc"]` exactly as VD15. Repo name from
   `agent_core.git_credentials.repo_full_name_from_url(remote_url)`; connections with no pages are left out; own repo
   first, then by repo name; pages by `page_key`; `links_to` from `list_repo_docs_links` rows whose `target_path`
   starts with `repo-docs:` and whose target page exists, qualified per VD1, de-duplicated, sorted. Do **not** add
   anything to `version_items`. Do not change any existing key.
6. Reconcile the `docs_sync` sections; map/04 (new `repo_docs_choices` table row), map/05 `:188` (`GET
   /api/runtime/context` gains `repo_docs_toc`).
7. Append the implementation-log entry.

## Evaluation Criteria

1. **Migration round trip.** On the scratch copy: opening a connection brings it to `0073`; `PRAGMA
   table_info(repo_docs_choices)` lists exactly the 8 VD9 columns; `alembic.command.downgrade(db_sqlite._alembic_config("sqlite:///~/.cache/vyomgrid-spec96/s96.db"), "-1")`
   removes the table; upgrade again restores it. Paste the three outputs.
2. **Upsert is one row.** `save_repo_docs_choice` twice for the same `(org, baa206d2, personalAgent)` with
   different `chosen` → `SELECT count(*)` is 1, `chosen` is the second value, `created_at` unchanged, `updated_at`
   moved.
3. **Org scope.** `get_repo_docs_choice` with another org id returns `None`. `db.delete_repo_connection` for personalAgent on a second
   scratch copy leaves 0 `repo_docs_choices` rows for it.
4. **Bundle.** For the baseline call of step 1: `len(bundle["repo_docs_toc"]) == 2`; the first entry is
   personalAgent with 31 pages, the second agentWhatsAppInterface with 10; no personalAgent page has a `body_md` key,
   every agentWhatsAppInterface page has a non-empty `body_md`; personalAgent's `contracts` page has
   `"Mikhil1990/agentWhatsAppInterface:contracts"` in `links_to`; `decisions/request-8940eade` has 17 entries in
   `links_to` (25 stored page links, 8 to pages that no longer exist); personalAgent's `realizations` include
   `android` and `backend`. `bundle["context_version"]` equals `base_bundle_version.txt`.
5. **Claude Code byte-identical.** `json.dumps(native._run_inputs_output(<new bundle>), sort_keys=True)` equals
   `base_plan_context.json` byte for byte (`cmp` exits 0).
6. `uv run python -m py_compile agent_monitoring/runtime_context.py agent_monitoring/db.py agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py agent_monitoring/migrations/versions/0073_repo_docs_choices.py` exits 0.
7. **Parity by reading.** `grep -c "def get_repo_docs_choice\|def save_repo_docs_choice"` is 2 in each of
   `db_sqlite.py` and `db_postgres.py`, and both names appear twice in `db.py`.
8. Related existing tests, end of session: `grep -rl "runtime_context\|repo_docs_pages\|disconnect" tests`, then
   `uv run pytest <those files> -q`. All pass; record the line.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md` (stream `agent-context`): Steps done by number,
  each criterion with its signal, Postgres not run live.
- map/04 and map/05 rows updated.

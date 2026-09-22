# Task 02 — Disconnect eviction and the docs reconcile

**Spec:** [phase-b/64](../spec-plan.md) · **ADRs:** [0193](../../../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md) §3 (delete-on-disconnect), [0075](../../../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md) (the delete-on-disconnect precedent), [0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) (as amended)
**Session:** B. **Depends on:** `tasks/01` verified in full. **Migration:** none (VD7). **New tests:** none unless asked (K7).

---

## ⚠️ Before you start

- Confirm from the session record that `tasks/01`'s ten Evaluation Criteria are verified with real
  printed output — especially the fallback (criterion 5) and no-credential-at-rest (criterion 6).
  If not, stop and say so; do not build docs on an unverified base.
- Read `db.delete_repo_connection` (`agent_monitoring/db_sqlite.py:1649`) — the disconnect path that
  already deletes `doc_mirror_files` rows (ADR 0075's precedent) and the pattern this task follows.
- Read `docs/architecture/06-runtime-view.md` Scenarios B and H, `docs/architecture/07-deployment-view.md`'s
  Persistence block and ADR 0149 blockquote, `map/03`'s job rows, `map/05`'s four CLI rows — the
  reconcile set. **No `map/` edit happened in Mode A** (this spec's Mode A wrote no map rows);
  Mode B reconciles them here, with the code landed.
- The fallback rule still binds: nothing in this task may make any path assume the cache exists.

## Steps

1. **Disconnect eviction:** when a repo connection is deleted, its cache entry
   `/home/data/clone-cache/<org_id>/<connection_id>/` is deleted with it — added to the existing
   `delete_repo_connection` disconnect flow (the same place the `doc_mirror_files` rows go), not a
   second deletion path. A missing entry deletes nothing and is not an error. The deletion runs in
   the request/job flow that already runs at disconnect — not a sweeper (ADR 0193 §3).
2. **architecture/06** Scenarios B and H: the per-run-clone steps gain one sentence naming the
   cache (objects rest ≤24 h per ADR 0193; the job's checkout is still a throwaway deleted on
   exit) — the scenario shape does not change.
3. **architecture/07**: the Persistence block gains the cache location (`/home/data/clone-cache/`),
   its TTL/budget, and the named SMB risk; the ADR 0149 blockquote's clone-lifetime line points at
   ADR 0193. The deployment implication is stated: no new storage resource, the B1's existing 10 GB
   quota (VD5).
4. **map/03**: the job-flow rows that run through `per_run_checkout` gain the cache step (hit/miss/
   refresh/fallback) with the flow pointer to ADR 0193. **map/05**: `plan`, `level-2`, `audit`,
   `open-dossier`'s rows gain one cache clause each — their argv and routes are unchanged.
5. **Reconcile honestly what Mode A closed:** `docs/constitution/product/guardrails.md` and
   `product-rules.md` §6 are **not** edited (the at-rest rule lives in ADRs, not in the guardrail
   table; N13 — ADR 0015 is amended by ADR 0193, not rewritten). If the `docs_sync` hook names any
   other section, reconcile it too.

## Evaluation Criteria

1. **Disconnect deletes the entry:** create an entry (a warm checkout), delete the connection
   through the real `delete_repo_connection` path, and the cache directory for
   `(org_id, connection_id)` is gone (print `exists? False`); a disconnect with no cache entry
   succeeds without error (print the exit path).
2. **Fallback still intact after the reconcile:** with the cache directory removed entirely (as if
   never built), a job checkout still succeeds via a fresh clone and leaves nothing behind
   (print the tree listing and the `/tmp` before/after count).
3. **No migration:** `ls migrations/versions/` shows no file added by either task of this spec
   (print the tail); `grep -rn "clone_cache" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py`
   is empty (print it) — the DB knows nothing of the cache, VD7.
4. **Docs verified:** the four reconciled sections exist and name ADR 0193 (grep each file for the
   ADR link, print the matching lines); no `map/` row's route/argv claims changed — only the cache
   clause (print the `git diff --stat` for `map/`).
5. **Suite:** `uv sync --extra dev --extra monitoring && uv run pytest` — count recorded before and
   after; no new tests (K7); any updated test named with the reason.

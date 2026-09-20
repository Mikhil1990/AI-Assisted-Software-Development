# tasks/01 — backend: the intake route, PR→connection resolution, the open-dossier job rewrite

**Stream `agent-context`. No migration.** Touches `agent_monitoring/api/_app.py`
(`api_open_dossier`), `agent_core/cli/dossier.py` (`cmd_open_dossier`,
`_compute_and_store_required_personas`), and `agent_core/agents/product_import.py` (exporting the
existing loader's output for this caller — no new loader). No SPA change (tasks/02).

## ⚠️ Before you start

- Read [ADR 0176](../../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
  in full, plus the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** the
  intake route is `POST /api/orgs/{org_id}/dossiers`, old route deleted with no alias (VD1); the
  default job path clones nothing (VD3); PR evidence attaches to the PR's own connection (VD4/VD5);
  persona inputs are product-scoped (VD6); **no migration** (VD7); the no-PR blast-radius loss is
  accepted and nothing may fake a score (VD8).
- Read `agent_core/cli/dossier.py::cmd_open_dossier` and `_compute_and_store_required_personas` in
  full before editing — you are removing the clone-and-derive front and keeping the run-record,
  session-link, section-state and persona-store plumbing.
- Read `agent_core/agents/product_import.py::_load_product_inputs` (`:680`) and
  `derive_product_sections_from_inputs` (`:946`) — the loader you must reuse (N10); its output
  shape, its stable sort and the ADR 0158 budget are already decided.
- Read `agent_monitoring/level_1.py::compute_level_1_dispatch` (`:97–157`) to confirm you are
  changing nothing in it: the dispatch already decides repos from the roster; this spec adds no
  input to it.
- Read `agent_monitoring/api/_app.py:4286–4353` (the current route) and
  `agent_core/integrations/github_pr.py::parse_pr_url` (`:31`) before writing the resolution.
- Count the existing tests that touch the changed surfaces first:
  `grep -rn "repos/.*dossiers\|open-dossier\|cmd_open_dossier" tests/ | wc -l` — record the number
  in the session notes; those tests are **moved** to the new surface, not deleted wholesale and not
  grown (K7).
- Confirm `git status` is clean or record the diff baseline; run
  `uv sync --extra dev --extra monitoring && uv run pytest` and report the count (expected
  baseline: **691 passed**). If yours differs, say so before starting rather than absorbing it.

## Steps

1. **The route.** Rename the intake to `POST /api/orgs/{org_id}/dossiers`; delete the old
   repo-scoped route entirely (Review Note 1). Keep: `_require_org_membership`, the `work_kind`
   422, `_resolve_org_product_id`, `db.create_dossier`, `db.open_session` (its `repo` argument
   becomes the product's name — `db.get_or_create_org_product_profile`'s name; VD7), and the
   `db.create_job(action="open-dossier")` enqueue. Drop the `get_repo_connection` lookup.
2. **PR→connection resolution, route-side.** When `body.pr_url` is present: parse it with
   `parse_pr_url` (a parse failure is left to the job, as today); match `{owner}/{repo}` against
   every `db.list_repo_connections(conn, org_id)` row's `remote_url` (exact substring on the
   `owner/repo` tail of the stored url — ADR 0143's identity, never a connection id from the
   client). No match ⇒ `404` with the unmatched `owner/repo` named in the detail (VD4, Review
   Note 5). On a match, pass the resolved connection id to the job argv.
3. **The argv.** `["--org-id", …, "--dossier-id", …]` + `["--pr-url", …]` and
   `["--pr-connection-id", …]` when a PR was resolved. `--repo-url`, `--scan-root` and the
   anchor `--connection-id` are gone from this enqueue (VD3).
4. **The job's default path (no `pr_url`).** Rewrite `cmd_open_dossier`: no `per_run_checkout`, no
   `_generate_map`, no `ProductUnderstandingAgent().execute()`, no config credential check. Set
   §01/§03/§12 `pending_review` and §10/§11 `waiting_for_pr`, run VD6's persona computation, write
   the run record (`repo` label = the product name) and link it to the bound session. The report
   text states the product-scoped read honestly (Review Note 2: verify zero clone calls by grep).
5. **The job's PR path.** Re-verify the `--pr-connection-id` resolution worker-side (the same
   remote-url match; a mismatch is a failed run with the reason, never a fallback to another
   connection). Clone it through the unchanged `per_run_checkout`, `fetch_pr_diff` from that
   clone, run Incident Learning + Change Impact against it, compute the blast-radius score from
   that clone's map and rescore exactly as today (VD5). Delete the bare `--repo-url` clone branch
   and `_generate_map`-for-its-own-sake; `--repo-url`/`--scan-root`/`--connection-id` leave the
   argparse parser too.
6. **The persona computation.** `_compute_and_store_required_personas` stops taking
   `clone_dir`/`connection_id`; it reads `_load_product_inputs`' output (corpus under budget,
   labelled per repository) plus every connected repo's stored profile
   (`db.get_repo_connection_repo_profile` per row), keeps `work_kind`/`request_text`, and keeps
   the fail-open contract (VD6, Review Note 4). The LLM config resolves from the worker's own
   environment — `load_config()` with no repo path, the DB-direct shape
   `derive_product_sections_from_inputs` already runs in.
7. **Move the affected existing tests to the new surface** — same assertions, new route/argv; no
   new test file, no grown assertions (K7, Review Note 10). Zero store-function changes expected
   (Review Note 9): if you find yourself editing `db_sqlite.py`, stop and re-read VD7.

## Evaluation Criteria

- `grep -c "repos/{repo_id}/dossiers" agent_monitoring/api/_app.py` → **0**; the new route
  `@app.post("/api/orgs/{org_id}/dossiers", status_code=201)` appears exactly **once**.
- `grep -n "per_run_checkout" agent_core/cli/dossier.py` → **exactly one hit**, inside a branch
  guarded on `pr_url` being present; the default path contains no clone call.
- `grep -n '"--repo-url"\|"--scan-root"' agent_core/cli/dossier.py` → **0 hits**.
- `grep -n "get_doc_mirror_files(conn, org_id, connection_id)" agent_core/cli/dossier.py` →
  **0 hits**; the persona computation's corpus comes from the `_load_product_inputs` call.
- `grep -rn "repos/{repo_id}/dossiers" agent_monitoring/api/` → **0 hits** (no alias anywhere in
  the API package).
- `uv sync --extra dev --extra monitoring && uv run pytest` → **all tests pass**; the count equals
  the recorded baseline (moved tests keep the count level; any drift is reported, never absorbed).
- The unresolvable-PR path is demonstrated in the session notes with the real `404` detail string
  naming the `owner/repo` (VD4) — via the moved test or a manual call against a local
  `agent-cli serve`, with the actual output pasted.

## Close the loop

- Append one dated entry to **`docs/status/phase-b-implementation-log.md`** (this is a spec-lane
  Mode B session — the phase log, never the stream ledger; ADR 0066 / §10) naming the stream, what
  changed, the before/after pytest counts, and what the next task must pick up.
- Do **not** write `direction-wedge.md` — the direction line was written at decision time; a build
  event adds none.
- The map/workflow reconcile happens in tasks/02, after both surfaces (API + SPA) exist.

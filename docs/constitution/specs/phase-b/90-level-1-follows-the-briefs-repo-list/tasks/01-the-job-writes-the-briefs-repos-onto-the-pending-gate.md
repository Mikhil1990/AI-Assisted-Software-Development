# Task 01 — The job writes the brief's repos onto the pending gate

**Spec:** [phase-b/90](../spec-plan.md) · VD2–VD5, VD7–VD12 · contract rows A1–A4, N1–N3 · session A · no migration

## ⚠️ Before you start

- **The spec must be `decisions-closed`.** If its Status line still says the read-back is pending, stop
  and tell the owner — do not build.
- Read the spec's VD1–VD12 and Review Notes 1–5, 9–13.
- Record `uv run pytest`'s passed count before your first edit (or, if the owner has said to run the
  suite only at the end, record that and the count CLAUDE.md §8 states).
- **`agent_monitoring/level_1.py` is not edited** (VD2, N1). The matcher goes in `_helpers.py`.
- **phase-b/88 and /89 hunks are already in** `product_understanding.py` and `_helpers.py`, uncommitted.
  Edit on top; never revert or reformat them.
- **Both backends.** `refresh_level_1_brief_repos` is written in `db_sqlite.py` and `db_postgres.py`
  with the same signature and the same SQL guard.
- No new test (K7). No commit (K8). No migration.

## Steps

1. `agent_monitoring/db_sqlite.py` and `agent_monitoring/db_postgres.py`: add
   `refresh_level_1_brief_repos(conn, org_id, dossier_id, brief_repos, brief_repos_unmatched) -> bool`,
   placed right after `refresh_level_1_dispatch_personas` and copying its shape: take
   `find_level_1_decisions(...)[0]`, return `False` unless its status is `pending`, set
   `patch_data["brief_repos"]` and `patch_data["brief_repos_unmatched"]` at the top level, `UPDATE
   approvals SET patch_data = … WHERE id = … AND tenant_id = … AND status = 'pending'`, commit, return
   `True`. Export it from `agent_monitoring/db.py` in both import lists beside
   `refresh_level_1_dispatch_personas`.
2. `agent_monitoring/api/_helpers.py`, beside `open_level_1_for_dossier`: add
   - `repo_connection_name(connection) -> str` — `owner/name` from `remote_url`: strip trailing `/` and
     `.git`, take the last two non-empty path segments joined by `/` (VD4);
   - `match_brief_repos(connections, names) -> tuple[list, list]` — build `name.lower() → [ids]` over the
     connections; for each brief name (deduplicated, order kept), exactly one id ⇒ append it to `ids`;
     zero or two-plus ids ⇒ append the name to `unmatched`. No other comparison (Review Note 5).
3. `agent_monitoring/api/_helpers.py::open_level_1_for_dossier` (VD10): after `dispatch` is built, read
   `db.get_dossier_feature_brief(conn, org_id, dossier_id)`. When it exists, run its
   `touches.repos` through `match_brief_repos(db.list_repo_connections(conn, org_id), …)` and pass the
   two lists into the gate's `patch_data` at creation — via a keyword on
   `create_level_1_decision_approval` in **both** backends (default `None` ⇒ the keys are not written),
   so a gate with no brief stays byte-for-byte as today. When there is no brief, write neither key.
4. `agent_core/agents/product_understanding.py`: `compute_required_personas` takes a `repo_names: list`
   argument. The prompt input lists those names under a heading, and the `touches.repos` line of the
   reply schema plus one rule tell the model to choose repos **only** from that list, copied exactly.
   The parser is unchanged (it already keeps `touches.repos` as strings).
5. `agent_core/cli/dossier.py::_compute_and_store_required_personas`:
   - build `repo_names` from the same `list_repo_connections` read already made for `repo_profiles`,
     using `repo_connection_name`, and pass it to `compute_required_personas`;
   - right after `set_dossier_feature_brief`, inside the existing `if brief is not None:` block, call
     `match_brief_repos(connections, brief["touches"]["repos"])` and
     `monitoring_db.refresh_level_1_brief_repos(...)` with the two lists. A failure here is caught and
     logged like the sibling best-effort writes; it never costs the brief or the persona set.
   - When `brief is None`, nothing is written (Review Note 13).
6. Reconcile docs the `docs_sync` hook names: `map/04-data-contracts.md` (the `level_1_decision`
   `patch_data` row gains `brief_repos`, `brief_repos_unmatched`), `map/03-runtime-flows.md` (the
   intake → open-dossier flow), `docs/architecture/blocks/` page for product understanding if it lists
   the prompt inputs.
7. Append the session's entry to `docs/status/phase-b-implementation-log.md`, naming stream
   `agent-context`, every criterion below with its signal, and what was not verified.

## Evaluation Criteria

Run on a scratch SQLite DB with a stub model, as phase-b/87 session A did: one product with two
connections A (`acme/alpha`) and B (`acme/beta`), each realizing one block whose name matches the request
text; submit a request through the intake route; run `agent-cli open-dossier` for it with the stub
model's brief set per criterion; read the gate with `sqlite3 <db> "SELECT status, patch_data FROM
approvals WHERE type='level_1_decision'"`. Paste the commands and outputs into the log.

1. **(A1)** A pending gate whose brief names A only has `patch_data.brief_repos` = [A's connection id]
   while `dispatch.repos` still lists A and B. Stub brief `touches.repos = ["acme/alpha"]`; the
   `sqlite3` read shows `brief_repos` = `["<A id>"]` and `dispatch.repos` = both ids.
2. **(A2)** A brief repo name matching no connection is absent from `brief_repos` and present in a
   `brief_repos_unmatched` list. Same run, brief `touches.repos = ["acme/alpha", "nonexistent-repo"]`:
   `brief_repos` = `["<A id>"]`, `brief_repos_unmatched` = `["nonexistent-repo"]`.
3. **(A3)** A failed brief leaves `brief_repos` unset and the gate otherwise unchanged. Same run with the
   stub's brief half malformed (the call fails for the brief only): `patch_data` has neither
   `brief_repos` nor `brief_repos_unmatched`, and is identical to a run with no brief-repos code except
   `dispatch.required_personas` (compare the JSON with `jq -S`).
4. **(A4)** A resolved gate's `patch_data` is not changed by a re-run of the job. Approve the gate from
   criterion 1, save `patch_data`, re-run `open-dossier` for the same dossier with a brief naming B
   only, read again: byte-identical (`diff` exit 0), and `refresh_level_1_brief_repos` returned `False`
   (log line or a one-line Python call).
5. **(N1)** `compute_level_1_dispatch` source and its output on a fixed roster are unchanged.
   `git diff --exit-code agent_monitoring/level_1.py` exits 0, and its output on the two-repo roster
   above, run before and after the session's edits, compares equal (`jq -S` + `diff`).
6. **(N2)** `POST …/level-1` with `ratified_repos` omitted still cuts one hand-off per join repo
   (spec § Route notes: the level-1 approve, `POST /api/approvals/{id}/approve`). A `TestClient` call
   approving a gate whose `brief_repos` = [A] with no body ⇒ `GET
   /api/packets?subject_type=dossier&subject_id=<id>&type=repo_handoff` returns 2 packets (A and B).
7. **(N3)** Walk 7: approval before the brief lands is refused as today. With the dossier's
   `required_personas_pending` still true (job not finished), the same approve call returns the
   `level1_signers_pending` refusal text and cuts 0 packets.

Also checked (no contract row; VD4, VD10 and backend parity):

- Exact match only (Review Note 5): a one-line Python call of `match_brief_repos` on connections
  `acme/alpha`, `acme/beta`, `other/alpha` with names `["ACME/Alpha", "alpha", "acme/alph", "beta"]`
  returns ids = [`acme/alpha`'s id] and unmatched = `["alpha", "acme/alph", "beta"]`.

- Re-open: approve the criterion-1 gate, then `POST /api/dossiers/{id}/level-1` to re-open; the new
  pending gate's `patch_data.brief_repos` = [A's id] without the job running.
- `grep -n "def refresh_level_1_brief_repos" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py`
  prints 2 lines, and both contain `status = 'pending'` in the `UPDATE`. Postgres not run unless a
  database is available — say so.

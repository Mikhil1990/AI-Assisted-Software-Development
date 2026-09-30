# Task 02 — pages code can write, and the link check on every read

**Spec:** [phase-b/84](../spec-plan.md) · ADR 0233 §1, §4 · VD1, VD2, VD6, VD7, VD8, VD16, VD19 · session A · no migration

## ⚠️ Before you start

- `tasks/01`'s seven criteria are verified.
- **No model call in this task.** Everything here is code over the clone, the map and the mirror.
- `build_map`, `CODE_SUFFIXES`, the mirror's file walk and `reindex-push` are LEAVE ALONE (blast-radius
  table). If a step seems to need one of them changed, stop and raise it.
- `webhook` and `reread` still never reach the interview or understanding (ADR 0141 §2). They gain only
  the link check.
- No new tests (K7); no commit or push (K8).

## Steps

1. **Blob index.** In `agent_core/repo_docs.py`, `blob_index(clone_dir) -> dict[path, blob_sha]` from
   one `git ls-tree -r HEAD` in `clone_dir`, and `head_sha(clone_dir)`.
2. **Code pages (VD7).** `build_code_pages(conn, org_id, connection, clone_dir, map_data) -> (pages, links)`:
   - `overview` — what each page answers (one line per page kind present), `commit_sha`, the stale
     pages list, the folder tree from the connection's folder report (`onboarding_state.steps.map_built.folders`)
     rendered as nested lists. Obeys VD1's page rules (no counts in prose, no dates).
   - `entry-points` — one row per map `endpoint`: method + route → `handler_file` (a `route` link and a
     `file` link), its folder. The one-line "what it does" column is left empty for `tasks/03`.
   - `folders/<path>` — one per folder at depth ≤ 2: file list (each a `file` link), depends on / used
     by (map `edges` aggregated to folder, each a `file` link), tests (VD1's path rule). "What it does"
     and "what each file owns" are left as `not described yet` for `tasks/03`.
   - `decisions` — only if VD16's rule finds mirrored records for this connection: one entry per record
     linking to its mirrored path (a `file` link, the mirrored path). No Changes line yet.
   Every page body passes `assert_storable` before return. `origin = "code"`. `commit_sha = head_sha`.
   Each link row gets `blob_sha` from `blob_index` and `status = verified` when its target resolves in
   the map (VD2), else `unverified`.
3. **Link check (VD6).** `check_repo_docs_links(conn, org_id, connection_id, clone_dir) -> dict` —
   loads the connection's links, compares each `target_path` against `blob_index`, sets `stale`
   (missing or blob differs) or `verified` (blob equal) through `set_repo_docs_link_statuses`, returns
   `{"checked": n, "stale": n, "pages_stale": [keys]}`.
4. **Wire into `_finish` (VD8).** Add `write_repo_docs: Optional[Callable[[Path, dict, ProgressCallback], None]] = None`
   to `RepoOnboarder._finish` and to `run()`'s pass-through, called after `check_repo_profile`. It
   notifies step `repo_docs` itself.
5. **Wire in `cmd_onboard_repo`.** For hosted `org_id`+`connection_id`: define the callback so that
   every trigger runs `check_repo_docs_links`; `first_read` and `new_repo` then also run
   `build_code_pages` → `replace_repo_docs_pages` (all code pages). Failure handling per VD11: the step
   records `error` with the reason, the pages stay as they were, and the command's exit is 1 after the
   result prints (a `repo_docs_error` beside `product_sections_error`).

## Evaluation Criteria

1. Standalone CLI against this repo (`uv run agent-cli onboard-repo --repo-path .` with no org) prints no `repo_docs` step and exits as before (the callback is not wired without org/connection).
2. A scratch hosted-style run against a local SQLite DB and a clone of personalAgent (`--repo-path ../personalAgent --org-id <o> --connection-id <c>` with a seeded connection) exits 0 and stores: exactly one `overview`, one `entry-points`, one `folders/<path>` per folder of depth ≤ 2 in its folder report (count them, paste both numbers), and no `decisions` page. Paste `list_repo_docs_pages` output.
3. Every stored link on that run has `status` `verified` or `unverified`, and `SELECT count(*) FROM repo_docs_links WHERE target_kind='file' AND status='unverified'` is `0`.
4. Touch one linked file in the personalAgent clone (commit a whitespace change on a scratch branch of a scratch copy, never the real repo), re-run with `--trigger reread`: exactly the pages whose links point at that file become `stale`; `pages_stale` in the step detail lists them and no other page's `status` changed. Revert: re-run, they are `current` again.
5. The `reread` run makes no model call (run with the LLM key unset: the step is `done`, not `error`) and writes no page body (`version` values unchanged).
6. Force a failure (monkeypatch `replace_repo_docs_pages` to raise in a scratch run): the `repo_docs` step is `error` with the reason in `onboarding_state`, page versions are unchanged, and the command exits `1`.
7. `grep -n "def build_map\|^CODE_SUFFIXES" agent_core/context/codebase_map_project.py` and `git diff --stat agent_core/context/codebase_map_project.py agent_core/cli/jobs.py` show no change to either file.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. `map/03` R22's flow gains the
`repo_docs` step in `tasks/06`. Session A ends here; show the owner the stored page list for
personalAgent as the scenario stands (pages exist, folder "what it does" not yet written).

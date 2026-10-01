# Task 03 — the close job, what was merged, and the repo-docs half

**Spec:** [phase-b/86](../spec-plan.md) · ADR 0235 §1–§3 · VD4–VD7, VD15 · session B · no migration

## ⚠️ Before you start

- Session A is verified and logged.
- Read the spec's **Review Notes 1–4**, VD4–VD7, VD15, and this file's Blast radius.
- **Only the closing go/no-go enqueues the job.** The trigger lives in `_approve_dossier_gate` after
  the `closed` experience entry. `_record_experience_entry`, the kill and recycle tails and
  `api_close_dossier` are not edited.
- The job runs as `agent-cli close-update` in the worker, never in the API process (ADR 0015). It reads
  GitHub read-only (ADR 0153): no comment, check, label, push or merge.
- The repo-docs half **is** the Re-run click's re-read. Do not write a second re-read or rewrite path.
- The brain half is `tasks/05`; in this task `cmd_close_update` ends after the repo-docs half.
- No test (K7). No commit or push (K8).

## Steps

1. **Trigger (VD4).** In `agent_monitoring/api/_helpers.py::_approve_dossier_gate`, right after
   `_record_experience_entry(..., event="closed", ...)` (`:4895-4898`), add the `create_job` call VD4
   gives, inside its own `try/except Exception` that logs with `logger.exception` and never raises.
2. **Command.** Register `close-update` (`--org-id`, `--dossier-id`, both required) in
   `agent_core/cli/_main.py`, handled by `cmd_close_update` in new `agent_core/cli/close_update.py`.
   It loads the dossier and exits 1 with `Error: dossier <id> is not closed` unless
   `status == "closed"` and its terminal experience entry's `event == "closed"`.
3. **What was merged (VD5).** Add `list_pull_request_files(token, owner, repo, pr_number)` to
   `agent_core/integrations/github_api.py` (GET `/pulls/{n}/files`, `per_page=100`, following pages).
   In `cmd_close_update`, read each PR link as VD5 states and print one `skipped …` line per skipped
   link.
4. **Re-read wiring (VD6).** Add `also_pages: tuple = ()` to `run_repo_docs_step`
   (`agent_core/repo_docs.py:754`) with the rewrite condition VD6 gives. In `cmd_onboard_repo`'s
   `write_repo_docs` closure (`agent_core/cli/onboard.py:384-392`) pass
   `also_pages=tuple(getattr(args, "extra_repo_docs_pages", ()) or ())`.
5. **Repo-docs half (VD6, VD7).** For each connection with a merged PR, compute
   `extra_repo_docs_pages` from the added files and call `cmd_onboard_repo` in-process as VD6 states.
   On failure, record the `repo_docs` error the way `_reread_stale_repos` does
   (`onboard.py:1005-1018`) and continue.
6. **Output (VD15).** Print the JSON line VD15 names (the `cards_opened` count is `0` until `tasks/05`),
   and exit 1 when any repo failed.

## Evaluation Criteria

Scratch SQLite DB and a local worker. personalAgent is connected with repo docs at a known commit, and
there is a dossier with one PR link to a merged personalAgent PR. GitHub reads go through the org's real
App installation (the same read Check deployment makes); paste the `get_pull_request` `merged` value.

1. Approving the closing go/no-go creates exactly **1** `jobs` row with `action = 'close-update'` and
   the dossier's id in `args_json` (query pasted).
2. **The other endings enqueue nothing** (Review Notes 1–2). On three more dossiers — a gate rejected
   with `kill`, an admin `POST …/close` (close without shipping), and a recycle — `SELECT COUNT(*)
   FROM jobs WHERE action='close-update'` is unchanged after each.
3. **The close is unchanged.** With `db.create_job` patched to raise for `close-update` only, the
   approve still returns 200, the dossier is `closed`, and the `experience_entries`, `compile-skills`
   and `write-session-digest` rows are the same set as a close without the change. `git diff` of
   `_record_experience_entry`, the kill/recycle tails and `api_close_dossier` is empty.
4. **Only affected pages move.** With a merged PR changing file F (linked from page P) and adding file
   G under folder page Q, `close-update` exits 0. Pages P, Q and `overview` have `version + 1`. Every
   other page's `content_hash` and `version` equal the before-snapshot (per-page table pasted), except
   pages the printed `pages_rewritten` list names as stale for other commits (Review Note 3).
5. **Nothing merged.** With the PR's `merged = false`, the job prints `skipped <url>: not merged` and
   `nothing merged for this request yet — Re-run understanding after merging`, exits 0, and no
   `repo_docs_pages` row changes.
6. **The click is unchanged.** `agent-cli understand-product` on a product with one stale page rewrites
   exactly that page and `overview`, as before this change. A `reread` with `rewrite_stale_repo_docs`
   unset rewrites no page.
7. **Failure is loud.** With the re-read made to raise for one connection, that connection's pages are
   unchanged, its onboarding state shows `repo_docs` = `error` with the reason, and the job exits 1
   naming it.

## Blast radius

| Touched | Path:line | Who else reads it | Proof it is unaffected |
|---|---|---|---|
| `_approve_dossier_gate` | `agent_monitoring/api/_helpers.py:4855-4898` | `api_approve` (`agent_monitoring/api/_app.py:4633`), benchmark close, experience entry | Criteria 1, 3 |
| Kill / recycle / hand-close / experience entry | `_helpers.py:7065-7106`, `_app.py:5339-5392`, `_helpers.py:4805-4852` | skill compile, session digest | Criterion 2; `git diff` empty |
| `_main.py` parser | `agent_core/cli/_main.py` | `validate_job_argv` (`:72-82`), `db.create_job` | One subcommand added |
| `github_api.list_pull_request_files` (new) | `agent_core/integrations/github_api.py` | none | Read-only GET |
| `run_repo_docs_step` | `agent_core/repo_docs.py:754-780` | first read, new repo, push re-read, the click | Criterion 6 (default `also_pages=()`) |
| `write_repo_docs` closure | `agent_core/cli/onboard.py:384-392` | every `cmd_onboard_repo` hosted run | Criterion 6 |
| Repo-docs store | `agent_monitoring/db_sqlite.py:3794-3859`, `db_postgres.py:2728-2798` | reader routes, `part_summary`, U42 | Called, not edited |

**Failure:** see criterion 7. The close never waits for, reads or undoes anything the job does (ADR
0154 §2). **What the user sees:** nothing on the request; the repo-docs pages' versions change; a failed
repo shows the `repo_docs` step error on Settings / Product as U41 renders it. **Backends:** no store
function added or edited. **Docs to reconcile:** `docs_sync` hook sections for `_helpers.py`,
`repo_docs.py` and `onboard.py`; `map/` rows in `tasks/07`.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Start `tasks/04` only after all seven
criteria are verified.

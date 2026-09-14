# U2 · tasks/01 — A queued or failed onboarding, and the default branch, are written at the source

**Session A — first of `tasks/01`, `02`, `03`.** Verify every criterion below before `tasks/02` starts.

## ⚠️ Before you start

- Read [ADR 0134](../../../../../decisions/0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md),
  the spec's VD2, VD3 and Review Notes 3, 5, 9.
- **VD2 is closed.** The state is written in `enqueue_reindex_job` and at the job runner's failure sites.
  Not an API field, not an SPA lookup of `/api/jobs`.
- Read `agent_monitoring/api/_helpers.py` `enqueue_reindex_job` + `_mark_reindex_awaited_from_runtime`,
  `agent_core/orchestrator.py` (both `complete_job(… "failed" …)` sites, ~252 and ~313),
  `db_sqlite.py`/`db_postgres.py` `fail_orphaned_jobs` + `_orphaned_onboarding_state`,
  `agent_core/agents/onboarding.py` `repo_reachable` (~296-310), `agent_core/cli/onboard.py:309`, and
  `_app.py` `api_ingest_onboarding_state` (~2024).
- The `--scan-root "src"` literal in `enqueue_reindex_job` is gap G6 (`onboarding-review-gaps.md`), **not
  this task** — leave it.
- Record `uv sync --extra dev --extra monitoring && uv run pytest` before the first edit (spec baseline:
  `669 passed, 12 skipped`). Report a differing count before starting.

## Steps

1. **Queued.** In `enqueue_reindex_job`, on the hosted branch, after a job id is known (created or the
   reused queued one), write `onboarding_state = {**existing, "status": "queued", "job_id": id}` keeping
   `steps`. The local branch is unchanged.
2. **Failed before the first step.** At each `complete_job(..., status="failed", ...)` site in
   `orchestrator.py`, for an `onboard-repo` job: read its `--connection-id` from `args_json.argv`; if that
   connection's `onboarding_state.status == "queued"` and `job_id` matches, write
   `{"status": "failed", "job_id", "error": <redacted job error, last 500 chars>, "steps": existing}`.
   A state already `running`/`succeeded`/`failed` is not touched (the job wrote its own).
3. **Orphans (Review Note 5).** Extend `_orphaned_onboarding_state` in both backends so a checklist left
   `queued` is also rewritten to `failed` with the existing restart message. Same pass, no second one.
4. **Branch detail.** In `onboarding.py`'s `repo_reachable` `done` notifications (clone and local
   checkout), add `default_branch` from the repo's `HEAD` (`git symbolic-ref --short HEAD`; omit the key
   when detached or on error — never fail the step for it).
5. **Store function (S5).** `set_repo_connection_default_branch_if_empty(conn, org_id, repo_id, branch)`
   in `db_sqlite.py` and `db_postgres.py`, exported through `db.py`; `UPDATE … WHERE default_branch IS NULL
   OR default_branch = ''`.
6. **Both writers call it.** `cli/onboard.py`'s direct-DB progress save and `api_ingest_onboarding_state`
   call it when `steps.repo_reachable.detail.default_branch` is a non-empty string.
7. **Checklist polling.** `OnboardingPanel.tsx` polls while `status` is `queued` as well as `running`, and
   renders `queued` as "Waiting to start" and a `failed` state with no steps as its `error` text. (One
   condition and two strings; the stage strip itself is `tasks/04`.)
8. **Docs.** `map/04-data-contracts.md` `repo_connections.onboarding_state` row: the `queued` status and
   `job_id` key; `default_branch` writer. `map/05-surface-map.md` `onboard-repo` row if it describes state.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | A hosted onboard enqueue writes `status: "queued"` + the returned `job_id` | scratch SQLite: `POST …/onboard` on a hosted connection, then `GET …/onboarding` → `status == "queued"`, `job_id` equals the POST's `job_id` (paste both JSON bodies) |
| 2 | A second enqueue while queued returns the same `job_id` and the state still carries it | same DB, second POST → identical `job_id` |
| 3 | A job failing before any step leaves `status: "failed"` with a non-empty, redacted `error` | run the worker against a connection with an unreachable `remote_url` that fails in credential resolution (or a stubbed start failure); `GET …/onboarding` output pasted |
| 4 | A job that reached `repo_reachable` keeps the job's own state | local no-PAT hosted-mode onboard (as in `frontend-ux.md` 2026-09-15) → final `status == "succeeded"`, not overwritten |
| 5 | A `queued` checklist is failed by the orphan pass; a `succeeded` one is untouched | scratch SQLite, call `fail_orphaned_jobs`; before/after rows pasted. Postgres: state run or not run |
| 6 | `default_branch` filled once, never overwritten | onboard a `file://` fixture repo on `main` → row `default_branch == "main"`; set it to `release` and re-run → still `release` |
| 7 | Local path fills it too | `POST …/onboarding-state` with a PAT and a body whose `repo_reachable.detail.default_branch = "main"` on a connection with none → row filled |
| 8 | `--scan-root "src"` untouched | `git diff agent_monitoring/api/_helpers.py \| grep scan-root` → no output |
| 9 | Suite unchanged | `uv run pytest` count equals the baseline; any updated assertion named in the log (Review Note 10) |

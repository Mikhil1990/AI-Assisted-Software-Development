# tasks/02 — the `pipeline-status` CLI action and the Check deployment button

**Stream `deployment`. No migration.** Backend: `agent_core/cli/pipeline.py` (a new subcommand the
hosted worker runs), `agent_monitoring/api/_app.py` / `_helpers.py` (the enqueue route + the result
read), the result stored as `audit_reports` kind=`pipeline_status`. Frontend: `Activity.tsx` /
`WorkRow.tsx` (the button and the result card).

## ⚠️ Before you start

- Read [ADR 0173](../../../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)
  §4 and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** view only —
  nothing posted, approved, re-run, queued or triggered by the result; any org member presses (VD7);
  the job is created server-side like `enqueue_audit_job`, never in `ALLOWED_HTTP_JOB_ACTIONS`; the
  result lives in `audit_reports` kind=`pipeline_status`, not in a new jobs-table column (VD6); the
  merged-commit lookup precedes any fallback (VD6, Review Note 5).
- Confirm tasks/01's Evaluation Criteria are all met and logged — this task starts only after that.
- Read how the hosted worker invokes CLI actions (`agent_core/orchestrator.py::_run_job` —
  `agent-cli <action> <argv>` subprocesses) and how `enqueue_audit_job` shapes argv and threads
  `trigger`; read `PipelineRun`'s new `branch` field (tasks/01) and the eligibility helper
  (tasks/01) before touching the Activity page.
- `uv run pytest` baseline; do not add tests (K7). Do not commit (K8).

## Steps

1. **The CLI action.** `agent-cli pipeline-status --org <id> --product <id> --run <run-id>`: reads
   the run row's PR from GitHub **read only** (the stored connection / App token, ADR 0079 seam for
   cloud credentials). **Merged →** find each applicable pipeline's run for the `merge_commit_sha`;
   **not merged →** record "no run found yet — the PR isn't merged yet" as the result (a success
   path, not an error — Review Note 5). Fallback per pipeline: the newest run on `PipelineRun.branch`
   — **labelled as the pipeline's newest run, never as this commit's** (Review Note 6). Map states:
   `queued`/`in_progress` → still running; `completed`+success → passed; `completed`+failure →
   failed; no match → no run found yet. Store the result (one line per pipeline: state, run URL,
   run id, checked-at) as **`audit_reports` kind=`pipeline_status`** carrying the build run's
   `run_id`. The action performs no writes to any cloud or repo.
2. **Enqueue route + result read.** `POST …/check-deployment` (org/product-scoped, run-row id in
   the body): the tasks/01 eligibility helper is the gate; any org member who can see the dossier
   may press (VD7). Creates one `pipeline-status` job via `db.create_job` shaped like
   `enqueue_audit_job`; `ALLOWED_HTTP_JOB_ACTIONS` unchanged. `GET` returns the latest
   `pipeline_status` result for the run — the four states, each pipeline's link, and the plain-words
   not-merged-yet answer; a suggested next step may appear as plain text only.
3. **Activity button and card.** The button renders on the run row only when the shared eligibility
   helper says so (Review Note 7 — no SPA-side re-derivation from `ActivityItem`); pressing shows
   the card, one line per pipeline with its state and link; pressing again after a run finishes
   shows the final result. Members and admins see the same button (VD7). No timer, no auto-refresh
   loop — pressing is the only trigger.

## Evaluation Criteria

Verify with real signals, not self-report:

- `uv run pytest` passes; count recorded before/after in the log.
- The CLI action, against a stubbed pipeline read and PR read: a **merged** PR whose merge commit
  has a successful run shows **passed**; `in_progress` shows **still running**; `failure` shows
  **failed**; a merged PR with no matching run on any pipeline shows **no run found yet**; an
  **unmerged** PR shows "the PR isn't merged yet" without consulting any pipeline run. All five
  exercised and seen in the output.
- The result lands as one `audit_reports` row of kind=`pipeline_status` carrying the build run's
  `run_id`; the jobs table schema is untouched (`git diff` shows no migration file).
- The enqueue route refuses nothing for a member (200, one job created) but refuses an unrelated
  org's member (403); a second press while one job is queued is refused or idempotent (say which
  the diff implements); `ALLOWED_HTTP_JOB_ACTIONS` is unchanged (import check).
- The button appears only on rows the eligibility helper passes — a §07 with only
  manual/schedule pipelines shows no button anywhere; a failed build row and a build without a PR
  show none.
- The branch-fallback result is visibly labelled as the pipeline's newest run, not as this commit's.
- The action writes no rows outside `audit_reports` and its own job row (the stub asserts no
  mutation calls); say plainly what could not be verified against a real cloud — the live check
  belongs to workflow test A8, not this task.

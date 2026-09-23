# Spec Plan: The test plan is drafted where the build is reported — the QE agent runs as a hosted job

**Status:** `built` · 2026-09-24 · unit U18 · tests 689 passed, 12 skipped (unchanged) · one session (`tasks/01` → `tasks/02`) done in one sitting — [ADR 0202](../../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U18 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context`
**Depends on:** U17 (phase-b/67, built — the `QeAgent`, the auto refusal, the card render)
**Governing ADRs:** [0202](../../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md) (amends [0200](../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) §3) · [0201](../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md) §1 · [0149](../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §1 · [0107](../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §1 · [0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) · [0153](../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) §2 · [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)

## Start here (Mode B session)

| Session | Task files | Reads first |
|---|---|---|
| **A** (one sitting) | [`tasks/01-the-hosted-qe-draft-job.md`](tasks/01-the-hosted-qe-draft-job.md) → [`tasks/02-the-u17-review-fixes.md`](tasks/02-the-u17-review-fixes.md) | ADR 0202 in full; this spec's Verified Decisions; the U17 implementation-log entry (phase-b log, 2026-09-23) |

`tasks/01`'s Evaluation Criteria are verified in full before `tasks/02` starts (CLAUDE.md §2).
**No migration.** One new job action (`qe-draft`), no new route, no new packet or approval type.

## Problem

The U17 code review (2026-09-24) found that the QE agent never runs on the product's real path.
It lives inside `agent-cli build`, which the hosted app never runs (ADR 0149), and the Claude Code
`feature-build` skill never calls it. When a developer runs `agent-cli build` by hand, its writes
land in their own local database under a hardcoded `"local"` tenant. So on every real feature the
`qa_test_owner` card waits for a draft that never comes. The owner's ruling: **the app writes it**
when the PR is reported.

The same review found seven defects (F1–F7). Moving the draft closes F1, F4 and F5 by
construction. F2, F3, F6 and F7 are fixed in `tasks/02`.

## Existing System Fit

- **Trigger:** `POST /api/runs` (`_app.py::api_ingest_run`) already receives the native build's
  report with `action="feature-build"`, `pr_number`, `dossier_id` / `packet_id`, stamped with the
  caller's `org_id`.
- **Job shape:** `enqueue_audit_job` (`_helpers.py`) is the template: a hosted job, reused if one
  is still queued, never `ALLOWED_HTTP_JOB_ACTIONS`.
- **Diff:** `agent_core/integrations/github_api.py::fetch_pr_diff_via_api(token, owner, repo, pr)`,
  already used by the hosted `impact-pr` path, with the token from
  `git_credentials.resolve_git_credential` (ADR 0153 §2).
- **Clone for the test layout:** `agent_core/cli/_clone.py::per_run_checkout(org_id,
  repo_connection_id)`, the same checkout the hosted `audit` job uses.
- **The agent, the packet write, the brief append, the auto refusal and the card:** all built
  by U17 and reused unchanged.

## Functional behavior

A developer's Claude Code session finishes a build and runs `report-run --status succeeded --pr N
--dossier-id D`. The ingest route stores the run and, if dossier D ratifies `qa_test_owner`, queues
one `qe-draft` job. The hosted worker does the following:

1. reads the PR diff through the GitHub App;
2. reads the admitted spec, the brief with its composed log, and the test layout from the clone;
3. makes the QE call;
4. writes the draft `test_plan`, the brief append and any recorded QA question, all under the org
   of the job.

The QA person sees the draft on the `test_coverage` card. If the draft fails, the job's run row
records the reason, and the card and the §10 view show it.

## Decisions Required

All rows closed 2026-09-24. None may be re-opened by a build session.

| # | Decision | State |
|---|---|---|
| 1 | ~~Where the QE draft runs on the product's real path~~ | closed — [ADR 0202](../../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md) §1–§3 (owner, 2026-09-24: a hosted job queued by the build report; `cmd_build` stops drafting; one path) |
| 2 | ~~The org key for the packet and brief writes (F4)~~ | closed — ADR 0202 §2: the job's own `--org-id`; there is no second key |
| 3 | ~~How the failure marker is found (F7)~~ | closed — ADR 0202 §4: the `qe-draft` run row, joined by `dossier_id` |
| 4 | ~~The brief the agent reads (F1)~~ | closed — VD3 below (the composed log through the sanctioned lazy import) |

## Verified Decisions

1. **The enqueue condition, exactly.** In `api_ingest_run`, after `record_terminal_run`:
   `body.action in FEATURE_BUILD_ACTIONS and body.status == "succeeded" and body.pr_number` and a
   resolvable dossier. The dossier is `body.dossier_id`, or else the `subject_id` of the admitted
   `feature_spec` packet `body.packet_id` when `subject_type == "dossier"`. The dossier's
   ratified persona set must contain `qa_test_owner`, read through the existing
   `_helpers.dossier_required_personas(dossier)["ratified"]`, the same read
   `GET /api/dossiers/{id}/required-packets` uses. Do not add a second read. The
   response gains `"qe_draft_job_id"`, or `"qe_draft": "<reason skipped>"`.
2. **`enqueue_qe_draft_job(conn, org_id, dossier_id, run_id, initiated_by)`** in `_helpers.py`,
   shaped like `enqueue_audit_job`. It reuses a queued `qe-draft` job whose argv has the same
   `--dossier-id` and `--run-id`. The argv is `["--org-id", org_id, "--dossier-id", dossier_id,
   "--run-id", run_id]`.
3. **F1: the brief is the composed log.** The job reads
   `_compose_feature_brief_log(conn, org_id, dossier)` through a lazy import inside the command
   body. That edge is already sanctioned by map/02, following ADR 0131 and the existing
   `cli/onboard.py` / `cli/pipeline.py` imports, so it needs no new ADR. The job passes the
   raw brief and the composed log together as `brief_text = {"brief": <raw>, "log": <composed>}`.
   `_render_brief` already JSON-renders a dict.
4. **The repo match.** The job picks the dossier's ratified repo connection whose repo name
   equals the run's `repo`, using the same comparison `resolve_pr_connection_id` makes. If none
   matches, the draft fails and the error names the repo.
5. **`cmd_build` loses the QE block** (lines around 850–950: the `will_write` check, the draft, the
   packet write, the brief append, and the `test_plan_error` / PR-body note). It **keeps** the
   `qa_ratified` merge-gate backstop (`_admit_ratified_set(only_types=("test_plan",))`).
   `FeatureBuildResult.test_plan_error` is removed along with it. F5, the `will_write` check sitting
   outside the try block, disappears with the block.
6. **The job's run row.** `start_run_record(tenant_id=args.org_id, repo=<repo>,
   pr_number=<the reported PR>, action="qe-draft", dossier_id=…)`. On success the status is
   `succeeded`. On failure it is `failed` with `error=f"{type(e).__name__}: {e}"`. This row is
   the `test_plan_error` source (F7). `_test_coverage_test_plan` reads the newest `qe-draft`
   run for the dossier: if there is no packet and that run failed, it returns
   `{"test_plan_error": run["error"]}`.
7. **No change to `feature-build/SKILL.md`** is needed for the trigger. Step 5 already passes
   `--pr` and `--dossier-id`/`--packet-id`. The skill's line "it never demands test_plan" stays
   true until U20's check. Add one sentence saying the app drafts the QA test plan from this report.

## Scope boundary — not in this spec

- The GitHub check that blocks the merge (U20, phase-b/70).
- QA questions that pop up for their owner (U19). The `build` row keeps recording QE questions
  only (spec 67 VD12, as amended by ADR 0204 for Claude Code sessions only).
- Feature risks from the QE call (U21 extends the same reply).
- The other hardcoded `"local"` tenants in `plan`/`impact`/`pipeline`/`review`/`infra`. These are
  backlog items and need a check of production data first.

## Review Notes

1. **Do not leave a QE call in `cmd_build` "for local use".** ADR 0202 §3 allows one drafting path.
   A second one reintroduces F4.
2. **The ingest route must stay fast.** It only enqueues. The GitHub read, the clone and the model
   call all happen in the worker (ADR 0059).
3. **A report can arrive twice** when the spool replays. The queued-job reuse (VD2) handles the
   case where the job is still queued. If a job already ran, a second draft goes through U17's
   skip-if-exists guard. Keep that guard in the job: a draft packet that already exists for the
   dossier means skip, unless the dossier's current draft was sent back.
4. **The auto refusal keys on `produced_by == "qe"`.** Keep that value in the job's packet write.

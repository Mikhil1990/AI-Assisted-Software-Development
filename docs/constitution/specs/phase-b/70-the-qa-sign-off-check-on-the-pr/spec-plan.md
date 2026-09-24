# Spec Plan: The QA sign-off check on the PR — a merge waits for QA to sign the test plan

**Status:** `partial` · 2026-09-24 · unit U20 · tests 683 → 683 (6 pre-existing failures unrelated to this spec, unchanged before/after) · decisions closed 2026-09-24 ([ADR 0207](../../../../decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md)). **Session A `tasks/01`+`tasks/02` built** — the check calls (`create_check_run`/`update_check_run`/`GitHubPermissionMissing`/`QA_CHECK_NAME` in `github_api.py`), the `qe-draft` opener (`qe_draft._open_qa_check`), the `qa-check` closer (`agent_core/cli/qa_check.py`, new), the two close points (`api_sign_packet`, `resolve_approval_decision`), §10's `qa_check_error` surface, and the permission/help docs — all evaluation criteria verified against a stubbed GitHub client and a real `TestClient`; no new tests (K7); no migration. **`tasks/03` is the only step left** — live deploy + accepting `Checks: write` on installation `161611809` + a signed-check `200` verification against a real PR, a separate session; it flips this line to `built`.
**Request:** [01-open-dossier](../../../requests/01-open-dossier/request.md) — [ADR 0209](../../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U20 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `deployment`
**Depends on:** U18 (phase-b/68): the hosted `qe-draft` job is the step that opens the check.
**Governing ADRs:** [0207](../../../../decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md) (amends [0153](../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) §1; corrects [0201](../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md) §1) · [0202](../../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md) · [0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) · [0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) · [0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)

## Start here (Mode B sessions)

| Session | Task files | Reads first |
|---|---|---|
| **A** | [`tasks/01-the-check-calls-open-and-close.md`](tasks/01-the-check-calls-open-and-close.md) → [`tasks/02-the-permission-and-help-docs.md`](tasks/02-the-permission-and-help-docs.md) | ADR 0207 in full; ADR 0153 §1–§4; this spec's Verified Decisions; U18's implementation-log entry |
| **B** (separate, live) | [`tasks/03-live-verification.md`](tasks/03-live-verification.md) | `tasks/01`–`02` log entries; `docs/architecture/07-deployment-view.md` App row |

**No migration.** The check-run ids live in dossier meta. One new job action, `qa-check`. No new
route. `tasks/03` is the step that flips this Status line to `built`.

## Problem

A PR built in Claude Code can be merged before QA has signed its test plan. The `agent-cli build`
merge gate refuses an unsigned plan, but that path is not the product's real path (ADR 0149), and
`feature-build/SKILL.md` says it "never demands `test_plan`". ADR 0201's fail-open argument leaned
on a backstop that the real path does not have. The owner's ruling (2026-09-24) is that QA always
gets a say, and the block is a GitHub check.

## Existing System Fit

- **GitHub calls:** `agent_core/integrations/github_api.py` holds `get_pull_request`,
  `fetch_pr_diff_via_api` and `upsert_sticky_pr_comment`, with `_api_headers(token)` and
  `_raise_for_missing_pr_permission`. The check calls go beside them.
- **Tokens:** `agent_core/git_credentials.py::resolve_git_credential` (ADR 0153 §2), used by the
  hosted `impact-pr` path.
- **The opener:** the U18 `cmd_qe_draft` job knows the org, the dossier, the repo connection and
  the PR number.
- **The signing act:** `POST /api/packets/{packet_id}/sign` (`_app.py::api_sign_packet`, ~line
  4834, gated by `_require_packet_owner`) is the only place a `test_plan` packet becomes signed.
  `_approve_feature_spec_build_approval` (`_helpers.py:1085`) signs only `feature_spec` packets
  and approving the `test_coverage` gate (`_approve_dossier_gate`) does not sign a packet, so
  neither of those is a close point.
- **The send-back:** a `test_coverage` gate that is rejected, killed or recycled goes through
  `_helpers.resolve_approval_decision` (the shared reject dispatch, ~line 5563).
- **Job shape:** `_helpers.enqueue_audit_job` (~line 3268): hosted, reuses a queued job, never
  in `ALLOWED_HTTP_JOB_ACTIONS`.
- **Dossier meta:** `_helpers.merge_dossier_meta` (~line 1676).
- **QA condition:** `_helpers.dossier_required_personas(dossier)["ratified"]` (~line 1595).

## Decisions Required

All rows closed 2026-09-24 by the owner's ruling, recorded in ADR 0207. None may be re-opened by a
build session.

| # | Decision | State |
|---|---|---|
| 1 | ~~How QA's say reaches the merge~~ | closed — ADR 0207 §1–§2 (a GitHub check, made required by the customer's branch protection) |
| 2 | ~~Which dossiers get the check~~ | closed — ADR 0207 §3 (only dossiers whose ratified set includes `qa_test_owner`) |
| 3 | ~~Where the check-run id is kept~~ | closed — ADR 0207 §5 (dossier meta `qa_check_runs`) |
| 4 | ~~What happens when the App lacks the permission~~ | closed — ADR 0207 §4 (recorded on the run, draft still succeeds, no fallback) |

## Verified Decisions

1. **Two new functions in `github_api.py`**, beside `fetch_pr_diff_via_api`:
   `create_check_run(token, owner, repo, *, head_sha, name, status, title, summary, details_url)
   -> int` and `update_check_run(token, owner, repo, check_run_id, *, head_sha=None, status,
   conclusion=None, title, summary, details_url) -> int`. `update_check_run` falls back to
   `create_check_run` when `head_sha` differs from the stored run's head, because a check run is
   pinned to one commit. A `403` raises `GitHubPermissionMissing("Checks: write")`, a subclass of
   the module's existing permission error, naming the permission.
2. **The check name is exactly `VyomGrid · QA sign-off`**, as a module constant
   `QA_CHECK_NAME` in `github_api.py`. `details_url` is the dossier's §10 page in the app.
3. **Opened in the `qe-draft` job.** After the draft attempt, whether it succeeded or failed,
   `cmd_qe_draft` opens the check `in_progress` on the PR's head sha (from `get_pull_request`),
   but only when the dossier ratifies `qa_test_owner` (the same condition as the draft). The
   summary is the test plan's `plain_summary` on success, or the `test_plan_error` text on failure.
   It stores the id with `merge_dossier_meta(conn, org_id, dossier_id, {"qa_check_runs":
   {**existing, "<owner>/<repo>#<pr>": id}})`.
4. **Closed by a small `qa-check` job, never inline** (ADR 0059: no GitHub call in the request
   path). Add `_helpers.enqueue_qa_check_job(conn, org_id, dossier_id, outcome, reason,
   initiated_by)`, shaped like `enqueue_audit_job`, with the argv `["--org-id", …, "--dossier-id",
   …, "--outcome", "success"|"action_required", "--reason", …]`. It reuses a queued `qa-check`
   job with the same dossier and outcome. `agent-cli qa-check` (new module
   `agent_core/cli/qa_check.py`) reads `qa_check_runs` from the dossier meta. For each PR, it
   fetches the **current** head sha and completes the check with the given conclusion, using
   `update_check_run`, which re-creates it on a new head (VD1). A dossier with no `qa_check_runs`
   is a no-op that exits 0.
5. **Close points, exactly two:**
   - in `api_sign_packet`, after `db.sign_packet` succeeds and when the packet's `type ==
     "test_plan"` and `subject_type == "dossier"`: enqueue `outcome="success"`;
   - in `resolve_approval_decision`, when the approval is the dossier's `test_coverage` gate and
     the decision is `reject`, `kill` or `recycle`: enqueue `outcome="action_required"` with the
     reason.

   Both enqueues are wrapped in `try/except`: a failure is logged and never fails the sign or the
   decision.
6. **A push after signing re-blocks by design** (ADR 0207 §1). The `qa-check` job uses the
   current head at the time it runs, so a push before the job runs is signed off on the new head.
   This is accepted. A push after it leaves the new head without the check, and the merge stays
   blocked until the developer reports again.
7. **Permission failure.** When `GitHubPermissionMissing` is raised, the `qe-draft` job still
   records the draft as succeeded and writes `{"qa_check_error": "<text naming Checks: write>"}`
   into dossier meta. The `qa-check` job marks its own run `failed` with the same text. §10 shows
   `qa_check_error` next to the test plan. There is no fallback token and no retry loop.

## Scope boundary — not in this spec

- Making the check required. That is the customer's branch-protection setting (ADR 0207 §2),
  and it is covered only by the help docs.
- Any merge by the App (ADR 0153 §4).
- A check for dossiers that do not ratify QA.
- Checks on the `agent-cli build` path, which keeps its own merge gate.

## Review Notes

1. **Never merge, never push** (ADR 0153 §4). The App's only new write is the check run.
2. **No check for a non-QA dossier.** A required check that is never posted blocks that repo
   forever. The ratified-set test must be the same read the draft uses.
3. **A required check that is never posted blocks forever.** This is why the check opens even when
   the draft fails (VD3), and why the help docs say to make it required only on repos where every
   feature goes through QA.
4. **The sign route stays fast.** It only enqueues. `grep -n "create_check_run\|update_check_run"
   agent_monitoring/` must return 0 matches.
5. **Checks: write must be accepted on the live installation** before `tasks/03` can pass. The
   code tasks can be verified against a stubbed GitHub client.

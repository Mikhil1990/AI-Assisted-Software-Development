# Block: PR goal review agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/pr_goal_review.py`, called from `agent_core/cli/pr_goal_review.py::cmd_pr_goal_review`
(the hosted `pr-goal-review` job).*

## Purpose

At Release readiness, tell the people who close the request, and the people who merge the PR,
whether each pull request does what the request asked. It checks each acceptance criterion
against the diff and ends with **Ready to merge** or **Not ready — fix these first**.
[ADR 0230](../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)
§2. It is advice only: the app holds no merge decision, and the review never holds the close.

## Trigger

This is not a developer command or a Claude Code skill. `PrGoalReviewAgent` is not a `BaseAgent`.
It runs inside the hosted `pr-goal-review` job, one job per PR link. The job is enqueued by:

- **`_helpers.enqueue_pr_goal_reviews`** when Release readiness is live. For a sequenced request,
  that is the live stage once Verification passes; for a legacy request, it is once the closing
  go/no-go opens. The enqueuer is called from `_open_next_sequence_step` (which both PR-link
  writers call) and from `_maybe_open_closing_gate`. A link that already has a stored review is
  never auto-reviewed again, so each link is reviewed once at go-live, plus once for a link added
  while the stage is live.
- **`POST /api/dossiers/{id}/pr-reviews`** ("Review again"), for one link. The assigned Tech Lead
  or an org admin may press it. It returns 409 while that link's review is queued or running.

It is never run in the request path (ADR 0059).

## Inputs — `PrGoalReviewAgent.review(...)`

It makes one class-D `LLMClient.call` (`glm-5p3-flash`, `reasoning_effort: high`,
`max_tokens: 32000`, config key `pr_goal_review`) per PR:

| Input | Source |
|---|---|
| `request_text` | `dossiers.request_text` (the owner's words), else the title |
| `brief` | `db.get_dossier_feature_brief` |
| `criteria`, `criteria_draft` | the latest live `feature_spec`: this repo's if the request has one per repo, signed preferred, else the latest draft, which is labelled draft |
| `diff`, `not_read` | the PR's full diff via the org's GitHub App (`fetch_pr_diff_via_api`), cut by `cap_diff` into whole files, in diff order, up to 160,000 characters; every file left out is named |
| `build_report` | that PR's newest build, from `request_build_evidence(...)["builds"]` (the full report) |
| `verification` | the newest `test_coverage` gate's status/decision/reason + `_test_coverage_test_plan` |

The PR comes only from `request_pr_links`, never from `dossiers.pr_url`. Its repo connection is
matched within the job's own org.

## Output

The result is `{criteria: [{criterion, verdict, evidence}], changes, summary, recommendation}`.

- **Verdicts:** each is one of `met`, `partly_met`, `not_met` or `cant_tell`, and each needs evidence.
- **Recommendation:** when there are criteria, it is **derived** — `ready` only when every verdict
  is `met` — so it cannot contradict its own list. With no criteria, the model's value stands.
- **Errors:** an empty or unusable reply, an unknown verdict, a verdict without evidence, a missing
  criterion or an empty summary raises `PrGoalReviewError`.

## Caller behaviour — `cmd_pr_goal_review`

- **Storage:** results go to the request's meta under `pr_reviews`, keyed by link URL, through
  `set_pr_review`. `status` moves queued → running → done / failed.
- **Page view:** `pr_reviews_view` serves only current links. A stale queued/running entry with no
  job in flight reads as failed.
- **Link check:** a link no longer on the request is skipped, with no model call and no comment.
- **Failure:** any failure (not connected, no GitHub App, diff read, model) is stored as
  `status: failed` with a plain reason, and the run record fails. The close is unaffected.
- **PR comment:** after a successful review, `upsert_sticky_pr_comment(..., header="pr-goal-review")`
  posts or updates one plain comment, stamped with the review time. A failure, such as a 403 for a
  missing *Pull requests: write*, is stored as `comment.error` in plain words; the review still
  counts.

## Boundary

- The job only lists, creates or updates an issue comment. It never uses a GitHub review state,
  approve, request-changes, label, merge or push (ADR 0064 §3, ADR 0153 §4).
- It never deletes a comment: a removed link's comment stays on its PR.
- It never resolves an approval.
- It changes no link, reopens no sign-off and re-drafts no test plan.

## Where it shows

- **Release readiness step:** `PrGoalReviews` on the request page lists each PR's recommendation,
  verdicts with evidence, "what I'd change", files not read, the draft-criteria note and the
  comment status.
- **Beside the closing go/no-go:** a compact copy appears on the section 01 card.
- **Implementation step:** a "Review again" button sits beside each PR link.

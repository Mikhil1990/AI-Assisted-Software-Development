# 0230. The app holds no merge decision; Release readiness reviews every PR against the request, and a person closes

**Status:** Accepted — owner rulings 2026-09-30 (code-lane session, stream `agent-context`).
**Date:** 2026-09-30
**Supersedes:** [ADR 0179](0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md) (whole).
**Supersedes in part:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md)
§2 (the Release readiness row: merge ledger, "every live repo's merge decision recorded",
"Tech Lead: merge"); [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§4 (the `test_plan` admission before the `feature_build_pr` merge gate);
[ADR 0109](0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
§4 (approving `ui_review` creates `feature_build_pr`). **Amends:**
[ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)
(adds `pr_goal_review` to class D).

## Context

Release readiness and the closing go/no-go both waited for a per-repo merge decision
(`feature_build_pr`, ADR 0179). A Claude Code build never creates that approval, and the ledger
that counted decisions only matched native `feature-build` runs, while the only creators
(`cmd_build`, `_approve_ui_review`) sit on a hosted `build` run. So no request with a live
hand-off could ever reach its close. Production held zero `feature_build_pr` rows in any org
(read-only snapshot, 2026-09-30).

Nothing checked the one thing a person wants to know before closing: does the PR do what was
asked? Impact review (ADR 0064) and `cmd_review` judge blast radius and repo rules, not the goal.

## Decision

1. **No merge in the app** ("lets remove that from app about merge lets not complicate things").
   No path creates a new `feature_build_pr` — not the hosted `cmd_build`, not a `ui_review`
   approval, not a report ingest. Release readiness and the close no longer wait on any merge
   decision; the per-repo merge-gate ledger is removed from the request page and the API.
   Merging happens in GitHub, by people. Historical `feature_build_pr` rows are left alone
   (owner: "Leave them alone") — they still render, and still resolve if someone acts on one.
2. **Release readiness reviews every PR against the goal** ("lets include that step and just post
   review in that gate in UI since you have the write access that feedback can be written on that
   pr and then just say your decision whether you want to merge or not let them do it from their
   portal not from our app"). When Release readiness goes live — and once for any link added
   while it is live — the hosted `pr-goal-review` job reviews each of the request's PR links
   (`request_pr_links`, ADR 0229) against the request in the owner's words, the feature brief and
   the acceptance criteria (latest `feature_spec`; a draft is used and labelled draft), reading the
   PR's full diff, its newest build report and the Verification outcome. It returns, per
   criterion, *met / partly met / not met / can't tell* with the lines or files that show it; what
   it would change; and **"Ready to merge"** or **"Not ready — fix these first"**. A diff too large
   to read in full names the files not read. A failed review is a visible marker, never a blank
   (ADR 0201 posture).
3. **Where the review lives.** In the request's meta, key `pr_reviews`, keyed by the link URL —
   no migration, never written inside `pr_links` (owner: "On the request"). A link removed from
   the request is not reviewed again and its review is no longer shown.
4. **The review is posted on the PR** as one plain comment per PR, upserted in place under its own
   marker (`pr-goal-review`, distinct from the ADR 0064 impact comment) and stamped with the review
   time. Never a GitHub review state, approval, request-changes, label, merge or push (ADR 0064 §3,
   ADR 0153 §4). A comment failure is recorded on the review in plain words and never fails it.
5. **"Review again"** ("review again button in implementation besides pr so that they dont have to
   change pr link"): a button beside each PR link re-runs the review for that PR only and
   re-posts; it changes no link, reopens no sign-off and re-drafts no test plan. The assigned Tech
   Lead or an org admin may press it (the same people who may set the link); it is not a decision,
   so a PAT may call it. One review per PR runs at a time.
6. **A person closes** ("human closes it yes"). The closing `feature_scope` go/no-go (ADR 0094 §7,
   ADR 0035) is the only sign-off in Release readiness. It opens as soon as Verification has
   passed, shows every PR's latest review beside it, and is never held by a running, failed or
   "Not ready" review — the review is advisory.
7. **What replaces ADR 0103 §4.** That rule guarded a merge gate that no longer exists. The QA
   guarantee it carried stays with Verification: its must-exist is the test plan (or its failure
   marker) and its gate is QA's `test_coverage` sign-off, and Release readiness — therefore the
   close — cannot go live before Verification passes.
8. **Model.** `pr_goal_review` is a reasoning pass over code, not a reshape: class D
   (`glm-5p3-flash`, `reasoning_effort: high`, `max_tokens: 32000` — the same ceiling as
   `qa_engineering`, which also reads a whole PR diff). One PR per call, the diff capped at
   160,000 characters of whole files per PR, so a multi-PR request never sums its diffs into one
   prompt.

## Consequences

- A Claude Code request can now reach its close: Verification signed → the go/no-go opens.
- The hosted deploy-check keeps its eligibility through the run's own PR number: `cmd_build` now
  records the PR number and request on its run (historical `feature_build_pr` URLs are still read).
- `ui_review` stays a sign-off; approving it no longer creates anything.
- `claude_plugin/skills/feature-build/SKILL.md` still mentions the merge gate; correcting it needs
  a plugin release (ADR 0008) and is left as a follow-up.
- The review never deletes a GitHub comment; a removed link's comment stays on its PR.

**2026-10-03 correction note:** two verbs on the closing go/no-go stranded the request at Release
readiness. (1) **Kill** resolved the row `rejected` and wrote the `killed` experience entry, but
never closed the dossier; `stage_gate_passed("release_readiness")` then counted the gate as
decided, `_maybe_open_closing_gate` opened no new one, and only the admin's "Close for good"
could end it — against spec phase-b/78 VD3 ("a feature the owner kills at go/no-go still closes
the request"). A kill on the closing go/no-go now closes the dossier and its bound session, the
same way the admin hand-close does: no `close-update` (ADR 0235 §1 — a killed request changes
nothing), no benchmark write. (2) **Send back** (and recycle) re-opened nothing, because Release
readiness has no signers (§6). Owner ruling, 2026-10-03: the go/no-go has no send-back. While a PR
review says "Not ready", the go/no-go stays pending; the developer fixes it in Claude Code and adds
the PR link, the new link is reviewed, and the owner then approves or kills. The server refuses
`reject` and `recycle` on the closing go/no-go with a 422 in plain words, and the request page
hides both controls on that card. Which `feature_scope` is the closing one is the existing rule in
`_approve_dossier_gate`, now one helper (`_is_closing_go_no_go`); the opening gate is unchanged.
No decision of §1–§8 changed (`docs/status/frontend-ux.md` 2026-10-03).

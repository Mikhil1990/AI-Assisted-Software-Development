# 0207. A PR built in Claude Code carries a "QA sign-off" GitHub check that passes only when the test plan is signed

**Status:** Accepted — decided 2026-09-24 (Mode A, unit **U20**, stream `deployment`). Spec
[phase-b/70](../constitution/specs/phase-b/70-the-qa-sign-off-check-on-the-pr/spec-plan.md).
**Date:** 2026-09-24
**Amends by name:** [ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§1. The App asks for a fifth permission, **Checks: write**. §4 and §5 stand: we never merge,
never push, and never run customer code.
**Corrects:** [ADR 0201](0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)
§1's safety argument, which held only on the `agent-cli build` path. Its fail-open design was safe
"because the merge gate refuses an unsigned plan", but the Claude Code feature-build path, the
product's real one, has no merge gate (`feature-build/SKILL.md`: it "never demands `test_plan`").
This ADR supplies that backstop on the real path.
**Builds on:** [ADR 0202](0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md)
(the hosted draft is triggered by the build report), [ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)
(which named check runs as not decided), [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§4 VD9 (only a human-signed `test_plan` admits the merge).

## Context

The owner's ruling, 2026-09-24: QA always gets a say before a PR built in Claude Code merges, and
the block is a **GitHub check**. Our App never merges (ADR 0153 §4), so the block has to live where
the merge happens, under the customer's own branch protection.

## Decision

### 1. One check, named "VyomGrid · QA sign-off", on the PR's head commit

- **Opened** by the hosted `qe-draft` job (ADR 0202) as `in_progress`, with a summary line and a
  link to the feature's test plan in the app. It opens the same way when the draft fails; the
  summary then carries the `test_plan_error` text, so a failure is visible on the PR and never
  silently passes.
- **Completed `success`** when a human signs that dossier's `test_plan` packet
  (`POST /api/packets/{id}/sign`, which the owner or an admin does, ADR 0151). The check is
  completed on the PR's **current** head commit, fetched at signing time.
- **Completed `action_required`** when the plan is sent back or rejected, with the reason.
- A push after signing leaves the new head commit without the check. GitHub then shows the
  required check as expected, and the merge stays blocked until the developer reports again,
  which triggers a new draft and a new signature. **This is intended:** the plan was signed
  against the older diff.

### 2. The block comes from the customer's branch protection, not from us

The check blocks a merge only once the repo's owner marks it **required** in branch protection. The
help docs give the one-time step. Until they do, the check shows but is only advisory. That is the
customer's choice and is not something we enforce (ADR 0039).

### 3. Only dossiers that ratify QA get the check

The check is opened only when the dossier's persona set includes `qa_test_owner`, the same
condition the draft uses. A dossier without QA gets no check, and a required check that is never
posted would block it forever. The help docs say this: *make the check required only on repos
where every feature goes through QA*.

### 4. Token path and failures

Tokens are minted through `git_credentials.resolve_git_credential` (ADR 0153 §2). A `403`
(the installation has not accepted Checks: write) is recorded on the run with the permission
named. Drafting still succeeds, since the check is best-effort next to the plan, and the
failure is visible on the dossier's §10 view. There is no fallback credential.

### 5. No migration

The check-run id is kept in the dossier's meta
(`qa_check_runs: {"<repo>#<pr>": check_run_id}`) through `merge_dossier_meta`.

## Rejected alternatives

- **An app-only "not QA-approved" marker.** The owner declined it: GitHub would still allow the
  merge.
- **Commit statuses instead of check runs.** They carry no summary text and are the legacy API.
  Check runs render the failure reason on the PR.
- **Merging through the App once QA signs.** Ruled out by ADR 0153 §4.

## Consequences

- The App gains one permission. The live installation (`161611809`) must accept it before the
  check appears (the ADR 0153 §3 pattern), and `07-deployment-view.md`'s App row is updated.
- Two hosted write points: the draft opens the check, and signing or sending back closes it.

**2026-10-03 correction note:** §1's human signature may now come from either of two places.
Before this note, the only way to sign the test plan was the Evidence card's **Sign** button. So QA
approved the Verification (`test_coverage`) sign-off, but the test plan stayed a draft. The request
stayed yellow (`unsigned`), and this check stayed `in_progress`. The owner decided on 2026-10-03:
approving QA's Verification sign-off also signs the test plan — one decision, one card. Approving a
`test_coverage` gate (`approve` or `approve_with_conditions`, through `/approve` or `/decision`) now
signs the dossier's current `test_plan` packet as the approver. The current packet is its newest
version, the same rule as `_test_coverage_test_plan`. A packet that is already signed, superseded or
withdrawn is left as it is. The approval then queues `qa-check` with `success`, exactly as the Sign
route does. This is best-effort and never fails the approval. The button reads "Approve and sign
test plan". The signature is still always a human's: the gate's owner check (ADR 0151 §1) runs
first, and auto coverage never decides `test_coverage` (ADR 0229). The Evidence card's Sign button
stays as a second way to sign. Reject, kill and recycle are unchanged (`action_required`).

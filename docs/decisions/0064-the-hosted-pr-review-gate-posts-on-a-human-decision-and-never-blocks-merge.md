# 0064. The hosted PR-review gate posts to the PR only on a human decision, and never blocks merge

**Status:** Accepted
**Date:** 2026-08-31
**Builds on:** [0012](0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) (the hosted webhook
path must gate on the same dashboard approval a local run does — this ADR says *what the gate is*
for an analysis-only path), [0013](0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) (a
rejection pushes a blocking comment to the PR), [0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
(the `impact-pr` job — ADR 0012's gate is the named next piece), [0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
(all I/O runs in the worker, not the request path), [0060](0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
(the queue and worker stay hosted, so the worker has monitoring-DB and inbox access),
[0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (surfaced, never
enforced or auto-resolved), [0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
§2 (resolving approvals in the inbox is open to any member).
**Unblocks:** unit **R11** — spec
[phase-b/28](../constitution/specs/phase-b/28-hosted-webhook-hitl-gate/spec-plan.md).

## Context

[ADR 0012](0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) decided the hosted webhook path
must be "analysis-and-gate", not "analysis-and-report", and phrased the trigger as *"before anything
consequential happens (patch apply, PR merge)"*. [ADR 0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
then noted the mismatch that has blocked the build ever since: **Model B has no patch or merge
step.** It runs Product Understanding → Change Impact Analysis and posts one sticky PR comment.
There is no consequential action for the gate to sit in front of, so ADR 0012's trigger never
fires and the gate was never built — the path still "only comments and moves on", the exact
behaviour [11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md) flagged
as two flows with different human contracts under one architecture.

The remaining product question, which this ADR settles so the build can start: **for an
analysis-only path, what is "the gate"?**

## Decision

**The consequential act the gate governs is the outward signal on the pull request itself.** A
hosted PR-triggered run produces its Change Impact assessment, then **stops and waits** — it posts
nothing to the PR until a human has decided. That decision is the gate.

1. **Nothing is posted to the PR before a decision.** The `impact-pr` job runs PU → CIA, writes a
   pending `approvals` row carrying the assessment, and completes. No sticky comment, no status,
   no check. This reverses today's post-immediately behaviour — the analysis lives in the run
   record and the pending approval until a person acts on it.

2. **The decision writes one comment, and only a comment.**
   - **Approve** → the CIA assessment is posted as the sticky PR comment under an "reviewed and
     approved" header.
   - **Reject** → the [ADR 0013](0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) blocking
     comment, carrying the reason, with the assessment below it.

   One idempotent sticky comment either way (`upsert_sticky_pr_comment`). **No GitHub commit
   status, no Check Run, no review-API "request changes".** Those need GitHub App permission
   scopes the receiver does not hold and would make the platform a merge-blocking authority — a
   larger decision, left to a future unit if a signed org asks for it.

3. **The platform never blocks the merge.** Approve and reject are both advisory. An org that
   wants an unresolved or rejected review to block a merge wires that on its own side — GitHub
   branch protection keyed to the sticky comment, a required label, or team practice. We surface
   the decision; we do not enforce it ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).

4. **The gate is unassigned and open to every org member.** The `approvals` row has no `persona`
   and no `assigned_to`. Any member of the run's org may approve or reject it from the dashboard
   inbox — the same standing [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
   §2 gives inbox resolution today. Per-persona routing of a PR review (a "Reviewer" or "Tech
   Lead" slot) is a per-feature concept that does not exist outside a dossier; if an org wants it,
   that is a later stakeholder-graph unit, not this one.

5. **No approver, no timeout.** A gate nobody acts on sits `pending` indefinitely — it is surfaced
   in the inbox with the queue-aging bands unit S5 already built, and nothing expires, escalates,
   or auto-resolves it ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).
   A human is always free to act natively in GitHub instead (merge, close, comment); doing so
   leaves our gate `pending` and is harmless.

## Consequences

- **A current Model B run posts nothing to the PR until someone acts on the gate.** This is a
  deliberate behaviour change (ADR 0012's whole point) and is safe under
  [ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) — no
  external org is connected yet. It does mean a hosted org must have a reachable inbox for the
  path to be useful; the `impact-pr` job's `org_id` is the Model B `tenant_id`, whose
  correspondence to a real hosted `org_id` is the gap [ADR 0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
  deferred to unit **P7**. R11 ships with the gate always created and notes the dependency; it
  does not wait on P7.
- The `impact-pr` job stops calling `upsert_sticky_pr_comment`. A new worker action posts the
  comment when the decision is made — GitHub App token exchange stays in the worker
  ([ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)), not
  the API request handler. The `approve_approval` / `reject_approval` dispatch in
  `agent_monitoring/api.py` gains a branch for the new `approvals.type` that enqueues it.
- No schema change — the new approval type is a string value and the assessment rides in the
  existing `approvals.patch_data` column (the `create_patch_approval` precedent). **No Alembic
  migration**, so no collision with the D2/D3 revisions.
- Scope is the **GitHub PR path only**. The push path is a reindex (no human decision) and the
  ADO ticket path enqueues `plan`, whose output already flows into the `feature_spec_build` gate
  downstream ([phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md)).
- Does not decide: GitHub Check Runs / commit statuses, PR-comment-driven approval (`/approve` in
  a PR thread), per-persona routing of a PR review, or the P7 identity reconciliation.

## Amendment (2026-09-08) — decision 4's unassigned gate is narrowed by ADR 0083

[ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
§5 opens a second producer of `pr_review` rows routed to the **`sre_ops`** persona slot (the ADR 0074
pattern) for T3 escalations — phase-b/33 built that form, while phase-b/28 built the unassigned
member-open form decided here. A new `pr_review` consumer should pick deliberately between the two
routings; "the gate has no persona" is no longer the only shape.

## Amendment (2026-09-17) — decision 4's member-open gate is superseded by ADR 0151

[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 gives the `pr_review` gate to the **Tech Lead** (dossier-less, so the org-scoped Tech Lead slot), with
the org admin as substitute. The comment it posts goes through the one GitHub App with
*Pull requests: write* ([ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) §1–§2).
Decided, not built (unit R19).

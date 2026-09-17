# 0001. Dashboard is the primary HITL decision surface; PR stays synced as secondary

**Status:** Accepted — the PR-sync mechanism is narrowed by [0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md): nothing posts to a PR before a human decision, and the decision writes one sticky comment — no commit status, check run, or draft→ready transition. Dashboard primacy stands (see the amendment at the end).
**Date:** 2026-08-22

## Context

The wedge's earlier framing ([status/current-implementation.md](../status/current-implementation.md) § Direction)
explicitly said "no dashboard... required to prove the concept" and treated PR comments / fix PRs as
the entire human-in-the-loop surface. Since then, a real dashboard was built
(`agent_monitoring/frontend/` — run history, approval inbox, pipeline-stage view) and the product
vision expanded from "company brain" to full plan→build→approve→merge execution with named personas
making decisions. Leaving PR comments as the primary decision surface doesn't scale to eight distinct
personas (a Business Stakeholder or UX Designer has no reason to live in GitHub's PR UI), and a
scattered set of approval mechanisms (dashboard forms, `gh pr` commands, PR comments) risks the
dashboard and the PR disagreeing about what was actually decided.

## Decision

The dashboard is the primary place every persona makes a decision (approve a patch, a PR, eventually
a spec, scope, or test-coverage sign-off). GitHub PRs are kept in sync — dashboard approvals write
back as PR comments/status checks/draft→ready transitions — but a PR-side action is not itself
authoritative. CLI/PR remains a valid execution and audit log, not a competing decision surface.

## Consequences

- Every new approval type (spec approval, scope approval, test-coverage gate, UX sign-off) is built as
  a dashboard screen against the existing `ApprovalItem` model
  ([08-crosscutting-concepts.md](../architecture/08-crosscutting-concepts.md)), not as a new PR-comment
  convention.
- The dashboard needs to gain auth before any of this is exposed beyond a single trusted operator —
  today it binds to `127.0.0.1` only ([02-constraints.md](../architecture/02-constraints.md)).
- Reverse sync (a human commenting directly on the PR reflecting back into the dashboard) is
  explicitly not built yet — tracked as a gap, not silently assumed to work.
- This does not deprecate `agent-cli`'s existing subprocess-based commands; they remain the CI/headless
  path and still write to the same approval store.

## Amendment (2026-09-08) — the PR-sync channel is narrowed by ADR 0064; dashboard primacy stands

[ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) replaced
this ADR's sync-channel mechanics for hosted PR-triggered runs: a run posts **nothing** to the PR until
a human decides, and the decision writes **one idempotent sticky comment** (the approve assessment, or
[ADR 0013](0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)'s blocker) — **no commit status, no
Check Run, no draft→ready transition**, which would make the platform a merge-blocking authority. This
ADR's surviving core — the dashboard (today the hosted app's approval inbox) is the primary decision
surface and a PR-side action is never authoritative — is unchanged. Architecture prose that still
describes comment/status-check/draft→ready write-back on every approval predates 0064 and defers to it.

## Amendment (2026-09-17) — approving a merge gate no longer merges

[ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§4: the Tech Lead's approval is recorded in the app; the merge happens in GitHub under the customer's
own branch rules. Our GitHub App holds no *Contents: write*. Decided, not built (unit R19).

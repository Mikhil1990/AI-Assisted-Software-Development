# 0013. Rejecting an approval pushes a blocking comment back to the PR

**Status:** Accepted — **built** (phase-d/08 `tasks/02`, unit P4, 2026-08-24; also carried by R11's `pr_review` gate per [0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md))
**Date:** 2026-08-22

## Context

Per [approval-model.md](../product/approval-model.md)'s state machine, an approval push to the PR
(comment/status-check/draft→ready) is built; rejection is not symmetric — today it persists a reason
and stops the pipeline, but nothing is written back to GitHub. Scenario G in
[06-runtime-view.md](../architecture/06-runtime-view.md) names this directly: "nothing is written
back to the PR (approval pushes to GitHub; rejection doesn't)." A reviewer working from PR habit
cannot tell a rejected patch from one nobody has looked at yet — this was Open Question #1 in
approval-model.md.

## Decision

Rejecting an approval pushes a comment back to the PR marking it as a blocker — the same PR-sync
channel an approval already uses (per [ADR 0001](0001-dashboard-first-hitl-with-pr-sync.md)), not a
new one. The rejection reason is included in the comment. This makes rejection visible to anyone
reading the PR, without requiring them to check the dashboard.

Explicitly not decided by this ADR (left as open questions in
[approval-model.md](../product/approval-model.md)): whether a rejection marks the **run** as failed,
whether a rejection reason should regenerate a revised artifact, or delegation/expiry semantics. This
ADR resolves only "does rejection reach the PR."

## Consequences

- `agent_monitoring/api.py`'s reject handler needs a PR-comment write-back, symmetric to the approval
  path's existing GitHub sync.
- The comment should read as a blocker (e.g. a clearly negative/blocking status), not merely
  informational — a reviewer scanning the PR should be able to tell rejection apart from silence at a
  glance.
- Does not by itself close a PR, request changes via the GitHub review API, or block merge at the
  platform level — those are larger decisions left open in approval-model.md's remaining questions.
- Tracked as not-yet-built in [status/not-built.md](../status/not-built.md).

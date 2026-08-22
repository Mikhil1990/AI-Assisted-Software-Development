# 0001. Dashboard is the primary HITL decision surface; PR stays synced as secondary

**Status:** Accepted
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

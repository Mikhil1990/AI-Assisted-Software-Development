# 11. Risks and Technical Debt

*arc42 section 11. Consolidates open questions and known gaps already tracked elsewhere in this repo
— this section indexes them against the current architecture rather than duplicating the discussion.*

## Product-cycle personas have no dashboard gate yet

The dashboard's approval inbox today only serves the dev-side path (Developer/Tech Lead approving
patches and PRs). None of Product Manager's spec approval, Business Stakeholder's scope approval,
Domain Expert's clarification loop, QA's test-coverage gate, or UX Designer's diff review exist as
dashboard screens — see [../product/hitl-decision-model.md](../product/hitl-decision-model.md) for
exactly which. This is the concrete, immediate gap between the new product vision and what's built,
not a hypothetical future concern.

## Dashboard/PR sync is one-directional

Dashboard approvals push to GitHub (comments/status checks); nothing reflects a PR-side action (e.g.
a human commenting directly on the PR) back into the dashboard. Per
[ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md), the dashboard is meant to be
authoritative, so this is a lower-severity gap than it would be under a PR-first model, but it means a
reviewer who works from GitHub habit today can silently diverge from the dashboard's record.

## No auth on the dashboard

Binds to `127.0.0.1` only; fine for a single trusted operator, not fine the moment a second real
persona (e.g. an external tester's Product Manager) needs their own login. Must be built before the
dashboard is exposed beyond localhost.

**Owned as of 2026-08-23** by [phase-d/01 — Accounts, Organizations & Repo
Connections](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md), per
[ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md). It stops being
standing debt and becomes a scheduled deliverable — but the spec has unanswered blocking decisions
(identity provider, and whether the hosted app executes agents or only observes them), so nothing is
buildable yet. This one gap also blocks [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md),
[phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md) and
[ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)'s hosted HITL gate.

## Native Claude Code skill runs don't appear in dashboard history

The 2026-08-12 native SDK skill rewrite (`change-impact`/`code-correction` invoked directly as Claude
Code skills) means those runs bypass `agent-cli`'s instrumentation — only the subprocess-based
`agent-cli impact`/`correct` paths write to the dashboard's run history. Accepted while usage is low;
becomes a real gap once native invocation is the common path.

## Monetization and MCP distribution are unresolved

No pricing model is written down; whether Change Impact/Incident Learning/Code Correction should also
ship as MCP tools (not just Claude Code skills) is undecided. Full discussion:
[../vision/objective.md](../vision/objective.md) § Open Questions.

## No RBAC — any caller can resolve any approval

Distinct from "no auth" above. Even once a login exists, nothing in the approval store records
*which persona* an item belongs to or *who* resolved it: the `approvals` table has `type`, `status`,
`reason`, and timestamps, but **no persona column and no `decided_by`**. Persona routing per
[ADR 0003](../decisions/0003-persona-based-approval-routing.md) is therefore a documentation
convention, not something the system enforces or audits. See
[../product/approval-model.md](../product/approval-model.md).

## The hosted webhook path has no HITL gate

[06-runtime-view.md](06-runtime-view.md) Scenario E posts a PR comment and records a run, but no
human is waiting in a dashboard — it is analysis-and-report, while the local path is
analysis-and-gate. Two flows with different human contracts now exist under one architecture, and
[ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md) does not say which one wins for a
hosted tenant.

**Decided 2026-08-22, not yet built:** [ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)
resolves which model wins — the hosted path gates on the same dashboard approval the local path does.
Blocked on dashboard auth (below) before it can be built for a real hosted tenant; tracked in
[status/not-built.md](../status/not-built.md).

## Rejection is terminal with no downstream effect

Rejecting persists a reason and safely stops the pipeline, but nothing pushes it to the PR, marks
the run, or regenerates from it — see [06-runtime-view.md](06-runtime-view.md) Scenario G. The
`reason` field is collected for a Feedback Intelligence consumer that exists only as a vision spec.

**Decided 2026-08-22, not yet built:** [ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)
resolves the PR-write-back half of this — rejection pushes a blocking comment to the PR, symmetric to
approval's existing write-back. Marking the run and regenerating from the reason remain open
questions in [product/approval-model.md](../product/approval-model.md). Tracked in
[status/not-built.md](../status/not-built.md).

## Stale `codebase-map.json` degrades every score silently

The map is a build artifact with no freshness check. Every deterministic score, blast radius, and
keystone flag derives from it, so a map generated weeks ago produces confidently wrong numbers with
no warning — and those numbers are exactly what a persona is asked to trust.

## Postmortems can be silently inert

A postmortem without YAML frontmatter is skipped with a log warning. A team can accumulate incident
history that never once reaches Change Impact Analysis and get no feedback that it isn't working.

## Cost and token data is received and discarded

`ResultMessage.total_cost_usd` and `.usage` come back from the SDK on every call and are dropped.
This is the cheapest unmeasured thing in the system and it blocks every cost question in
[10-quality-requirements.md](10-quality-requirements.md) § Numbers still owed.

## Orchestrator and docs-bridge are newer than most of this description

`agent_core/orchestrator.py` (job queue, `RepoLock`, `JobWorkerPool`) and
`agent_core/context/docs_bridge.py` are documented in
[08-crosscutting-concepts.md](08-crosscutting-concepts.md) and
[05-building-block-view.md](05-building-block-view.md) but are not yet reflected in the older
diagrams or in [../status/current-implementation.md](../status/current-implementation.md)'s
connector tables.

## Other tracked gaps (not re-litigated here)

- RBAC/multi-user, notification SLA tracking, cost/token capture, prompt-version stamping — see
  [roadmap/implementation-plan.md](../roadmap/implementation-plan.md) § Phase B v2+.
- Tenant switcher (dropdown of known tenants) — `RunList.tsx` has a text filter, not a switcher; no
  `GET /api/tenants` endpoint yet.
- Docs↔Code Bridge Index (Phase C) — deliberately not built until a concrete failure case justifies it.
- "Proven itself" threshold for the wedge is left undefined — every long-term-phase item is gated on
  "once the wedge has real users" with no concrete N.

## What this architecture explicitly does not attempt

Per [04-solution-strategy.md](04-solution-strategy.md), generic multi-step code generation competing
head-on with Devin/Cursor/Sourcegraph/CodeRabbit is deliberately out of scope — Feature Planning/Build
are scoped narrow (single-repo, draft PR only, human approves) by design, not as an accepted
shortcoming.

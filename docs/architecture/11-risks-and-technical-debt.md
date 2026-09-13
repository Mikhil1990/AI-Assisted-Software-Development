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

## No auth on the dashboard — resolved 2026-08-23

**Closed** by [phase-d/01 — Accounts, Organizations & Repo
Connections](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) task
02: every `/api/*` route requires a real OIDC session cookie or bearer PAT (`agent_monitoring/auth.py`).
Every accessor requires the caller's `org_id` as a positional argument (task 01, D10) — no client can
name another tenant's data via a query parameter any more. **phase-b/12 (2026-08-29) then deleted the
`local` no-login mode outright** — there is no configuration left that serves `/api/*` unauthenticated. Verified against a real OIDC provider
(Dex, containerized) end to end. See
[phase-d-implementation-log.md](../status/phase-d-implementation-log.md) for the session record.

**Task 03 closed the screens**: sign-in, org rename, members/invites, connected repos, and API token
screens all now exist in the SPA (`App.tsx` waits on `GET /api/me` before rendering, shows a sign-in
screen on 401). **Still not closed**: an org switcher (see "Org switcher" below — creating a second
org from Settings does not let a session switch into it) and persona-level RBAC within an org (see
"No RBAC" below, and [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md),
which this unblocks now that a second real signed-in identity can exist). [ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)'s
hosted HITL gate was **built 2026-08-31** (unit R11 / phase-b/28); [phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md)
is similarly unblocked.

## Native Claude Code skill runs don't appear in dashboard history

The 2026-08-12 native SDK skill rewrite (`change-impact`/`code-correction` invoked directly as Claude
Code skills) means those runs bypass `agent-cli`'s instrumentation — only the subprocess-based
`agent-cli impact`/`correct` paths write to the dashboard's run history. Accepted while usage is low;
becomes a real gap once native invocation is the common path.

## Monetization and MCP distribution are unresolved

No pricing model is written down; whether Change Impact/Incident Learning/Code Correction should also
ship as MCP tools (not just Claude Code skills) is undecided. Full discussion:
[../vision/objective.md](../vision/objective.md) § Open Questions.

## No RBAC — any member of an org can resolve any of that org's approvals

Distinct from "no auth" above, which is now resolved. A login exists and `approvals.tenant_id`
scopes every read/write to the caller's own org (no cross-org access), but nothing in the approval
store records *which persona* an item belongs to or *who* resolved it: the `approvals` table has
`type`, `status`, `reason`, and timestamps, but **no persona column and no `decided_by`**, and D6
deliberately ships no role column on `org_members` — every member of an org has identical standing.
Persona routing per [ADR 0003](../decisions/0003-persona-based-approval-routing.md) is therefore
still a documentation convention, not something the system enforces or audits, within an org. See
[../product/approval-model.md](../product/approval-model.md) and
[phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md).

## The hosted webhook path has no HITL gate — RESOLVED 2026-08-31 (unit R11 / phase-b/28)

Historically [06-runtime-view.md](06-runtime-view.md) Scenario E posted a PR comment and recorded a
run with no human waiting in a dashboard — analysis-and-report, while the local path was
analysis-and-gate. Two flows, two human contracts, one architecture.

**Resolved** by unit R11 / [phase-b/28](../constitution/specs/phase-b/28-hosted-webhook-hitl-gate/spec-plan.md)
([ADR 0064](../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md),
implementing [ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)): the
`impact-pr` job now parks at a `pr_review` approval and posts nothing to the PR until a member
approves or rejects it; the decision enqueues an `impact-pr-publish` job that posts the one sticky
comment. The gate is **advisory** — no Check Run, no commit status, no merge block (ADR 0064 §3).

**Residual, tracked as unit P7:** the `impact-pr` job's `org_id` is the Model B `tenant_id`; a gate
whose tenant does not resolve to a real hosted `org_id` is created but appears in no member's inbox.
The assessment is preserved in the run record and the approval payload.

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

## Pre-pilot hardening — eight resolved 2026-09-13, the rest still open

An external review before X2/X1 found these. Detail and verification output:
[deployment.md](../status/deployment.md) § 2026-09-13.

- **Resolved** — `POST /api/jobs` ran any `agent-cli` action with any `argv` for any org member's PAT;
  now limited to `impact-pr`/`reindex-push`/`plan` and `--initiated-by` is refused.
- **Resolved** — Code Correction and Track C's `open_draft_pr` staged the whole working tree with
  `git add -A`; both now stage only the paths the patch / `file_edits` touch.
- **Resolved** — jobs left `running` by a restarted worker stayed that way forever and blocked their
  org's per-tenant slot; the pool now fails them on start. **Assumes one pool per DB** — true of the
  hosted B1 today; a second instance, a slot swap, or `agent-cli worker` beside `serve` on one DB
  would fail the other pool's live jobs.
- **Resolved** — SQLite `claim_next_job` read the connection-cumulative `total_changes`, so a lost
  claim could still return the job and run it twice.
- **Open** — no rate limiting on the API, and no upper cap on `limit` query parameters.
- **Open** — Postgres `claim_next_job` counts running jobs, then claims, without a lock: two pools
  can both pass the concurrency check.
- **Open** — nothing checks that `gh` is installed and authenticated before a run reaches PR creation.
- **Open** — the webhook bundle packaging still lacks its live deploy (phase-b/19 `tasks/03`).
- **Resolved** — Alembic's `fileConfig` (`agent_monitoring/migrations/env.py`) disabled every logger
  that already existed when the first migration ran, `agent_core.orchestrator`'s included; now called
  with `disable_existing_loggers=False`.
- **Resolved** — `_webhook_queue.py::enqueue_webhook_job` had no logger; a `HostedClientError` from
  `post_job` (network failure, timeout, rejected PAT, hosted-API 5xx) propagated out of all three
  cloud adapters with nothing logged anywhere in the chain. Now wrapped in `try/except Exception`,
  `logger.exception(...)`, re-raise — one fix at the shared root covers all three adapters and both
  enqueue paths.
- **Resolved** — `agent_core/integrations/github_pr.py` raised `RuntimeError` on every git/gh failure
  with no logger; callers (`cli/pipeline.py`, `cli/infra.py`) have no try/except around the call, so
  the only trace was the raw traceback in a job's captured stdout/stderr. Now each raise site logs
  the same message via `logger.error(...)` before raising.
- **Resolved, retiring the "remaining limit" note above** — `alembic.ini`'s `[logger_root]` was
  `level = WARN`; once the first migration ran, every app logger without its own `setLevel` (all of
  them) inherited `WARN` from the root for the rest of the process, dropping INFO-level app logs
  (job starts, orchestrator lifecycle) for good. Now `level = INFO`. `[logger_sqlalchemy]` stays
  `WARN` (unchanged — SQL-statement-per-line noise, not wanted).

## Other tracked gaps (not re-litigated here)

- RBAC/multi-user, notification SLA tracking, cost/token capture, prompt-version stamping — see
  [roadmap/implementation-plan.md](../archive/roadmap/implementation-plan.md) § Phase B v2+.
- Org switcher (dropdown for a user who belongs to more than one org) — `RunList.tsx`'s client-chosen
  tenant text filter was removed in phase-d/01 task 02 (it let a caller name another tenant; the org
  now comes only from the caller's credential). `GET /api/orgs` lists the identity's orgs, and
  Settings (task 03) can create an additional one, but nothing switches a session's active org —
  the session cookie's `org_id` is fixed at sign-in and re-login always resolves the caller's oldest
  membership. Tracked as [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)
  D4 ("org switcher, or one org per login context?"), still open.
- Docs↔Code Bridge Index (Phase C) — deliberately not built until a concrete failure case justifies it.
- ~~`agent_monitoring/api.py::_write_guardrail_rule_locked` still runs `git checkout -b` against the
  live working tree...~~ **Closed 2026-09-06** (unit D9, `phase-d/18` `tasks/06`,
  [ADR 0097](../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md))
  by removing the path rather than hardening it: the guardrail writer no longer touches a working
  tree at all — no branch, no commit, no push, no `gh pr create` — it appends the approved rule to
  the hosted repo profile instead.
- "Proven itself" threshold for the wedge is left undefined — every long-term-phase item is gated on
  "once the wedge has real users" with no concrete N.

## What this architecture explicitly does not attempt

Per [04-solution-strategy.md](04-solution-strategy.md), generic multi-step code generation competing
head-on with Devin/Cursor/Sourcegraph/CodeRabbit is deliberately out of scope — Feature Planning/Build
are scoped narrow (single-repo, draft PR only, human approves) by design, not as an accepted
shortcoming.

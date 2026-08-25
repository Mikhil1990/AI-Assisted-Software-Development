# 0026. The GitHub PR webhook enqueues instead of running inline

**Status:** Accepted
**Date:** 2026-08-26

## Context

[ADR 0024](0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) made the ADO Boards
webhook the job queue's first automatic submitter, and named the GitHub PR webhook path as an
explicitly deferred follow-on: "the three cloud webhook adapters (GitHub-triggered) still call
`handle_request()` synchronously ... converting them is a separate, not-yet-scheduled piece of
work." That gap meant a PR-opened event ran Change Impact Analysis synchronously inside the webhook
request and posted a sticky PR comment, with no `enqueue_job()` call — the run never appeared in
Fleet View, the Approvals inbox, or any other job-queue-backed surface Phase D built, even though
Phase D's own blocker (dashboard auth) was resolved in phase-d/01.

[ADR 0012](0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) separately decided the *eventual*
shape for this path: not just enqueue-and-report like ADO's `plan` job, but "analysis-and-gate" —
pause on a dashboard approval before anything consequential happens (patch apply, PR merge), the
same as the local flow. That is a materially larger piece of work (a pending-approval-then-resume
flow) than this session scoped, and Model B currently has no patch/push step — it is analysis-only,
so ADR 0012's "before anything consequential happens" trigger does not fire yet. The user, presented
with this trade-off, chose the minimal enqueue now, deferring the HITL-gate shape rather than
building it in the same session.

There was also no existing `agent-cli` subcommand able to replay the webhook's steps 4-7 (GitHub App
installation-token exchange, tenant-scoped `codebase_map_uri`/`constitution_uri` fetch, sticky PR
comment) as a subprocess — `agent-cli impact` only operates on a local checkout (CI mode). Passing
Model B's `TenantRegistry.tenant_id` through as the job queue's `org_id` (as ADR 0024 already does
for the ADO path — `jobs.tenant_id` carries no foreign key to Phase D's `orgs` table) is reused here
rather than re-litigated.

## Decision

`GitHubWebhookHandler.handle_request` (`cloud_deployment/agent_serverless/adapters/azure_functions.py`)
validates the signature, filters the action, and resolves the tenant, then calls
`enqueue_job("impact-pr", argv, org_id=tenant_config.tenant_id)` — the same function and call shape
ADR 0024 established, extended from the ADO Boards path to this one. It returns as soon as the job is
queued; it no longer runs the pipeline inline.

The pipeline itself (steps 4-7 of the old inline flow) was extracted into
`agent_core/pipeline.py::run_model_b_pr_pipeline` — moved out of `cloud_deployment` and into
`agent_core` because `agent_core` may not depend on `cloud_deployment` (`cloud_deployment` depends on
`agent_core`, never the reverse — [02-module-graph.md](../constitution/product/map/02-module-graph.md)
§Layers), and the new `agent-cli impact-pr` subprocess (`agent_core/cli.py::cmd_impact_pr`) needs to
call it directly. `agent-cli impact-pr` re-derives the tenant from `--tenant-id` via a new
`TenantRegistry.lookup_by_tenant_id`, since the webhook handler already resolved it once and that
resolution shouldn't happen twice with two chances to disagree.

This closes Phase 1 spec 07's item 12 gap (cited in ADR 0024) for the GitHub-triggered path
specifically. It does **not** implement ADR 0012's HITL gate — that remains open, tracked below.

## Consequences

- A PR-opened/synchronize/reopened event now appears in Fleet View, the Approvals inbox's underlying
  activity feed, and other job-queue-backed surfaces, the same way `onboard-repo` and `plan` jobs do.
- The webhook response can no longer report the Change Impact result synchronously — it reports
  `"queued"` with a `job_id` only, matching ADR 0024's ADO precedent. Any caller relying on the old
  synchronous `comment_action`/`report` fields in the webhook's own HTTP response breaks; the sticky
  PR comment itself is unaffected (still posted, just asynchronously by the `impact-pr` job).
- `GitHubWebhookHandler.__init__` no longer takes a `history_engine` parameter — run tracking
  (`AgentHistoryEngine.start_run`/`complete_run`) moved into `run_model_b_pr_pipeline`, executed by
  the subprocess rather than the request handler. No caller constructed the handler with an explicit
  `history_engine`, so this is not a breaking change to any known call site.
- **Explicitly deferred, not resolved:** ADR 0012's dashboard HITL gate for this path. Model B stays
  analysis-and-report (sticky comment), not analysis-and-gate, until that follow-on is scoped and
  built — tracked in [status/not-built.md](../status/not-built.md). Building it will mean the
  `impact-pr` job creates a pending `approvals` row and pauses before any future patch/push step,
  mirroring the local approve-then-resume flow, rather than completing to a sticky comment.
- **Explicitly deferred, not resolved:** whether Model B's `TenantRegistry.tenant_id` and Phase D's
  `org_id` (monitoring DB `orgs` table) are the same identity space. This ADR reuses ADR 0024's
  existing pass-through rather than reconciling it — if a Model B tenant's `tenant_id` does not
  correspond to a real Phase D `org_id`, the job is orphaned to a non-existent org in the same way an
  ADO-sourced job already can be.
- Supersedes nothing. Extends ADR 0024's pattern to a second webhook family.

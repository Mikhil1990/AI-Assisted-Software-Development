# 0059. Webhook handlers enqueue payload-only; enrichment runs in the worker

**Status:** Accepted — Amended by [0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md) — §2 (the worker fetches the ADO ticket) and §4's ADO sentence are retired; §1, §3 and the rest of §4 stand.
**Date:** 2026-08-30
**Builds on:** [0024](0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) /
[0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
(every handler validates → filters → resolves tenant → enqueues; the pipeline runs in the
worker), [0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(R3 is Role A only — the inbound receiver — and R3's de-blocking must land as a shared pattern,
not an ADO-specific patch), [0058](0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md)
(the receiver is two handler classes / three trigger roles).
**Unblocks:** unit **R3** — spec
[phase-b/20](../constitution/specs/phase-b/20-webhook-request-path-deblocking/spec-plan.md).

## Context

ADRs 0024/0026 moved the *pipeline* (token exchange, diff fetch, PU→CIA, sticky comment;
Feature Planning) out of the webhook request path into a queued `agent-cli` job. They did not
move the **enrichment I/O the handler still does before it can enqueue**:

- `AdoBoardsWebhookHandler.handle_request` calls `agent_core.integrations.ado_boards.get_ticket`
  — a synchronous Azure DevOps REST call (`requests.get`, 30 s timeout) — to turn a work-item id
  into the `--request` text it enqueues.
- `GitHubWebhookHandler._handle_push` opens a monitoring-DB connection and runs
  `find_repo_connections_by_remote_url` (query), then per match `record_repo_connection_push_seen`
  (write) + `create_job` (write), because it fans one push out to one reindex job per connected
  org and cannot know those orgs without the lookup.
- `GitHubWebhookHandler.handle_request` (the PR path) already enqueues identifiers only — tenant
  resolution is an in-memory scan of a JSON file loaded once at construction. No request-path I/O.

If the ADO call or the DB is slow, the function invocation is held open, the sender's delivery
times out, and GitHub/ADO retry — duplicate jobs. The sender's retry policy, not ours, then
decides what happens when we are slow.

The catalog's R3 entry and ADR 0057's checklist item 4 require the fix to be a **reusable
"enqueue with payload-only, enrich in the worker" pattern** every current and future handler
(Track C, A1, A2) uses.

## Decision

**A webhook handler's synchronous responsibilities are exactly: authenticate, parse, filter,
resolve the tenant from payload fields only, and make one enqueue call. Every external API
fetch and every database query or write beyond that single queue insert happens in the
dispatched `agent-cli` worker.**

Specifically:

1. **One shared enqueue path.** `cloud_deployment/agent_serverless/adapters/_webhook_queue.py`
   exposes `enqueue_webhook_job(action, argv, *, org_id)` — a thin, documented wrapper over
   `agent_core.orchestrator.enqueue_job` — and the sentinel `WEBHOOK_FANOUT_ORG = "_webhook"`
   for the one case (push) where the real org is not knowable before the worker's lookup. All
   three handlers call it; Track C / A1 / A2 handlers call it too rather than re-deriving the
   contract.

2. **ADO: the worker fetches the ticket.** The handler enqueues `plan` with the work-item
   *reference* (`--from-ticket --ticket-key <id> --ticket-provider ado --ado-organization <org>
   --ado-project <project> --ticket-url <url>`), never the ticket body. `cmd_plan` gains a
   `--from-ticket` branch that calls `get_ticket`, builds the request text (including the D5
   thin low-confidence prefix — that logic moves from the handler to `cmd_plan`), and otherwise
   proceeds exactly as the `--request` path. The existing `--request` / `--request-file`
   callers (Model A CI, `SchedulerLoop`) are unaffected — the mutually-exclusive group's
   `required=True` is relaxed and the "no request source" case is rejected in the function with
   a non-zero exit, the same outcome as before.

3. **Push: the worker resolves connections and fans out.** A new thin subcommand
   `agent-cli reindex-push --repo-full-name <owner/repo>` runs
   `find_repo_connections_by_remote_url` + `record_repo_connection_push_seen` +
   `_enqueue_reindex_job`'s job shape, per matching connection. `_handle_push` enqueues exactly
   one `reindex-push` job under `WEBHOOK_FANOUT_ORG` and returns. A push that matches no
   connection is **not an error** — `reindex-push` exits 0 with a "nothing to reindex" message,
   mirroring today's `200 ignored`.

4. **Enrichment failure fails the job with captured stderr — no new terminal status.** An ADO
   ticket 404 / API error raises out of `get_ticket`, `cmd_plan` exits non-zero, and the
   orchestrator records the job `failed` with the captured stderr (`_run_job`'s existing
   behavior). A hung ADO call is bounded by the job's existing `timeout_seconds` budget
   (`timed_out`). The `jobs` table gains **no** `enrich_failed` status — that would be a
   two-backend migration plus a status-vocabulary change across `phase-d/05` and `Activity.tsx`
   for a distinction the captured error text already carries.

## Consequences

- **Easier:** the receiver bundle (unit R1 / ADR 0058) needs no outbound network egress beyond
  the queue write in the request path; a slow ADO board or a slow DB can no longer time out a
  webhook delivery; the pattern is set once for A1/A2/Track C.
- **The PR path is already compliant** and changes only cosmetically (routing its existing
  enqueue through `enqueue_webhook_job`).
- **`reindex-push` is a new `agent-cli` surface** — recorded in `map/05-surface-map.md` and
  `map/01-feature-map.md`; it is worker-facing only (enqueued, never a first-class operator
  command) and takes no credentials.
- **A push now always enqueues one job**, even for an unconnected repo, where before it
  short-circuited to `200 ignored` with no row. The extra row is a fast no-op job; the trade is
  a bounded request path.
- **`WEBHOOK_FANOUT_ORG = "_webhook"`** is a reserved org id. It only ever labels the outer
  fan-out job; every reindex job `reindex-push` then enqueues carries the real `org_id`.
- **Deferred / ruled out** (each needs a new ADR): a dedicated `enrich_failed` job status;
  moving the PR path's tenant-registry read anywhere (it is not blocking); a generic
  "webhook payload" job type that defers action selection to the worker.

## Amendment (2026-09-28) — ADR 0226 retires the ADO ticket chain

[0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md): work enters only through the web app and Claude Code. The ADO ticket chain (`/ado-webhook`,
`AdoBoardsWebhookHandler`, `plan --from-ticket`, the ticket `feature_intent` mint, the spec
write-back, the ADO Boards client, the lookup by ADO project) is removed. The parts of this ADR that
describe it are historical; everything else here stands.

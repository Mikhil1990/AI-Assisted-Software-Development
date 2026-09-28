# 0024. Ticketing webhook intake is the job queue's first automatic submitter

**Status:** Superseded by [0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md) — the ADO ticket intake it made the first automatic submitter is retired.
**Date:** 2026-08-24

## Context

[Phase 2 spec 03 — Ticketing Intake](../constitution/specs/phase-2/03-ticketing-intake/spec-plan.md)'s
Decision 4 asked whether the ADO Boards webhook receiver should call
`agent_core/orchestrator.py::enqueue_job()` when a ticket reaches its trigger state, or run
Feature Planning synchronously inside the request handler for now.

Recon for this session confirmed `enqueue_job()` has exactly one caller in the codebase today —
`agent_core/cli.py:1044`, a manual CLI invocation. Nothing submits to the queue automatically.
[Phase 1 spec 07 — Serverless Webhook Adapters](../constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md)
is built and shipped, but its own scope table documents this exact gap as unresolved (item 12:
"Webhook runs submit to the job queue instead of running synchronously... Adapters still call
`handle_request()` inline per request"). [Phase 4 spec 03 — Scheduled Audit Runner](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
is blocked on the same gap from the other direction (a scheduler that needs somewhere to submit
work). Because the answer here sets the pattern at least two other specs would otherwise have to
re-derive, it is recorded as an ADR rather than a line in phase-2/03's own Verified Decisions.

## Decision

The ADO Boards webhook receiver submits via `enqueue_job("plan", argv, tenant_id=..., timeout_seconds=...)`
— the same function and call shape `agent_core/cli.py` already uses — rather than calling Feature
Planning inline. `JobWorkerPool` (already running inside `agent-cli serve`, per
[ADR 0023](0023-digest-scheduler-is-a-thread-in-the-existing-process.md)'s description of the same
process) picks the job up and dispatches it; the webhook handler's job is signature validation,
trigger filtering, and normalization into a `Ticket`, then one `enqueue_job()` call. It returns as
soon as the job is queued — it does not wait for planning to finish.

This is reuse, not new infrastructure: no new queue, no new worker, no new dependency. It is the
first *caller* of an existing mechanism from a webhook context, not a new mechanism.

## Consequences

- Phase 1 spec 07's item 12 gap is closed by this spec, for the ADO Boards path specifically — the
  three cloud webhook adapters (GitHub-triggered) still call `handle_request()` synchronously and
  are unchanged by this decision; converting them is a separate, not-yet-scheduled piece of work.
- Phase 4 spec 03 (Scheduled Audit Runner) can cite this ADR when it needs to submit
  scheduler-triggered work to the same queue, instead of re-asking whether webhook/scheduler-style
  triggers are allowed to enqueue.
- The webhook response can no longer report planning's outcome synchronously — it reports "queued"
  only. Any user-facing confirmation of planning's result comes from write-back to the ticket
  (phase-2/03 Decision 3) or from the existing run-history surfaces, not the webhook response body.
- Supersedes nothing.

## Amendment (2026-09-28) — ADR 0226 retires the ADO ticket chain

[0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md): work enters only through the web app and Claude Code. The ADO ticket chain (`/ado-webhook`,
`AdoBoardsWebhookHandler`, `plan --from-ticket`, the ticket `feature_intent` mint, the spec
write-back, the ADO Boards client, the lookup by ADO project) is removed. The parts of this ADR that
describe it are historical. This ADR is wholly superseded.

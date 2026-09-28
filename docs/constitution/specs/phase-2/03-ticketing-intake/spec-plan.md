# Spec Plan: Ticketing Intake (Jira / ADO Boards / Linear)



**Status:** `built` · 2026-08-24 · tasks 01–03 all done and verified; ADO Boards only, not wired to a deployed HTTP endpoint **Superseded 2026-09-28 by [ADR 0226](../../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)** — the ADO ticket chain this spec built is removed; historical baseline only.

---

## Start here

The Ticketing Intake feature reads a ticket from a provider (currently ADO Boards), normalizes it, and triggers the planning pipeline via a webhook. It enqueues a job instead of running planning synchronously, then writes the generated spec back as a comment/attachment and links the resulting PR to the ticket. This eliminates manual copy‑paste, keeps provider‑specific fields out of core agent code, and ensures the spec is visible in the PM’s own tool.

---

## Review Notes

Nothing to review yet. When this is picked up, the first review question is whether the
`Ticket` normalization actually holds — a provider-specific field leaking into
`feature_planning.py` is the failure mode this spec exists to prevent.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D1 | Which provider first? | **ADO Boards** | Best repo-fit — this repo already has Azure integration (Azure MCP server, and the Azure Functions adapter built in [phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md)). Jira and Linear are deferred until ADO is proven end to end (Success Criteria item 4) |
| D2 | Which trigger state starts planning? | **A named status transition** (e.g. ticket moves to "Ready for Spec") | Matches this spec's own Functional Behavior example; a workflow-state signal, not an ad‑hoc label or comment‑parsing path |
| D3 | Is write-back in v1? | **Yes** — comment/attach the spec back to the ticket | Required to meet this spec's own Success Criteria item 2 ("the spec is visible to the PM in their own tool"); Implementation Plan step 8 and `tasks/03` already scope it |
| D5 | Quality floor for thin tickets | **Plan anyway, flag thinness** | Feature Planning already runs on plain language; no calibration data exists in this repo yet to set a numeric reject threshold, and an ask‑back loop would double this spec's v1 surface (a second write‑back path plus an answer‑detection mechanism) |
| D6 | PR↔ticket linkage scope | **In this spec** | The normalized `Ticket.key` is available at intake time; without threading it through, this spec would ship without meeting its own Success Criteria item 3 ("the resulting PR references the ticket") |

## Success Criteria

- [ ] A real ticket produces a spec plan without manual copy-paste
- [ ] The spec is visible to the PM in their own tool
- [ ] The resulting PR references the ticket
- [ ] Exactly one provider is implemented before a second is started

---

## Governing ADRs

- [0024-ticketing-webhook-is-first-auto-submitter-to-job-queue](../../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.

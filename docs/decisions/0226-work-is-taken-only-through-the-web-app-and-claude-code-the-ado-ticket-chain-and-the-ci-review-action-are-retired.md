# 0226. Work is taken only through the web app and Claude Code — the ADO ticket chain and the CI review action are retired

**Status:** Accepted — owner ruling 2026-09-28 (code-lane session, decision-first).
**Date:** 2026-09-28
**Supersedes:** [ADR 0024](0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) whole;
[ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §3
(the ticket ingress produces a `feature_intent`); the ADO clauses of
[ADR 0058](0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md) (the `POST /ado-webhook` route),
[ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) §2 and §4's ADO sentence (the worker fetches the ticket), and
[ADR 0060](0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
(`/ado-webhook` and the ADO Basic header on the catcher); narrows
[ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)'s R1
"all handlers" to the GitHub handler. **Leaves unchanged:** the rest of each of those ADRs, and
[ADR 0225](0225-a-ratified-persona-owes-only-the-documents-the-flow-produces-a-sign-off-persona-owes-no-packet.md)
(the `feature_intent` / `ux_intent` types stay registered; only the owed set was narrowed).

## Context

Work could reach the product through three initiation chains: the hosted intake (someone submits a
request in the web app), the developer chain (a developer drafts or advances work in their own
Claude Code and submits it — the only build executor, ADR 0149 §2), and the ADO ticket chain (an
Azure DevOps service hook on *Ready for Spec* enqueued `plan --from-ticket`, which fetched the
ticket, minted a draft `feature_intent`, planned, and wrote the spec back as a ticket comment). The
ticket chain was never deployed live (phase-b/19 `tasks/03` outstanding; the manifest said "none
deployed today").

Separately, `github_action/` shipped a customer-installed CI composite that ran `agent-cli review` /
`impact` on the runner with the customer's own model key and posted a sticky AI comment straight onto
every PR — no sign-off, no recorded decision, no app involvement. Its legitimate replacement is
built: the hosted `pr_review` gate (phase-b/28, [ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md))
holds the assessment in-app and publishes the one PR comment only after a human decides.

Owner rulings, 2026-09-28 (verbatim in request 04 `statements.md`): "i want to stick to submit request
from web app workflow others i think is not needed"; "developer chain is needed a user should be able
to submit their work from claude code"; the ticket chain is removable; "github action will post pr on
users repo then thats a issue"; the GitHub push webhook is kept "to keep product data updated"; "only
non useful things we need to remove".

## Decision

**Work enters the product through exactly two doors: a request submitted in the web app, and work
submitted from a developer's Claude Code. Nothing else creates work.**

1. **The ADO ticket chain is removed end to end.** The `/ado-webhook` route on all three cloud
   entry points and in `webhook-bundle.json` (with `ADO_WEBHOOK_AUTH_HEADER` / `ADO_TRIGGER_STATE`),
   `AdoBoardsWebhookHandler`, `agent-cli plan --from-ticket` / `--ado-organization` / `--ado-project`,
   the worker-side ticket fetch and request-text build, the ticket `feature_intent` mint, the spec
   write-back (`--ticket-provider` / `--ticket-thin`, whose only consumer it was), the ADO Boards client
   module, and the tenant lookup by ADO project (`TenantRegistry.lookup_by_ado_project`, the hosted
   tenant-config `?ado_project=` lookup, `find_org_id_by_ado_project` on both backends).
2. **`github_action/` is removed.** An ungated AI comment on a customer's PR is not a delivery
   surface this product offers; the hosted `pr_review` gate is.
3. **What stays, and why it is not an initiation door:**
   - The GitHub `/github-webhook` routes — the push leg (`reindex-push`) keeps product data fresh,
     the PR leg feeds the hosted `pr_review` gate. Neither creates planned work.
   - The org's `ado_organization` / `ado_project` settings, **relabelled as the Azure Pipelines
     connection**: the hosted pipeline read (DevOps / SRE, unit R20) uses them to read an org's Azure
     Pipelines. No migration. The Azure Pipelines reader keeps its token lookup (moved into
     `pipeline_query_azure.py` from the deleted Boards client).
   - `--ticket-key` / `--ticket-url` on `plan`: an optional reference a developer may pass so the task
     file's marker carries it through to the PR title. It fetches nothing and writes nothing back.
   - The `feature_intent` packet type (ADR 0225). With the ticket mint gone, its only remaining
     producer is the customer upload route (`POST /api/packets/upload`, ADR 0099 §5), which is a web-app door.
4. **Admission without the ingress exemption.** With ADR 0103 §3's producer path gone, `agent-cli
   plan` has no un-admitted branch: every run is admission-checked. The request-source chain is
   `--request-file` → `--request` → the Design-phase exemption (ADR 0217 §3) → error.

## Consequences

- phase-b/19 (webhook receiver packaging) stays `partial`: its remaining `tasks/03` (live deploy +
  a signed-webhook `200`) now covers the `/github-webhook` route only; nothing about the ADO route is owed.
  phase-b/20's ADO half and phase-2/03 (ticketing intake) are historical.
- A customer who wants Azure DevOps Boards tickets planned copies the ticket into a web-app request.
  Reopening a ticket door is a new ADR, not a revert of this one — it must say how the work lands in
  the web app's request model rather than beside it.
- ADR 0224's argv smoke shape `plan --from-ticket` no longer exists; the validator itself is
  unchanged and now refuses that argv like any other unknown flag.
- `agent-cli enqueue` (local-only dev tool, no hosted hook) is not an initiation door and is kept.

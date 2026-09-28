# 0060. The webhook catcher runs standalone in the customer's cloud; the queue and worker stay hosted

**Status:** Accepted — Amended by [0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md) — the catcher exposes `POST /github-webhook` only; `/ado-webhook` and the ADO Basic header are retired.
**Date:** 2026-08-30
**Builds on:** [0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(a run works from an ephemeral read-only clone; the hosted control plane orchestrates),
[0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md) /
[0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
(the handler's only job is authenticate → filter → resolve tenant → one enqueue call),
[0058](0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md)
(the receiver packages as one function per cloud).
**Resolves:** the Model B queue/worker topology open question in spec
[phase-b/19](../constitution/specs/phase-b/19-webhook-receiver-packaging/spec-plan.md) *Risks*.

## Context

The webhook receiver ("catcher") catches a GitHub / ADO event and drops a job on a queue; a
worker then does the real work (diff fetch, Product Understanding → Change Impact, sticky
comment). Packaging the catcher for a customer's cloud (unit R1) forced the question: for a
customer who self-hosts the catcher, **where do the queue and the worker run?**

Today the catcher calls `agent_core.orchestrator.enqueue_job`, which writes **directly to the
hosted monitoring database** (`agent_monitoring.db`). That is fine when the catcher runs on our
own infrastructure, but a catcher in a customer's cloud cannot reach that database, and giving it
database credentials across the internet is the wrong security posture.

The user's decision (2026-08-30): **minimise what the customer has to run and touch — the catcher
should be one tiny function that does not require the customer to stand up a queue or a worker,
and must not widen their security surface.**

## Decision

**Only the catcher runs in the customer's cloud. The job queue and the worker stay on the hosted
platform. The catcher enqueues by making one authenticated HTTPS call to the hosted API — it never
touches a database and holds no cloud credentials.**

Concretely:

- **What runs in the customer's cloud:** one function per cloud (ADR 0058), exposing
  `POST /github-webhook` and `POST /ado-webhook`. Nothing else — no queue, no worker, no database.
- **The catcher's entire security surface:**
  1. the inbound webhook-verification secrets (`GITHUB_WEBHOOK_SECRET`, the ADO Basic header) —
     used only to *reject* forged deliveries;
  2. one **scoped outbound token** (`AGENT_PLATFORM_PAT`) and the hosted URL
     (`AGENT_PLATFORM_API_URL`), used only to POST a queued job.
  It has **no** read access to the customer's cloud, **no** access to their source code, and
  makes **no** outbound call other than the single enqueue to our API.
- **The enqueue path changes from a direct DB write to an HTTP call.**
  `cloud_deployment/agent_serverless/adapters/_webhook_queue.py::enqueue_webhook_job` (R3's single
  enqueue seam) posts to a hosted endpoint (the existing `POST /api/jobs` shape, bearer PAT — the
  same authenticated-ingest pattern as `POST /api/runs` for native-skill runs, ADR 0044) instead
  of calling `orchestrator.enqueue_job`. When the catcher and the platform run together on our own
  infrastructure, the same code path may still resolve to a local enqueue — the seam decides.
- **The worker is unchanged** and runs on the hosted platform, fetching the customer's code with
  the GitHub App installation token exactly as it does now (ADR 0026). The customer's diff is
  pulled by *our* side, from GitHub, per-run and read-only — not pushed by the catcher.
- **Tenant resolution stays in the catcher** (in-memory `TenantRegistry` scan, ADR 0059) — it
  needs no database for that.

## Consequences

- **The customer runs one function and sets three env values** (`GITHUB_WEBHOOK_SECRET`,
  `AGENT_PLATFORM_API_URL`, `AGENT_PLATFORM_PAT`; ADO adds two). No queue, no worker, no DB, no
  cloud-permission grant to us for this path.
- **spec phase-b/19 VD1 changes:** the bundle env schema drops the `job-queue-persistence` group
  (`AGENT_MONITORING_DB_*`, `SUPABASE_DB_URL`) and gains `AGENT_PLATFORM_API_URL` +
  `AGENT_PLATFORM_PAT` in a new `hosted-enqueue` group. `webhook-bundle.json` and `map/05` §6.1
  are updated accordingly.
- **`tasks/02` gains one item:** route `enqueue_webhook_job` through an HTTP client
  (`agent_core.hosted_client`) rather than `orchestrator.enqueue_job`. Small — one function, the
  seam R3 already isolated.
- **`tasks/03`** no longer has to stand up per-customer queue/worker infrastructure — it deploys
  the catcher, points it at the hosted API with a scoped PAT, and verifies the round trip.
- **Deliberately not chosen:** running the queue + worker in the customer's cloud (more for the
  customer to operate, bigger bundle) and a customer-run worker container (middle option, still
  more moving parts). Either would need a new ADR to revisit — e.g. a customer contractually
  requiring that source never transit our infrastructure, which this path does not satisfy for the
  worker's read-only fetch.
- **ADR 0015 alignment:** the hosted platform still does not *execute* customer code — the worker
  runs read-only analysis from a per-run clone, which ADR 0015 already permits. This ADR places
  that worker on hosted infrastructure rather than the customer's; ADR 0015 allowed either.
- **Cross-org identity (`jobs.tenant_id` vs hosted `org_id`)** remains as ADR 0026 left it —
  unreconciled, tracked by unit **P7**; this ADR does not change it.

## Amendment (2026-09-28) — ADR 0226 retires the ADO ticket chain

[0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md): work enters only through the web app and Claude Code. The ADO ticket chain (`/ado-webhook`,
`AdoBoardsWebhookHandler`, `plan --from-ticket`, the ticket `feature_intent` mint, the spec
write-back, the ADO Boards client, the lookup by ADO project) is removed. The parts of this ADR that
describe it are historical; everything else here stands.

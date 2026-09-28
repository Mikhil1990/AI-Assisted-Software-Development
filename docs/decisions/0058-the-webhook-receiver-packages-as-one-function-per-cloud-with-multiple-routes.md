# 0058. The webhook receiver packages as one function per cloud, with multiple routes

**Status:** Accepted — Amended by [0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md) — the `POST /ado-webhook` route is retired; one function per cloud with a routes list stands.
**Date:** 2026-08-30
**Builds on:** [0036](0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)
(package the deploy gap once, covering three clouds — no per-cloud tiering),
[0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(R1 is the inbound receiver only; Track C's outbound cloud-access routes are additive to the
same deployable, never a second architecture),
[0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md) /
[0024](0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md)
(every handler validates → filters → resolves tenant → enqueues; the pipeline runs in the worker).
**Unblocks:** unit **R1** — spec
[phase-b/19](../constitution/specs/phase-b/19-webhook-receiver-packaging/spec-plan.md).

## Context

Unit R1 packages and deploys the inbound webhook receiver for Azure, GCP and AWS. The catalog's
R1 entry left one shape decision open: the receiver is **not** one handler — it is two handler
classes across three trigger roles —

| Trigger role | Handler | Auth scheme | Enqueues |
|---|---|---|---|
| GitHub PR `opened`/`synchronize`/`reopened` | `GitHubWebhookHandler.handle_request` | GitHub HMAC `X-Hub-Signature-256` | `impact-pr` |
| GitHub `push` to a branch | `GitHubWebhookHandler._handle_push` (same method, dispatched on payload shape) | same HMAC | `onboard-repo` reindex |
| ADO Boards work-item → trigger state | `AdoBoardsWebhookHandler.handle_request` | HTTP Basic `Authorization` header | `plan` |

— and packaging cannot be specified until it is decided whether that is **one function exposing
several routes** or **one deployment per trigger role**.

Repo evidence at decision time:

- The two GitHub roles **already share one handler and one HTTP route** — `handle_request`
  branches internally (`action is None and "commits" in event_data` → `_handle_push`).
- The three cloud entry points (`azure_functions.py::main`, `gcp_functions.py::main`,
  `aws_lambda.py::handler`) wire **only** `GitHubWebhookHandler`. `AdoBoardsWebhookHandler` has
  **no deployed HTTP entry point** (`map/05` — "enqueues only, no deployed HTTP entrypoint yet").
- ADR 0057 requires that a later Track C read-only query route be an *additive* case on the same
  deployable — "new use cases add a template, not an architecture" ([objective.md](../vision/objective.md)).

## Decision

**The webhook receiver deploys as one function/app per cloud, exposing multiple HTTP routes.**

- Each cloud target produces **one deployable unit** (an Azure Function App, one GCP Cloud
  Function, one AWS Lambda) exposing:
  - `POST /github-webhook` — `GitHubWebhookHandler`, GitHub HMAC, serving **both** GitHub trigger
    roles (the handler already dispatches internally).
  - `POST /ado-webhook` — `AdoBoardsWebhookHandler`, HTTP Basic. This route's per-cloud entry
    point does not exist yet and is **added** by R1 (spec phase-b/19 `tasks/02`), reusing the
    same thin request/response-shim pattern the GitHub entry points use.
- **Routes are a list, not a fixed set.** The packaging manifest (Verified Decision, phase-b/19)
  carries a `routes[]` array — each entry is `{path, handler, auth}`. Adding Track C's read-only
  cloud-query route later is one more array entry and its shim, on the **same** bundle and the
  **same** deploy — never a second function, never a second manifest schema, never a per-role
  deploy pipeline. The manifest schema must not name a "receiver" type or otherwise hard-wire the
  receiver-only assumption.
- **One deployment per trigger role is rejected.** It splits the two GitHub roles that already
  share code, triples the deploy/monitor/credential surface for no isolation benefit (all three
  roles do the same bounded work — validate, filter, resolve, `enqueue_job`), and recreates
  exactly the per-cloud/per-case tiering ADR 0036 forbids one level down.

**This changes no handler behaviour and extends no vision.** The receiver still only validates,
filters, resolves the tenant, and enqueues; the analysis pipeline still runs in the worker
(ADR 0026). ADR 0057's boundary is unchanged — this deployable carries inbound-verification and
job-queue-persistence configuration only, and **no** Azure/GCP/AWS credential.

## Consequences

- **`tasks/02` adds an ADO route + per-cloud entry point.** "Package the receiver, all handlers"
  (ADR 0057) means the ADO handler gets deployed, not just the GitHub one. The contract table
  (`map/05`, `tasks/01`) carries its row so `tasks/02` builds against a complete model.
- **The manifest's `routes[]` is the Track C seam.** Units R6–R9's Mode A extends that array; it
  does not design a new packaging path.
- **Open, deferred to `tasks/03` (live deploy):** where the job queue / monitoring DB and the
  worker live for a receiver deployed in a *customer's* cloud (`enqueue_job` and `_handle_push`
  both write to `agent_monitoring.db`). This overlaps unit **P7** (multi-tenant registry) and is
  a deployment-topology question, not a packaging-format one — `tasks/01` and `tasks/02` are
  cloud-agnostic and do not depend on its answer.
- **Not decided here:** the `agent-cli` bundling verb, the manifest file format, the env-var
  schema, and the Git-ref resolution mechanism — all Verified Decisions in phase-b/19, closed
  from existing ADRs or recorded there.

## Amendment (2026-09-08) — the bundle's env-config clause is superseded by ADR 0060

[ADR 0060](0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
superseded the deployable's "inbound-verification and job-queue-persistence configuration": the
customer-cloud function carries **no DB credentials and no queue config** — it authenticates the
request and makes one authenticated HTTPS enqueue call to the hosted API. The packaging decision
itself — one function per cloud, multiple routes via the manifest — stands.

## Amendment (2026-09-28) — ADR 0226 retires the ADO ticket chain

[0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md): work enters only through the web app and Claude Code. The ADO ticket chain (`/ado-webhook`,
`AdoBoardsWebhookHandler`, `plan --from-ticket`, the ticket `feature_intent` mint, the spec
write-back, the ADO Boards client, the lookup by ADO project) is removed. The parts of this ADR that
describe it are historical; everything else here stands.

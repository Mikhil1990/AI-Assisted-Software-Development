# Spec Plan: Webhook Receiver Packaging (unit R1)

**Status:** `partial` · 2026-08-30 · unit R1 · tests 161 · Mode A closed ([ADR 0058](../../../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md) one-function-per-cloud + [ADR 0060](../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md) catcher-only-in-customer-cloud + VD1–VD4). **`tasks/01`–`02` implemented** — contract table `map/05` §6.1, manifest `webhook-bundle.json`, `map/03`/`phase-1/07` reconciled (`01`); `agent-cli package-webhook --cloud azure｜gcp｜aws`, the per-cloud ADO route on all three entry points, `enqueue_webhook_job` → `POST /api/jobs` via `hosted_client.post_job` (`02`); pytest 161, no new tests (K7). **`tasks/03` is the only step left** — live deploy against real cloud credentials + a signed-webhook `200` check, a separate session; it flips this line to `built`. **2026-09-28 ([ADR 0226](../../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)):** the ADO route is retired from all three entry points and the manifest — `tasks/03` now covers the `/github-webhook` route only.
**Phase:** B — platform hardening (unit R1, `deployment` stream)
**Inherits:** [phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) (the adapters, the shared handler, the local runners — a review baseline)
**Boundary:** [ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) — **Role A only** (the inbound event receiver). The outbound "reach the org's cloud" role is Track C (units R6–R9) and is out of scope.

---

## Problem

The three cloud webhook adapters (`cloud_deployment/agent_serverless/adapters/`) are code-complete
and locally verified, but **cannot be deployed without a manual per-customer wheel/vendoring step**
([phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) scope row 11,
[ADR 0036](../../../../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)).
Until a repeatable bundle-and-deploy path exists for Azure, GCP and AWS **together**, "connect your
org" is not an honest self-serve path for any customer who self-hosts the receiver.

Two things also block a clean spec: the `map/` model of what the adapters do is stale (the
`phase-1/07` *Functional Behavior* block still shows the pre-[ADR 0026](../../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
inline pipeline), and there is no single place that states the adapter/trigger contract every
current and future handler must satisfy. ADR 0057's checklist makes writing that contract table a
first-class R1 deliverable, not a side note.

---

## Existing System Fit

**Reused, unchanged:**

- `GitHubWebhookHandler` (`adapters/azure_functions.py`) — the cloud-agnostic handler; both GitHub
  trigger roles. `AdoBoardsWebhookHandler` (`adapters/ado_boards_webhook.py`) — the ADO role.
- The three cloud entry points (`azure_functions.py::main`, `gcp_functions.py::main`,
  `aws_lambda.py::handler`) and the four `*_local_runner.py` simulators.
- `agent_core.orchestrator.enqueue_job`, `TenantRegistry`, `agent_monitoring.db` (the enqueue and
  `_handle_push` reindex paths).
- The pinned-Git-ref install path (`agent-platform @ git+…@<tag>`) from
  [ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2
  + [ADR 0054](../../../../decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md),
  already documented in `cloud_deployment/README.md`.

**Added by this spec:**

- `cloud_deployment/webhook-bundle.json` — the cloud-agnostic packaging manifest (`tasks/01`).
- `agent-cli package-webhook --cloud azure|gcp|aws` — the bundler (`tasks/02`).
- A per-cloud ADO Boards HTTP entry point (`tasks/02`) — none exists today.
- `_webhook_queue.py::enqueue_webhook_job` re-pointed from a direct DB write to `POST /api/jobs`
  over a bearer PAT (`tasks/02` step 0, ADR 0060) — so the catcher runs with no database.

**Not touched:** any agent logic; the `agent_monitoring` schema; the worker / LLM pipeline;
`POST /api/jobs` itself (reused as-is); anything in `agent_core/agents/`.

---

## Decisions

### Product-shape (ADR)

- **[ADR 0058](../../../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md)** —
  the receiver packages as **one function/app per cloud, exposing multiple routes**
  (`POST /github-webhook`, `POST /ado-webhook`), with a manifest `routes[]` list so a later Track C
  read-only query route is additive on the same bundle. One-deploy-per-trigger-role is rejected.
- **[ADR 0060](../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)**
  (user decision, 2026-08-30) — **only the catcher runs in the customer's cloud; the queue and the
  worker stay hosted.** The catcher enqueues by one authenticated HTTPS call to the hosted API
  (`POST /api/jobs` shape, bearer PAT), never a database write, and holds no cloud credentials.
  Resolves the topology open question below.

### Verified Decisions (implementation-shape — closed from existing ADRs / repo evidence)

**VD1 — the bundle's env-var schema is inbound-verification + tenant-resolution + hosted-enqueue,
and cloud-credential-free.** Per [ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
checklist item 3, [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
(no outbound fetch in the request path — the GitHub App key and `ADO_PAT` are the **worker's**), and
[ADR 0060](../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
(the catcher enqueues over HTTPS to the hosted API, not a database). The manifest's `env[]` schema
lists **names only**, grouped:

| Group | Variables | Why the catcher needs it |
|---|---|---|
| Inbound verification | `GITHUB_WEBHOOK_SECRET` (HMAC), `ADO_WEBHOOK_AUTH_HEADER` (the ADO service-hook Basic header), `ADO_TRIGGER_STATE` (filter predicate) | authenticate + filter the delivery |
| Tenant resolution | `TENANT_REGISTRY_PATH` | in-memory `TenantRegistry` lookup |
| Hosted enqueue | `AGENT_PLATFORM_API_URL`, `AGENT_PLATFORM_PAT` | one authenticated `POST /api/jobs` per accepted delivery (`enqueue_webhook_job` via `agent_core.hosted_client`, ADR 0060) — no DB, no direct queue |

It **must never** carry an LLM-provider credential, the GitHub App private key, `ADO_PAT`, a
database credential, or any Azure / GCP / AWS credential. `FIREWORKS_API_KEY` and
`GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY` are **not** in the schema (the `GitHubWebhookHandler`
constructor still accepts the App-id params but `handle_request` never reads them post-ADR 0026 —
vestigial, noted for a later cleanup, not fixed here).

> **Basis:** ADR 0059 (R3, `built` 2026-08-30) confirms no request-path fetch; ADR 0060 (user
> decision, 2026-08-30) makes the enqueue an HTTPS call, replacing the DB-persistence env group with
> `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT`. Wiring `enqueue_webhook_job` to the HTTP client
> is a `tasks/02` item.

**VD2 — the pinned `agent-platform` Git ref is how every cloud build resolves the package.** Each
cloud bundle carries a `requirements.txt` with
`agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@<locked-pair tag>`
(the exact tag from the ADR 0052 §3 locked-pair release; `agent-platform[azure]` for the Azure
bundle), resolved over the org-scoped git credential
([ADR 0054](../../../../decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md)).
No wheel-build, no vendoring. The per-cloud mechanics of presenting that credential to the build
machine (Azure Oryx, GCP Cloud Build, the Lambda build image) are `tasks/02` detail. Already
documented in `cloud_deployment/README.md`; this VD records it as the spec's basis.

**VD3 — the bundler verb is `agent-cli package-webhook --cloud azure|gcp|aws --out <dir>`.** New
CLI surface (ask-first K3 — user-confirmed 2026-08-30). Deterministic, no LLM, no network: reads
the manifest, emits a bundle directory (or zip for Lambda), exits 0. `package`, `cloud`, `infra`,
`bundle` are left unclaimed for Track C (ADR 0057 checklist item 5).

**VD4 — the manifest is `cloud_deployment/webhook-bundle.json`** — one JSON file, a top-level
`clouds` object keyed `azure|gcp|aws`, plus shared `routes[]` / `env[]` / `agent_platform_ref`.
JSON matches the repo's config convention (`config.example.json`, `marketplace.json`,
`plugin.json`, `host.json`). Schema in `tasks/01`.

---

## Functional Behavior

`agent-cli package-webhook --cloud <c> --out <dir>` (built in `tasks/02`):

1. Load `cloud_deployment/webhook-bundle.json`; select `clouds.<c>`.
2. Emit into `<dir>`: the provider entry-point wiring (Azure `host.json` + function folder / GCP
   `main.py` source dir / Lambda handler + zip layout), a `requirements.txt` (provider SDK +
   VD2 pinned ref), and a `.env.example` listing the VD1 schema names.
3. Exit 0 on a valid manifest; non-zero with a named error otherwise.

The **runtime** behaviour of a deployed bundle: each route validates → filters → resolves tenant
(in-memory) → `enqueue_webhook_job` (one authenticated `POST /api/jobs` to the hosted API, ADR 0060)
→ returns `queued`. No pipeline, no queue, no worker, no database in the function.

---

## Risks & Open Questions

- **Model B queue/worker topology — resolved by [ADR 0060](../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
  (user decision, 2026-08-30).** Only the catcher runs in the customer's cloud; the queue and worker
  stay hosted. The catcher enqueues over HTTPS (`POST /api/jobs`, bearer PAT). `tasks/02` wires
  `enqueue_webhook_job` to `agent_core.hosted_client` instead of `orchestrator.enqueue_job`.
  Cross-org identity (`jobs.tenant_id` vs hosted `org_id`) is still unit **P7**'s, unchanged.
- **The ADO entry point does not exist yet.** `tasks/02` adds it per cloud. If it turns out the ADO
  handler needs a materially different request/response shim than GitHub (it does not — same
  `(body_bytes, auth_string)` shape), stop and raise it.
- **`tasks/03` is a separate session** with real Azure/GCP/AWS credentials and is not scheduled
  here (ADR 0033 as amended — not ahead of a signed org's requirement).

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Repo Fit / anti-fork** | One manifest schema, three cloud sections; ADR 0058 forbids a per-role deploy architecture; ADR 0036's "package once" honoured |
| **Simplicity** | No serverless-framework abstraction, no IaC generator (`deployer/` stays a stub); a JSON manifest + a deterministic bundler verb |
| **ADR 0057 seam** | `routes[]` / `env[]` lists are the additive seam for Track C; the bundle is cloud-credential-free by VD1 |

---

## Start here

| You are on | Read | It ends with |
|---|---|---|
| **`tasks/01`** (this session, Mode B) | this plan's *Decisions* + *Review Notes*; `tasks/01`'s ⚠️ block; `map/05` §Cloud webhooks; the corrected `map/03` R6 | the adapter/trigger **contract table** in `map/05`; `map/03` R6 + `phase-1/07` *Functional Behavior* reconciled; `cloud_deployment/webhook-bundle.json` + its documented schema |
| `tasks/02` | `tasks/02` ⚠️ block; ADR 0058; the contract table `tasks/01` wrote | `agent-cli package-webhook`; a per-cloud ADO entry point; three bundles that emit with exit 0 |
| `tasks/03` (separate session, real creds) | `tasks/02` output; the topology open question above | a deployed endpoint per cloud returning `200`/`202` to a signed test webhook |

---

## Review Notes

- **The contract table is the deliverable, not a note** (ADR 0057 checklist item 1). One row per
  trigger role — source system, auth scheme, filter predicate, tenant/org resolution key, enqueued
  job `action`, that job's argv contract. If `tasks/01` writes a paragraph instead of a table, or
  omits the ADO row because it has no entry point yet, that is the regression.
- **The manifest must not hard-wire "receiver-only"** (checklist item 2). No `"type": "receiver"`
  key, no fixed route set. A reviewer checks that adding a hypothetical `{path, handler, auth}`
  entry needs no schema change.
- **No IaC generator.** `cloud_deployment/agent_serverless/deployer/` is a stub and stays one —
  building a Bicep/Terraform generator here is the "speculative architecture" the synthesizer
  forbids. The bundle emits provider-native config files directly.
- **`tasks/01` writes no executable code.** It is `map/` reconciliation + a JSON manifest + schema
  docs. The bundler is `tasks/02`. If `tasks/01` starts writing `cmd_package_webhook`, stop.
- **Cloud-credential-free bundle** (checklist item 3 / VD1). A reviewer greps the manifest `env[]`
  and the emitted `.env.example` for any `AZURE_`/`GOOGLE_`/`AWS_`/`ARM_` credential name — there
  must be none.
- **Env-schema honesty** *(corrected 2026-09-07 — the original bullet is kept below for the
  record; it predated [ADR 0060](../../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
  and instructed the reader to keep a `job-queue-persistence` DB group, the exact opposite of
  what VD1 settles).* As built (`cloud_deployment/webhook-bundle.json`, tasks/02): the catcher
  enqueues over HTTPS to the hosted API and carries **exactly three** env groups —
  `inbound-verification`, `tenant-resolution`, `hosted-enqueue` (`AGENT_PLATFORM_API_URL` /
  `AGENT_PLATFORM_PAT`). **No database credential in any form**: a reviewer greps `env[]` and
  the emitted `.env.example` for `AGENT_MONITORING_DB_*` and `SUPABASE_DB_URL` as well as the
  cloud-credential names above, and there must be none. `tasks/03` deploys this schema; do not
  "harden" it back into a DB-backed receiver.

  *(Superseded original text, 2026-08-30):* VD1 lists job-queue-persistence vars as well as
  verification secrets — the receiver genuinely needs DB access to enqueue.
  "Inbound-verification only" in the checklist means "no *cloud write* credentials", not
  "no DB config". Don't drop the DB group to match a literal reading.

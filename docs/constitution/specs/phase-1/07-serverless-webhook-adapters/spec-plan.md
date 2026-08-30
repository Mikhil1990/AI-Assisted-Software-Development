# Spec Plan: Serverless Webhook Adapters (Model B)

**Phase:** 1 — Change Impact Analysis (formerly "Spec 09 — Azure Functions / Serverless Framework")
**Depends on:** Phase 0 Spec 06 (deployment topology, D-19/D-20/D-21)
**Blocks:** [08-multi-tenant-registry](../08-multi-tenant-registry/spec-plan.md), the hosted HITL gate ([ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md))
**Status:** `built` · Azure, GCP and AWS adapters over two shared handlers, each cloud function exposing `POST /github-webhook` + `POST /ado-webhook` (unit R1 / [ADR 0058](../../../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md); the ADO route + `agent-cli package-webhook` bundler built 2026-08-30, phase-b/19 `tasks/02` — live per-cloud deploy is that spec's `tasks/03`). Request-path blocking I/O removed 2026-08-30 (unit R3 / [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md), spec [phase-b/20](../../phase-b/20-webhook-request-path-deblocking/spec-plan.md))

---

## Problem

Model B is the vendor-hosted half of the topology: the customer installs a GitHub App instead
of a workflow, and analysis runs in *our* environment against a diff fetched over the API.

The architectural risk is obvious and was called out in Phase 0 Spec 06 — three clouds, three
adapters, and agent logic quietly forking per cloud. The whole design goal here is that the
cloud-specific code stays a request/response shim.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | One cloud-agnostic webhook handler, shared by every adapter | ✅ Built | `GitHubWebhookHandler` — validate/filter/resolve/enqueue lives here, nowhere else (post-ADR 0026; the analysis pipeline is now `agent_core.pipeline.run_model_b_pr_pipeline`, run by the worker) |
| 2 | Webhook signature validation (`X-Hub-Signature-256`, per D-20) | ✅ Built | HMAC SHA-256, rejects with 401 |
| 3 | GitHub App JWT → installation access token exchange | ✅ Built | `agent_core/integrations/github_app.py` |
| 4 | PR diff fetch + sticky comment upsert over REST | ✅ Built | `agent_core/integrations/github_api.py`; same marker as Model A |
| 5 | Azure Functions entry point | ✅ Built (2026-08-22) | v2 programming model — `func.FunctionApp` + two `@app.route`s (`github-webhook`, `ado-webhook` — the ADO route added phase-b/19 `tasks/02` 2026-08-30); `azure.functions` imported lazily so the module stays importable elsewhere |
| 6 | GCP Cloud Functions entry point | ✅ Built (2026-08-16) | `adapters/gcp_functions.py` — one function, `main` dispatches `/ado-webhook` vs GitHub by request path (`tasks/02`) |
| 7 | AWS Lambda entry point | ✅ Built (2026-08-17) | `adapters/aws_lambda.py` — Function URL / API Gateway HTTP API payload v2.0, handles base64 bodies; `handler` dispatches on `rawPath` (`tasks/02`) |
| 8 | Local runners per cloud, no cloud SDK required to test | ✅ Built | `local_runner.py`, `{gcp,aws,azure}_local_runner.py` — each takes an optional `ado` arg to drive the ADO route (`tasks/02`) |
| 9 | Secrets resolved from a managed store, not env vars only | ✅ Built (2026-08-17) | `agent_core/secrets.py::SecretResolver` — additive fallback; per-tenant Key Vault / Secret Manager / Secrets Manager, Vault process-wide |
| 10 | Runs land in the monitoring run history | ✅ Built | JSONL + SQLite history written by the `impact-pr` worker job; the dashboard HITL gate shipped 2026-08-31 (unit R11 / phase-b/28, [ADR 0064](../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)) |
| 11 | Deploy packaging of the local package | 🟡 Partial | Resolution is the pinned `agent-platform @ git+…@<tag>` ref over the org-scoped credential (unit R2 / [ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)); `agent-cli package-webhook --cloud azure\|gcp\|aws` emits the per-cloud bundle (unit R1 / phase-b/19 `tasks/02`, 2026-08-30). The live per-cloud deploy is phase-b/19 `tasks/03`. |
| 12 | Webhook runs submit to the job queue instead of running synchronously | ✅ Built (2026-08-30) | `handle_request()` enqueues (`impact-pr` / `plan --from-ticket` / `reindex-push`) rather than running PU→CIA inline — ADRs 0024/0026. Unit **R3** ([ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md), spec [phase-b/20](../../phase-b/20-webhook-request-path-deblocking/spec-plan.md)) then moved the last blocking I/O out of the request path: the ADO `get_ticket` fetch runs in `agent-cli plan --from-ticket`; the push→`repo_connections` lookup + fan-out runs in `agent-cli reindex-push`. All three handlers now share `adapters/_webhook_queue.py::enqueue_webhook_job`. |

---

## Functional Behavior

**Updated 2026-08-30 (phase-b/19 `tasks/01`)** — the request path stops at the enqueue. The old
inline pipeline (App-JWT exchange, diff fetch, PU→CIA, sticky comment, run history) moved out of
request into the `agent-cli impact-pr` worker job
([ADR 0026](../../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)).

```
GitHub / ADO webhook
  → adapter (cloud-specific: unwrap request → (body_bytes, auth_string), return response)
  → {GitHubWebhookHandler | AdoBoardsWebhookHandler}.handle_request()
        1. validate signature / shared secret
        2. filter to an interesting action
        3. resolve the tenant from payload fields only (in-memory TenantRegistry scan;
           the push path defers repo_connections resolution to the worker)
        4. adapters/_webhook_queue.enqueue_webhook_job(<action>, argv, org_id=<tenant_id>)   → "queued"
  ← the worker later dispatches the job and does ALL enrichment I/O out of request:
      impact-pr      → agent_core.pipeline.run_model_b_pr_pipeline
                       (App-JWT → installation token → diff fetch → PU → CIA → run history);
                       then cli.cmd_impact_pr parks at a pending `pr_review` approval — NO PR
                       comment (unit R11 / ADR 0064). The decision enqueues impact-pr-publish,
                       which posts the one sticky comment (approve = assessment,
                       reject = ADR 0013 blocking comment). Advisory — no merge block.
      plan --from-ticket → agent_core.integrations.ado_boards.get_ticket → Feature Planning
      reindex-push   → find_repo_connections_by_remote_url → per-connection onboard-repo reindex
```

No external API call and no enrichment DB query/write happens in the request path — only the
single queue insert (unit R3 / [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)).

Each adapter is a shim over the request unwrap and the response build. That is the invariant this
spec exists to protect. The three trigger roles and their exact contracts:
[`map/05` §6.1](../../../product/map/05-surface-map.md#61-adapter--trigger-contract) and
[`map/03` R6](../../../product/map/03-runtime-flows.md).

---

## Contracts

- **Sticky marker** must equal Model A's, or a repo that moves between models grows a second
  comment thread.
- **Tenant lookup** keys on repo full-name or installation id; see spec 08.
- **Lazy SDK imports** — each adapter's cloud SDK must be imported inside the entry point so
  the shared module stays importable in the other two clouds and in local runners.

---

## Risks & Open Questions

- Packaging is the real blocker to a live hosted tenant, not adapter code (unit R1 / ADR 0058).
- ~~Synchronous per-request execution means a slow LLM call holds a function invocation open~~ —
  resolved: the pipeline moved to the worker (ADRs 0024/0026) and the remaining enrichment I/O
  moved with it (unit R3 / ADR 0059). The request path is now bounded.
- ~~No auth on the dashboard blocks the hosted HITL gate~~ — resolved: auth built (phase-d/01), and the gate itself built 2026-08-31 (unit R11 / phase-b/28, [ADR 0064](../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) implementing [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)). Residual: the Model B `tenant_id` ↔ hosted `org_id` identity gap (unit P7).

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Repo Fit / anti-fork** | One handler, three shims — an ADR is required to change the webhook seam |
| **Simplicity** | No serverless framework abstraction layer adopted; plain per-cloud entry points |

---

## Success Criteria

- [x] Valid signature accepted, invalid rejected, on all three clouds' local runners
- [x] Tenant-not-configured returns 404 rather than crashing
- [x] No agent logic exists in any adapter module
- [ ] A real deployment of any one cloud, end to end, against a live GitHub App

---

## Review Notes

The single highest-value check: grep each adapter for anything beyond request unwrapping and
response building. Second: confirm every cloud SDK import is lazy.

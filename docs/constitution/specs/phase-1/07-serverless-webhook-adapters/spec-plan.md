# Spec Plan: Serverless Webhook Adapters (Model B)

**Phase:** 1 — Change Impact Analysis (formerly "Spec 09 — Azure Functions / Serverless Framework")
**Depends on:** Phase 0 Spec 06 (deployment topology, D-19/D-20/D-21)
**Blocks:** [08-multi-tenant-registry](../08-multi-tenant-registry/spec-plan.md), the hosted HITL gate ([ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md))
**Status:** ✅ Built — Azure, GCP and AWS adapters over one shared handler; deploy packaging still manual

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
| 1 | One cloud-agnostic webhook handler, shared by every adapter | ✅ Built | `GitHubWebhookHandler` — the seven-step sequence lives here, nowhere else |
| 2 | Webhook signature validation (`X-Hub-Signature-256`, per D-20) | ✅ Built | HMAC SHA-256, rejects with 401 |
| 3 | GitHub App JWT → installation access token exchange | ✅ Built | `agent_core/integrations/github_app.py` |
| 4 | PR diff fetch + sticky comment upsert over REST | ✅ Built | `agent_core/integrations/github_api.py`; same marker as Model A |
| 5 | Azure Functions entry point | ✅ Built (2026-08-22) | v2 programming model — `func.FunctionApp` + `@app.route`; `azure.functions` imported lazily so the module stays importable elsewhere |
| 6 | GCP Cloud Functions entry point | ✅ Built (2026-08-16) | `adapters/gcp_functions.py` |
| 7 | AWS Lambda entry point | ✅ Built (2026-08-17) | `adapters/aws_lambda.py` — Function URL / API Gateway HTTP API payload v2.0, handles base64 bodies |
| 8 | Local runners per cloud, no cloud SDK required to test | ✅ Built | `local_runner.py`, `gcp_local_runner.py`, `aws_local_runner.py`, `azure_local_runner.py` |
| 9 | Secrets resolved from a managed store, not env vars only | ✅ Built (2026-08-17) | `agent_core/secrets.py::SecretResolver` — additive fallback; per-tenant Key Vault / Secret Manager / Secrets Manager, Vault process-wide |
| 10 | Runs land in the monitoring run history | 🟡 Partial | JSONL history is written; native-path parity and the dashboard HITL gate are open |
| 11 | Deploy packaging of the local package | ❌ Not built | No `uv pip install -e ..` equivalent on any of the three clouds' PyPI-only builds — manual vendoring/wheel step, see `cloud_deployment/README.md` |
| 12 | Webhook runs submit to the job queue instead of running synchronously | ❌ Not built | Adapters still call `handle_request()` inline per request — see [phase-b/09](../../phase-b/09-orchestrator-job-queue/spec-plan.md) |

---

## Functional Behavior

```
GitHub webhook
  → adapter (cloud-specific: unwrap request, return response)
  → GitHubWebhookHandler.handle_request()
        1. validate signature
        2. look up tenant (by repo or installation id)
        3. exchange App JWT for an installation token
        4. fetch the PR diff
        5. run Product Understanding → Change Impact
        6. upsert the sticky PR comment
        7. append to run history
```

Each adapter is a shim over step 0 and the response. That is the invariant this spec exists
to protect.

---

## Contracts

- **Sticky marker** must equal Model A's, or a repo that moves between models grows a second
  comment thread.
- **Tenant lookup** keys on repo full-name or installation id; see spec 08.
- **Lazy SDK imports** — each adapter's cloud SDK must be imported inside the entry point so
  the shared module stays importable in the other two clouds and in local runners.

---

## Risks & Open Questions

- Packaging is the real blocker to a live hosted tenant, not adapter code.
- Synchronous per-request execution means a slow LLM call holds a function invocation open —
  the queue exists but nothing submits to it.
- No auth on the dashboard blocks the hosted HITL gate ([ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)).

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

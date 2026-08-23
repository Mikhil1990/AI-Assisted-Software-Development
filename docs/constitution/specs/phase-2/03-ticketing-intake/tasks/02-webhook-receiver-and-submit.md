# Task 02: Webhook Receiver and Job Submission

**Spec:** [Ticketing Intake](../spec-plan.md) — Implementation Plan steps 4–6
**Depends on:** Task 01; Decisions 2 and 4

---

## Steps

1. Add a receiver under `cloud_deployment/agent_serverless/`, modelled on
   `GitHubWebhookHandler.handle_request(body_bytes, signature)`
   (`adapters/azure_functions.py:49`).
2. **Validate the provider's signature before parsing the body.** Reject invalid signatures
   without touching the payload — the handler precedent does this first, for good reason.
3. Filter to the trigger condition from Decision 2. Every other event returns 200 and does
   nothing — a webhook that errors on uninteresting events will be disabled by the customer.
4. Resolve the tenant via `TenantRegistry`, following `_lookup_tenant` (line 188).
5. Submit with `enqueue_job("plan", argv, tenant_id=...)`, where `argv` is the verbatim CLI
   args `agent-cli plan` accepts. Do not build a second flag-mapping layer.
6. Add a local simulator beside `local_runner.py::simulate_webhook` so this is testable with
   no cloud account and no live board.

---

## Evaluation Criteria

- [ ] An invalid signature is rejected before the body is parsed
- [ ] A non-trigger event returns 200 and enqueues nothing
- [ ] A trigger event produces exactly one `jobs` row
- [ ] Nothing executes synchronously in the request path
- [ ] The simulator reproduces the full path offline
- [ ] No provider-specific field reaches `feature_planning.py`

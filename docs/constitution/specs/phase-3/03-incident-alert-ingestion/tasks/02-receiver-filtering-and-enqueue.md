# Task 02: Receiver, Noise Filtering, and Enqueue

**Spec:** [Live Incident Ingestion](../spec-plan.md) — Implementation Plan steps 4–7
**Depends on:** Task 01; **Decision 4 (which alerts are worth agent context) — the spec calls
this "the design question to settle first"**

---

## Steps

1. Add a receiver under `cloud_deployment/agent_serverless/`, following
   `GitHubWebhookHandler.handle_request`. Validate the provider's signature before parsing.
2. Apply the Decision 4 filter **before** enqueueing. Alert volume is orders of magnitude
   above postmortem volume; unfiltered ingestion floods agent context with noise.
3. Log filtered-out alerts with the reason, so the filter itself is reviewable.
4. `enqueue_job("rca", argv, tenant_id=...)` — never run synchronously in the request path.
5. Implement the failure posture from Decision 6. Ingestion failure must degrade to
   postmortem-only and never break the loop.
6. Add a local simulator for offline testing.

---

## Evaluation Criteria

- [ ] Low-severity alerts are kept out of agent context
- [ ] Filtered alerts are logged with a reason
- [ ] A malformed or failing alert never breaks the postmortem path
- [ ] Alerts enqueue rather than executing inline
- [ ] Testable with no live paging provider

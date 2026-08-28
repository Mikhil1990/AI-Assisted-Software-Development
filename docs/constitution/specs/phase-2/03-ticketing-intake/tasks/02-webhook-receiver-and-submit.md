# Task 02: Webhook Receiver and Job Submission

**Spec:** [Ticketing Intake](../spec-plan.md) — Implementation Plan steps 4–6 (D5's thinness
signal is folded into step 6, not a separate Implementation Plan step)
**Depends on:** Task 01

---

## ⚠️ Before you start

Per Verified Decision D2, the trigger is a **named work-item status transition** (the board's
"Ready for Spec" state, or whatever equivalent state the connected board is configured with —
make the state name a config value, not a hardcoded string, since different ADO projects name
their states differently; do not build a label- or comment-based trigger). Per D4 and
[ADR 0024](../../../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md),
this receiver enqueues; it never calls Feature Planning inline.

---

## Steps

1. Add a receiver under `cloud_deployment/agent_serverless/`, modelled on
   `GitHubWebhookHandler.handle_request(body_bytes, signature)`
   (`adapters/azure_functions.py:49`).
2. **Validate ADO's webhook signature/shared secret before parsing the body.** Reject invalid
   signatures without touching the payload — the handler precedent does this first, for good
   reason.
3. Filter to work-item events whose new status matches the configured trigger state. Every other
   event returns 200 and does nothing — a webhook that errors on uninteresting events will be
   disabled by the customer.
4. Resolve the tenant via `TenantRegistry`, following `_lookup_tenant` (line 188).
5. Per Verified Decision D5, do not reject thin tickets (empty/near-empty body and no
   acceptance criteria) — submit anyway. Carry a thinness signal (e.g. an
   `is_thin: bool` computed from `Ticket.body`/`Ticket.acceptance_criteria`, not a stored
   field — consistent with the spec's "no database change" contract) through to the planning
   job's argv so the resulting spec plan can surface a low-confidence note. Do not build a
   ticket-comment "needs more info" loop — D5 rejected that as doubling this spec's v1 surface.
6. Submit with `enqueue_job("plan", argv, tenant_id=...)`, where `argv` is the verbatim CLI
   args `agent-cli plan` accepts, plus the D5 thinness signal from step 5. Do not build a
   second flag-mapping layer beyond that.
7. Add a local simulator beside `local_runner.py::simulate_webhook` so this is testable with
   no cloud account and no live board.

---

## Evaluation Criteria

- [x] An invalid signature is rejected before the body is parsed — `test_invalid_signature_rejected_before_parsing`
- [x] A non-trigger event (wrong status, or a non-status field change) returns 200 and enqueues
      nothing — `test_non_trigger_event_ignored`
- [x] A transition into the configured trigger state produces exactly one `jobs` row, thin or not
      — `test_trigger_transition_enqueues_exactly_one_job`
- [x] A thin ticket (empty body, no acceptance criteria) still produces a job, carrying a
      low-confidence signal rather than being rejected — `test_thin_ticket_still_enqueues_with_low_confidence_signal`
- [x] Nothing executes synchronously in the request path — `AdoBoardsWebhookHandler` imports no
      agent (`ProductUnderstandingAgent`/`FeaturePlanningAgent`); it only calls `enqueue_job`
- [x] The simulator reproduces the full path offline — `local_runner.py::simulate_ado_webhook`,
      verified by `test_simulator_reproduces_full_path_offline` and a direct run
- [x] No provider-specific field reaches `feature_planning.py` — `test_no_provider_specific_field_reaches_argv`
      asserts `System.State`/`System.TeamProject`/`workItemId` never appear in the `--request` text

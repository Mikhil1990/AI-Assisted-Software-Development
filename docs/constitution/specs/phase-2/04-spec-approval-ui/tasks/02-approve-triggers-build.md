# Task 02: Approve Triggers the Build

**Spec:** [Spec Approval UI](../spec-plan.md) — Implementation Plan steps 4–5
**Depends on:** Task 01; **Decision 2 (inline vs. enqueue) must be answered first**

---

## Steps

1. Add `_approve_feature_spec_approval(conn, approval)` to `agent_monitoring/api.py`, modelled
   on `_approve_patch_approval` (line 82).
2. Register it as a `type` branch in `approve_approval` (line 115).
3. Per Decision 2, either `enqueue_job("build", build_argv, tenant_id)` (recommended — an
   approval handler must not block an HTTP request on a full build) or run inline.
4. Resolve the approval `approved` and record the resulting `job_id` or PR URL on the row.
5. On failure resolve with a distinct status and a reason; mark the run failed.
6. Reject already works generically — confirm it captures a reason and builds nothing.

---

## Evaluation Criteria

- [ ] Approving starts a build with no CLI invocation
- [ ] Rejecting captures a reason and builds nothing
- [ ] Only one resume path exists — the patch handler's machinery is reused, not duplicated
- [ ] A failed build does not leave the approval reading `approved`
- [ ] The HTTP request returns promptly, even for a long build

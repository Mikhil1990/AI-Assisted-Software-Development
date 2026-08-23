# Task 02: Approve Handler and the Guarded Write Path

**Spec:** [RCA → Policy Guardrail Flow](../spec-plan.md) — Implementation Plan steps 4–5
**Depends on:** Task 01; **Decision 1 (PR vs. direct commit) must be answered first**

---

## Steps

1. Add `_approve_guardrail_approval(conn, approval)` to `agent_monitoring/api.py`, modelled on
   `_approve_patch_approval` (line 82).
2. Register it as a `type` branch inside `approve_approval` (line 115). Do **not** add a route.
3. Implement the write per Decision 1. The rule text is appended under its category heading in
   `constitution/product/product-rules.md`, carrying a provenance line naming the source
   incident — an unexplained rule gets deleted by the next person.
4. On success: `resolve_approval(status="approved")`; chain a follow-up approval if the write
   produced a PR, mirroring how the patch handler chains `code_correction_pr`.
5. On failure: `resolve_approval(status="write_failed", reason=...)` and mark the run failed.
   Never resolve as `approved` when nothing was written.
6. **Guard the write function itself:** the function that edits `product-rules.md` must take a
   resolved approval id and verify its status before writing. A prompt instruction is not an
   enforcement mechanism.

---

## Evaluation Criteria

- [ ] No code path writes `product-rules.md` without a resolved approval — verified by reading
      every caller, not by testing the happy path
- [ ] Rejecting captures a reason and writes nothing
- [ ] A failed write resolves with a distinct status, never `approved`
- [ ] The appended rule carries provenance back to the source incident
- [ ] The next Product Understanding run picks up the new rule with no further wiring

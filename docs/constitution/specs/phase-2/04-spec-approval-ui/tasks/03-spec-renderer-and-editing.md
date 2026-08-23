# Task 03: Spec Renderer and Edit-Before-Approve

**Spec:** [Spec Approval UI](../spec-plan.md) — Implementation Plan step 6
**Depends on:** Tasks 01–02; **Decisions 3–4 (is editing in v1, and what validates an edit)**

---

## Steps

1. Add a `feature_spec` renderer to the approval inbox in
   `agent_monitoring/frontend/src/`, alongside the existing patch-diff renderer. Render the
   spec markdown and each task file so the reviewer never leaves the page.
2. **Only if Decision 3 says editing is in v1:**
   - Add `edited_at TEXT` and `edited_payload TEXT` to `approvals` in both backends.
   - Add `PATCH /api/approvals/{id}/payload`, accepting an edit only while `status='pending'`,
     returning `409` otherwise.
   - Keep the original agent-authored payload intact — the provenance is what makes it
     possible to evaluate whether the agent's output was any good.
   - Validate the edited payload per Decision 4 before it can be approved.
3. Distinguish agent-authored from human-edited content in the UI.

---

## Evaluation Criteria

- [ ] A generated spec is readable in the inbox without opening a file
- [ ] If editing shipped: the original payload is still retrievable after an edit
- [ ] If editing shipped: an invalid edited spec cannot be approved
- [ ] An approval already resolved cannot be edited

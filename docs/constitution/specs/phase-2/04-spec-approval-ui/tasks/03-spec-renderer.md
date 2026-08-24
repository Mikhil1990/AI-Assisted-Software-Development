# Task 03: Spec Renderer (Approve/Reject Only)

**Spec:** [Spec Approval UI](../spec-plan.md) — Implementation Plan step 6, Verified Decisions 3–4

---

## ⚠️ Before you start

- Depends on Tasks 01–02.
- Verified Decision 3 closed edit-before-approve as **out of v1 scope**. Build approve/reject
  only — no edit UI, no `PATCH /api/approvals/{id}/payload` route, no `edited_payload` column.
  Verified Decision 4 (validation) is moot for v1 as a result; do not build a validation story for
  a feature that isn't shipping.
- This is a frontend-only task (`agent_monitoring/frontend/src/`) plus the auth guard on the
  route it renders behind — no other backend change.

---

## Steps

1. Add a `feature_spec` renderer to the approval inbox, alongside the existing patch-diff
   renderer. Render the spec markdown and each task file so the reviewer never leaves the page.
2. Gate the inbox route behind the authenticated session (phase-d/01) — an unauthenticated
   request must not see spec content.
3. Wire the existing Approve/Reject actions (already generic) to this renderer; no new action
   types.
4. Confirm the rendered spec markdown and task files match exactly what Task 01 stored on the
   approval row — no client-side reformatting that could diverge from what the build agent will
   actually consume.

---

## Evaluation Criteria

- A pending `feature_spec` approval renders its spec markdown and every task file inline in the
  inbox, for an authenticated reviewer.
- An unauthenticated request to the inbox route does not return spec content (`401`/`403` or a
  redirect to sign-in, matching the pattern the rest of the SPA uses).
- Approve and Reject both work through the existing generic actions with no new endpoints added.
- No edit affordance exists in the UI for this approval type.
- `tsc` / `vite build` clean; `uv run pytest` passes at the same or higher count than the recorded
  baseline.

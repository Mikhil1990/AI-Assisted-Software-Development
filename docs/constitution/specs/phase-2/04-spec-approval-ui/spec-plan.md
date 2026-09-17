# Spec Plan: Spec Approval UI ("Approve and Build")



**Status:** `built` · 2026-08-24 · `feature_spec_build` approval type, approve-triggers-build via `enqueue_job`, inline spec/task-file renderer, approve/reject only

---

## Start here

The Approve & Build UI lets a product manager view a generated spec plan and its task file directly in the inbox. After authenticating, the PM can **approve** to enqueue a build job or **reject** with a reason. Approvals are stored as `feature_spec_build` rows and resume the same pattern used for patch approvals. No edit‑before‑approve functionality is included in this version.

---

## Review Notes

**Task 03 (2026-08-24):** the inbox route (`/orgs/:orgId/approvals`) was already gated by
`App.tsx`'s identity boot — every route waits on `fetchMe()` and renders `SignInScreen` on a 401
before any route content mounts, and `GET /api/approvals` already requires `get_identity`. No
separate auth change was needed for this task's Step 2; verified by reading the existing code, not
a live unauthenticated request (same sandbox limitation noted in phase-d/05's task 02 entries — no
listening port available in this environment). The review question from task 01/02 (does this
reuse the patch-approval resume machinery, or grow a parallel one) was answered in task 02: yes,
`_approve_feature_spec_build_approval` is a sibling branch, not a parallel mechanism — no
regression there.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| 3 | Is edit-before-approve in v1? | **No — approve/reject only.** Ships the smaller surface that matches `code_correction_patch` exactly. | User decision, 2026-08-24. Editing (new `edited_at`/`edited_payload` columns, a `PATCH /api/approvals/{id}/payload` route, and a validation story) is deferred to v2. |
| 4 | What validates an edited spec? | **Moot for v1** — falls away with Decision 3, not defaulted. Re‑open when editing is scheduled. | Follows from 3. |
| 5 | Approval fatigue — one gate or two? | **Two separate, unconditional gates.** The spec‑approval gate (PM, after planning) and the patch‑approval gate (Developer, after build) both stand. | [HITL decision model](../../../../product/hitl-decision-model.md) rows 4 and 8 already treat these as different personas at different pipeline stages, not one person double‑gated — confirmed by user, 2026-08-24. |

## Success Criteria

- [x] A generated spec appears as a pending approval
- [x] Approving it starts the build without a CLI invocation
- [x] Rejecting it captures a reason and builds nothing
- [x] The approver is authenticated

---

## Governing ADRs

- [0020-web-session-is-a-cookie-ide-uses-a-revocable-pat](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
- [0024-ticketing-webhook-is-first-auto-submitter-to-job-queue](../../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.

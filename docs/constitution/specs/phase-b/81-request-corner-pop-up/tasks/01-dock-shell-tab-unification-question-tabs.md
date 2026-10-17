# Task 01 — the dock shell, tab-list unification, and question tabs

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** U38 · **Request 04, step S8**

## ⚠️ Before you start

- Read the spec plan's *Start here* and *Verified Decisions* (VD1–VD3, VD6, VD7) in full, and
  [ADR 0219](../../../../../decisions/0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md)'s
  two Review sections (§1 closed for S7, §2–§5 closed for this spec) — they carry the source
  evidence this task's steps are grounded in; do not re-derive it from scratch.
- Confirm [phase-b/80](../../80-request-page-sequence/spec-plan.md) (S7)'s footer removal is still
  present in the working tree (`git diff` or `git log` on `agent_monitoring/frontend/src/pages/Dossier.tsx`
  should show `SectionCard`'s action footer already gone). If it has been reverted or committed and
  re-added, say so before starting — this task assumes the footer is absent, not present.
- This task does **not** wire sign-off tabs — that is `tasks/02`. Sections remain unsignable in the
  UI at the end of this task, same as they are today post-S7. Do not partially wire sign-off tabs
  here; keep the split clean so `tasks/02`'s own Evaluation Criteria have something unambiguous to
  verify against.
- Record the test baseline (`uv sync --extra dev --extra monitoring && uv run pytest`) before your
  first edit, per convention — this spec's own criteria are structural/browser-based, not pytest
  counts, but the baseline is still owed.

## Steps

1. **Define the `DockTab` type and `dockItems()`** (VD2, VD3), in a new module (e.g.
   `agent_monitoring/frontend/src/components/RequestActionDock.tsx`, exported for `tasks/02` to add
   the `signoff`-kind branch onto — or as its own `dockItems.ts` if that reads cleaner beside the
   component; your call, no ADR question here). Fold `pageDecisionGates`'s `part="mine"` filter logic
   into it for the `question` kind only in this task (sectionless-gate items that are not questions —
   `ux_intent`/`security_review`/`ui_review`/`pr_review`/`cloud_change`/etc. — also route through
   `dockItems`; classify each by whether `hasQuestionThread` is true for that approval, not by
   `approval.type`, matching the existing type-agnostic pattern). Do **not** touch `yourTurn` — it
   stays as the anchor-link function it already is (Review Notes: two functions, same facts,
   deliberately).
2. **Build `RequestActionDock`** (VD1): fixed bottom-right position, tab strip, active-tab state
   seeded to the first tab, reset when the tab-id set changes (VD2's poll-safety requirement), a
   minimize/collapse toggle, renders nothing when `dockItems()` is empty.
3. **Wire question tabs** (VD6): for each `DockTab` of `kind: "question"`, render
   `<ApprovalCard approval={item.approval} mode="page" canDecide={...} onResolved={onAction}
   members={membersById} productId={null} productIdFailed={false} />` — `canDecide` computed the
   same way `RequestDecisions` already computes it (`isAdmin || isMyGate(a, userId, assignedToMe)`).
4. **Mount `RequestActionDock` once inside `DossierPage`**, passing `dossier`, `membersById`,
   `isAdmin`, `userId`, `assignedToMe`, and `onAction={load}` — the same props/values already threaded
   to `SectionCard`/`RequestDecisions` (VD7), no new identity plumbing.
5. Leave `RequestDecisions`'s existing rendering untouched for now (`tasks/02` is where its
   `part="mine"` question/sectionless-gate cards actually get removed from the inline page in favour
   of the dock — or confirm in `tasks/02` whether removing them there is in scope; if this task
   finds itself needing to delete `RequestDecisions` content to avoid a duplicate action surface,
   stop and flag it as a scope question for `tasks/02` rather than deciding it here, since VD1–VD8
   do not explicitly call for `RequestDecisions`'s removal).

## Evaluation Criteria

1. `dockItems()` returns one entry per pending question/sectionless-gate item assigned to the viewer
   (mirrors today's `pageDecisionGates` `part="mine"` set), each carrying a stable `id`.
2. `RequestActionDock` renders no dock chrome when `dockItems()` is empty (spec EC1).
3. A pending question tab's body is `<ApprovalCard mode="page" .../>`, structurally identical to
   today's inline `RequestDecisions` question card (spec EC2).
4. Resolving a question (answer + submit, or approve/reject) removes its tab on the next `load()`
   (spec EC5, question half only — sign-off resolution is `tasks/02`'s to verify).
5. The active tab survives a poll tick that resolves a *different* tab, and is cleared/reselected
   when the tab whose id it held disappears (VD2's poll-safety requirement) — exercised against the
   page's existing 3s poll, not asserted from state alone.
6. `yourTurn`'s existing anchor-link output (the "Agree the scope" / section links atop the page) is
   unchanged (Review Notes: do not fold it into `dockItems`).
7. `uv run pytest` passes at the recorded baseline; no Python source is touched by this task.

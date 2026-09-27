# Task 02 — one flow controller; the pop-up holds every item; the page has no controls; questions name their stage

**Spec:** [phase-b/83](../spec-plan.md) · ADR 0221 §1 · VD1–VD4 · session B · SPA only · no migration

## ⚠️ Before you start

- **SPA only.** No server file changes. If a field you need is not on the `Dossier` payload, stop and
  ask (K1). Do not derive it client-side from a hand-written list.
- **No client-side stage list** (S1 invariant). Stage order and labels come from `dossier.stages`.
- `ScopePanel` / `level_1_decision` are untouched (VD3). `StageBlock` / `SectionCard` stay
  read-only as phase-b/80 built them.
- Server permission checks (ADR 0151) stay the authority. `canAct` only decides whether buttons render.
- No new tests (K7). No commit or push: a push deploys (K8).

## Steps

1. **The controller (VD1).** Create `agent_monitoring/frontend/src/pages/requestFlow.ts` exporting
   `requestFlowController(dossier, viewer)` and its item type. Move into it the logic now in
   `dockItems` (the section sign-off half, including §11's `waiting_for_pr` case and
   `isNotYetLive`), `pageDecisionGates`, and `isMyGate`. Remove the viewer filter: every pending item
   is returned, with `mine` and `canAct` set per VD2. Attach `stageKey` (sign-off: the section's
   `stage`; question: `patch_data.questions[0].target_stage`; other gates: the stage whose
   `gate_types` contains the approval's type). Sort `mine` first, then by index in `dossier.stages`.
   The function must be pure: no hooks, no fetches.
2. **The dock renders the controller (VD2).** `RequestActionDock` takes its tabs from
   `requestFlowController(...).items`. Label each tab with the item's label; the tab body names who
   the item is for. When `canAct` is false, render the content without controls, with
   `For <persona label> — only they or an admin can answer` where the controls would be. Pass `canAct`
   into `RequestDecisionCard` / `SignoffTabBody`, replacing their own computation. Keep phase-b/81's
   poll-safety rule: tab ids stay stable across polls.
3. **The page has no controls (VD3).** `RequestDecisions` renders the controller's items that are
   not sign-offs as read-only rows: title, `For <persona>`, `About: <stage>`, age. No `ApprovalCard`,
   no `DecisionActions`, no buttons. Keep `id="decisions"`. The "Waiting on you" box's links read the
   controller's `mine` items. `yourTurn`'s level-1 "Agree the scope" link stays as it is.
4. **Stage label (VD4).** In each dock tab body and each read-only row, show `About: <label>`, where
   `<label>` is `dossier.stages.find(s => s.key === item.stageKey)?.label`. Omit the line when
   `stageKey` is absent.
5. **Delete the old filters.** Remove `dockItems` and `isMyGate` from `Dossier.tsx`, and every other
   local "is this mine" check that the controller now owns. Keep the `DockTab` type only if the
   controller's item type does not replace it.
6. **Docs.** Reconcile the sections the `docs_sync` hook names. Update the `map/` surface row for the
   request page (pop-up = the only action surface). Append one implementation-log entry.

## Evaluation Criteria

1. `npx tsc -b` in `agent_monitoring/frontend/` exits 0.
2. `grep -n "function dockItems\|function isMyGate" agent_monitoring/frontend/src/pages/Dossier.tsx`
   → 0 hits. `grep -rn "requestFlowController" agent_monitoring/frontend/src/` → one definition in
   `requestFlow.ts`, plus call sites for the dock, `RequestDecisions` and the "Waiting on you" box
   (paste them).
3. `grep -n "ApprovalCard\|DecisionActions" agent_monitoring/frontend/src/pages/Dossier.tsx` → every
   remaining hit is inside the dock's tab bodies (`RequestDecisionCard` / `SignoffTabBody` reached
   only from `RequestActionDock`). Paste a call-site list showing `RequestDecisions` renders neither.
4. `grep -rn "target_stage" agent_monitoring/frontend/src/` → ≥ 1 hit, in `requestFlow.ts`.
   `grep -rn "About: " agent_monitoring/frontend/src/pages/` → ≥ 1 hit.
5. **No item lost (Review Note 4).** Take the `Dossier` JSON of a request with ≥ 1 pending
   `planning_question` whose `assigned_to` is null. Use a local fixture or the owner's live request
   from the evidence picture, read-only. Show, by a scripted DOM check or a short `tsx`/node run of
   the pure function, that:
   (a) that question is in `items` with `mine: false` for a non-holder, and `canAct: true` when
   `isAdmin`;
   (b) `items.length` ≥ the old `pageDecisionGates(dossier).length` plus the old `dockItems` sign-off count.
6. The invariant `grep -rn "SIGNOFF_STEPS\|DEFAULT_SIGNOFF_ORDER\|_REQUEST_SECTIONS" agent_monitoring/ agent_core/`
   → 0. No new literal stage list: `grep -n '"analysis", *"design"\|"Analysis", *"Design"' agent_monitoring/frontend/src/`
   → 0 hits.
7. **Owed, named individually if not run:** browser walk on the deployed app (Auth0 sign-in needed).
   The walk must cover:
   - the evidence-picture request shows no buttons on the page;
   - its unassigned PM question is a pop-up tab reading `About: <stage>`;
   - an admin can answer it from the pop-up;
   - a non-admin, non-holder sees that tab read-only.

# Task 03 — The question thread in the SPA, and the doc reconcile

**Spec:** [The clarifying question is a routed gate](../spec-plan.md) · unit **D16** · session **B** (alone)
**Migration:** none. If you reach for `alembic revision` in this task, stop and report it.

## ⚠️ Before you start

- **`tasks/01` and `tasks/02` must both be built and every criterion of both verified.** This task
  renders the payload they settled; it changes no backend behaviour.
- Read [ADR 0108](../../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
  §3, §6, §9; [ADR 0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §1 (the verb UI is built — `DecisionActions` renders all six on every card, and this task adds a
  form to one of them, it does not build a verb UI);
  [ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
  (the four-location shell — **do not add a fifth location**); and the spec's **VD5, VD8, VD11** and
  **Review Notes 4, 7, 9**.
- **Read these before writing:** `agent_monitoring/frontend/src/pages/Approvals.tsx` and its
  `DecisionActions` component, and `Dossier.tsx` where the per-gate rows render. The `ux_intent` and
  `feature_scope` cards are the shape to follow.
- **`docs/archive/product/dashboard-spec.md` is superseded and must not be implemented from**
  ([ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)),
  even though it is still the most detailed screen inventory in the repo.

## Steps

1. **The `planning_question` card renders the thread**: the questions in this approval, the persona
   it is for, who it is assigned to, and — once resolved — the answers beside their questions. One
   answer field per question, so the reader can see which answer belongs to which.
2. **`approve` submits the answers** as `tasks/02` step 1 defined. **The approve control is disabled
   while any answer is empty**, so the 422 is a backend guarantee rather than the primary UX
   (Review Note 4) — the server rule stays and is still tested; this only stops a user reaching it.
3. **The round is shown** (VD8) — "round *n*" on the card. **No warning, no colour change, no nudge at
   any round count.** Surfaced, never enforced ([ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md));
   a badge that turns red at round 4 is a governor with a stylesheet.
4. **`recycle` is not offered on this card** (VD11) — the other five verbs are, unchanged. The
   backend 422 stays as the enforcement; this removes the control that can only ever fail.
5. **The reject path is legible** (Review Note 9): the card says a rejection's reason becomes the
   answer of record and planning re-runs, so a reviewer is not choosing between "reject" and "answer"
   without knowing what reject does here.
6. **Reconcile every doc section the `docs_sync` hook names.** At minimum:
   - `docs/product/hitl-decision-model.md` — **rows 2 and 3 move to ✅**, and the **2026-08-27 update's
     claim that rows 2/3/6 "have no equivalent in the dossier flow either" is no longer true for 2 and
     3** and must be corrected, not left standing. Add a dated update note naming unit D16 and
     [ADR 0108](../../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md).
   - `docs/product/approval-model.md` — the reserved `planning_question` row moves from ⬜ to built,
     with what approving causes (rule 3) and what rejecting causes (rule 5); its
     *"would still need a payload column + screen"* note is now answered by `patch_data` and this task.
   - `docs/product/personas.md` — Product Manager and Domain Expert gain the clarifying-question
     decision point.
   - `docs/constitution/product/map/03-runtime-flows.md` — a new flow row for the
     ask → route → answer → re-invoke round trip.
   - `docs/constitution/product/map/05-surface-map.md` — the `answers` payload on the resolve route.
   - `docs/status/backend-ui.md` — a dated entry for the new card.
7. **Flip the spec-plan's `**Status:**` line to `built`** with the date and the verified pytest count,
   and let the Stop hook regenerate the rollups. **Never hand-edit `specs/README.md`,
   `not-built.md`, `unit-catalog.md`'s generated block or `CLAUDE.md` §8.**

## Evaluation Criteria

1. **The thread renders.** Screenshot or paste the rendered `planning_question` card showing the
   questions, the persona, the assignee, the round, and one answer field per question.
2. **Approve is blocked until every answer is filled.** Paste/screenshot the disabled control with one
   answer empty, then enabled with all filled. Then confirm the **server** rule still holds
   independently: re-run `tasks/02` criterion 2's 422 against the API directly and paste it.
3. **The answers reach the backend in the shape `tasks/02` expects.** Paste the request body the SPA
   sends and the resulting `patch_data`.
4. **`recycle` is absent from this card and present on others.** Paste the rendered verb set for a
   `planning_question` card (five verbs) and for a `feature_spec` gate card (six).
5. **No round governor** (VD8, step 3). Drive a card to round 4 and paste/screenshot it — the round is
   shown, and there is no warning, no colour change and no disabled control. Then
   `grep -rn "round" agent_monitoring/frontend/src/pages/Approvals.tsx` and show no threshold
   comparison.
6. **Resolved cards show answers beside questions.** Paste the rendered resolved card.
7. **No fifth nav location** ([ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)).
   Paste `git diff --stat -- agent_monitoring/frontend/src/components/Nav.tsx` ⇒ empty, or explain.
8. **The frontend builds.** `npm run build` (or the repo's build command) in
   `agent_monitoring/frontend` exits **0**. Paste the tail of the output.
9. **Every doc section the hook named is reconciled.** Paste the hook's list and, for each, the diff
   hunk that reconciles it. Specifically show `hitl-decision-model.md` rows 2 and 3 as ✅ **and** the
   corrected 2026-08-27 update sentence.
10. **The generated blocks are untouched by hand.**
    `uv run python scripts/spec_status_rollup.py --check` exits **0** after the Status flip, and
    `uv run python scripts/render_agent_rules.py --check` exits **0**. Paste both exit codes.
11. **Test suite.** `uv run pytest` — report the real count against `tasks/02`'s closing count. No new
    tests (K7).

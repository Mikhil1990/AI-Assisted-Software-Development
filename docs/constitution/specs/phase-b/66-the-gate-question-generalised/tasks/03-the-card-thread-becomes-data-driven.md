# tasks/03 — The card thread becomes data-driven

**Unit:** U16 · **Spec:** [../spec-plan.md](../spec-plan.md) · **Session:** B (after `tasks/02`) · **Stream:** `frontend-ux`
**Governing ADRs:** [0197](../../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§6 · [0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§4 (one card for every viewer) · [0114](../../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§4 (options, never preselected)

## ⚠️ Before you start

- `tasks/02`'s Evaluation Criteria are **verified in full first** — the server must already
  open and resolve questions under the routing rules before the card generalises.
- Read [ADR 0197](../../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
  §6. The change is **exactly two branches made data-driven** — nothing else. If a diff touches
  the verb logic, the option chips, the disabled-approve hint or the thread's answer ordering,
  it has drifted.
- One card for every viewer (ADR 0113 §4): no branch anywhere on the viewer's persona.
- The headline copy keys on the payload's `stage` (default `plan`), which the server writes in
  `tasks/02` — the SPA never infers it from the approval type.

## Steps

1. **`agent_monitoring/frontend/src/pages/Approvals.tsx`**: replace `isPlanningQuestion`
   (line 256, `approval.type === "planning_question"`) with a data-driven
   `hasQuestionThread` — true when the parsed `patch_data.questions` is a non-empty array.
   The thread block, the per-question answer fields, the round number and the answer-on-approve
   payload read from the same parsed shape they read today.
2. **`agent_monitoring/frontend/src/copy.ts`**: the headline for a question-thread card
   (line 103, "There's a question before planning can finish") gains per-stage variants keyed
   on the payload's `stage`, with `plan` (and its absence on legacy rows) rendering today's
   copy byte-for-byte. No other copy changes.
3. **`DecisionActions.tsx`**: the recycle-hidden branch follows the same data-driven flag —
   a card carrying a question thread hides `recycle` (the server refuses it with a 422 anyway,
   ADR 0108 §9; the UI keeps telling the truth).
4. **Verify with real signals:**
   - `npx tsc -b` and `npm run build` inside `agent_monitoring/frontend/` — both exit 0.
   - Real-browser walkthrough: open a staged question card (or the existing planning-question
     fixtures) — the thread renders with questions, options, round; approve stays disabled
     until every answer is filled; answers ride the approve payload; a second signed-in viewer
     sees the identical card.
   - A card **without** `questions` in `patch_data` renders exactly as today (no thread, no
     copy change) — the screenshot diff against `main`'s render is the proof.
5. **Close the spec:** flip the spec plan's **Status** line to `built` **only if** every task
   file's criteria are recorded verified (name any that are not, honestly); run `uv run python
   scripts/spec_status_rollup.py --write` and confirm the generated tables updated.

## Evaluation Criteria

- `npx tsc -b` and `npm run build` both exit 0 (real output recorded in the implementation log).
- The browser walkthrough shows: the question thread on a `stage`-carrying card with per-stage
  headline; approve gated on every answer; the approve payload carrying the answers; two
  viewers seeing one identical card.
- A no-thread card renders byte-identically to `main` (screenshot/diff evidence in the log).
- `grep -n "isPlanningQuestion" agent_monitoring/frontend/src/pages/Approvals.tsx` returns
  **no matches** — the type-keyed branch is gone, replaced by the data-driven flag.
- `uv run pytest` exits 0; the before/after count is recorded; the spec plan's Status line and
  the rollup output agree.

## Close the loop

Append **one** dated entry to `docs/status/phase-b-implementation-log.md` — steps, criteria
with signals (including the walkthrough), test counts, files touched, any criterion not
verified named with why. The map (`docs/constitution/product/map/`) rows this build moves —
`map/05`'s approval-card surfaces and `map/03`'s approvals table question row — are reconciled
in the same session per the `docs_sync` hook's list.

# Task 04 — RICE at `feature_scope`, the verb UI, and the two product docs reconciled

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D12 · **Governing ADR:** [0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §1/§4 · **Migration:** none

## ⚠️ Before you start

- **`tasks/03` must be done first**, with its criteria verified.
- Read ADR 0102 §4's placement paragraph — the score goes to the **Business Stakeholder** at
  `feature_scope`, not to the Architect at `level_1_decision`, and the reason is the persona, not the
  data's convenience.
- Read the spec's **Review Notes 5, 7, 8 and 9**.
- Read `agent_monitoring/frontend/src/pages/Approvals.tsx` and `Dossier.tsx`, and unit S5's aging-band
  rendering — the verb UI sits beside it, not on top of it.
- Record `uv run pytest` before your first edit.

## Steps

1. **The `feature_scope` gate renders the score** with the four inputs, each labelled *derived* or
   *entered*, each editable, and Reach visibly required before a `rice` value appears.
2. **It is advisory and reads as advisory.** No badge implying a threshold, no colour implying pass or
   fail, no ordering that buries a low score. It is a number in front of a person who is deciding.
3. **The risk score renders separately** where it already does, with no shared control and no combined
   figure.
4. **The verb UI**: the six verbs on every approval, with the reason field mandatory for `reject`, `kill`
   and `recycle`, and `recycle` behind its own confirmation naming the agent that will re-run and that it
   costs a model call. `hold` visibly keeps the item in the queue.
5. **Conditions on `approve_with_conditions`** are entered as text, shown on the packet, and shown to
   every downstream signer. Nothing verifies them and the UI does not imply anything does.
6. **Docs — this is a criterion, not cleanup.**
   `docs/product/approval-model.md`: the state machine gains the six verbs; the "what the schema does not
   have" table loses `supersedes`; the ⬜ *no regeneration from reason* and ⬜ *no consumer of the reason*
   markers become ✅.
   `docs/product/hitl-decision-model.md`: **row 10 widens** from "reject with a reason" to the full verb
   set, and row 1 records that the worth-it gate now carries an advisory RICE score.
   `docs/status/backend-ui.md` gains a dated entry.

## Evaluation Criteria

- The `feature_scope` gate's API response carries the score with per-input source labels and a separate
  risk object. Show the actual JSON and show the two are distinct objects (Review Note 8).
- With Reach empty, the UI shows no `rice` value and prompts for it; entering Reach produces the value.
  Show both states.
- All six verbs are reachable from the approval UI; `reject`, `kill` and `recycle` block submission with
  an empty reason; `recycle` requires a distinct confirmation naming the producing agent. Show each.
- A `hold` leaves the item visible in the approvals list with its aging band intact. Show the list before
  and after.
- `grep` the frontend for any comparison of a RICE value against a constant, any threshold styling, or
  any sort keyed on it — show none exists.
- `docs/product/approval-model.md` contains **no** ⬜ marker on *regeneration from reason*, *consumer of
  the reason*, or `supersedes`. Show the diff of that section.
- `docs/product/hitl-decision-model.md` row 10 names all six verbs. Show the row.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

DORA or cycle-health metrics. Enforcing a condition. Any threshold. Units **D10** and **D11**.

## Close the loop

Part of session **B2** with `tasks/03` — **one** dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files, their Steps and both sets of
criteria with real signals, pytest before/after, files touched, and `approval-model.md`,
`hitl-decision-model.md`, `backend-ui.md`, `map/04` reconciled. **This is the last task of unit D12** —
flip the spec-plan's `**Status:**` line to `built` with the date and verified pytest count, and state
plainly any criterion across the four task files that could not be verified and why.

# Task 02 — Just-in-time gate opening: the resolve path opens the next step, and the bend rules hold

**Spec:** [phase-b/57](../spec-plan.md) · **Session:** Session A (tasks 01–02, server) — this is task 02
**Governing ADR:** [0185](../../../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §3–§7
**Depends on:** task 01 verified in full (the helper exists; its criteria are met).

## ⚠️ Before you start

- **Task 01's Evaluation Criteria must all be met and verified first** — this task builds on the
  helper; a helper that is wrong here becomes a product that opens the wrong gates.
- The closed decisions this task implements — never re-open them: **just-in-time opening**
  (a not-yet-live gate has **no approvals row** — Approach A; filtering is rejected, ADR 0185 §3);
  **no admin override, none** (Q5 — if a test scenario seems to need a skip, the scenario is
  wrong: the release valve is persona-slot reassignment, ADR 0151 §1); **send-back parks**
  (Q4a); **re-cut freezes completed steps and re-orders only the rest** (Q4b); **auto-delegation
  decides in its turn** (Q3); **notifications fire at open time** (Q7).
- `_open_ratified_persona_gates` (`_helpers.py:4022`) and `_maybe_open_closing_gate`
  (`_helpers.py:3569`) are the heart of this task — read both, and the close condition's current
  assumption that persona gates were pre-opened (Review Note 2), before editing.
- **Grandfathering is load-bearing:** every change here is behind the stored-order discriminator.
  A request with no stored order must resolve exactly as today — run the legacy path's criteria
  too.
- No migration, no new tests unless asked (K7), no commit/push (K8), land on `main` (N18).
  `uv` is broken — `.venv/bin/python -m pytest`.

## Steps

1. **Open the first gate only.** On level-1 approval, the sequenced path opens **only the first
   live step's** approvals row (instead of one per ratified persona). Personas not ratified are
   still marked `not_required` (the close condition depends on it, ADR 0100 §3).
   `notify_approval_created` fires here — the moment of opening is the moment of notifying.
2. **Each resolve opens the next.** Every resolve route, after a successful resolution, asks the
   sequence helper for the next non-skipped step and opens it (with its notification). Direct-ratify
   sections 11/12: resolving the turn means the section flip — the route that flips §11/§12
   triggers the same "open next". The build chain stays fixed and causal: `feature_spec_build` →
   `ui_review` (when the diff touches UI) → `feature_build_pr` (created by `ui_review`'s approval,
   `_helpers.py:1150`) → closing go/no-go.
3. **The close condition, re-derived.** `_maybe_open_closing_gate` reads the sequence helper: the
   go/no-go opens when the stored order's sign-off steps are all `resolved`/`skipped`, the build
   chain is done, and every live hand-off's merge-gate is decided (ADR 0179's ledger rule
   unchanged). Remove the assumption that all persona gates were pre-opened.
4. **The bend rules.** Send-back at the live step re-lives exactly that step (park); planning
   question rounds keep the step live. A level-1 re-cut (repo set / personas change, ADR 0177)
   freezes resolved steps, marks dropped personas `skipped`, and re-runs the **LLM order pass for
   not-yet-started steps only** — completed positions are never rewritten. Auto-delegated gates
   resolve through the same resolve route when their turn comes — verify no side door decides a
   row that does not exist yet.
5. **Postgres parity** as in task 01, step 4.

## Evaluation Criteria

All verified with real signals before Session B starts:

1. `.venv/bin/python -m pytest` passes; before/after counts in the log entry (no regression).
2. **Just-in-time (scripted, scratch DB):** on level-1 approval of a sequenced request with four
   ratified personas, `db.list_approvals` contains **exactly one** new pending persona gate row —
   not four; the notification job recorded exactly one `approval_created` emission at that moment.
3. **Sequential advance:** resolving the live gate yields exactly one new pending row — the next
   non-skipped step; `GET /api/approvals` for the persona of a step two places later in the order
   returns **no row** for it (absence, not a filtered row).
4. **Direct-ratify turns:** flipping §11 (`sections["11"] == "ratified"`) on its turn opens the
   next step with **no approvals row created for §11 itself**.
5. **Close:** a sequenced request walked through its whole order opens the closing go/no-go
   (`_maybe_open_closing_gate` fires) and closes on its approval — a request that skipped two
   `not_required` personas closes identically (Review Note 4: the skip advances exactly once —
   assert no double-open of the next step).
6. **Bend rules (scripted):** send-back at step 3 of 5 leaves exactly step 3 pending, steps 1–2
   resolved, steps 4–5 with no rows; a planning-question round on the live step changes no row
   states. A re-cut that drops a resolved persona and adds a new one leaves resolved steps'
   resolutions intact, marks the dropped one `skipped`, and the new persona's step position comes
   from the re-run pass over the not-yet-started steps only.
7. **Legacy requests unchanged:** the full resolve walk of a no-stored-order request produces the
   same approvals rows, in the same states, as the pre-change code — verified by running the
   legacy path end-to-end on a scratch DB before/after the change and diffing the row lists.
8. Map rows for `_maybe_open_closing_gate` / the open-next route behavior (`map/03`, `map/05`)
   updated in this task.

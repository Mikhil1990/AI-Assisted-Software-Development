# 0157. An `auto` proposal never overwrites a confirmed answer, and a proposal is confirmable in the UI

**Status:** Accepted
**Date:** 2026-09-18
**Raised by:** a user bug report against the Product page: step 3 "Answer our questions" sat
at *in progress* with the detail "Answer questions: 3 to confirm" while the step's own body
said "Read and understood — no open questions." and offered one button labelled **Done**
that changed nothing. There was no reachable control anywhere in the SPA that could move the
step to done.

## Context

Two separate defects met on that screen.

**There was nowhere to confirm a proposal.** `compute_completeness`
(`agent_core/ontology/loader.py`) deliberately skips every `produced_by='auto'` answer row —
an auto value is a proposal, not an answer ([ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
§2, Review Note 4), and counting it would silently accept the model's guesses. That is
correct and stays. But the understanding run stores LLM proposals for *any* required field as
`auto` (`agent_core/cli/onboard.py::_store`), and the whole SPA had exactly two callers of
`postProfileAnswer`: the parts tree's per-item Confirm (covering `parts` alone) and
[ADR 0155](0155-critical-vs-good-to-have-product-questions-and-free-text-clarification.md)'s
clarify-critical box (firing only for fields already in `unresolved_critical`). A
`product_name` or `product_description` proposal was therefore unconfirmable by any means —
"Rename product" PATCHes `product_profiles.name` and never writes the `product_name` answer.
The step could not be finished, and re-running understanding only re-proposed the same values
as `auto`.

**An `auto` write could demote a human answer.** `db.upsert_profile_answer` (both backends)
branches on the content hash: an unchanged value with a new `produced_by` flips the producer
without a version bump (the confirm-a-proposal case), but a *changed* value takes the UPDATE
branch, which overwrites the value **and** resets `produced_by` from whatever it was to the
caller's. So a re-run proposing a different value silently replaced a person's confirmed
answer with a machine guess, and the step that had gone green went back to blocked with no
trace of what happened. Nothing in the store said a confirmed answer outranks a proposal.

## Decision

### 1. A `produced_by='auto'` write never overwrites a row whose `produced_by` is anything else

In `db_sqlite.py::upsert_profile_answer` and its `db_postgres.py` twin, the
content-hash-differs UPDATE branch is guarded: when the incoming `produced_by` is `'auto'`
and the existing row's `produced_by` is not `'auto'` (and not `NULL`), the write is a no-op
and the existing row is returned unchanged. Every other combination is unaffected — `auto`
over `auto` still updates, a human write over anything still updates, and the same-value
producer flip is untouched.

The guard lives in the **store**, not in `api/_helpers.py::ingest_profile_answer`, because it
is an invariant of the row rather than a rule of one write path: a direct store call must not
be able to bypass it. Both backends carry it identically ([ADR 0007](0007-storage-backend-router.md)).

### 2. The rejected proposal is dropped, not recorded and not re-asked

When the guard fires, the incoming value is discarded silently. We deliberately do **not**
open a `product_questions` row asking the person to adjudicate ("we now read X as *new*, you
said *old*"), and we deliberately do **not** add a column to hold the superseded value.

The disagreement is real information, and a future unit may want to surface it. It is not
built now because its actual cost is question volume — every re-run that disagrees would ask
again, so it needs a dedupe rule and a product judgement about how often the interview is
allowed to second-guess a person. That is a decision about the interview, not about the
store, and it was not worth blocking this fix on. The column option was rejected outright:
a migration for a field nothing reads.

**The person's answer always wins, and they are never told it was challenged.** That is the
accepted cost of this decision, recorded here so a later session does not read the silence as
an oversight.

### 3. An `auto` proposal on a required field is confirmable in "Questions for you"

The proposals that block the step render as cards in the same card the open questions use
(`ProductQuestions`), in the same visual family — not a new panel elsewhere on the page.
Each names its field from the ontology's own `label` (`GET /api/ontology`, already fetched
for ADR 0155's warning names — never a second hardcoded label map), shows the proposed value,
and offers **Confirm** · **Change** · *I don't know*.

- **Confirm** POSTs the same value through the existing `POST /api/profile/answers`, which
  fixes `produced_by: "interview"` — the same-value-different-producer branch flips the row
  without a version bump. Confirming approves nothing else (ADR 0071 Review Note 2).
- **Change** posts a replacement through the same route. An enum field reuses the ontology's
  `enum_values`/`option_labels` and the existing "Other" free-text path
  ([ADR 0148](0148-every-asked-enum-field-offers-other-and-free-text-matching-is-whole-word.md),
  [ADR 0150](0150-a-typed-other-answer-is-matched-to-an-option-by-one-small-llm-call.md)),
  so normalization and write-through behave exactly as they do for any other answer.
- ***I don't know*** posts `unknown: true`, ADR 0155's first-class terminal state: the field
  leaves `missing_required`, and a `critical` field lands in `unresolved_critical` instead —
  the existing yellow warning, never a block.
- **Dismiss is deliberately absent.** On a `QuestionCard` it is a *question row's* status
  change whose only effect on the profile is that it also posts `unknown=True` (ADR 0155 §3).
  A proposal has no question row, so a Dismiss button would be a second control with exactly
  the same effect as *I don't know* — the duplication D11 removed from the re-run control.
- **`parts` is excluded.** It has its own per-item Confirm in the parts tree
  ([ADR 0142](0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
  §2); two controls doing one job is what D11 removed.

### 4. The blocking set is derived once, and the header counts it

`understanding.ts` exports `autoProposalKeys(completeness, answers)` — the `auto` answers
whose field is in `missing_required`, minus `parts`. `answerWork`'s `toConfirm` counts that
set instead of every `auto` row, so the number in the step header is the number of cards in
the step body **by construction** rather than by coincidence. A non-required `auto` answer
blocks nothing and is no longer counted or shown.

The `answer` step's `NextAction` is deleted rather than wired: `StepList` excludes `answer`
from `StepAction` for the same reason it excludes `signoff` — the step body owns its
controls, and `ProductQuestions` is that body. Its label duplicated `answerDetail` verbatim,
so nothing is lost.

### 5. A button that starts a job never says "Done"

`rerunButtonLabel` returned `"Done"` on `succeeded` and `"Failed"` on `failed`, and held that
label until the page unmounted — a terminal-state word on a control that starts a job, on the
one step a person was trying to finish. The label is now the stable action
(*Re-run understanding*), with `Queued…`/`Running…` kept as the disabled-state text, and the
job's terminal state moved to a separate status line under the button.

## Consequences

- A person can finish "Answer our questions" — the step's blockers are all reachable.
- A confirmed answer survives every subsequent understanding run.
- A model disagreement with a confirmed answer is lost. §2 names this and why.
- No migration, no new route, no new store column. `POST /api/profile/answers` and
  `GET /api/ontology` are unchanged; this is which surfaces call them.

## Rejected alternatives

- **Make `auto` count toward completeness.** Would have fixed the stuck step in one line and
  silently accepted every model guess as a person's answer — exactly what ADR 0071 §2 and
  Review Note 4 exist to prevent.
- **Guard in `ingest_profile_answer` instead of the store.** Leaves a direct store call able
  to demote a human answer; the invariant belongs to the row.
- **Surface the rejected proposal as a question** (§2) — deferred, not refused.
- **Record the superseded value in a new column** — a migration for a field nothing reads.

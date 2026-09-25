# 0206. The brief's "Decisions this feature needs" become routed questions — there is one question channel

**Status:** Accepted — decided 2026-09-24 (Mode A, unit **U19**, stream `agent-context`). Spec
[phase-b/69](../constitution/specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md).
**Date:** 2026-09-24
**Amends by name:** [ADR 0194](0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
(the brief's `decisions_needed` shape: `for: requester|product_manager` becomes a
`[persona|kind]` tag, and each item opens a question gate).
**Builds on:** [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
(routing and kind tags), [ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)
§2 (a producer that cannot re-run has its answer appended to the brief),
[ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md),
[ADR 0204](0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md).

## Context

The persona pass at intake drafts a `decisions_needed` list. The list is tagged only
`requester|product_manager`, so it has no kind and goes through no routing check, and it is shown
as-is under "Decisions this feature needs" on the §01 and §03 cards. That is how technical
questions reached the business stakeholder (ADR 0203's context). It is also a second question
channel: nobody is asked, and nothing records an answer. The owner's ruling, 2026-09-24: **one
channel**. Each decision reaches its owner as a real question.

## Decision

### 1. The brief's decisions are tagged like every other question

The intake prompt asks for `decisions_needed[]` items shaped
`{question, persona, kind, options?, blocking}`, worded in the register of the target persona
(ADR 0203), and parsed with the same degradation rules as planning questions. An item whose
persona or kind is outside the vocabulary loses that part of its tag at parse time and is never
rejected. The brief keeps the list as it was drafted, as part of its record.

### 2. Intake opens them as gates, at the `intake` stage

After the brief is stored, `_run_persona_pass`'s caller opens the tagged items through
`_open_planning_question_gates(stage="intake", replay_action=None)`. That gives them the routing
checks, the dedup, the assignment chain and the dialog (ADR 0205). **The persona pass is not
re-run on an answer.** It has no replay; the answer is appended to the brief (ADR 0198 §2's
no-replay branch), and the next producer reads it. A routing mismatch is logged and skipped, never
raised, because intake must not fail over a question (ADR 0194 §2's fail-open rule).

### 3. The cards stop listing the decisions verbatim

The "Decisions this feature needs" block on the §01 and §03 cards is replaced by a line showing
how many questions for this section's owner are open or answered, with a link to them.
**A card never lists another persona's question.**

## Rejected alternatives

- **Keep it as a read-only list, filtered by owner.** This was the owner's other option, and they
  declined it. It keeps two channels, and nobody is prompted to answer.
- **Re-run the persona pass on an answer.** That would re-draft the persona set and the brief for
  one answer. The brief append already carries the answer forward.

## Consequences

- One prompt shape change and one call to `_open_planning_question_gates`. On the cards, one block
  is replaced. No migration: old briefs keep their `for:` items, which render as they are drafted
  and are never opened as gates.

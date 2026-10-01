# 0239. Every question carries one recommendation, and an answer records whether it was the recommendation; a human still answers

**Status:** Accepted (decision recorded; code built, owner demo pending — see the spec Status line — unit U45, spec [phase-b/88](../constitution/specs/phase-b/88-trust-your-recommendation/spec-plan.md))
**Date:** 2026-10-01
**Request:** [07-trust-your-recommendation](../constitution/requests/07-trust-your-recommendation/request.md) — contract rows C1, C2, C3
**Amends:** [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) §4(a) (options only "when the question has a small set of plausible answers"); [ADR 0206](0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) §1 (the intake item's `options?` shape).
**Upholds:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only a human decision ratifies), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5 (an admin substitute is shown as one), [ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) §3 (auto coverage never answers a question), [ADR 0218](0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) (an answer unlocks the stage; unchanged).

## Context

On request `422e003c` the owner answered five intake questions with "i trust your recommendation" or
"i trust your judgement". None of those questions had a recommendation: the intake prompt asks for
options only "when genuinely choosing between named options", as plain strings, with no recommended
mark. Across production (snapshot 2026-10-01), all 8 "trust" answers were on intake questions, and
0 of 50 intake questions carried a recommendation. Planning-stage questions already do (31 of 37).

The answer is stored as a bare string in `patch_data.answers`. It is passed to the brief, to the
re-run's answers file and to the context bundle as `A: i trust your recommendation`, so the next run
receives a sentence with no content. Nothing records that a person accepted the agent's answer rather
than giving their own. That difference matters: in the same request, the Analysis recommendations the
owner accepted rested on doc claims the code did not back.

Request 07's [evidence](../constitution/requests/07-trust-your-recommendation/evidence.md) has the
references.

## Decision

1. **Every question carries one recommendation.**
   - A choice question keeps 2–4 options, exactly one marked recommended (ADR 0114 §4(a) unchanged
     there).
   - An open-ended question carries **one proposed answer**, held as a single option marked
     recommended. This replaces ADR 0114 §4(a)'s "leave an open-ended question with none".
   - Intake's `decisions_needed` items use the same option shape as planning, `{text, recommended}`,
     never a bare string. This replaces ADR 0206 §1's `options?` shape.
   - The rule lives in the one place every producer reads the question rules from.
   - A question that arrives without a recommendation still opens (degrade, never reject). It just
     has nothing to accept.
2. **An answer records its source.**
   - Each answer gets one of `recommendation`, `other option`, `own words`.
   - The server sets it by exact match of the answer text against that question's options. The
     client does not send it, and free text is never parsed for intent.
   - Who and when stay `resolved_by` / `resolved_at`. The stored answer text is the recommendation's
     own words.
   - **There is no delegation record.** Accepting a recommendation is the answerer's decision on
     that one question, not a hand-off.
3. **Who, and never.**
   - Only the person the question is assigned to may accept, or an org admin standing in (ADR 0045
     §5, shown as a substitute).
   - One question at a time. There is no "accept all" and no standing per-persona setting.
   - Never on a sign-off: a sign-off is not a question (ADR 0035).
   - Never by auto coverage: ADR 0198 §3 stands, and a model never answers.
   - Every question kind allows it.

## Rejected alternatives

- **Options only where plausible** (ADR 0114 §4(a) as it was). This leaves the open-ended questions,
  where every "trust" answer happened, with nothing to trust.
- **A delegation table (who, what, when).** It models a standing hand-off that did not happen, and it
  duplicates `resolved_by` / `resolved_at`.
- **Store only the chosen text.** An accepted recommendation then cannot be told apart from the
  person's own answer, and the next producer cannot tell an agent's guess from new knowledge.
- **A standing "trust the agent for this persona" setting.** That is a model answering for a person,
  which ADR 0198 §3 forbids.
- **Forbid acceptance for some kinds (e.g. security).** Each acceptance is still a human choice, and
  the rule was not asked for.
- **A "Trust" button that submits at once.** It bypasses the empty answer box ADR 0114 §4(a) keeps.
  The recommended option still only fills the box.

## Consequences

- Every producer prompt changes, so `effective_prompt_hash` moves for intake and planning calls.
- The question payload's option shape is uniform. Readers that treated intake options as strings
  (the brief's "Decisions" list on the request page) move to `{text, recommended}`.
- `patch_data` gains `answer_sources` beside `answers`, and `answered_as_substitute` when it applies.
  No migration: both are keys on the existing JSON column.
- The brief, the re-run answers file and the context bundle carry the source on every answer line.
- Existing answers are not backfilled (request 07 contract C6); a row without `answer_sources` reads
  as before.

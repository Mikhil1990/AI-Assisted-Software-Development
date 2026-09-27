# 0218. A question for an earlier stage locks the live stage, a question for a later stage does not exist until that stage, and every question blocks

**Status:** Proposed — pending its own review under the new request process (owner, 2026-09-26, request 04 statement #22)
**Date:** 2026-09-26
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #2, #12–#15
**Builds on:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md);
[ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §3 ("a step not yet live must not appear in anyone's Inbox" — extended to questions, not a second rule);
[ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) (routing table and kinds — kept);
[ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) (replay / append, auto never answers — kept).
**Would supersede by name:** [ADR 0204](0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md)
§1's sentence "'Upstream or downstream' is not a separate concept" and §4 (non-blocking questions).
**Extends, does not narrow:** [ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md)'s
per-persona register (corrected 2026-09-26, request 04 statement #25 — the owner's "tech or
non-tech" names what a given persona's register happens to be, not a second, persona-independent
pair of registers) — §7 below widens it to cover handover sections, not just questions.

## Context

Verified live on dossier 422e003c: a `qa_test_owner` and a `security_compliance` question stayed
pending across two planning runs, independent of which step was live — `_open_planning_question_gates`
(`plan_submissions.py:96`) reads no sequence state. The owner: questions "popping up left and right
of the live gate" (#2).

## Decision (proposed)

1. **Every question is tagged with the stage it belongs to**, decided by the AI in the same call that
   writes the question — no extra call (#14: "use llm anywhere you think its needed").
2. **Earlier stage (left):** the question opens now and **locks the whole live stage** — no section
   of it can be signed — until answered (#12). Answering **never reopens** the earlier gate (#13);
   the answer is appended to that stage's handover and its signature is marked "changed after
   signing" (ADR 0214's pattern).
3. **Later stage (right):** no row exists until that stage goes live — the same absence rule as
   ADR 0185 §3. It then opens with that stage.
4. **The Implementation line:** every question belonging before Implementation must be answered
   before Implementation's gate can open; questions belonging after wait for their stage (#14).
5. **Live stage:** the question opens now and must be answered before that stage's gate can pass.
6. **Every question blocks.** There are no non-blocking questions (#15); `blocking` stops being a field.
7. **The register follows the answering persona, short and precise** (#13, corrected 2026-09-26 by
   #25 — not a register picked independent of who reads it): a question, its options, and every
   handover section the AI writes are framed in that persona's own register. "Tech" and "non-tech"
   name what a given persona's register happens to be, not two fixed modes the writer chooses
   between. No over-explaining.

## Rejected alternatives

- **Lock only the related section** — the owner chose the whole live stage (#12).
- **Reopen the earlier gate** — stalls everything; the owner ruled no (#13).
- **Show later-stage questions early, disabled** — the Inbox rule is absence, not filtering (ADR 0185 §3).
- **Non-blocking questions** — none exist (#15).

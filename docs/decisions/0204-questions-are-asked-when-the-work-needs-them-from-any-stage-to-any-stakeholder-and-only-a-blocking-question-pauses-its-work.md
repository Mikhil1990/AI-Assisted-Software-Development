# 0204. Questions are asked when the work needs them — from any stage, to any stakeholder — and only a blocking question pauses its work

**Status:** Accepted — recorded 2026-09-24 (Mode A, unit **U19**, stream `agent-context`). Spec
[phase-b/69](../constitution/specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md). **Changed 2026-10-18 (owner review):** [ADR 0218](0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §6 reverses "only a blocking question pauses its work": every question blocks, and `blocking` is no longer a field. The rest of this ADR stands.
**Date:** 2026-09-24
**Records two owner rulings** made during the phase-b/65–66 Mode A discussions and never written
down. They were re-stated on 2026-09-24 and are not re-asked here:
(1) the Claude Code interaction model: a question surfaces when the work reaches the point that
needs it, and it goes to the assigned human;
(2) questions are asked on demand, never front-loaded as a batch at planning time.
One detail was confirmed on 2026-09-24: **the work pauses only when a question blocks it**.
**Amends by name:** [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§2's producer inventory (the `build` row becomes live for asking, and an `intake` row is added);
spec [phase-b/67](../constitution/specs/phase-b/67-the-qe-agent-drafts-the-test-plan/spec-plan.md)
VD12 (its ban on any build-stage path that opens a gate is lifted for the developer's Claude Code
session only; the hosted QE draft still records its question and opens no gate).
ADR 0197's mechanism is unchanged: the routing table, the kind tags, the stage keys, the checks
when a question opens, and question identity.
**Builds on:** [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
(Claude Code reads one bundle, submits to the app and pulls the work that is ready for it),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(a coding-tool token never decides; asking a question is a submission, not a decision),
[ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)
§2 (the answer of record lands in the brief),
[ADR 0199](0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md)
(purposeful questions), [ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md)
(worded in the answerer's register).

## Context

Today only Feature Planning can open a question, at `plan` and `level-2`. The `build` row only
records questions. A developer's Claude Code session that reaches a point where it needs the
business owner, the QA person or the architect has no way to ask any of them. Planning's prompt
also tells the model to ask its 2–3 questions up front. The owner's model is the one people use in
Claude Code itself: the question comes up at the moment the work needs it, goes to the person who
can answer it, and the work carries on.

## Decision

### 1. Any producing stage may ask any persona, each only in their own kinds

Every stage with a producing moment has a routing row that admits all eight personas, each limited
to their own kinds (the existing `_GATE_QUESTION_FULL_ROW`):

- `intake`: the persona pass that drafts the Feature Brief (ADR 0206);
- `plan` and `level-2`: Feature Planning (unchanged);
- `build`: the developer's Claude Code session, through the new ask route in §3.

The hosted QE draft asks under `build`, still records its question only, and opens no gate (spec
67 VD12, as amended). A future producer gets a row with its spec. "Upstream or downstream" is not
a separate concept: any stage asks whichever persona owns the answer. That persona may already
have signed an earlier gate, or may not have been reached yet.

### 2. On demand, not front-loaded

The prompt rules drop "ask at most 2–3 questions up front" and replace it with: *ask at the point
where the answer changes what you produce next, and not before*. ADR 0199's three tests stand
unchanged. A stage never asks what a later stage will know better. The batch at planning time
stops being the norm.

### 3. Claude Code asks through one route and never waits on a socket

`POST /api/runtime/questions` accepts a PAT or a cookie, because asking is a submission
(ADR 0151). It takes `{dossier_id, stage, questions: [{text, persona, kind, options?, blocking}]}`
and opens gates through the existing `_open_planning_question_gates`. That means the same
routing checks, the same 422 on a mismatch, the same dedup and the same assignment chain. **There
is one path that opens questions.** `agent-cli ask` wraps the route, and the Claude Code
`feature-build` skill gains a step telling the session when to use it.

### 4. Only a blocking question pauses its work

Each question carries `blocking: true|false`, set by the producer. That is the same producing call
that knows why it asks (ADR 0199 §3).

- **Blocking:** the producer stops *that piece* of work. Planning already does this through its
  `needs_clarification` branch. A Claude Code session tells the developer what it is waiting on
  and who has it, then moves to other work or ends. When the question is answered, the answer
  appears in `GET /api/runtime/ready-work` under a new `answered_questions` bucket for the asker,
  and in the next context bundle through the brief. The session resumes from there. **Nothing
  polls**, and nothing holds a connection open.
- **Non-blocking:** the producer states its working assumption where the artifact already records
  assumptions and carries on. The answer lands in the brief (ADR 0198 §2). If the answer
  contradicts the assumption, the asker sees it in the same `answered_questions` bucket, marked
  `differs_from_assumption`. That flag is set only when the answerer picks an option other than
  the one the producer marked as assumed.

Planning's stored questions are all `blocking: true`, which is today's behaviour. A question
without the key reads as blocking.

## Rejected alternatives

- **Always pause.** One slow stakeholder would stall every piece of work that asked anything.
- **Never pause.** Work would be redone whenever a blocking answer comes back different.
- **A separate question channel for Claude Code.** A second path that opens questions would drift
  from the routing checks; this is the ADR 0197 §1 argument again.
- **A live wait in the session (polling or a socket).** It holds a developer's session open on a
  person, and ADR 0152 already defines the pull model for this.

## Consequences

- Two new routing rows (`intake`) or row changes (`build` becomes a full row). No routing
  mechanism changes.
- One route, one CLI command, one step in the skill, one new ready-work bucket. No migration:
  `blocking` and `assumed_option` are keys in the question payload.

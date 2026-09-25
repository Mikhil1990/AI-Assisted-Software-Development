# 0203. A question is worded for the person who answers it — in their own register, never in code terms for a business persona

**Status:** Accepted — recorded 2026-09-24 (Mode A, unit **U19**, stream `agent-context`). Spec
[phase-b/69](../constitution/specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md).
**Date:** 2026-09-24
**Records an owner ruling** made during the phase-b/65–66 Mode A discussions and never written
down. It was re-stated on 2026-09-24 and is recorded here without being asked again.
**Amends:** [ADR 0199](0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md)
by name. Its "framed" now means framed in the feature's record **and** in the persona's register.
**Builds on:** [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§2 (the routing table routes by kind: *who* is asked), [ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)
(rules are authored once and rendered everywhere), [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1 (no second model call for what the producing call already knows),
[ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§4 (one card, the same for every viewer).

## Context

Routing by kind decides *who* gets a question. It says nothing about *how* the question reads. The
owner found the business stakeholder's card showing questions about enums and refactors. The
root cause is in the code: the Feature Brief's "Decisions this feature needs" list
(`product_understanding.py`, `decisions_needed`) is a second question channel, tagged only
`for: requester|product_manager`. It is rendered as-is on the §01 card, which the business
stakeholder owns. Planning questions have kind routing, but no rule about wording.

## Decision

### 1. Each persona has a question register, authored once beside the kind vocabulary

`agent_monitoring/personas.py` gains `PERSONA_QUESTION_REGISTER`, a one-paragraph register for each
roster persona. It says who this person is, the words they use, the words they never see, and what
a good question to them looks like. The business half (`business_stakeholder`, `product_manager`,
`domain_expert`, `ux_designer`) is framed in outcomes for customers and the business.
**Their questions never name a code identifier, a field, a table, an enum, a file, a library, or a
refactor.** The technical half (`TECHNICAL_PERSONAS`) may be asked in technical terms. An
import-time invariant fails loudly if any roster persona lacks a register entry.

### 2. The register is rendered into every producer's rules, next to the tag format

`GATE_QUESTION_RULES_TEXT` renders the register table. Each producer applies it to the persona it
tags (ADR 0106). This covers every producer that asks: the persona pass that drafts the brief
(intake), Feature Planning, the QE agent, and the rules rendered into the Claude Code skills
(ADR 0204).

### 3. Enforcement is routing plus the producing call — never a rewrite

- **Structural:** a technical kind already cannot reach a non-technical persona
  (`TECHNICAL_KINDS` ⊂ `TECHNICAL_PERSONAS`, import-time invariant, 422 at open). ADR 0206 routes
  the brief's decisions through the same check, which closes the channel that caused the report.
- **Wording:** the producing call writes the question in the target persona's register, in the
  same call that decides to ask. This is the ADR 0199 §3 split: the producer knows why it asks.

**No render-time rewrite and no second model call.** Rewording at display time would change the
text a person answers, the answer of record would then answer a different question, and it would
add the model call ADR 0114 §1 forbids.

### 4. Each person sees only their own questions. Every viewer sees the same card.

A question appears only on its owner's card and dialog (ADR 0205). The business stakeholder is
never shown a technical question. "One card for every viewer" (ADR 0113 §4) means that an admin
who opens the business stakeholder's card sees exactly what that stakeholder sees. It never means
everyone sees everyone's questions.

## Rejected alternatives

- **Rewriting questions at render time for each viewer.** This changes what is answered, needs a
  second model call, and gives different viewers different text.
- **A model-judged wording filter at open.** ADR 0199 §3 already rejected the classifier shape.
- **A register only in the planning prompt.** It would have missed the brief's list, the channel
  that actually leaked.

## Consequences

- One authored constant; rendered into the rules text, the prompts and the skills.
- ADR 0199's three tests now have a fourth clause: *asked in the answerer's own words*.

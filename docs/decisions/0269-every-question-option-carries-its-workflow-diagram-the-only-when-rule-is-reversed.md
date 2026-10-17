# 0269. Every question option carries its workflow diagram — the "only when" rule is reversed

> **Number clash (noted 2026-10-18):** two ADRs carry 0269. This is the question-option diagram one; the other is [0269-the-triage-approver-may-a…](0269-the-triage-approver-may-add-a-stage-the-ai-dropped-not-only-remove-one.md). Cite by file name. Not renumbered, because commits, code comments and map rows already cite "ADR 0269" for both.

**Status:** Accepted — owner-directed 2026-10-15
**Date:** 2026-10-15
**Stream:** `agent-context` (rules text) + `frontend-ux` (what the panel shows)
**Request:** [11-decisions-show-the-workflow-of-each-option](../constitution/requests/11-decisions-show-the-workflow-of-each-option/request.md) (statements #34–#35).
**Supersedes in part:** [ADR 0263](0263-each-question-option-carries-its-workflow-diagram-and-two-lines-written-by-the-same-call-that-writes-the-question.md) §7 only. §1–§6 and §8–§9 stand.

## Problem
ADR 0263 §7 gave an option a diagram "only when it changes a flow of 3 or more steps"; a wording,
naming or yes/no question got none. Prod evidence 2026-10-15: 1 of 10 planning questions had a
diagram, and the newest intake question had none. Three places in the prompts told the model the
diagram was optional — the rules text, the planning line format ("each is optional") and the intake
JSON shape (`<optional>`). "Workflow" was never defined, so the model read it as a code path and
skipped business questions. Since [ADR 0268](0268-feature-planning-runs-on-glm-5p3-flash-at-high-effort-as-a-measured-trial.md)
the planning model is a smaller one that takes "optional" literally.

## Decision
1. **Every option gets `flow`, `users` and `trade_off`** — every question, every persona, every
   stage, a yes/no, naming, wording or open-ended question included.
2. **"Workflow" is defined in the rules text** as the steps a person or the system goes through once
   the option is picked — a customer's path, a business process, who approves what, or the code path,
   whichever the answering persona cares about.
3. **An option that adds or removes no step** still gets a diagram: the flow where the answer shows
   up, with that step marked "◀ changed".
4. **`users` is written "Before: … After: …"** — what people see today and with this option. One
   line, no new field.
5. Every producer's format text drops "optional" for the three fields. The parsers stay lenient
   (ADR 0239 §1, degrade never reject): an option that still arrives without a diagram opens, and the
   panel shows "No diagram for this option".

## Rejected
- **Mermaid or box-and-arrow diagrams** — needs a render library and safe handling of untrusted
  text in the SPA, and does not show in Claude Code's terminal; the plain-text diagram works in both.
- **A separate "today" diagram per question** — doubles output; the "◀ new / changed / removed"
  marks already show the before/after difference.
- **A refusal or retry when a diagram is missing** — contradicts ADR 0239 §1.

## Consequences
- More output per question: about 300–600 tokens per option (ADR 0263 §9 estimate), about 13.5k for
  10 questions × 3 options against the 32,000 ceiling. ADR 0263 §9 stands: the per-call log line
  (ADR 0260) is read on the first live runs; a ceiling is raised only when a run comes close.
- The rules text is rendered into the QA test-plan prompt; the `feature-build` skill carries a
  hand-written copy. Plugin and wheel go 0.7.5 → 0.7.6 together; the release is the owner's
  `/release-pair` (K8).

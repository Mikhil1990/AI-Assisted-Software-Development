# 0220. Stages hand out turns, an answered earlier-stage question re-opens the sign-offs AI picks, and the sign-off ordering pass is retired

**Status:** Accepted — owner rulings 2026-09-27 (request 04 statements #37–#44); read-back pending.
**Date:** 2026-09-27
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #35, #36, #38–#44
**Builds on:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md) §4 (built here, not re-decided);
[ADR 0217](0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §2 (the stage path — first read here);
[ADR 0218](0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §2 (the question lock — extended by §3 below).
**Supersedes:** [ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §1 ("one live step per request") and §2 (the LLM-finalized order);
spec phase-b/74 VD2 ("relabel, never reorder"), which was scoped to S1 only and ends here by ADR 0216 §4.

## Context

ADR 0216 §4 decided that sections within one stage are signed in any order and stages run strictly one
after another. S2 (phase-b/75) built how a stage *passes*, but turns were still handed out one persona
at a time in an LLM-chosen persona order. That put the UX designer's Design turn ahead of the domain
expert's Analysis turn, and queued Design's three signers. The owner: "i need a top bottom sequnce flow
with sdlc gates in sequnece and passed by signing of single or multiple stakeholders" (#36).

## Decision

1. **Stages hand out turns.** The live stage is the first stage (after Intake) that has not passed, by
   the same derivation the page's `passed` flag uses. Every required signer of that stage who has not
   signed is live at once and may sign in any order. Nothing in a later stage opens until the live stage
   passes. A send-back leaves its section unsigned, so the stage stays live (parked).
2. **Stages the request's path leaves out are skipped** (#42). The path is `stage_path.ratified`, else
   `.proposed` (ADR 0217 §2). A skipped stage passes and its sections are marked `not_required` at
   level-1. Intake, Triage and Release readiness are never skipped. No path skips nothing.
3. **An answered question about an already-signed stage re-opens the sign-offs AI picks** (#43, #44).
   When a question aimed at Analysis, Design or Verification is answered and someone has already signed
   that stage, the stage is locked and one model pass reads the question and its answer and names which
   of that stage's signers sign again. Those sign-offs re-open; later stages' signatures still count.
   The pass is fail-closed: on any failure, everyone who signed that stage re-signs. Triage changes keep
   going through the level-1 re-cut (ADR 0100 §6).
4. **Implementation is strict** (#38). Verification's turn opens only once the PR exists and any UI
   review the build opened is signed. A build that opens no UI review passes Implementation when its PR
   lands.
5. **The sign-off ordering pass is retired** (#41). The stages set the order; which stages apply (ADR
   0217 §1) and which stakeholders sign (ADR 0100) are still decided by AI at intake. The stored order
   stays only as the "this request is sequenced" flag.
6. **Requests from before the sequence are unchanged** (#39): every sign-off stays open at once.

## Rejected alternatives

- **Keep one live person and reorder by stage.** Still queues a stage's signers; ADR 0216 §4 says any order.
- **QA opens right after Design** (the recommendation, overruled by #38) — Verification would open before
  Implementation passed.
- **AI picks re-signers when the question arrives** — the answer is what shows whether a signature
  still holds (#44).
- **Every later stage re-signs too** — the owner kept later signatures (#44).

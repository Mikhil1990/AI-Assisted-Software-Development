# 0219. The request page is a read-only top-to-bottom gate sequence, and every question and sign-off is taken in a corner pop-up scoped to that request

**Status:** Proposed — pending its own review under the new request process (owner, 2026-09-26, request 04 statement #22)
**Date:** 2026-09-26
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #11, #13, #16, #17, #19, #20
**Builds on:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md);
[ADR 0211](0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) §1–§3 (one Inbox row per request — kept);
[ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1 (the signer sees what they sign — the pop-up tab shows the section).
**Would supersede by name:** ADR 0211 §4 (the "Waiting on you" section on the request page) and §5's
"the question thread renders inside the request"; [ADR 0205](0205-a-question-reaches-its-person-as-a-focused-dialog-that-opens-on-their-next-visit-one-question-at-a-time.md) §2 (already retired by 0211).

## Context

The owner: "i have always been saying pop up on right corner but it didnt understand that and
misinterpreted my request" (#16). Reference image:
[question-popup-reference.png](../constitution/requests/04-dossier-states-and-question-order/question-popup-reference.png).

## Decision (proposed)

1. **The request page shows the sequence top to bottom**, one block per gate (#11). The live block
   is expanded by default, the rest collapsed; anyone can expand or collapse any block. Blocks are
   **read-only**: status, handover content, who signed. No buttons, no Q&A in them (#13, #17).
2. **All actions are in a pop-up docked in the bottom-right corner** (#16), shaped like the reference:
   tabs across the top, one item per tab, options each with a one-line description, "Other", submit.
3. **A tab is either a question or a sign-off** (#17). A sign-off tab shows that person's handover
   section and Approve / Send back. Each tab names the stakeholder it is for (#13).
4. **The pop-up appears only inside a request, and only for that request's items** (#19) — a persona
   owed items on a feature and a bug answers each only inside that request. Nothing opens over other pages.
5. **The Inbox stays one row per request** (ADR 0211 §1–§3); clicking the row opens the request, where the pop-up is.

## Rejected alternatives

- **A pop-up over every page** — mixes requests; the owner ruled inside-the-request only (#19).
- **Q&A subsections inside gate blocks** — the owner moved questions and sign-offs into the pop-up to keep the page clean (#17).

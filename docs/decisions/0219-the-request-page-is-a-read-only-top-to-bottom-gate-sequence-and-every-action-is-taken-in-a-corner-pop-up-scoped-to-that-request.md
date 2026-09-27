# 0219. The request page is a read-only top-to-bottom gate sequence, and every question and sign-off is taken in a corner pop-up scoped to that request

**Status:** Proposed — §1 reviewed and closed for spec S7 2026-09-27 (see Review section below).
§2–§5 remain Proposed, pending S8's own review, per the owner's ruling that every ADR here is
reviewed again, separately, before it is treated as Accepted (owner, 2026-09-26, request 04
statement #22).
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

## Review 2026-09-27 — §1 closed for spec S7

Reviewed against source (`agent_monitoring/frontend/src/pages/Dossier.tsx`: `DossierPage`
line 2310, `dossierSections(dossier).map(...)` line 2492 rendering one `SectionCard` per gate,
`SectionCard` itself line 634; the existing `Reveal` disclosure primitive,
`agent_monitoring/frontend/src/components/card-parts.tsx:54`; `request_sequence`'s shape,
`agent_monitoring/api/_helpers.py:1897`, and its SPA readers `sequenceStep`/`isNotYetLive`/
`sequenceStages` at Dossier.tsx:2113-2136 plus `SectionCard`'s own live-state read at lines
691-701/1057-1063; `pageDecisionGates`/`RequestDecisions`, Dossier.tsx:2044-2048/1973-2043, the
"Waiting on you" box's action surface) and against the contract's S7 row ("Read-only gate blocks,
live expanded"; acceptance: "Blocks have no action controls"; proven by "Browser walkthrough"). No
open question blocks writing S7's spec:

- **The data this needs already exists and is already read inside `SectionCard`.** `request_sequence`
  (built by phase-b/74) already carries `sequenced`/`steps[].state`/`live`, and `SectionCard` already
  computes `sequenceStep(dossier, section.persona)?.state === "live"` for its own `EarlierLearnings`
  panel (Dossier.tsx:1057-1063). **Accepted**: the same read seeds the new expand/collapse state — no
  server change, no new field, no migration. This is an SPA-only spec, like phase-b/76's Triage
  confirmation step.
- **§1's "top to bottom, one block per gate" is already true today** — `dossierSections(dossier).map`
  already renders one `SectionCard` per section in server-given order. What §1 actually adds is the
  live-expanded/rest-collapsed default and the whole-block toggle, neither of which exists yet: every
  `SectionCard` renders fully open today, unconditionally.
- **The toggle reuses the existing `Reveal` disclosure pattern (`card-parts.tsx:54`), not a new
  primitive.** `Reveal` is already a closed-by-default `useState<boolean>` chevron toggle used inside
  several cards for secondary content. **Accepted**: `SectionCard` gains the same shape at its own
  top level — a local, per-card `useState<boolean>`, seeded once from the live-state read above, that
  any viewer can flip independently; no shared or persisted state, no URL param (none exists anywhere
  in the SPA to reuse).
- **"No buttons, no Q&A" means deleting `SectionCard`'s existing footer outright, not hiding it** —
  the "Sign off"/"Send back…" composer (direct-ratify sections) and the `DecisionActions` menu
  (gate-backed sections), Dossier.tsx:1085-1137. **A real sequencing risk, not a hypothetical one:**
  `RequestDecisions`'s "Waiting on you" box — the only other action surface on this page — reads
  `pageDecisionGates`, which explicitly **excludes** every `SECTION_GATE_TYPES` approval
  (Dossier.tsx:2044-2048). It backs a different, sectionless set of approvals (PR review, cloud
  change, etc.) and provides **no** alternative path to sign off or answer a section-backed gate.
  Removing `SectionCard`'s footer with nothing in place would leave no way to approve, send back, or
  answer any section in the product until S8's pop-up ships. **Accepted, as an explicit build-order
  constraint carried into the spec's Review Notes**: S7's footer-removal step is written and
  verified, but is not deployed to production ahead of S8 — the same layering phase-b/74's `passed`
  field already used ("no consumer yet" is fine for a field nothing reads; it is not fine for
  deleting the only control that lets a human act). This is this spec's own build-sequencing call, not
  a re-opening of the owner's product-shape decision that blocks have no buttons.
- **The "Waiting on you" box itself is out of scope for S7.** ADR 0219 §1 speaks to the per-gate
  "blocks" (`SectionCard`s); the box is a different rendering path over a different, non-section
  approval set, untouched by this review.

This closes the review S7 needs. §2–§5 (the pop-up itself) remain S8's own review.

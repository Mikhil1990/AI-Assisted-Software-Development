# 0219. The request page is a read-only top-to-bottom gate sequence, and every question and sign-off is taken in a corner pop-up scoped to that request

**Status:** Accepted — owner review 2026-10-18 (later ADRs only add to it, except where noted below). Earlier review history: §1 closed for spec S7, §2–§5 for spec S8, 2026-09-27 (see Review sections below).
**Amended by:** [ADR 0262](0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md) — §2 and §3's corner pop-up is now a large centred panel opened by the person's click; §1, §4, §5 stand.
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

## Decision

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

## Review 2026-09-27 — §2–§5 closed for spec S8

Reviewed against source, now that S7 (phase-b/80) has landed its footer removal in the working
tree: `agent_monitoring/frontend/src/pages/Dossier.tsx` — `SectionCard` (`directRatifySections`
line 172, `findGateApproval` line 278, the component itself line 631, its body line 848 onward,
its now-empty action surface confirmed absent by `git diff` — the "Sign off"/"Send back…" composer
and the per-section `DecisionActions` call, with §01/§03's `approveLabel`/`suggestedReasons`
overrides, are gone from the page entirely); `RequestDecisions`/`pageDecisionGates` (lines
1924/1995, the sectionless-gate and question action surface, split into `part="mine"`/`"others"`);
`OtherSignOffs`/`SECTIONLESS_GATES` (lines 1912/2005, read-only status only, never actionable);
`yourTurn` (line 2128, enumerates level-1 + section items only, not sectionless gates/questions);
`ApprovalCard` (`agent_monitoring/frontend/src/pages/Approvals.tsx:247`, `mode="page"` at line 791
only suppresses the `RequestLine` "which request is this" header — nothing else keys off `mode`);
the question-thread render path (`hasQuestionThread`, line 617, data-driven off
`patch_data.questions`, not off `approval.type` — already generic across any gate type). Checked
against the contract's S8 row ("Corner pop-up: Questions + sign-offs as tabs, request-scoped";
acceptance: "A persona on two requests sees only the open request's items"; proven by "Walk (a),
(e)") and against the reference image. No open product-shape question blocks writing S8's spec —
what follows is implementation-shape, recorded as that spec's own Verified Decisions:

- **Nothing new needs inventing for a question tab's content.** The clarifying-question thread
  (options-as-chips that fill, never auto-submit, a draft the reviewer still owns; "Other"; a submit
  action) is already fully built inside `ApprovalCard` and is already type-agnostic (`hasQuestionThread`
  keys off `patch_data.questions`, not `approval.type`). **Accepted**: a question tab's body is
  `<ApprovalCard approval={...} mode="page" .../>` unchanged — the pop-up supplies only the dock,
  the tab strip, and per-tab width; no new question-answering UI is written.
- **A sign-off tab has two different backing shapes today, and S7 removed the only place either
  was rendered.** Direct-ratify sections (`directRatifySections`) carry no `Approval` row at all —
  their action was two bare calls, `ratifyDossierSection`/`sendBackDossierSection`, keyed by
  `(dossier.id, section.key)`. Gate-backed sections (`findGateApproval`) carry a real `Approval` and
  were actioned through `<DecisionActions approval={gate} .../>` called directly inside
  `SectionCard` with per-section `approveLabel`/`suggestedReasons` overrides for §01/§03 — never
  through `ApprovalCard` (that component's own header/badge chrome duplicates what `SectionCard`
  already renders around it). **Accepted, as this spec's own call**: `SectionCard`'s body-rendering
  (the `FeatureBriefLead`/`EarlierLearnings`/artifact panels between `CARD_BODY` and the deleted
  footer) is factored into one shared render function callable from both `SectionCard` (read-only,
  page context) and a new sign-off tab body (interactive, pop-up context) — one content renderer, an
  `interactive` boolean deciding whether the direct-ratify composer or the per-section
  `DecisionActions` call appears beneath it. This is reuse of exactly what S7 deleted, not new
  design; duplicating that content into a second copy inside the pop-up would violate ADR 0113 §1
  (the signer sees what they sign) the moment the two copies drifted.
- **The "my tabs" set merges two enumerations that exist separately today and neither is
  request-scoping-aware in the way S8 needs.** `yourTurn` (level-1 + section items) and
  `pageDecisionGates` filtered to `part="mine"` (every other pending gate, sectionless gates and
  questions alike) are today two different code paths feeding two different renderers on the same
  page. **Accepted**: the pop-up's tab list is the union of both, re-expressed as one ordered list
  of `{tab-id, kind: "question" | "signoff", persona, ...}` entries, computed once per page load from
  `dossier` alone — no new server field, no migration (mirrors phase-b/74's `passed`/phase-b/79's
  "no consumer yet" shape: the union is a pure client-side re-projection of data already on the
  `Dossier` payload). `level_1_decision` stays out of this list exactly as it is excluded from
  `pageDecisionGates` today (line 1997) — the owner's statements (#11–#20) and the contract's Walk
  scenarios never name the scope gate, and it already has its own affordance (`ScopePanel` plus the
  "Agree the scope" anchor); reopening that carve-out is a scope surprise to flag, not to decide here.
- **"Only that request's items" (#19) is already true by construction, not something to add.**
  Every entry the union above produces is read off one `dossier` object already scoped to the one
  request the page is rendering — there is no cross-request query to filter, and no existing
  mechanism (Inbox, `yourTurn`, `pageDecisionGates`) ever mixes two requests' items today. The
  acceptance line ("a persona on two requests sees only the open request's items") is proven simply
  by the pop-up mounting inside `DossierPage` and unmounting when the viewer navigates away — no new
  guard is invented for a leak that cannot occur from this data source.
- **The dock is new UI, not a reused primitive** — nothing in the SPA today docks fixed-position
  content in a viewport corner with a tab strip. This is the one genuinely new component the spec
  writes; it owns only the tabs-and-position chrome, over the two content shapes named above.
- **`OtherSignOffs` (line 2005) is untouched.** It was already read-only status, never a control
  surface; ADR 0219 does not ask it to change and this review finds no reason to touch it.

This closes the review S8 needs. The spec is [phase-b/81](../constitution/specs/phase-b/81-request-corner-pop-up/spec-plan.md).

---

**2026-10-12:** §2 and §3's "the tab is the action surface" — superseded in part by [ADR 0262](0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md) §11: the corner dock is only the launcher, and a click opens the large panel, where the question or sign-off is answered. The one-request scope, the tabs and the Inbox row stand.

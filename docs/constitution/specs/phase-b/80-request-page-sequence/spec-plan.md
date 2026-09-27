# Spec Plan: the request page shows its gate sequence top to bottom, live expanded, the rest collapsed, and every block is read-only

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U37** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S7** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0219](../../../../decisions/0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md)
§1 (reviewed and closed for this spec 2026-09-27 — see the ADR's Review section). §2–§5 are S8's.
**Builds on:** [phase-b/74](../74-stage-table-and-sequence-engine/spec-plan.md) (`request_sequence`,
consumed unchanged), [phase-b/75](../75-stage-handover-and-section-signatures/spec-plan.md) (the
`SectionCard` this spec edits). No dependency on S6/phase-b/79 (question ordering) — this spec touches
no question-related code.
**Status:** `partial` · 2026-09-27 · unit U37 · `tasks/01` code-complete, uncommitted, `uv run pytest` pending; not deployed — do not ship ahead of S8.

---

## Start here

- **What this delivers, in one sentence:** every `SectionCard` on the request page becomes a
  collapsible block, expanded by default only for the live section and collapsed for the rest, any
  viewer can toggle any block open or closed, and the inline "Sign off" / "Send back…" / approve-menu
  footer is removed from the block entirely (the content shown becomes strictly status, handover
  content, and who signed).
- **This is an SPA-only spec** — no server route, no new field, no migration. `request_sequence`
  already carries everything the collapse/expand seed needs (ADR 0219's Review confirms
  `SectionCard` already reads `sequenceStep(dossier, section.persona)?.state === "live"`).
- **The session unit is one task file, one session.** Zero migrations; the two-condition grouping
  rule is satisfied trivially.
- **Test baseline:** this repo's test suite is Python (`uv run pytest`); it does not exercise the
  React SPA. Record the baseline anyway per convention, but do not expect it to move — this spec's
  own Evaluation Criteria are a grep plus a browser walkthrough, not a pytest count.
- **⚠️ Hard build-order constraint, not a re-ask of the owner's decision:** this task's footer-removal
  step must **not** ship to production ahead of S8 (phase-b/8x, not yet specced — the corner pop-up).
  `RequestDecisions`'s "Waiting on you" box is the only *other* action surface on this page, and it
  explicitly excludes every `SECTION_GATE_TYPES` approval (`pageDecisionGates`,
  `agent_monitoring/frontend/src/pages/Dossier.tsx:2044-2048`) — it cannot stand in for the footer
  this spec removes. Landing this task's code on `main` is fine (K8/N18 already govern that); deploying
  it to app.vyomgrid.com ahead of S8 would leave no way for anyone to sign off, send back, or answer a
  section-backed gate. Say this plainly at session close if S8 has not also landed.
- **What is genuinely true today, verified 2026-09-27 against source (the ADR's Review section runs
  this in full — summarized here for the task file):**
  - `dossierSections(dossier).map(...)` (`Dossier.tsx:2492`) already renders one `SectionCard` per
    gate, top to bottom, in server-given order — the "one block per gate" shape already exists.
  - Every `SectionCard` renders fully open today; there is no existing whole-block collapse anywhere
    in the SPA. The closest existing pattern is `Reveal` (`components/card-parts.tsx:54`), a
    closed-by-default `useState<boolean>` chevron toggle used today for *secondary* content inside a
    card (e.g. "Why the agent decided this"), never for a whole card.
  - The footer to remove is `Dossier.tsx:1085-1137`: the `canActDirectly` "Sign off" button
    (1088-1091), the inline send-back composer (1093-1117), and the gate-backed `<DecisionActions>`
    menu (1118-1128), gated by the footer's own visibility condition at line 1085.
  - `SectionCard` is the only file this spec touches; `RequestDecisions`/`pageDecisionGates`
    (Dossier.tsx:1973-2048, the "Waiting on you" box) render a disjoint set of approvals and are
    untouched.

## Verified Decisions

Implementation-shape only — the ADR's Review already closed the product-shape questions (see that
Review section). These are this spec's own calls, editable in place with a dated note if S8 needs to
revise one.

- **VD1 — the toggle is local component state, not shared or persisted.** Each `SectionCard` gets its
  own `useState<boolean>` for `expanded`, seeded once at mount from
  `dossier.request_sequence?.sequenced ? sequenceStep(dossier, section.persona)?.state === "live" :
  <today's existing live-detection fallback the file already computes for non-sequenced dossiers>`.
  No URL param, no context, no server write — matches "anyone can expand or collapse any block"
  (each viewer's own toggle, not a shared one) and needs no new plumbing.
- **VD2 — the toggle reuses `Reveal`'s visual shape (chevron + button, `aria-expanded`), applied one
  level higher.** Either lift `Reveal` itself to wrap `SectionCard`'s whole body, or extract its
  chevron-button markup into a small shared piece `SectionCard` also uses at its own top level — the
  exact refactor is this task's own call; the constraint is "no new disclosure visual language," not
  which of the two shapes the diff takes.
- **VD3 — the footer (`Dossier.tsx:1085-1137`) is deleted outright, not hidden behind a flag.** The
  `canActDirectly`/`canActOnGate`/`sendingBack`/`backReason` state and the `<DecisionActions>` import
  go with it if nothing else in the file uses them after deletion (verify with a grep before removing
  the import, per Evaluation Criterion 3). The `waitingOnEarlier`/`waitingOnSomeone` status lines
  (also inside that footer block, informational only, no button) may be kept as read-only content —
  moving them is this task's own call as long as no interactive control survives inside the block body.
- **VD4 — `RequestDecisions`/`pageDecisionGates`/the "Waiting on you" box are untouched.** ADR 0219 §1
  scopes to per-gate blocks (`SectionCard`); this box renders a disjoint approval set and is not part
  of this spec (VD in the ADR's Review, restated here as this task's own boundary).
- **VD5 — no server change, no migration.** Confirmed against `_helpers.py:1897`'s `request_sequence`
  shape — every field this spec's SPA change reads already exists and is already returned.

- **VD6 — 2026-09-27, owner re-key: the blocks are per stage, not per section** (request 04 statements
  #29–#34). The owner judged the per-section blocks a miss of the scenario ("gates top to bottom" =
  one gate per stage, C1/C13). Now the page renders one read-only `StageBlock` per entry of the served
  `stages`, in server order; the persona strip ("The steps, one at a time") and the client-derived
  `featureStages` strip are gone, replaced by one strip over `stages`. Owner rulings: (a) the block open
  by default is the **first stage whose served `passed` is false** — not the stage of the sequence's live
  turn, which can sit ahead (UX designer's Design turn precedes Analysis's domain expert, 74 VD2); (b)
  **every request gets the blocks, legacy ones too** — a knowing override of phase-b/74's "legacy renders
  as before"; (c) **all 7 stages always show**, no stage-path field (`stage_path.ratified` still has no
  reader, 76 VD5/VD8); (d) recorded here, no new spec. Inside a block, `SectionCard`s (grouped by
  `section_signers[].stage`) keep VD1's own live seed; the Triage block also holds `ScopePanel`; the
  section-less gates (`OtherSignOffs`) land in their stage via a new derived `stages[].gate_types` list —
  **this supersedes VD5's "no server change" by exactly one additive, table-derived field**, so no
  client-side stage map is reintroduced. A collapsed block keeps its content mounted and opens itself
  when the URL hash points inside it, so the "Waiting on you" anchors still land.

## Steps

1. **`tasks/01` — collapsible blocks, live expanded, footer removed.** Wrap `SectionCard` in a
   collapse/expand shell seeded by live-state (VD1, VD2); delete the action footer and now-unused
   state/imports (VD3); leave `RequestDecisions` untouched (VD4).

## Review Notes

A naive read of "read-only gate blocks" can pass while missing the real regression:

- **Do not deploy this task's change to production before S8 lands.** A test or demo that only checks
  "the footer is gone" without checking "and something else now lets a person act" would pass while
  quietly breaking every sign-off in the product — the `RequestDecisions` box does **not** cover
  section-backed gates (confirmed by the ADR's Review: `pageDecisionGates` explicitly excludes
  `SECTION_GATE_TYPES`). Landing the code on `main` is fine; shipping it live ahead of S8 is not.
- **The live-state seed must come from `request_sequence`, not be re-derived.** A diff that computes
  "is this section live" with new logic instead of reusing `sequenceStep(...)?.state === "live"`
  (already computed at `Dossier.tsx:1057-1063`) risks drifting from what `EarlierLearnings` and the
  `StageStrip` already show as live on the same page — two sources of truth for the same fact.
  Non-sequenced dossiers (`request_sequence?.sequenced` false) must keep whatever fallback
  `SectionCard` already uses today for "is this the live one" (it has one — do not remove it).
  Verify the file's own current fallback path before touching this branch (do not assume it doesn't
  exist and delete it).
- **Toggling one block must not affect any other block's state** — a shared `expanded` variable
  across all cards (e.g. one `useState` in the parent `DossierPage` keyed by nothing) would collapse
  the wrong section when two blocks are opened at once. Each `SectionCard` owns its own state.
- **Do not touch `RequestDecisions`/`pageDecisionGates`/the "Waiting on you" box** — it is a different
  action surface for a disjoint approval set (VD4); this spec's scope is `SectionCard` only.

## Evaluation Criteria

1. `dossierSections(dossier).map(...)` still renders one block per section, top to bottom, in
   server-given order (unchanged) — but each block now mounts collapsed unless
   `sequenceStep(dossier, section.persona)?.state === "live"` (or the file's existing non-sequenced
   fallback) is true at mount.
2. `grep -n "DecisionActions" agent_monitoring/frontend/src/pages/Dossier.tsx` shows no reference
   inside `SectionCard`'s own body (the import itself is removed if nothing else in the file uses it —
   verify with a second grep for other call sites before deleting the import).
3. `grep -n "Sign off\|Send back" agent_monitoring/frontend/src/pages/Dossier.tsx` inside
   `SectionCard`'s function body returns nothing after this change.
4. `git diff --stat` for this task touches only frontend files (`agent_monitoring/frontend/src/...`)
   — no server route, no migration file, no `agent_core`/`agent_monitoring/api` change.
5. `RequestDecisions`/`pageDecisionGates` are byte-for-byte unchanged (`git diff` shows no hunk
   touching those functions).
6. Browser walkthrough on the local app (per the contract's own "Proven by"): open a request with at
   least two sections, confirm the live one renders expanded and the others collapsed on load, confirm
   clicking any block's header toggles it independent of the others, and confirm no block shows a
   button of any kind — only status, handover content, and who signed.
7. `uv run pytest` passes at the recorded baseline count (this spec touches no Python code, so no
   count movement is expected; name any change explicitly rather than assuming none occurred).

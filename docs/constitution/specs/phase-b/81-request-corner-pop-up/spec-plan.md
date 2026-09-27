# Spec Plan: every question and sign-off is answered from one bottom-right pop-up, tabbed, scoped to the request it opens inside

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U38** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S8** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0219](../../../../decisions/0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md)
§2–§5 (reviewed and closed for this spec 2026-09-27 — see the ADR's Review section). §1 was S7's.
**Builds on:** [phase-b/75](../75-stage-handover-and-section-signatures/spec-plan.md) (per-section
signatures, `directRatifySections`), [phase-b/79](../79-question-stage-tags-and-ordering/spec-plan.md)
(question ordering — no SPA change there, this spec is the first reader of it), [phase-b/80](../80-request-page-sequence/spec-plan.md)
(S7 — deleted `SectionCard`'s action footer; this spec is where that action re-appears, in the
pop-up, satisfying that spec's own build-order note: S7's code must not deploy to production ahead
of this one).
**Status:** `built` · 2026-09-27 · unit U38 · `tasks/01`+`tasks/02` built, uncommitted, not deployed
(`uv run pytest` started in background this session, at the owner's instruction not awaited before
committing — see the implementation log entry for the count once it lands).

---

## Start here

- **What this delivers, in one sentence:** a pop-up docked in the bottom-right corner of the request
  page, tabs across the top, one tab per pending item (question or sign-off) that names the viewer's
  own request-scoped work; a question tab reuses `ApprovalCard`'s existing question-thread render
  unchanged; a sign-off tab reuses a newly-shared piece of `SectionCard`'s own content renderer
  (factored out, not duplicated) plus that section's action control (the direct-ratify composer or
  `DecisionActions`, whichever backs it); the pop-up never appears outside a request and never shows
  another request's items.
- **This is an SPA-only spec** — no server route, no new field, no migration. Every tab's data
  (`dossier.approvals`, `dossier.sections`, `dossier.claims`, `request_sequence`) is already on the
  `Dossier` payload the page already fetches; the union that becomes the tab list is a pure
  client-side re-projection (ADR 0219's Review confirms this in full).
- **The session unit is two task files, one session** — `tasks/01` builds the dock/tab shell and
  wires question tabs (the easy content, already fully built); `tasks/02` factors `SectionCard`'s
  body into the shared renderer and wires sign-off tabs (the real work: reconciling two backing
  shapes — direct-ratify and gate-backed — into one interactive tab body without duplicating the
  content the read-only page block already shows). Zero migrations; the two-condition grouping rule
  is satisfied trivially.
- **Test baseline:** this repo's test suite is Python (`uv run pytest`); it does not exercise the
  React SPA. Record the baseline anyway per convention (`uv sync --extra dev --extra monitoring &&
  uv run pytest`), but do not expect it to move — this spec's own Evaluation Criteria are structural
  (grep, a component tree check) plus a browser walkthrough, not a pytest count. **Per the owner's
  instruction this session, no test command is run while this spec-plan and its task files are
  being written — the next Mode B session records the baseline before its first edit, as usual.**
- **⚠️ Hard build-order note, not a re-ask of a closed decision:** [phase-b/80](../80-request-page-sequence/spec-plan.md)
  (S7) already removed `SectionCard`'s footer in the working tree, uncommitted. That code must not
  reach app.vyomgrid.com ahead of this spec's own sign-off tabs (`tasks/02`) — until then there is no
  way for anyone to sign off, send back, or answer a section-backed gate anywhere in the product.
  Landing S7's commit on `main` is fine (N18 already governs that); deploying it is not, until this
  spec's `tasks/02` also lands.
- **What is genuinely true today, verified 2026-09-27 against source (the ADR's Review section runs
  this in full — summarized here for the task files):**
  - The question-thread UI (`hasQuestionThread`, `agent_monitoring/frontend/src/pages/Approvals.tsx:617`)
    is already fully built and already generic across gate type — a tab needs nothing new here beyond
    mounting `<ApprovalCard approval={...} mode="page" .../>` inside it. `mode` gates exactly one thing
    (`RequestLine`, the "which request" header, `Approvals.tsx:791`) — irrelevant inside a pop-up
    already scoped to one request, so it is simply omitted rather than a third mode value being added.
  - `SectionCard`'s content (`FeatureBriefLead`/`EarlierLearnings`/testPlan/artifact panels, between
    `agent_monitoring/frontend/src/pages/Dossier.tsx:848` and the point S7's `git diff` shows the old
    footer used to start) has no shared entry point today — it is inlined once, in one component, for
    one caller. Making a sign-off tab show the same content (ADR 0113 §1: the signer sees what they
    sign) means factoring that inlined block into a function both the page block and the new tab call.
  - Two different action shapes back a "sign-off", and both were only ever rendered inside
    `SectionCard`, deleted by S7: direct-ratify sections call `ratifyDossierSection`/
    `sendBackDossierSection(dossier.id, section.key, ...)`, no `Approval` row involved; gate-backed
    sections render `<DecisionActions approval={gate} approveLabel={...} suggestedReasons={...} />`,
    with real per-section overrides for §01 ("Approve (go/no-go)") and §03 (spec alternatives as
    reason suggestions) that must survive the move, not be dropped as incidental.
  - The "my items" set is two separate enumerations today, on two separate renderers: `yourTurn`
    (`Dossier.tsx:2128`, level-1 + section items, produces anchor links) and `pageDecisionGates`
    filtered `part="mine"` (`Dossier.tsx:1995`/`1924`, every sectionless gate and question). Neither
    alone is the pop-up's tab list; the union of both, re-expressed as tab entries, is.
  - `level_1_decision` is excluded from `pageDecisionGates` today (`Dossier.tsx:1997`) and named by no
    owner statement or contract Walk scenario for this step — it stays excluded, unchanged, with its
    own affordance (`ScopePanel`, the "Agree the scope" anchor) untouched by this spec.
  - `OtherSignOffs`/`SECTIONLESS_GATES` (`Dossier.tsx:2005`/`1912`) is read-only status, never a
    control surface, on either side of S7 or this spec — it is not touched.
  - Every tab's underlying data is already present on the `Dossier` object the page already fetches
    (`dossier.approvals`, `dossier.sections`, `dossier.claims`, `dossier.request_sequence`) — no new
    endpoint, no new field.

## Verified Decisions

Implementation-shape only — ADR 0219's Review already closed the product-shape questions (§2–§5, see
that ADR's Review section). These are this spec's own calls, editable in place with a dated note if
a later step needs to revise one.

- **VD1 — the dock is one new component, `RequestActionDock`, mounted once inside `DossierPage`**,
  fixed-position bottom-right, rendered only while its own tab list (VD3) is non-empty (an empty dock
  renders nothing, not an empty shell — matches this product's honest-empty-state convention). It
  owns the tab strip, the active-tab state (`useState<string | null>`, first tab selected on mount,
  reset when the tab list's own id set changes so a resolved item's tab does not linger), and a
  minimize/collapse affordance (a persona working through several items should be able to tuck the
  dock without losing their place — no owner statement forbids this, and the reference image shows a
  close/dismiss control on the dock chrome itself).
- **VD2 — a tab is a plain discriminated value, not a new server or wire type:**
  `{ id: string; kind: "question" | "signoff"; label: string; persona: string } &
  ({ kind: "question"; approval: Approval } | { kind: "signoff"; section: DossierSection })`.
  `id` is `approval.id` for a question, `"section-" + section.key` for a sign-off — stable across a
  reload, used both as the React key and to preserve the active tab across a poll refresh (the page
  already polls every 3s while a dossier is open, `Dossier.tsx`'s `pollRef` effect — the dock must not
  silently swap the visible tab out from under a viewer mid-read on a poll tick that resolves a
  *different* tab).
- **VD3 — the tab list is `yourTurn`'s enumeration and `pageDecisionGates`'s `part="mine"` filter,
  unified into one function, `dockItems(dossier, userId, assignedToMe)`, replacing both call sites'
  private logic with one shared read** (not two independent re-implementations of "is this mine").
  `yourTurn`'s anchor-link shape (used today for the "Agree the scope"/section links atop the page)
  is unaffected — it keeps producing links for `#section-<key>` (which still exist, collapsed, on the
  page); `dockItems` is a new, separate projection of the same underlying facts into dock tabs. A
  section already signed, or a gate already resolved, produces no tab (mirrors `pageDecisionGates`'s
  own `status === "pending"` filter and direct-ratify's `sectionLive` check).
- **VD4 — `SectionCard`'s body is factored into `SectionCardBody({ section, dossier, packets,
  gate, artifact, interactive })`**, called with `interactive={false}` from `SectionCard` itself (the
  page's read-only block, unchanged rendering) and `interactive={true}` from the new
  `SignoffTabBody` (below). `interactive` gates exactly one thing: whether the action control
  (VD5) renders beneath the content — the content itself (`FeatureBriefLead`, `EarlierLearnings`,
  test-plan/artifact panels) never differs between the two callers, which is the whole point (one
  render path, so a signer's tab can never show something different from what the page's own block
  shows for the same section).
- **VD5 — `SignoffTabBody` renders `SectionCardBody` with `interactive={true}`, then, beneath it,
  exactly the action control S7 deleted, moved verbatim**: the direct-ratify Sign-off/Send-back
  composer (`ratifyDossierSection`/`sendBackDossierSection`, its own local `busy`/`error`/
  `sendingBack`/`backReason` state, now owned by `SignoffTabBody` instead of `SectionCard`) for
  `directRatifySections` members, or `<DecisionActions approval={gate} approveLabel={...}
  suggestedReasons={...} />` for gate-backed sections — **with the §01/§03 overrides carried across
  unchanged**, not dropped as the move happens. `canAct`/`isAdmin`/busy-disabled behaviour is
  unchanged from what `SectionCard` used to do; only the container moves.
- **VD6 — a question tab is `<ApprovalCard approval={item.approval} mode="page" canDecide={...}
  onResolved={...} members={membersById} productId={null} productIdFailed={false} />` with nothing
  else added** — this is the one tab body with zero new code beyond the prop wiring, per the ADR
  Review's finding that the question-thread UI is already complete and already type-agnostic.
- **VD7 — the dock reads `assignedToMe`/`isAdmin`/`userId` the same way `DossierPage` already
  computes them for `yourTurn`/`RequestDecisions` today** — no new identity plumbing; `RequestActionDock`
  is given these as props from `DossierPage`, the same values already threaded to `SectionCard` and
  `RequestDecisions`.
- **VD8 — no migration, no new endpoint.** Every field the dock reads already exists on `Dossier`;
  `onResolved`/`onAction` callbacks already trigger the same `load()` refetch every other actionable
  card on this page uses — a resolved item's tab disappears on the next successful `load()`, the same
  way a resolved `SectionCard` gate already stops rendering its (now page-side, read-only) content.

## Steps

1. **`tasks/01` — the dock shell, tab-list unification, and question tabs.** `RequestActionDock`
   component (VD1), the `DockTab` type (VD2), `dockItems()` replacing `yourTurn`'s
   section-enumeration half and `pageDecisionGates`'s `part="mine"` filter with one shared read (VD3),
   mount `RequestActionDock` once inside `DossierPage`, question tabs wired per VD6. At the end of
   this task, every pending question this viewer owns is answerable from the dock; sign-off tabs are
   not yet wired (still `tasks/02`) — direct-ratify and gate-backed sections remain unsignable in the
   working tree until `tasks/02` lands, same as they are today post-S7 (no regression, since S7's
   footer removal has not deployed).
2. **`tasks/02` — `SectionCardBody` extraction and sign-off tabs.** Factor `SectionCard`'s body into
   `SectionCardBody` (VD4), reroute `SectionCard` itself to call it with `interactive={false}`
   (behaviour-preserving refactor — the page block must render byte-for-byte the same content it does
   today, only relocated into the new function), build `SignoffTabBody` (VD5) calling
   `SectionCardBody` with `interactive={true}` plus the recovered action control, wire sign-off tabs
   into `dockItems`'s output. This is the task that actually restores the ability to sign off, send
   back, or approve any section-backed gate — verify it before calling either task done.

## Review Notes

A naive read of "corner pop-up with tabs" can pass while missing the real regressions:

- **A tab for a resolved item is a stale-state bug, not cosmetic.** A test that opens the dock once
  and checks tab count is not enough — resolve one item (approve a question, sign a section) and
  confirm its tab is gone from the *next* render, not just absent from a fresh mount. The page's 3s
  poll (`pollRef`) means this is exercised for real, not only on navigation.
- **§01/§03's `approveLabel`/`suggestedReasons` overrides are easy to lose in the extraction** — a
  test that only checks "DecisionActions renders" without checking the label text or the reason
  suggestions array would pass while silently regressing the go/no-go wording and the spec-alternative
  reason chips both already shipped features.
- **`SectionCardBody` must be identical content in both callers, or ADR 0113 §1 is violated silently.**
  A test that renders `SectionCard` and `SignoffTabBody` for the same section and diffs their content
  (not their action controls) catches a fork the moment one is introduced; without it, a future edit
  to one caller's rendering and not the other's would ship invisibly — exactly the failure mode the
  extraction exists to close off.
- **Two requests open in two browser tabs must never cross-contaminate the dock.** `RequestActionDock`
  is mounted per `DossierPage` instance with no module-level or shared state — a test asserting this
  (or at minimum, a review confirming no `useState` here is hoisted above the component) is the
  acceptance line's ("a persona on two requests sees only the open request's items") actual proof,
  not just "it looked right in one tab."
- **Do not add a fourth `ApprovalCard` mode.** VD6 is deliberate: nothing about the question-thread
  render differs inside the dock. If a review finds it does (spacing, width), fix it with CSS on the
  tab body's wrapper, not a new `mode` branch inside `ApprovalCard` — that component already carries
  a long list of `approval.type`-keyed branches and does not need a second axis of variation.
- **`yourTurn`'s anchor-link output is a separate, still-live feature** (the top-of-page "Agree the
  scope" / section links) — `tasks/01` must not delete or fold it into `dockItems` by mistake; the two
  serve different purposes (a same-page anchor jump vs. an action tab) and VD3 keeps them as two
  functions reading the same facts, deliberately, not one.

## Evaluation Criteria

1. `RequestActionDock` renders nothing when `dockItems()` returns an empty list — no empty shell, no
   dock chrome with zero tabs (grep/component check).
2. A pending `planning_question` (or any gate carrying `patch_data.questions`) assigned to the viewer
   produces exactly one dock tab whose body is `<ApprovalCard mode="page" .../>` for that approval,
   unchanged from today's question-thread rendering (structural/snapshot check).
3. A direct-ratify section (e.g. an unsequenced dossier's §01) live and assigned to the viewer
   produces one sign-off tab whose body renders the same content `SectionCard`'s own (now read-only)
   block shows for that section, plus a working Sign-off / Send-back composer that calls
   `ratifyDossierSection`/`sendBackDossierSection` and closes the tab (via the next `load()`) on
   success.
4. A gate-backed section (e.g. §11 `feature_build_pr`) live and assigned to the viewer produces one
   sign-off tab rendering `<DecisionActions approval={gate} .../>` with §01's `"Approve (go/no-go)"`
   label and §03's spec-alternative reason suggestions preserved verbatim where applicable.
5. Resolving any tab's item (approve, reject, sign off, send back) removes that tab from the dock on
   the next successful `load()` — exercised against the page's existing 3s poll, not only on a fresh
   mount.
6. `SectionCard`'s page-rendered content and `SignoffTabBody`'s pop-up-rendered content for the same
   section are produced by the same `SectionCardBody` call (grep for a single call site definition,
   two call sites consuming it) — not two independently maintained render paths.
7. `level_1_decision` and every `SECTIONLESS_GATES` entry not itself gate-backed-and-pending produce
   no dock tab; `OtherSignOffs` renders unchanged.
8. Opening two different requests (two dossiers) in two browser tabs shows each dock only that
   dossier's own items — a manual browser walkthrough (Walk (a), (e) from the contract's *Shown on*
   scenario), since nothing in this repo's test suite exercises the SPA.
9. `uv run pytest` passes at the recorded baseline count; this spec is not expected to move it (no
   Python source touched) — any movement is named and explained, not silently absorbed.

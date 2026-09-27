# Task 02 — `SectionCardBody` extraction and sign-off tabs

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** U38 · **Request 04, step S8**

## ⚠️ Before you start

- `tasks/01` must be done and verified first — this task adds the `signoff` branch onto the
  `DockTab`/`dockItems()` machinery `tasks/01` built; it does not re-derive the dock shell.
- Read the spec plan's VD4/VD5 and ADR 0219's §2–§5 Review section in full before touching
  `SectionCard`. The extraction in step 1 below must be **behaviour-preserving for the page's own
  read-only block** — the Review Notes name the exact regression to guard against: `SectionCard`'s
  page-rendered content and the new sign-off tab's content silently forking over time because they
  were built as two copies instead of one shared function.
- This is the task that actually restores the ability to sign off, send back, or approve any
  section-backed gate, which S7's footer removal took away in the working tree. Until this task's
  own Evaluation Criteria are met and verified, that code must not deploy to production (the spec's
  own hard build-order note).

## Steps

1. **Factor `SectionCard`'s body into `SectionCardBody({ section, dossier, packets, gate, artifact,
   interactive })`** (VD4). Everything currently between `agent_monitoring/frontend/src/pages/Dossier.tsx`'s
   `CARD_BODY` open and the point the deleted footer used to start (`FeatureBriefLead`,
   `FeatureBriefLogView`, the test-plan/artifact/spec-alternative panels, `EarlierLearnings`,
   `RecommendationsBlock`, the `sentBack`/error messaging) moves into this function, unchanged in
   content. `SectionCard` itself becomes a thin wrapper: header (unchanged from S7's collapsible
   toggle work) + `{expanded && <SectionCardBody ... interactive={false} />}`. Verify by diffing
   the page's rendered output before/after this step alone — it must be byte-for-byte identical
   (spec EC6's "same content, same call" is the point of this step).
2. **Build `SignoffTabBody`**, calling `SectionCardBody` with `interactive={true}`, then rendering
   beneath it exactly the action control the footer used to hold (VD5):
   - **Direct-ratify sections** (`directRatifySections(dossier).has(section.key)`): the Sign-off /
     Send-back composer, moved verbatim from what `git diff` on `phase-b/80`'s commit shows was
     deleted — `ratifyDossierSection(dossier.id, section.key)` for Sign off,
     `sendBackDossierSection(dossier.id, section.key, reason)` for Send back, with its own local
     `busy`/`error`/`sendingBack`/`backReason` state now owned by `SignoffTabBody`.
   - **Gate-backed sections** (`findGateApproval` returns a gate): `<DecisionActions approval={gate}
     onResolved={onAction} approveLabel={section.key === "01" && status === "ratified" ? "Approve
     (go/no-go)" : "Approve"} suggestedReasons={section.key === "03" ? specAlternatives-derived : 
     undefined} />` — the exact per-section overrides `SectionCard` used to pass, carried across
     unchanged (spec EC4). Re-derive `specAlternatives` the same way the pre-S7 code did (from the
     latest `feature_spec` packet), since S7's diff also dropped that local when it removed the
     footer that consumed it.
   - `canAct`/`waitingOnEarlier`/`waitingOnSomeone` messaging: same gating logic `SectionCard` used
     before S7 — a viewer without `canAct` sees the same "waiting on…" text `SectionCardBody`
     already renders, no action control.
3. **Extend `dockItems()` (from `tasks/01`) with the `signoff` kind**: for each section in
   `dossierSections(dossier)` that is live and assigned to the viewer (mirror `yourTurn`'s own
   `open` computation, `Dossier.tsx:2148-2150`, for direct-ratify vs. gate-backed — this is the
   union VD3 names, not a third independent re-derivation), emit `{ id: "section-" + section.key,
   kind: "signoff", persona: section.persona, label: section.label, section }`.
4. **Wire sign-off tabs**: for each `DockTab` of `kind: "signoff"`, render `<SignoffTabBody
   section={item.section} dossier={dossier} packets={packets} onAction={onAction} ... />`.
5. **Resolve the `tasks/01` step-5 open question**: with sign-off tabs now live, decide (and record
   in this file or the spec's Verified Decisions, dated) whether `RequestDecisions`'s inline
   `part="mine"` rendering is now redundant with the dock and should be removed to avoid a duplicate
   action surface, or left as a fallback. Given ADR 0219 §2 ("all actions are in a pop-up") the
   expected answer is removal, but confirm no other page or flow depends on `RequestDecisions`
   rendering actionable controls inline before deleting it — `part="others"` (gates not assigned to
   the viewer, still informational for other people's items) is unaffected either way.

## Evaluation Criteria

(spec-level EC3, EC4, EC5 [sign-off half], EC6, EC7, EC8, EC9 — this task closes each of them)

1. A direct-ratify section's sign-off tab shows the same content as its (now read-only) page block,
   plus a working Sign-off / Send-back composer that calls the right two functions and closes on
   success.
2. A gate-backed section's sign-off tab renders `DecisionActions` with §01/§03's overrides intact,
   verified by asserting the actual label text and reason-suggestion array, not just that the
   component mounts.
3. `SectionCard` (page) and `SignoffTabBody` (dock) both call `SectionCardBody` — one function
   definition, two call sites — confirmed by grep, not by eyeballing.
4. Resolving a sign-off (sign off, send back, approve, reject) removes its tab on the next `load()`.
5. The page's read-only rendering of every section is unchanged from before this extraction (step 1's
   own before/after diff check).
6. A manual browser walkthrough of the contract's *Shown on* scenario, Walk (a) and (e): two open
   requests in two tabs, each dock shows only its own dossier's items; a signer answers a question and
   signs a section from the dock alone, with the page block never growing an action control back.
7. `uv run pytest` passes at the recorded baseline; report the real count, name any pre-existing
   unrelated failure rather than absorbing it silently.

# Task 04: The dossier §01/§03 brief lead, and "what happened so far" on every gate card

**Spec:** [The Feature Brief](../spec-plan.md) — Implementation Plan step 4 · Session B, task 2 of 2
**Depends on:** `tasks/03` (the composed log and bundle keys this renders). `tasks/03`'s criteria
are verified in full before this task starts.

## ⚠️ Before you start — address these first

**1. `BaselineArtifact` is not deleted, repointed or reshaped on §01 — or anywhere.** The brief
*leads* the §01/§03 cards; the signed product section text, its version line, its last-signed
line and its prose diff stay below it, same component, same props ([ADR 0196](../../../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md)
§2; spec Review Note 4). The §11/§12 signers' cards keep rendering exactly as
[ADR 0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
built them — this task adds the brief lead where a brief exists, nothing else, on those cards.

**2. One card for every viewer (ADR 0113 §4).** No persona-keyed summary/detail layering, no
`persona ===` branch in the new JSX. A viewer-chosen disclosure is the only permitted variance;
v1 ships none.

**3. Skip-on-absent everywhere.** A pre-migration dossier (brief `NULL`) renders **byte-identically
to today's page**. No empty bordered boxes, no dead headings — the [ADR 0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§3 empty-state contract. The log composing to empty renders its honest failure/empty state with
the sign controls untouched (fail-open display, fail-closed gates — [ADR 0110](../../../../../decisions/0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
§3's asymmetry).

**4. The brief is context, never a control.** `decisions_needed` renders as text; it opens no
modal, no answer form, no routed gate — answering happens through the gates that exist
([ADR 0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
§1, [ADR 0108](../../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)'s
machinery is not re-used for display). No sign control is disabled, refused or
confirmation-gated by anything in the brief or the log (ADR 0039 — the U13 pattern, Review Note 8).

---

## Steps

1. **Fetch + type:** extend the SPA's dossier type with `feature_brief` (and the log, via the
   composed field the dossier read returns — join the fetches the page already makes; no new
   endpoint). `touches` joins the stored keys to the dispatch/roster rows the page already has
   or fetches for the dispatch render — display the joined names, never raw keys alone.
2. **The §01/§03 brief lead** (`agent_monitoring/frontend/src/pages/Dossier.tsx`): when a brief
   exists, render above the existing artifact — a "Feature brief v\<n\>" header with the
   staleness line; the `meaning` prose; `decisions_needed` as a question list (options as plain
   text). `BaselineArtifact` follows, unchanged. No brief → exactly today's card.
3. **The "what happened so far" log on every gate card** (`Dossier.tsx`'s gate sections and
   `Approvals.tsx`'s shared card body): above the artifact, the composed log — one row per
   entry, its origin label (gate / plan / level-2 repo / learning), its text, its brief version.
   One component, used by every card; identical for every viewer.
4. **Copy:** the two headings and the empty/failure states in the page's existing copy home
   (`copy.ts` or local constants, matching `tasks/02`'s choice). Words carry the actor
   ([ADR 0145](../../../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md));
   rendered text is markdown/never live HTML (ADR 0113 §3).
5. **Verify:**
   - `npx tsc -b` exit 0; `npm run build` exit 0.
   - Real-browser walkthrough (the standing rule): a dossier with a brief — §01 shows brief lead
     over the unchanged baseline artifact; a gate card shows the log above its artifact; a
     pre-brief dossier renders byte-identically to today; the log's failure state leaves the
     sign controls usable; the level-1 card from `tasks/02` still renders correctly beside the
     new pieces.

## Evaluation Criteria

- [ ] `grep -n "BaselineArtifact" agent_monitoring/frontend/src/pages/Dossier.tsx` → the
      component and its two call sites unchanged in props; the brief lead is a separate sibling
      block.
- [ ] `grep -n "persona ===" agent_monitoring/frontend/src/pages/Dossier.tsx
      agent_monitoring/frontend/src/pages/Approvals.tsx` → no new matches.
- [ ] `npx tsc -b` → exit 0; `npm run build` → exit 0.
- [ ] The walkthrough shows all five states listed in step 5, with the sign controls usable in
      every one of them.
- [ ] `uv run pytest` → the inherited count, exit 0 (SPA-only task, but the standing instruction
      wants the real count at session end).

## Close the loop

Append the final dated entry to `docs/status/phase-b-implementation-log.md`: task, Steps done,
criteria met/not-verified with why, pytest before/after, files touched. Then flip the spec's
`**Status:**` line to `built` with the verified date and test count, run
`uv run python scripts/spec_status_rollup.py --write`, and reconcile the map rows the spec's
ADR consequences name (`map/01`, `map/03` level-1 + intake rows, `map/04` column + bundle
contract, `map/05` card surfaces). **This is the spec's last task — closing it closes the spec.**

# tasks/02 (session A) — the §12 card, two layers plus product heading

**Stream `frontend-ux`. SPA only.** Touches `agent_monitoring/frontend/src/pages/Dossier.tsx`,
`agent_monitoring/frontend/src/types.ts`.

## ⚠️ Before you start

- Read ADR 0213 §2 again. Spec layer leads when present; intake layer stays beneath as history —
  never merged into one list, never the reverse.
- Read `Dossier.tsx:780-830` — §11 already renders two feature layers beside the product
  `BaselineArtifact` block; §12's replacement block (`:811-816`) follows the same shape.
- Read `BaselineArtifact`'s definition for its existing product-heading pattern before inventing one.
- Read `types.ts:626-644` (`section_artifacts`). Confirm which route assembles the dossier detail
  response and add the `terms`/`section_signatures` fields tasks/01 stored, if not already surfaced.
- Record the test baseline. Do not add tests (K7).

## Steps

1. Wire the API fields: intake `terms`, the admitted packet's `terms`, and `section_signatures["12"]`
   (and `["11"]`) for the "last signed" line — reuse `section_artifacts[...].last_signed`
   (`types.ts:632`) rather than inventing a parallel field, if that shape is not already populated.
2. Replace `Dossier.tsx:807-816`: render "Terms the spec uses" (packet layer) when non-empty, leading;
   "Terms this request uses" (intake layer) beneath it as history, or alone when no spec exists yet.
   For each entry whose `source` matches a product §12 glossary term, render that entry's text under
   "From the product's §12 — version N" with a link to Product. Delete the stale comment at
   `:805-806` and replace it with one line naming ADR 0213 §2. Empty layers → `ArtifactEmpty`.
3. Never render the full glossary — only entries the feature's own `terms` list names.

## Evaluation Criteria

Browser-verify with the scratch data from tasks/01 (intake `terms` = one sourced entry, an
after-planning packet with a different `terms`).

1. `uv run pytest` identical before/after (report any route-field diff too).
2. Before planning: card shows "Terms this request uses" only.
3. After planning: card leads "Terms the spec uses", intake layer still visible beneath, unmerged.
4. The sourced entry renders "From the product's §12 — version N" with a working Product link; an
   entry sourced "new to this product" renders with no product heading.
5. `grep -n "§12 keeps the single product-scoped artifact" Dossier.tsx` → 0 matches.
6. §11's existing rendering is visually and functionally unchanged.

## Close the loop

1. Reconcile `map/` rows the `docs_sync` hook names.
2. Append one dated entry to `docs/status/phase-b-implementation-log.md` covering tasks/01+02
   (session A): steps, criteria + signals, test counts before/after, files, any decision made and
   where recorded.
3. Do not flip the spec Status line — session D owns it.
4. State plainly anything not verified (e.g. no live browser session).

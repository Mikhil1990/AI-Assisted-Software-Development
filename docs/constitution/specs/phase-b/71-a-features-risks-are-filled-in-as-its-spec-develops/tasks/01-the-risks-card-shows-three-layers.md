# Task 01 — The Risks card shows three layers and says honestly what is missing

**Spec:** [phase-b/71](../spec-plan.md) · **ADR:** [0208](../../../../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §1 · **Session:** A (stream `frontend-ux`) · **Depends on:** nothing · **Migration:** none · **SPA only** (plus the read-only field in VD6 if needed)

## ⚠️ Before you start

1. **Read ADR 0208 §1.** These points are decided and not open for a build session:
   - **The admin instruction is deleted**, not reworded.
   - **The two empty texts are word for word** as in VD1.
   - **The product layer is unchanged.** It renders baseline §11 exactly as today.
2. Read this spec's VD1, VD2, VD6 and Review Note 3.
3. Read `agent_monitoring/frontend/src/pages/Dossier.tsx`: `isBaselineSection` (~line 641), the
   baseline branch and its empty state (~lines 752–760), `BaselineArtifact`, and where the page
   loads the `feature_spec` packet and the composed brief.
4. **Baseline:** `cd agent_monitoring/frontend && npm run build` passes before your first edit.

## Steps

1. **The §11 card.** For `section.key === "11"` only, render three layers in the VD2 order:
   - the product layer: the existing `BaselineArtifact`, or *"No incidents recorded for this
     product yet."* when the artifact has no text;
   - the spec-writing layer: the `feature_spec` payload's `risks`;
   - the after-build layer: the newest `test_coverage` brief append entry's `risks`.

   When both feature layers are empty, show one line under them: *"Risks for this feature are
   filled in when its spec is written, and again after it is built."* When only one is empty, its
   heading shows *"None found yet."*
2. **§12 keeps its own empty text,** without the admin instruction. Replace it with the plain
   statement that the section is drafted when the product's repos are read. Do not change any
   other baseline section.
3. **Data.** Use the packet and brief data the page already has. Only if one of them is missing,
   add the VD6 read-only `feature_risks` field to the dossier GET response and record it in
   `map/05`.
4. **Copy.** Put the new strings in the existing copy module, in plain language.

## Evaluation Criteria

1. **It builds.** `npm run build` (and the typecheck) exit 0.
2. **The wrong text is gone.** `grep -rn "re-runs understanding" agent_monitoring/frontend/src`
   returns 0 matches.
3. **The texts are exact.** `grep -rn "No incidents recorded for this product yet\." src/` and
   `grep -rn "Risks for this feature are filled in when its spec is written, and again after it is
   built\." src/` each return 1 match.
4. **In a browser** (Playwright against a local `serve`), with screenshots:
   - a dossier on a product with no §11 text and no feature risks shows both empty texts;
   - a dossier whose `feature_spec` payload carries two `risks` (seeded by hand in a temp DB)
     shows them under "Risks found while writing the spec", and the after-build heading shows
     "None found yet.".
5. **Nothing else moved.** If Python was touched (VD6), the `uv run pytest` count equals the
   baseline. `git status` shows no migration file.

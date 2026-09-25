# tasks/06 (session C) — product headings on §01/§11/§12, and close session C

**Stream `frontend-ux`. SPA only, from `artifact.source`.** Touches `Dossier.tsx`.

## ⚠️ Before you start

- Read ADR 0213 §1. Every product-scoped block on a dossier card gets its own labelled heading naming
  it as the product's, with version and a link — never interleaved unlabelled with feature content.
- Read `types.ts:629` (`artifact.source: "request" | "packet" | "baseline_section" |
  "build_evidence"`) — `"baseline_section"` is the product-scoped case.
- §12 already got its product heading in session A (tasks/02) for the terms-matching case — this
  task covers §01 and §11's existing product blocks, which today render with no heading at all
  (evidence.md).
- Record the test baseline. Do not add tests (K7).

## Steps

1. §01: wherever the card shows product §01 text (ADR 0192 §3, amended by ADR 0213), wrap it under
   its own "From the product's §01 — version N" heading with a link, same shape session A used for §12.
2. §11: the existing `BaselineArtifact` product block (`Dossier.tsx:818-824`) gains the same heading;
   the feature-layer `FeatureRiskLayer` blocks beside it are untouched.
3. Confirm no product block on any of these three sections renders without its heading afterward.

## Evaluation Criteria

1. `uv run pytest` identical before/after (SPA-only).
2. §01 and §11 product-scoped blocks each show "From the product's §NN — version N" with a working
   Product link; feature-only content on the same cards is unchanged.
3. No interleaving: a screenshot/DOM check shows the product heading wraps only the product text, not
   the feature layers beside it.

## Close the loop

1. Reconcile `map/` rows the `docs_sync` hook names for `Dossier.tsx`.
2. Append one dated entry to `docs/status/phase-b-implementation-log.md` covering tasks/05+06
   (session C): steps, criteria + signals, test counts, files, any decision made and where recorded.
3. Do not flip the spec Status line — session D owns it.
4. State plainly anything not verified.

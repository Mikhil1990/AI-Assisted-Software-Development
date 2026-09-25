# 0213. A dossier is about one feature; product information appears on it only under its own labelled heading

**Status:** Accepted — decided 2026-09-25 (owner ruling, request [03](../constitution/requests/03-signers-see-what-they-decide/request.md)). Units **U24**, **U29**.
**Date:** 2026-09-25
**Stream:** `frontend-ux`
**Supersedes by name:** [ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§1's table, **the §12 row only** ("the product-scoped §12 baseline text"). The rest of 0187 stands.
Also supersedes spec [phase-b/71](../constitution/specs/phase-b/71-a-features-risks-are-filled-in-as-its-spec-develops/spec-plan.md)
`tasks/01` step 2 ("§12 keeps its own empty text"), where §12 was kept product-only. ADR 0208 itself
never mentions §12 and is not edited.
**Extends:** [ADR 0208](0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md)
§1/§3 — the §11 layer pattern now also governs §12.
**Amends:** [ADR 0192](0192-the-rice-value-estimate-is-gonogo-advice-it-renders-only-at-the-closing-gonogo-never-at-intake.md)
§3 — the product §01 text stays on the intake §01 card, but under the product heading of §1 below.
RICE stays closing-only.
**Keeps:** [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) /
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) /
[ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(the baseline is product-scoped, derived and evidence-backed),
[ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
(open-dossier drafts no *section text* per dossier),
[ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §2,
[ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md).

## Context

The owner's ruling, never recorded until now: *a dossier is about one feature. Product-level
information may appear on it only as clearly labelled augmentation — its own heading, its
provenance — never merged or unlabelled. The §12 Business terms card must lead with the terms this
feature's dispatch and spec actually use; the full product glossary stays on the Product page.*

`copy.ts:69-73` already states the separation in prose. §11 applied it (ADR 0208). §12 is its
inversion: 100 % product glossary, nothing about the feature (`Dossier.tsx:807-816`). §01 and §11
show product blocks with no product heading, and the wire field that would say so
(`artifact.source`, `types.ts:629`) is never rendered.

## Decision

### 1. Feature first; product content only under a product heading

Every dossier card leads with the feature's own artifact. Any product-scoped content on the card
renders under its own heading that names it as the product's (for example "From the product's §11 —
version 7"), shows where it comes from (`artifact.source` and version), and links its home on the
Product page. Product and feature content are never interleaved under one heading.

### 2. §12 leads with the terms this feature uses — two feature layers, then a pointer

1. **Terms this request uses** — written by the open-dossier persona call from the request text and
   the product glossary. Each entry is `{term, meaning, source}`, where source is a glossary entry or
   "new to this product". It exists from intake, so the Domain Expert step never opens on nothing.
   This is not section text: it is stored as a dossier-scoped layer, and product §12 is untouched
   (ADR 0176 stands).
2. **Terms the spec uses** — a `terms` list in Feature Planning's `feature_spec` payload, same shape,
   signed with the spec (ADR 0114 §1). When present it leads; the intake layer stays beneath it as
   history.
3. **The product glossary is not rendered in full.** Each feature term that matches a glossary entry
   shows that entry's text under the product heading; the whole glossary is one link to Product.

Empty feature layers are said plainly, with who fills them in — ADR 0208 §1's pattern.

### 3. Nothing a feature learns is written back into the product baseline

Feature terms, constraints, intent and risks live on the dossier only (ADR 0208 §3, extended). A term
marked "new to this product" is surfaced for a person to add on Product; the system never merges it.
The baseline stays derived current state with its evidence (ADR 0034 / 0047 / 0092).

## Rejected alternatives

- **Keep §12 product-scoped** (ADR 0187 §1's row). Rejected by the owner: it asks the Domain Expert
  to sign a glossary that says nothing about this feature.
- **Filter the product glossary to matching terms at render time.** Rejected — deciding relevance is
  a judgement, and making it at render is a re-derivation ADR 0113 §2 forbids. It would also miss
  terms the glossary does not have yet.
- **Feature Planning as the only producer.** Rejected — the §12 step can go live before any spec
  exists (the default sequence), so it would open empty.
- **Match glossary words literally against the LLM-free level-1 dispatch.** Rejected — it finds
  only words already in the glossary, and never a term new to the product.
- **Write feature terms into product §12.** Rejected — ADR 0208 §3's reason: it mixes derived and
  per-feature content and churns the baseline hash.

## Consequences

- The open-dossier persona call gains a `terms` output; Feature Planning gains a `terms` payload key.
- Every dossier card that shows a product block gains a product heading from `artifact.source`.
- The separation stated in `copy.ts:69-73` is now an ADR-backed rule.

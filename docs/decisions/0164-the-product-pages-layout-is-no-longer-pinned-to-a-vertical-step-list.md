# 0164. The Product page's layout is no longer pinned to a vertical step list

**Status:** Accepted — amends [ADR 0145](0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md) §1 (layout only; §2–§3 unchanged)
**Date:** 2026-09-18
**Raised by:** the same review as [ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md).
What the platform learned about the product is the most valuable thing on the Product page,
and it is the hardest thing to find. Drafted sections sit three levels deep behind a *Read*
button, and the full twelve-section write-up is one link at the bottom of a collapsed
*More about your product* block. A user cannot tell it exists.

## Decision

1. **The five steps, their names, their order, their five states (in words and an icon) and
   their derivation in `understanding.ts` all stand.** [ADR 0145](0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
   §1's *substance* is kept. What changes is that the page is no longer only a vertical list
   of five rows with everything else collapsed underneath.
2. **Product opens on what we know about the product.** It leads with an overview: the
   product's name, progress through the five steps, and the drafted sections shown as readable
   content. The steps become a compact stepper that still opens each step's body.
3. **The full write-up is a first-class view on Product, not a link.** The twelve sections,
   today's `VisionSections` page, are reachable from Product's own top-level views: the
   overview, setup (the steps), the full write-up, and connections between parts. The
   standalone route keeps working.
4. **Everything else in [ADR 0145](0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
   holds.** A note, not an edit, changes a derived section (§2). Approve is sign-off and
   send-back withdraws the note (§3). A stale signature is a *needs re-signing* badge that
   never moves a step back ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).
   No step field, route or migration is added on the server.

## Consequences

`map/05-surface-map.md`'s Product paragraph, which says "the page **is** the stepper", is
updated when the Product redesign lands. Until then it stays true.

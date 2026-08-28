# 0040. The Feature Dossier is the work object for an existing product; greenfield gets a vision section

**Status:** Accepted
**Date:** 2026-08-28

## Context

[Open question #22](../vision/open-questions.md), filed 2026-08-27: *is the Feature Dossier the product's
primary work object, or an onboarding fixture?*

[ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) built the dossier —
a change set amending baseline sections 01/03/12/11/10, with five blocking persona ratification gates and
an `approvals.persona` column — and scoped it deliberately to `phase-d/06`'s guided first run. Nothing
said what it becomes afterwards.

It matters because the dossier is the only built object that matches the vision's unit: **a decision with
a named owner**, rather than a task with a status
([product-vision.md §3](../vision/product-vision.md) — *the shape of the problem is a graph, not a
queue*). If it stays a fixture, the built system has no object at that grain and several units have to
invent one.

It also collides with a gap [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
left open. A dossier *amends a baseline*, and a baseline is derived from an existing product. For a
**greenfield** product there is nothing to derive from — ADR 0034 says such a baseline is derived "from
the accompanying documentation" and "starts thin and grows", but named no object that holds the intent
before any of it exists.

## Decision

**The Feature Dossier is the primary work object for changing an existing product. A greenfield product
gets a vision section instead, which is what the features are then written from.**

Two entry points, one downstream model:

- **Existing product → Feature Dossier.** The dossier is promoted from onboarding fixture to the general
  unit of work. A change is proposed as a dossier: a change set amending named baseline sections, with
  the persona gates those sections carry. This is what a run, an approval queue, and a fleet view are
  *about*. ADR 0022's built scope is unchanged and remains correct — this promotes it in intent, and the
  work of generalising it beyond `phase-d/06`'s flow is scheduled as its own units, not assumed done.
- **Greenfield product → vision section.** Where there is no product to derive a baseline from, the org
  writes a **vision section**: the intent for the thing that does not exist yet. It is the seed the
  feature dossiers are written from, and it is the greenfield answer to ADR 0034's "derive per section
  from the existing product." As the product gets built, the baseline grows underneath it in the normal
  way, and the vision section stops being the only thing there.
- **The vision section is authored intent, and that is not a contradiction of ADR 0034.** ADR 0034
  forbids an *authored ideal architecture* standing as a reference the product is measured against.
  A vision section describes what is intended to be built *before it exists*; it is not a target the
  derived baseline is scored against, and once sections are derivable they are `observed` per
  [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) as usual.
- **Ratification is unchanged in both paths.** Only humans ratify (ADR 0035); agent-derived content is
  `observed`; a signature records `ratified_against_version`.

## Rejected alternatives

- **Keep the dossier as an onboarding fixture and introduce a separate general work object.** Rejected:
  two objects at the same grain, one of which is already built and already carries persona gates. The
  second would be the first with a different name.
- **Promote the dossier and force greenfield through it too**, treating an empty baseline as the thing
  amended. Rejected: a change set against nothing is a confusing way to express "here is what we intend
  to build," and it would have made the product's greenfield story a degenerate case of its brownfield
  story rather than a first-class one.
- **Make the vision section a target architecture the baseline is measured against.** Rejected — that is
  exactly the authored ideal [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
  rejected, and it would reintroduce the adoption blocker (a documentation project before anyone sees
  value).

## Consequences

- **[Open question #22](../vision/open-questions.md) is closed.**
- **Three units in the catalog are now dossier-scoped, not run-scoped** — the per-person decision queue
  (**S2**), persona slot assignment (**S3**), and the fleet view (**P3**). See
  [unit-catalog.md](../roadmap/unit-catalog.md). This was the concrete thing #22 was blocking.
- **One new unit exists that nothing covered before: the vision section for a greenfield product**
  (**D5**). It has no home in any existing spec.
- **`phase-d/06`'s dossier implementation becomes the generalisation target**, not a one-off. Any unit
  that needs a work object uses it rather than defining a parallel one; if it cannot be generalised
  without a seam change, that is an ADR (guardrail K1), not a second object.
- **[spec-ontology.md](../vision/spec-ontology.md) and [product-vision.md](../vision/product-vision.md)
  gain a named greenfield entry point.** Neither previously said how a product with no code starts.
- ADR 0022 is **not** superseded. Its narrowing of root decision R3 for the onboarding flow stands; only
  its scoping note ("this flow only") is widened by this decision. Note that R3 was separately superseded
  in general by [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md).

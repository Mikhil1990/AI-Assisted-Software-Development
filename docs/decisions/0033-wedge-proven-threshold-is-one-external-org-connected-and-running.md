# 0033. "The wedge has proven itself" means one org outside the author, connected and running

**Status:** Accepted
**Date:** 2026-08-27
**Closes:** [open question #8](../vision/open-questions.md), open since 2026-08-12 and reaffirmed as
deliberately undefined on 2026-08-22.

## Context

Every long-term item in [vision/objective.md](../vision/objective.md), the roadmap, and open questions
#11–#16 was gated on "once the wedge has real users." Nothing said what that meant. The absence was
deliberate, twice — but it was also the only brake on pulling vision-layer work forward.

The 2026-08-27 vision review found the brake had failed in the one case it existed for.
[phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) built the first
slice of the document layer — the Feature Dossier with blocking persona ratification
([ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)) — through a
spec-level decision, without #8 ever being consulted. An undefined gate does not slow anything down; it
just makes the moment of crossing invisible, and leaves nine documents claiming nothing had been built.

## Decision

**The wedge has proven itself when one organization other than the author is connected to the hosted
platform and running.**

- **"One org, not one user."** The unit is an organization, matching
  [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md), which makes the
  org connection the unit of the product. The threshold and the unit of sale are deliberately the same
  thing, so proving the product and selling it are not two separate milestones.
- **"Connected"** means the org exists in the hosted app with at least one repository connected through
  the normal onboarding path — not a manually seeded record, not the author's own org under a different
  name.
- **"Running"** means agent runs are actually reaching the hosted backend from that org, per
  [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md). A signed-up org that never runs
  anything has not proven the wedge; it has proven the sign-up form.
- **What it unlocks:** the document-layer work gated on it — open questions #11–#16, and the structural
  gaps named in [roadmap/implementation-plan.md](../archive/roadmap/implementation-plan.md)'s document-layer note
  (a stored baseline, the `Section` entity, correspondence edges, staleness propagation, a persisted
  realization edge). Reaching the threshold does not schedule them; it removes the stated reason not to.

## Rejected alternatives

- **A usage number (N real runs).** Rejected: the author can generate runs. A metric that the person
  being gated can move at will is not a gate.
- **An outcome measure (N changes shipped because an agent was right).** Rejected as the *threshold*
  though it is the better measure of value — attribution is subjective and currently unmeasurable, so it
  would reintroduce exactly the ambiguity this ADR exists to remove. It stays the right thing to look at
  once there is an org to look at it in.
- **Revenue / first paying customer.** Rejected: pricing is still open
  ([question #1](../vision/open-questions.md)), so this would gate engineering on an unmade commercial
  decision.
- **Delete the concept — decide case by case.** Considered and rejected by the user. Case-by-case is what
  produced the phase-d/06 crossing, which was defensible in itself but invisible in the docs for three
  days.

## Consequences

- [Open question #8](../vision/open-questions.md) is **closed**, and #11–#16 now have a named, checkable
  gate rather than an implicit one.
- **The threshold is not met today.** There is one external tester (GCP + Supabase, 2026-08-16 —
  [direction-wedge.md](../status/direction-wedge.md)), which predates the hosted org model and is not a
  connected-and-running org in the sense above. Whether that tester converts into the first qualifying
  org is the nearest path to the threshold, and worth treating as such.
- **This does not retroactively invalidate phase-d/06.** ADR 0022's slice stays built and scoped. What
  changes is that the *next* piece of document-layer work has a stated condition to meet or to
  explicitly override.
- **Overriding it is allowed and must be written down.** If a future session decides to build
  document-layer work before the threshold is met, that is a decision with its own ADR — not a silent
  judgment call. That requirement is the actual point of this ADR.

## Amendment (2026-08-27) — it is a marker, not a brake

Recorded the same day, after the user's clarification: **do not weight this threshold heavily.**

The definition above stands as the answer to open question #8 — "proven itself" has a meaning now, and
that is worth having. What it is *not* is a gate that holds work back. The intended way to make progress
is the opposite direction of travel: **sign an organization, then build what that organization actually
needs.** A real org's requirements are better evidence than any pre-declared number, and waiting for a
threshold before serving one would invert the point.

Concretely:

- **Scope follows a signed org.** If a connected org needs a capability, that is sufficient reason to
  build it — including capabilities this repo has parked as long-term. The threshold does not have to be
  "met" first, because signing the org *is* meeting it.
- **The "overriding it requires its own ADR" clause is relaxed** for work pulled forward to serve a real
  org's stated need. It still applies to work pulled forward on *speculation* — that was the failure this
  ADR was written about, and speculation is what it still guards against.
- **The document-layer questions (#11–#16, #21, #22) are no longer blocked *by this*.** They are
  sequenced by ordinary priority and by what a real customer surfaces, not held behind a counter.

The distinction being kept: a named threshold stops "have we proven it?" from being re-argued from
scratch every few weeks. It was never meant to become a reason to say no to a customer.

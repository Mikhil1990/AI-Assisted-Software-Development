# 0039. Blocking edges have no budget; staleness is surfaced, not enforced

**Status:** Accepted
**Date:** 2026-08-28

## Context

[Open question #16](../vision/open-questions.md) has been the highest-priority unresolved question in
the decision model since it was filed, and [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
escalated it further: keeping a stakeholder attached to a feature until its lifecycle closes multiplies
open items per person, and a queue that only fills is worse than no queue.

It has two halves:

1. **A deadlock rule** — does silence become consent after N days, does an edge expire, does a Tech Lead
   hold override authority? **Answered 2026-08-27** by
   [ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md), which
   rejected timeout-consent outright and answered coverage with the three-tier fallback instead.
2. **A budget** — how many blocking edges may one section carry? This half stayed open, and it blocked
   the *staleness propagation* work from being specified at all: if the platform were obliged to cap or
   resolve blocking edges, propagation would have to know what to do when the cap is hit.

[product-vision.md §7](../vision/product-vision.md) names review deadlock as the first way this product
fails: *"Twelve personas and a 'needs feedback from' relationship defaults to everyone signing
everything. This is precisely what killed heavyweight SDLC process."* The instinct that follows from
that risk is to build a governor — a cap, an expiry, an escalation ladder. That instinct is what this
ADR rejects.

## Decision

**There is no blocking-edge budget, and no mechanism that resolves a pending or stale decision on the
org's behalf. The platform surfaces state; the organization acts on it.**

- **A section may carry as many blocking edges as its structure implies.** The platform does not cap
  them, warn above a threshold, or refuse to add one. If a section genuinely requires five signatures,
  that is a fact about the organization, and hiding it behind a cap would make the graph lie.
- **A stale section is a legitimate steady state, not an error condition.** Staleness is information:
  *this was signed against a version that no longer holds.* It is rendered, it is routed to the owner's
  queue, and it stays there until a human acts. It does not expire, auto-resolve, escalate on a timer,
  or degrade into consent.
- **Not everything is our responsibility to resolve.** An org may rationally decide that a stale section
  is not worth re-ratifying right now. The product's claim — [product-vision.md §6.1](../vision/product-vision.md)
  — is that it can tell you *what a sign-off was signed against and whether that still holds*. It is not
  a claim to make anyone act on the answer.
- **Consequently, staleness propagation is unblocked and specifiable.** Propagation computes and renders
  reach. It has no enforcement branch to design, which is the reason it was blocked and is now not.

## Rejected alternatives

- **A hard cap on blocking edges per section** (e.g. at most three). Rejected: the number of people who
  must sign is a property of the organization, not a parameter the tool gets to set. A cap would either
  be routinely overridden — making it decorative — or would force the graph to under-represent reality,
  which is the one thing it cannot do and remain worth reading.
- **A soft cap — allow any number, warn above a threshold.** Rejected for the reason a warning nobody can
  act on becomes noise, the same argument [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s
  amendment used to require a *stated reason* on raised urgency.
- **Expiry: a blocking edge lapses after N days.** Rejected — this is timeout-consent wearing a different
  hat, and [ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)
  already rejected it: it converts inattention into approval.
- **Escalation ladders — unactioned decisions rise to a Tech Lead, then an admin.** Rejected as premature
  and as an accountability leak. ADR 0038's three tiers already answer *coverage* (nobody holds the slot)
  with a named, recorded, revocable human decision. *Inattention* by someone who does hold the slot is a
  management problem, and routing it to a different human silently moves accountability off the person
  the sign-off will name.

## Consequences

- **[Open question #16](../vision/open-questions.md) is closed** — its deadlock half by ADR 0038, its
  budget half here.
- **Staleness propagation becomes buildable work.** In the unit catalog
  ([unit-catalog.md](../roadmap/unit-catalog.md)) this is unit **D3**, previously parked as blocked.
  Its scope is compute-and-render only: no cap, no expiry, no auto-resolution.
- **The deadlock risk in [product-vision.md §7](../vision/product-vision.md) is accepted, not mitigated
  by mechanism.** It is mitigated by [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
  instead — an admin assigns slots per feature, so the number of blocking signatures is chosen by a
  named human per feature rather than defaulting to everyone. That is the control, and it is a human one.
- **Queue growth is a visible, expected condition.** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s
  amendment — age in days, colour-banded, urgency raised with a stated reason — is the entire response to
  a filling queue. No further mechanism is to be added without superseding this ADR.
- **Nothing may quietly clear a decision.** Any future feature that closes, hides, or downgrades a
  pending or stale decision without a named human act contradicts this ADR and requires one that
  supersedes it (guardrail K1).

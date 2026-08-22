# 0003. Route dashboard decisions to eight named personas, not one generic "human"

**Status:** Accepted
**Date:** 2026-08-22

## Context

Every existing HITL description in this repo (`components/agent-human-platform.md`,
`minimum-viable-cases.md`, the approval inbox itself) treats the human side as one undifferentiated
actor, split at most into "tenant operations" vs. "platform operations." As the product scope grew
from analysis-only to full plan→build→approve→merge execution, decisions now span very different
kinds of judgment — a Product Manager judging whether a spec matches intent is not the same skill as
a Developer judging whether a patch is safe to merge, or a Business Stakeholder judging priority. A
single approval inbox with no persona distinction would either overload one role with decisions
outside their judgment, or force every decision through a technical reviewer regardless of its actual
nature.

## Decision

Eight named personas are the addressable actors in the HITL model:
**Developer, Tech Lead, Platform Admin** (dev-side, mirrors the existing
tenant-ops/platform-ops split) and **Product Manager, Domain Expert, QA/Test Owner, Business
Stakeholder, UX Designer** (product-cycle). Each pipeline stage's approval routes to a specific
persona, documented in [../product/hitl-decision-model.md](../product/hitl-decision-model.md), rather
than a single generic approval queue.

## Consequences

- The dashboard needs per-persona views eventually (a Business Stakeholder should see a simplified
  scope-approval screen, not a diff viewer) — not built yet, tracked as a gap in
  [../product/personas.md](../product/personas.md).
- New approval types must state which persona they route to before being built — this is now a
  required field on any new `ApprovalItem.type`, not an implicit assumption.
- The existing tenant-ops/platform-ops split ([vision/components/agent-human-platform.md](../vision/components/agent-human-platform.md)
  vs [vision/components/platform-operations.md](../vision/components/platform-operations.md)) is preserved and
  refined, not replaced: Platform Admin maps onto platform-ops; the other seven personas all live in
  the tenant-facing inbox.
- This is a routing/addressing model, not an auth model — RBAC enforcement of "only a Tech Lead can
  approve this" is still unbuilt (see [02-constraints.md](../architecture/02-constraints.md)).

# 0017. The Platform Admin boundary is reserved in the schema, not built, in Phase D v1

**Status:** Accepted (decision recorded; nothing built)
**Date:** 2026-08-23

## Context

[vision/components/README.md](../vision/components/README.md) § Platform 3 forbids one auth/inbox
serving both tenant operations and platform (internal ops) operations. Phase D's accounts/orgs spec
([01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D7) has to
decide, before any table is written, whether that second boundary is built now alongside tenant
identity or deferred — because retrofitting a second boundary onto a `users`/`orgs` model that assumed
only one is expensive, while deferring it cleanly is not. This is root question R7 in
[phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md).

## Decision

**The Platform Admin boundary is not built in Phase D v1 — no platform-admin UI, no `/platform/*`
routes, no internal-ops auth flow. But the accounts/orgs schema and auth model must reserve room for
it**, so that adding it later is an additive change, not a retrofit. Concretely: platform-level access
(if and when built) must be modeled as a separate flag or table from org membership — never inferred
from being a member or admin of any particular org — so a future platform-admin boundary can be added
without altering how org membership works.

### Rejected alternatives

- **Build it now, alongside accounts/orgs.** Avoids the retrofit risk entirely, but Phase D v1's
  accounts/orgs spec is already the phase's single hard gate ([R1](0015-hosted-app-never-executes-read-only-per-run-cache.md),
  [R2](0016-local-first-path-stays-independent-of-hosted-accounts.md), R4–R6 all land there); adding a
  second, mostly-unused-at-launch auth boundary to the same spec enlarges the gate without a validated
  need for it yet.
- **Defer with no schema reservation.** Punts entirely and accepts the retrofit cost later. Rejected
  specifically because [vision/components/README.md](../vision/components/README.md) § Platform 3's
  warning is about the *shape* of the boundary, not just its existence — building `users`/`orgs` in a
  way that structurally assumes one boundary is the mistake to avoid now, even while deferring the
  feature itself.

## Consequences

- [01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)'s
  Implementation Plan must include the reservation (e.g. a `platform_role` concept separate from
  `org_members`) even though nothing reads it yet in v1.
- No `/platform/*` routes, no platform-admin screens, ship as part of Phase D v1.
- When a Platform Admin boundary is eventually built, it is a new spec that adds a second auth check,
  not a schema migration that reshapes `users`/`orgs`.
- Does not decide what platform operations actually are, who holds platform-admin access initially, or
  when this gets built — only that the schema doesn't foreclose it.

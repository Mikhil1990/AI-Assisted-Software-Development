# 0018. Phase D's four-location navigation model wins; dashboard-spec.md's routes and per-persona rendering are superseded

**Status:** Accepted — the four-location shell is **built** (spec phase-d/04, 2026-08-23). The 2026-08-27 amendment's self-service persona-claiming clause is superseded by [0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)/[0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md) — see the second amendment below. The location list is amended by [0129](0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md) — see the third amendment.
**Date:** 2026-08-23

## Context

Two documents specify the product's navigation with different grammars, and neither points at the
other. [product/dashboard-spec.md](../archive/product/dashboard-spec.md) defines routes like `/features/new`,
`/features/{id}/questions`, and `/platform/*`, plus a § Per-persona view specification that
operationalizes [ADR 0003](0003-persona-based-approval-routing.md)'s "route decisions to eight named
personas" — different personas see different screens. [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)
proposes four locations (Inbox / Activity / Agents / Settings) rendered the same way for everyone, and
has no slot for `/features/new` (upstream intake), `/features/{id}/questions` (a conversation thread —
neither a run nor an approval), or `/platform/*` (a separate auth boundary, see
[ADR 0017](0017-platform-admin-boundary-reserved-not-built.md)).

[ADR 0014](0014-product-surfaces-as-one-platform-three-surfaces.md) explicitly declined to resolve
this, naming it as [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)
Decisions 6 and 7. This is root question R8 in
[phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md), also
[vision/open-questions.md](../vision/open-questions.md) #19.

## Decision

**Phase D's four-location model (Inbox / Activity / Agents / Settings) is the product's navigation
grammar going forward.** [product/dashboard-spec.md](../archive/product/dashboard-spec.md) is superseded by
this ADR — both its route list and its § Per-persona view specification. Concretely:

- **Per-persona rendering is retired, not carried forward.** Every user in an org sees the same
  four-location shell rendering the same way. [ADR 0003](0003-persona-based-approval-routing.md)'s
  core decision — routing *approval* decisions to named personas (who is asked to approve what) — is
  **not** retired by this ADR and stays Accepted; what's retired is specifically the *rendering*
  consequence dashboard-spec.md built on top of it (different screens/visibility per persona). See the
  amendment note added directly to [ADR 0003](0003-persona-based-approval-routing.md). This tracks
  [R3](../constitution/specs/phase-d/decisions-required.md) (no roles in v1) — persona-differentiated
  rendering needs a role system to gate it, and none exists yet.
- **dashboard-spec.md's routes are folded into or marked superseded by the four locations.**
  `/features/new` and `/features/{id}/questions` become part of the Inbox/Activity flow (intake and
  in-progress conversation are not a fifth location, they are states within Activity); `/platform/*`
  stays out of scope entirely per [ADR 0017](0017-platform-admin-boundary-reserved-not-built.md)
  (Platform Admin boundary deferred).
- **[phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s four
  locations stand as proposed** (Decision 5 resolved: yes, the right ones).

### Rejected alternatives

- **Merge: four locations stay, personas still shape rendering within them.** Preserves
  [ADR 0003](0003-persona-based-approval-routing.md)'s rendering consequence in a scoped-down form.
  Considered and rejected for now because it requires a role system to be meaningful (a Business
  Stakeholder and a Developer can't render differently with no way to tell them apart), and
  [R3](../constitution/specs/phase-d/decisions-required.md) already decided no roles ship in v1. Worth
  revisiting once roles exist — this ADR retires per-persona rendering for now, not permanently.
- **Not deciding now, flagging as an open conflict.** Considered — this is a real design decision, not
  just a technical default — but leaving two live, contradictory navigation specs in the docs tree
  indefinitely was judged worse than deciding now and revisiting if wrong.

## Consequences

- [product/dashboard-spec.md](../archive/product/dashboard-spec.md) is marked superseded by this ADR; it stays
  in the tree as the prior information architecture (per this repo's append-only decision convention)
  but is no longer authoritative.
- An amendment note is added to [ADR 0003](0003-persona-based-approval-routing.md) clarifying that its
  approval-routing decision stands, but the "dashboard needs per-persona views" consequence it named is
  superseded by this ADR.
- [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md) Decisions
  5, 6, and 7 are resolved (see that spec's Verified Decisions).
- [phase-d/05](../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md) Decision 4 is
  resolved: Command Center replaces both `Dashboard` and `RunList` — they were part of the grammar this
  ADR retires.
- Revisiting per-persona rendering later (once [R3](../constitution/specs/phase-d/decisions-required.md)'s
  no-roles-in-v1 stance changes) is a new spec decision, not a reversal of this one — this ADR is about
  the shell's default state, not a permanent ban on persona-aware UI.
- [vision/open-questions.md](../vision/open-questions.md) #19 is resolved by this ADR.

## Amendment (2026-08-27) — same shell, but not every control is live for every user

This ADR's "every user in an org sees the same shell in v1" is a statement about **navigation and
information architecture**: the same four locations, in the same order, with the same content, for
everyone. It was never a claim that every *control* on a screen is actionable by everyone.

That distinction became load-bearing when
[ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) built persona-gated
ratification for the Feature Dossier flow: a user who has not claimed a dossier's Product Manager slot
sees the section-03 gate — same screen, same data, R3's "anyone in the org has full access to viewing"
intact — but cannot resolve it. That is the same asymmetry the pre-existing `code_correction_patch`
gate already had between seeing a run and approving its patch; ADR 0022 only made the accountable
party a *named persona* rather than an implicit one.

**So: this ADR governs rendering; ADR 0022 governs who may act.** Neither reverses the other, and
neither reopens R3 (no roles in v1) — persona↔human assignment in the dossier flow is self-service
precisely because there is no role system to assign through. What would reverse this ADR is a screen
whose *content or navigation* differs by persona; nothing has proposed one.

Recorded because the two ADRs were read as contradictory in the 2026-08-27 vision review, and the
reconciliation existed only as reasoning, not as text.

## Second amendment (2026-09-08) — the self-service claiming clause above is superseded

[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) made persona assignment an
admin act, and [ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
deleted the claim mechanism (route, request model, SPA buttons). The 2026-08-27 amendment's sentence —
"persona↔human assignment in the dossier flow is self-service precisely because there is no role system
to assign through" — states the reverse of settled truth and is retired. This ADR's own decision (one
shell for every user; no per-persona content or navigation) is untouched.

## Third amendment (2026-09-14) — the location list is six, not four

[ADR 0129](0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)
adds **Product** and records **Sessions** (added by unit P5 without an ADR). The list is now Inbox ·
Activity · Product · Agents · Sessions · Settings. This ADR's grammar is untouched: one shell for every
user, and intake / in-progress work stay states within Activity and the Inbox.

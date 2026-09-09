# 0037. Persona slots are admin-assigned; display is open to all; anyone may recommend, one person decides

**Status:** Accepted
**Date:** 2026-08-27
**Supersedes:** the self-service claim mechanism in
[ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md).
**Supersedes:** root decision **R3** ("no roles in v1") generally — ADR 0022 had narrowed it for one flow.
**Built by:** [0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(unit S3) — admin assignment replaces the self-service claim code; persona eligibility on profiles and
third-party delegation are deferred there with a record.

## Context

[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) established that only
human decisions ratify and that each stakeholder holds a queue. Its amendment then recorded *routing* —
deciding which persona slots a feature has and who fills them — as agent-shaped judgment with no home in
the agent catalog.

The user's answer is simpler and better: **routing is not a judgment the platform should be making.** The
admin knows who does what in their organisation. Asking an agent to infer it introduces a guess where an
authoritative answer already exists.

The mechanism ADR 0022 shipped — any org member self-service *claims* an open persona slot — was chosen
because R3 deferred roles and there was no assignment machinery to route through. That constraint is what
is being lifted.

## Decision

**Persona slots are assigned by an admin from the organisation's own people.**

- **User profiles expand** to carry what assignment needs — who a person is in this org, and which
  persona slots they can be assigned to.
- **When a feature is defined, the admin assigns people to its persona slots from a dropdown** of org
  members. Assignment is per feature, not a standing global role: the same person may be Product Manager
  on one feature and nothing on the next, which is how real teams work and what
  [spec-ontology.md](../vision/spec-ontology.md) means by *"assignment of a real human to a persona-edge
  is a separate, per-feature act."*
- **Display is open to everyone in the org.** Every member sees every decision on every feature. This is
  deliberate and preserves [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) — one
  shell, same content for everyone.
- **Anyone may recommend; only the assigned person decides.** An unassigned member can put a
  recommendation on any pending decision. A recommendation is input, never a signature — the same line
  [product-vision.md §6.3](../vision/product-vision.md) draws for agent evidence, now drawn for human
  advice too. Open visibility plus open recommendation is what makes the narrow decision right tolerable.
- **The admin may grant decision rights to someone else** — for a specific decision, when the assigned
  person is unavailable. This is an explicit act, not a silent takeover.
- **Whoever actually decided is recorded in the sign-off.** Assigned person, delegate, or admin: the
  sign-off carries the human who made the call, not the slot they filled. A record that shows only the
  role is useless the first time someone asks who decided this.

## Rejected alternatives

- **Keep self-service claiming** ([ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)).
  Rejected now that roles exist to assign through. It was a workaround for R3, and it has a real failure
  mode: whoever is fastest claims the slot, which is not the same as whoever is accountable.
- **An agent infers who should sign** (the previous amendment's routing agent). Rejected: the admin has
  the authoritative answer. Inferring it would be a guess dressed as a judgment, and wrong assignments are
  expensive — they route a decision to someone who then has to find the right person anyway.
- **Restrict display to assigned people only.** Rejected: it kills the recommendation path, hides
  cross-feature collisions from the people most likely to spot them, and would require the per-persona
  rendering ADR 0018 retired.

## Consequences

- **R3 is over, and RBAC is now required work.**
  [phase-b/10 — Governance, RBAC & Escalation](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)
  is currently "❌ Deferred — gated on a second real approver." Its gate has been passed by decision:
  an **admin** role and per-feature assignment are prerequisites for this ADR, not future niceties. Any
  phase re-cut must schedule it.
- **`assigned_to` is confirmed as the mechanism** ADR 0035 said it would be, and it is admin-set rather
  than self-claimed. `approval-model.md`'s long-standing gap list shrinks accordingly.
- **A new record type is needed: recommendations.** Distinct from approvals, attached to a pending
  decision, authored by anyone, never closing anything. This is the `payload`/`thread` gap
  [approval-model.md](../product/approval-model.md) already names.
- **The sign-off record needs both the slot and the human** — `persona` (built) plus the actual decider
  (`resolved_by`, built) plus, where relevant, who authorised a delegate.
- **The routing gap recorded in [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s
  amendment is closed** — routing is admin assignment, not agent judgment. What remains agent-shaped from
  that amendment is only **triage** (noticing a stalled queue and proposing what to do), and that stays
  an unfilled catalog gap, not scheduled.
- Does not decide what happens when an assigned person is simply absent —
  [ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) covers that.

## Amendment (2026-09-08) — ADR 0100 computes a proposed persona set; admin assignment of people stands

[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) (spec
phase-d/19, built) has Product Understanding propose an over-inclusive required-persona set per feature,
ratified by a human at the level-1 gate. This ADR's "routing is admin assignment, not agent judgment"
consequence is read through that: the platform still never *decides* who acts — the agent proposes a
candidate set, the human ratifies it, and the admin still assigns the *person*. Eligibility on user
profiles and third-party delegation remain deferred per ADR 0050.

# 0022. Feature Dossier ratification narrows R3, scoped to phase-d/06's guided first run

**Status:** Accepted **Changed 2026-10-18 (owner review):** The self-service claiming part is replaced by admin assignment ([ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md), [ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)).
**Date:** 2026-08-23

## Context

[phase-d/06 — Onboarding & First-Run](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)
Decision 5 ("what is the guided first run") was resolved, by the user, to something bigger than
running one agent: the guided first run opens a **Feature Dossier** — the change-set-against-a-baseline
object described in [vision/spec-ontology.md](../vision/spec-ontology.md) — and runs it through the
existing six-agent loop with **persona ratification as a blocking gate**, closing on a Business
Stakeholder go/no-go. That document is explicit that nothing in it is built or scheduled; this ADR is
what makes one narrow slice of it a near-term build decision.

Persona-gated ratification directly conflicts with root decision **R3** ("no roles in v1 — anyone in
the org has full access"), recorded as a Verified Decision in specs
[01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D6,
[02](../constitution/specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md) D2, and
[04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md) D2. R3 was never
recorded as its own ADR (it's implementation-shape per
[decisions-required.md](../constitution/specs/phase-d/decisions-required.md) § *Recording answers*),
so there is nothing to supersede directly — this ADR records the exception as new decision text instead.

The conflict is real but narrow: R3 governs *org access* (who can see/act on what inside an org).
Feature Dossier ratification is a *content-approval* gate on one specific flow, structurally the same
shape as the `code_correction_patch` / `code_correction_pr` gates the `approvals` table already
enforces today (see [approval-model.md](../product/approval-model.md)) — those already gate on a named
persona (Developer), just not yet labeled or role-checked as one.

## Decision

**Persona-labeled ratification gates are built for the Feature Dossier flow only, narrowing R3 for
that flow.** Concretely:

- The `approvals` table gains the `persona` and `decided_by` columns that
  [approval-model.md](../product/approval-model.md) § *What the schema does not have* already names
  as missing and needed for "routing to eight personas" — this ADR is what makes building them a
  near-term decision rather than a documented gap.
- Three previously-`⬜` gate types from [approval-model.md](../product/approval-model.md) §
  *Gate types* are built: `feature_scope` (Business Stakeholder, open), `feature_spec` (Product
  Manager), `test_coverage` (QA / Test Owner). The existing Tech Lead blast-radius escalation (row 7,
  `⚠️` — mechanism exists, not persona-labeled) gets its `persona` column populated as part of the same
  change, closing that row to `✅` for the dossier flow.
- **R3 still holds everywhere else.** Nothing about org membership, repo access, or any Phase D screen
  outside this one ratification flow becomes role-gated. A user who is not the named persona for a
  gate can still *see* the dossier (R3's "anyone in the org has full access" to viewing), but cannot
  resolve that specific gate — the same asymmetry the existing `code_correction_patch` gate already has
  between "can see the run" and "can approve the patch."
- Persona↔human assignment for this flow is **self-service, not admin-assigned**: any org member can
  claim an open persona slot on a dossier (there is no role/permission system to assign it through —
  that is exactly what R3 defers). This keeps the exception additive and revocable without building
  RBAC.

## Rejected alternatives

- **Supersede R3 outright, org-wide.** Rejected — R3 was answered deliberately (roles stall a v1 with
  no admin UI to manage them) and nothing about this flow's need for a Business Stakeholder / Product
  Manager / QA gate requires reopening org-wide access control.
- **Keep R3 intact; personas are labels only, informational.** Considered and rejected by the user
  after the tradeoff was named: it would satisfy "no roles" but not "confirmation by business that
  this is what was needed" — an unenforced label is not a confirmation.
- **Build full RBAC now to support this properly.** Rejected as disproportionate — the self-service
  claim model gets the one property this flow needs (a named, accountable approver per gate) without
  the admin/assignment machinery RBAC would require, which R3 already deferred for good reason.

## Consequences

- [phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) Decision 5 is
  resolved; recorded there as a Verified Decision, along with the exact section/persona scope (sections
  01, 03, 12, 11, 10 — the only ones the six built agents draft or evidence; see that spec's Verified
  Decisions for the full mapping).
- [approval-model.md](../product/approval-model.md) § *What the schema does not have* — `persona` and
  `decided_by` move from "missing" to "built by phase-d/06," scoped to the gate types this ADR names.
  `assigned_to`, `expires_at`, `payload`/`thread`, `supersedes` remain open gaps, not addressed here.
- [personas.md](../product/personas.md) summary table: Business Stakeholder, Product Manager, Domain
  Expert, and QA / Test Owner move from `⬜` to built-and-enforced *for the dossier flow specifically*
  — their status elsewhere in the product is unchanged by this ADR.
- Does not build the fuller [spec-ontology.md](../vision/spec-ontology.md) machinery: no `Section`
  entity table, no correspondence graph, no staleness propagation, no Architect / Security-Compliance
  / SRE-Ops / Customer-Success personas, no sections 02/04/06/08/09. Those remain vision-layer, not
  scheduled by this ADR or by phase-d/06.
- Any later spec that wants persona-gated ratification on a *different* flow needs its own decision —
  this ADR authorizes the phase-d/06 dossier flow specifically, not a general persona-gate mechanism.

## Amendment (2026-09-08) — self-service claiming is superseded; the gate core stands

[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) supersedes this ADR's
self-service claim mechanism, and [ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
deleted its code (`POST /api/dossiers/{id}/claim`, the claim request model, the SPA claim buttons) in
favor of admin-only assignment. The "self-service, not admin-assigned" consequence and the rejected-RBAC
alternative above are historical — org roles are now binary `admin｜member`
([ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)). This
ADR's surviving decision is the persona-labeled ratification gate built for the dossier flow.

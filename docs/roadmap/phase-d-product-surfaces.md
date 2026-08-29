> Part of [roadmap/implementation-plan.md](implementation-plan.md) — added 2026-08-23 per
> [ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md).

# Phase D: Product Surfaces — specs 01–08 built; P5 (`phase-d/09`) and D1 (`phase-d/10`) in Mode B

> **Status (reconciled 2026-08-29).** Phases were retired as a plan
> ([ADR 0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)) and
> Phase D's specs are now units in the [unit catalog](unit-catalog.md). **Specs 01–08 are built and
> verified** (01–04 on 2026-08-23; 06/07/08 on 2026-08-24; 05 verified 2026-08-26). **`phase-d/09`
> (unit P5):** `tasks/01`+`tasks/02` built 2026-08-24, but the session machinery had no opener —
> `tasks/03` (the trigger; [ADR 0049](../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md),
> a dossier-bound session + two-stage digest) is Mode B. **`phase-d/10` (unit D1):** decisions closed
> 2026-08-29 (ADRs 0047 + 0048), `tasks/01`+`tasks/03` built, `tasks/02` remains. **Authority is
> [specs/README.md](../constitution/specs/README.md).** Everything below is the historical record of
> why the phase existed.

**Goal:** Make the human-facing product one platform with three surfaces — a hosted web app you
sign into, a VS Code extension that renders the same entity model in the editor, and a
notification channel an approval can be actioned from — sharing one identity, one session, and
one context model.

**Sequenced before Phases 2, 3 and 4.** Each of those phases currently carries a UI requirement
of its own (spec approval screen, SRE inbox, audit digest). Building the shell, the identity
model, and the inbox once means those phases add a view, not a product.

**Scope is feature and workflow, not visual design.** These specs say what a user can do, what
they see when they arrive, what is attributable to whom, and where a decision can be made from.
They do not specify layout, component libraries, or styling.

---

## What forces this phase

| Symptom today | Where it's recorded |
|---|---|
| The dashboard binds to localhost with no auth — no non-local human can use any screen we spec | [phase-b/02](../constitution/specs/phase-b/02-read-api/spec-plan.md), [architecture/11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md) |
| The spec approval UI's own spec calls auth "the real blocker" and cannot proceed | [phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md) § Decision 1 |
| Hosted webhook runs can't reach a HITL gate, for the same reason | [ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) |
| The VS Code extension shares no session, identity, or state with the dashboard | [status/not-built.md](../status/not-built.md) § VS Code extension |
| RBAC/escalation is deferred pending "a second real approver" — who has no way to sign in | [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md) § Trigger condition |
| `tenant_id` is on every row and enforced by nothing; `approvals` has no `tenant_id` at all | [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md) item 7, [phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md) § Data Changes |

---

## What is buildable (2026-08-23)

The nine specs opened with **53** blocking decisions, collected and de-duplicated in
[constitution/specs/phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md).
Nine of those were *roots* asked by several specs at once (does the platform hold customer source?
does the local no-login path survive? are roles in v1?). **All nine roots are now answered**, and the
four that changed what the product *is* became [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md),
[ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md),
[ADR 0017](../decisions/0017-platform-admin-boundary-reserved-not-built.md) and
[ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md), closing
[vision open questions #17–#19](../vision/open-questions.md).

**Historical (2026-08-23):** the nine specs opened decision-complete one at a time between
2026-08-23 and 2026-08-24, and were then implemented. As of 2026-08-29 specs 01–08 are built and
verified; `phase-d/09` (unit P5) has `tasks/01`+`tasks/02` built but its `tasks/03` (the session-open
trigger, [ADR 0049](../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md))
is Mode B — see the per-spec Status lines and [specs/README.md](../constitution/specs/README.md).
`phase-d/10` (unit D1) was added later and also has work left (`tasks/02`).

---

## D1 — Identity: who signed in, which agent acted, on whose behalf

| # | Spec | Delivers |
|---|---|---|
| 01 | [Accounts, Organizations & Repo Connections](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) | Sign in on the web; an org with members; connect a repo to it; invite a teammate |
| 02 | [Agent Registry & Capability Card](../constitution/specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md) | The six agents are named, listed, and described in-product, each with what it may touch and what it must ask before doing |
| 03 | [Actor Chain & Attribution Trail](../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md) | Every step reads `human → agent → sub-agent → tool`; outward artifacts carry the originating human, not a service identity |

## D2 — The surface: arriving, seeing everything, getting to first value

| # | Spec | Delivers |
|---|---|---|
| 04 | [Workspace Shell & Navigation Model](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md) | One entity model and one navigation grammar both surfaces render; deep links; empty/loading/error/permission states |
| 05 | [Command Center — Multi-Run Fleet View](../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md) | Every run in flight in one view, live status, filter/group, command palette, and steering a run that is still going |
| 06 | [Onboarding & First-Run Experience](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) | Sign-up → connect repo → index → first run → first artifact, without a terminal |

## D3 — Reach: the editor, the notification, and what the session leaves behind

| # | Spec | Delivers |
|---|---|---|
| 07 | [VS Code Surface Parity](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) | The IDE shares the web session and entity model; inbox, run status, on-demand check, and web↔IDE deep-link handoff |
| 08 | [Notification & Async Approval Surface](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md) | Routing, per-user preferences, digest vs immediate, dedupe/threading, and approve/reject from the notification itself |
| 09 | [Session & Organizational Context Memory](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md) | A finished session leaves a durable digest the next human or agent picks up, built on the Phase C bridge |

---

## Explicitly out of scope for Phase D

- **Per-hunk inline diff review with line comments.** The pre-apply HITL gate is whole-patch
  approve/reject; splitting it is an approval-model change, not a surface change — see
  [ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) § Rejected
  alternatives and [product/approval-model.md](../product/approval-model.md).
- **Visual design, component library, branding.** Feature and workflow only.
- **The document layer** (personas negotiating a live arc42 doc set) — still not on the
  roadmap, per the note at the top of [implementation-plan.md](implementation-plan.md).
- **Pricing, billing, and plan tiers.** Multi-tenancy here is an isolation and identity
  boundary, not a commercial one.

## Dependencies this phase absorbs

Phase D is where [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)'s
item 1 (authentication) and item 7 (tenant isolation enforcement) actually land. Roles, team
routing, SLA tracking, and escalation stay in phase-b/10 behind its stated trigger — Phase D
makes that trigger reachable rather than pre-empting it.

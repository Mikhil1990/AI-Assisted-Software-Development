> Part of [roadmap/implementation-plan.md](implementation-plan.md) — added 2026-08-23 per
> [ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md).

# Phase D: Product Surfaces — ❌ not built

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

## Nothing here is buildable yet

All nine specs stop at **Decisions Required Before Implementation** — 53 questions, collected and
de-duplicated in
[constitution/specs/phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md).
Nine of them are roots asked by several specs at once (does the platform hold customer source? does
the local no-login path survive? are roles in v1?); the rest follow from those. The four that change
what the product *is*, rather than how a screen behaves, are also logged as
[vision open questions #17–#20](../vision/open-questions.md).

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

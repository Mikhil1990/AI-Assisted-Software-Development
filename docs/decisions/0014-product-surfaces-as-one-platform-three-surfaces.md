# 0014. Product surfaces are one platform with three surfaces, specified as Phase D

**Status:** Accepted (decision recorded; nothing built)
**Date:** 2026-08-23

## Context

The product's human-facing surfaces have accumulated one phase at a time, each phase
inventing its own. Phase B built a server-rendered dashboard ([phase-b/06](../constitution/specs/phase-b/06-web-ui-v1/spec-plan.md))
and then a React SPA over it ([phase-b/07](../constitution/specs/phase-b/07-spa-frontend/spec-plan.md)).
Phase 1 built a VS Code extension as a thin wrapper over `agent-cli`
([phase-1/04](../constitution/specs/phase-1/04-ide-on-demand-check/spec-plan.md)) that shares no
state, session, or identity with the dashboard. Phase 2 proposes a spec approval screen
([phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md)) whose own spec calls
auth "the real blocker." Phase 3 proposes an SRE inbox. Phase 4 proposes an audit digest view.

Four unbuilt phases each carry a UI requirement, and there is no doc that says what "the
product surface" is — so each will answer the question again, differently. The dashboard also
binds to localhost with no auth at all, which means every screen those phases propose is
specced for a user who cannot reach it.

Three published patterns were reviewed as input (feature-level workflow only, not
implementation): Uber's agent identity work (registry, actor chain, per-action attribution),
Vorn's agent command center (parallel runs, live status, session persistence, steer-a-running-
agent), and Spotify's Xirp (sessions that accumulate org context and hand it to the next
person or agent). Slack was reviewed for the notification/inbox grammar. Vercel and Stripe's
agent posts were reviewed and contributed nothing at this layer.

## Decision

**The surfaces are one product, specified once, as a phase of their own — Phase D, Product
Surfaces — sequenced ahead of Phases 2, 3 and 4.**

Four commitments follow from that:

1. **Hosted and multi-tenant, with a real login on the web.** The web app is a product you
   sign into, not a localhost dashboard. This makes authentication a Phase D deliverable
   rather than a blocker other phases inherit — it unblocks
   [ADR 0012](0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) and
   [phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md)'s Decision 1, and it
   fires the first half of [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)'s
   trigger condition ("a second real approver exists") by making a second approver reachable.

2. **Same platform, different surfaces.** Web and VS Code render one entity model
   (org → repo → run → approval → session) over one session and one identity. Neither is a
   reimplementation of the other: the IDE gets diff-native and in-editor affordances, the web
   gets fleet, history, and governance views. A notification channel (Slack/email/PR) is the
   third surface, not an afterthought — an approval must be actionable from wherever it
   reaches the human.

3. **Agents are named, registered, and attributable.** Every action carries an actor chain —
   human → agent → sub-agent → tool — and every artifact the platform writes outward (PR
   comment, patch, status check) is attributed to the originating human, never to a generic
   service identity.

4. **Sessions accumulate org context.** A finished session leaves a durable digest that the
   next person or agent picks up, built on the Phase C docs↔code bridge rather than a second
   knowledge store.

**Sequenced before Phases 2–4.** Phases 2, 3 and 4 then plug views into an existing surface
instead of each defining a shell, an auth story, and an inbox of its own.

### Rejected alternatives

- **Extend Phase B.** Phase B is a delivered v1/v1.5 whose specs are review baselines; adding
  nine forward specs to it would mix retrospective records with build instructions in one
  phase. Phase B's governance spec ([phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md))
  stays where it is and becomes a Phase D dependency, not a Phase D spec.
- **Distribute the UI features across Phases 1–4.** Matches use-case alignment but leaves the
  cross-cutting shell, identity model, and inbox with no owner — which is the failure being
  corrected.
- **Sequence Phase D after 2–4.** Ships SKU capability sooner at the cost of three more
  bespoke UIs to unify later.
- **Local-first now, hosted later.** Considered and rejected: every screen Phases 2–4 propose
  has a non-local approver (a PM approving a spec, an SRE receiving an incident digest, a
  compliance reviewer reading an audit). Specifying them local-first means specifying them for
  the wrong user.
- **Inline diff review with per-hunk line comments** (the Vorn/PR-style review pattern) was
  considered as a Phase D feature and deliberately left out of scope — the existing pre-apply
  HITL gate is whole-patch approve/reject, and splitting it into per-hunk decisions is an
  approval-model change belonging to [product/approval-model.md](../product/approval-model.md),
  not a surface change. Recorded here so the omission reads as a decision, not a gap.

## Consequences

- Nine spec plans are written under [constitution/specs/phase-d/](../constitution/specs/phase-d/),
  all ❌ Not built. Each carries a **Decisions Required Before Implementation** section; none
  should be picked up before those are answered.
- The roadmap gains [phase-d-product-surfaces.md](../archive/roadmap/phase-d-product-surfaces.md) and the
  index in [implementation-plan.md](../archive/roadmap/implementation-plan.md) is updated.
- The localhost/no-auth posture recorded in
  [architecture/11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md)
  and [phase-b/02](../constitution/specs/phase-b/02-read-api/spec-plan.md) becomes a Phase D
  work item rather than standing debt.
- `tenant_id` exists on rows today and is enforced by nothing
  ([phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md) item 7); Phase D
  is where enforcement lands, and `approvals` has no `tenant_id` column at all
  ([phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md) schema note).
- This ADR decides scope and sequence only. It does not decide the identity provider, the
  hosting model, the pricing/tenancy boundary, or whether the VS Code extension stays a thin
  `agent-cli` wrapper — those are the per-spec open decisions.
- **"Three surfaces" deliberately excludes the Claude Code plugin, and that is not yet settled.**
  The plugin is the *currently shipping* distribution
  ([ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md),
  [ADR 0011](0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)) and carries six skills
  that are, in practice, a human-facing surface. This ADR does not decide whether it becomes a
  fourth surface, stays a separate distribution channel, or is absorbed —
  [phase-d/07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) Decision 5
  raises it, and it should be answered before D3 is scheduled. Recorded so the count "three"
  reads as scoping, not as an oversight.
- **[product/dashboard-spec.md](../archive/product/dashboard-spec.md) is not superseded by this ADR.** It
  holds the prior information architecture, a ranked build order, and the per-persona "must show /
  must not show" rules that operationalize
  [ADR 0003](0003-persona-based-approval-routing.md). Phase D's four-location model is a
  *different* navigation grammar, and reconciling the two is
  [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)
  Decisions 6 and 7 — not something this ADR resolves.
- **Tenant identity vs. platform identity stay two boundaries.**
  [vision/components/README.md](../vision/components/README.md) § Platform 3 forbids one auth or
  one inbox serving both; Phase D specs the tenant half. Whether the Platform Admin boundary is
  built alongside it or deferred is
  [phase-d/01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
  Decision 7.
- The blocking decisions across all nine specs are collected in
  [constitution/specs/phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md),
  which also marks the handful that are the *same* question asked in several specs.
- Tracked as not-yet-built in [status/not-built.md](../status/not-built.md).

## Amendment (2026-08-23) — the nine root decisions are answered

The blocking-decisions register's nine root questions (R1–R9) are resolved. Four changed what the
product *is* and got their own ADRs, referenced from here rather than restated:

- **R1 — hosting model:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md). The
  hosted app never executes and never holds a durable clone; a read-only, per-run/evicted cache
  (customer-VPC by default, our pods opt-in; Azure/AWS/GCP only) stands in for one.
- **R2 — local path:** [ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md). The
  CLI/plugin stays fully independent of accounts/orgs; the hosted app is optional on top.
- **R7 — Platform Admin boundary:** [ADR 0017](0017-platform-admin-boundary-reserved-not-built.md).
  Deferred, but the schema reserves room for it.
- **R8 — navigation model:** [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md).
  The four-location model wins; [product/dashboard-spec.md](../archive/product/dashboard-spec.md) and
  [ADR 0003](0003-persona-based-approval-routing.md)'s rendering consequence are superseded.

The remaining five (R3 no roles in v1, R4 generic OIDC, R5 org **is** tenant_id, R6 introduce a
migration framework now, R9 runs flow through the job queue) are implementation-shape and are recorded
per-spec as Verified Decisions rather than as ADRs — see
[phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md) for the full
record and pointers.

## Amendment (2026-08-24) — the "fourth surface" question is closed; three stands

The open item this ADR's Consequences section raised — whether the Claude Code plugin
(`claude_plugin/skills/`, six skills) becomes a fourth surface, stays a separate distribution, or is
absorbed — is resolved: **it stays separate.** Recorded as
[phase-d/07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) Verified Decision D5
during that spec's Mode A session. The Claude Code plugin remains the distinct local-first
distribution [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md)/[ADR 0011](0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)
already commit to; folding its skills into the VS Code extension would have doubled spec 07's scope
(HTTP client, session storage, inbox, deep links) for a question nothing forced answering now. "Three
surfaces" (web, IDE, notification channel) reads as the final count for Phase D, not a placeholder.
This also closes [vision open-question #18](../vision/open-questions.md) for Phase D's purposes — the
plugin stays local-first and independent per [ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md);
whether it converges with the hosted product further out is unchanged vision-layer territory.

## Amendment (2026-09-08) — the phase framing is retired; the product claim stands

[ADR 0041](0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md) retired the phase model
as a plan: "specified as Phase D" and the sequencing against Phases 2–4 are historical — the surfaces
are units in [the flat catalog](../roadmap/unit-catalog.md). This ADR's product claim — one platform,
three surfaces, one identity, named-actor attribution — survives ("ADR 0014's product claim survives;
its phase framing does not", ADR 0041).

# 0021. Retire the server-rendered UI; the SPA becomes the only web surface

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) ended the account-free local path this ADR calls independent; local runs sign in through the hosted app.
**Date:** 2026-08-23

## Context

Two web UIs ship today against the same FastAPI backend: the server-rendered Jinja2 pages from
[phase-b/06](../constitution/specs/phase-b/06-web-ui-v1/spec-plan.md) (`GET /`, `GET /runs/{run_id}`,
`GET /approvals`, `POST /ui/approvals/{id}/approve|reject`) and the React/Vite SPA from
[phase-b/07](../constitution/specs/phase-b/07-spa-frontend/spec-plan.md), mounted at `/app`. The
server-rendered pages were built deliberately with no JS framework and no CDN asset, matching the
local-first/no-build-step philosophy in [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md).

[phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md) — the
workspace shell and four-location navigation model (Inbox / Activity / Agents / Settings,
[ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)) — is the contract every later
Phase D and Phase 2–4 screen renders against. Building that shell, its entity model, deep links, and
permission-denied states twice — once for the SPA, once for the Jinja2 pages — doubles the cost of
every screen from this spec forward, and the spec plan names this explicitly as Decision 1, flagging
that retiring is a deletion decision requiring an ADR.

Spec 01's implementation already gated the server-rendered pages behind the same `get_identity`
sign-in check the SPA and `/api/*` routes use, but explicitly left Decision 1 open — see
[phase-d-implementation-log.md](../status/phase-d-implementation-log.md) Step 8 (2026-08-23).

## Decision

**The server-rendered pages are retired. The SPA (`/app`) becomes the only web UI.** `GET /`,
`GET /runs/{run_id}`, `GET /approvals`, and `POST /ui/approvals/{id}/approve|reject` are removed, along
with `agent_monitoring/templates/`. The four-location shell, entity model, and deep-link scheme in
[phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md) are built
once, in the SPA.

This narrows [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md)'s local-first
guarantee: local-first distribution of the **agent platform** (the plugin, `agent-cli`, the six-agent
loop) is unaffected and remains fully independent of any hosted account
([ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md)) — a user can run the whole
loop with no dashboard at all. What's given up is the no-build-step, no-JS-framework *fallback UI* for
the cases where a dashboard is wanted; from this decision forward, "wants a dashboard" means "builds
the SPA."

### Rejected alternatives

- **Keep both in step.** Rejected: doubles the cost of the four-location shell and every screen queued
  behind it in Phase D and Phases 2–4, for a fallback surface with no evidence of active use beyond
  its original local-first rationale.
- **Keep as a frozen no-JS fallback**, not maintained going forward. Rejected: a UI that silently stops
  gaining permission-denied states, org scoping fixes, or the new nav is worse than no UI — it looks
  live and isn't. If a no-build-step fallback is wanted later, it should be re-scoped as a deliberate,
  minimal read-only view, not the full existing page set left to drift.

## Consequences

- [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md) Decision 1
  is resolved; recorded there as a Verified Decision.
- [phase-b/06](../constitution/specs/phase-b/06-web-ui-v1/spec-plan.md) stays in the tree as a review
  baseline (what shipped, historically) but its routes are slated for removal — the removal itself is
  implementation work for phase-d/04's task files, not this ADR.
- `docs/constitution/product/map/05-surface-map.md` § *Server-rendered UI and SPA* and
  `docs/status/backend-ui.md` need updating once the removal lands (tracked by phase-d/04's own
  doc-reconciliation step, not here).
- [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md) is not superseded — its local-first
  distribution claim about the agent platform still holds — but its dashboard fallback rationale is
  narrowed by this ADR, and a note is added there pointing here.

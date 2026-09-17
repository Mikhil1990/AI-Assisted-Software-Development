# Spec Plan: Workspace Shell & Navigation Model



**Status:** `built` · 2026-08-23 · the entity model and the four locations both surfaces render

---

## Start here

The Workspace Shell defines a single entity model (org → repo → run → step → approval → session) and a four‑location navigation (Inbox, Activity, Agents, Settings) shared by the web SPA and VS Code extension. It unifies previously ad‑hoc pages into one platform, providing stable deep links, permission‑denied handling, and an org‑switcher. The shell replaces the legacy server‑rendered UI, making the SPA the sole web surface. This enables consistent navigation and future screens to slot into the four locations without adding new top‑level locations.

---

## Review Notes

When picked up: the review question is whether later screens landed *inside* the four
locations. A fifth top-level location appearing without an ADR means the shell did not hold.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D2 | **Shared queue** — anyone in the org can action any inbox item, matching today. Per-person assignment needs roles, which [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 deferred | User | 2026-08-23 |
| D3 | **Reserved now.** `session` is a first‑class entity in this spec's model and deep‑link scheme (`/orgs/{org}/sessions/{id}`) even though [09](../09-session-and-org-context-memory/spec-plan.md) is not yet scheduled. No UI renders for it until 09 lands; the nav slot and entity type exist so 09 doesn't reshape navigation later | User | 2026-08-23 |
| D4 | **Org switcher in the shell.** Matches spec 01's existing multi‑org membership model — `GET /api/me` already returns a plural `orgs` list, and users join additional orgs via Settings invites (spec 01 D3, D9–D11). Every deep link stays org‑scoped (`/orgs/{org}/...`); the switcher changes which org's URLs the shell points at | User | 2026-08-23 |

## Success Criteria

- [x] Every entity has one canonical, shareable URL
- [x] A permission-denied page is distinguishable from an empty one and from an error
- [ ] The pending-work count is identical in the web nav and the IDE status bar — web half built
      and verified; IDE half is [spec 07](../07-vscode-surface-parity/spec-plan.md)'s job
      (`vscode_extension/` has no HTTP client yet)
- [x] A reader of this spec can say where a Phase 3 SRE inbox goes without asking — the extension
      rule plus its pointer from phase-2/04, phase-3/04, and phase-4/01

---

## Governing ADRs

- [0021-retire-server-rendered-ui-spa-only](../../../../decisions/0021-retire-server-rendered-ui-spa-only.md)
- [0014-product-surfaces-as-one-platform-three-surfaces](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)
- [0003-persona-based-approval-routing](../../../../decisions/0003-persona-based-approval-routing.md)
- [0018-phase-d-four-location-nav-supersedes-dashboard-spec](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
- [0017-platform-admin-boundary-reserved-not-built](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md)
- [0008-local-first-distribution-via-claude-code-plugin](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)
- [0004-docs-layered-by-volatility-and-audience](../../../../decisions/0004-docs-layered-by-volatility-and-audience.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.

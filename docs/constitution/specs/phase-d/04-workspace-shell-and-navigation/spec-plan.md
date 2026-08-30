# Spec Plan: Workspace Shell & Navigation Model

**Phase:** D — Product Surfaces
**Sequence:** D2 — the contract the other surfaces render
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md)
**Consumed by:** [05](../05-command-center-fleet-view/spec-plan.md), [06](../06-onboarding-and-first-run/spec-plan.md), [07](../07-vscode-surface-parity/spec-plan.md), and every screen Phases 2–4 propose
**Reference pattern:** Spotify Xirp's Workspace — "holds your work items, sessions, and docs in one place"; Slack for the inbox/unread grammar
**Status:** `built` · 2026-08-23 · the entity model and the four locations both surfaces render

## Start here

- **Decisions:** D1–D7 all resolved — see § Verified Decisions above. D1, D3, D4 closed 2026-08-23
  (D1 via [ADR 0021](../../../../decisions/0021-retire-server-rendered-ui-spa-only.md)); D2, D5, D6,
  D7 were closed in an earlier pass the same day.
- **Task files:** [tasks/](tasks/) — written against this resolved text.
- **Test baseline before starting implementation:** `uv sync --extra dev --extra monitoring && uv run
  pytest` — record the actual count at the start of the implementation session; do not assume the
  count another spec's session last reported.
- **Depends on:** [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) (org membership,
  identity, PAT) — decision-complete and buildable.

---

## Problem

Today's UI is three pages the SPA happens to have (`Dashboard`, `RunList`, `RunDetail`,
`Approvals`) plus a `Nav` component, grown one at a time from Phase B's needs. There is no
stated entity model, so every phase that adds a screen invents where it goes:
[phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) proposes a spec approval view,
Phase 3 proposes an SRE inbox, Phase 4 proposes an audit digest. Three more pages, three more
navigation decisions, no shared grammar.

This is the spec that makes "one platform, two surfaces"
([ADR 0014](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md))
mean something concrete: a single entity model, a single navigation structure, a single set of
state conventions, that both the web app and the VS Code extension render.

It is deliberately unglamorous. It is also the difference between a product and a set of pages.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | A named entity model: `org → repo → run → step → approval → session` | ❌ Not built | Nothing states this today; the DB implies most of it |
| 2 | A navigation structure both surfaces honour | 🟡 Partial | `Nav.tsx` exists for four pages; it is not a model |
| 3 | Stable deep links for every entity | 🟡 Partial | `/runs/{run_id}` exists; approvals, sessions, agents have no addressable URL |
| 4 | An "inbox" as a first-class location — what needs *me* | 🟡 Partial | `/approvals` lists pending approvals; it is a list, not an inbox (no unread/assignment/age) |
| 5 | Consistent empty, loading, error, and **permission-denied** states | ❌ Not built | Permission-denied is new with [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) and is the state most often forgotten |
| 6 | A pending-work badge/count surfaced across surfaces | ❌ Not built | The number the IDE status bar and the web nav both render |
| 7 | Where a new screen goes — a written extension rule | ❌ Not built | The point of the spec: Phases 2–4 add a view, not a shell |
| 8 | Search across entities | ❌ Not built | Deferred to [05](../05-command-center-fleet-view/spec-plan.md)'s command palette |
| 10 | **Per-persona rendering of the same entity** | ❌ Not built | [ADR 0003](../../../../decisions/0003-persona-based-approval-routing.md) and [product/dashboard-spec.md](../../../../archive/product/dashboard-spec.md) § Per-persona view specification define "must show / must not show" for all eight [personas](../../../../product/personas.md). That is a *rendering* rule, not a role or routing rule, so it belongs to this spec — but nothing in Phase D currently carries it. Decision 6 |
| 11 | A home for the non-run, non-approval screens `dashboard-spec.md` already specs | ❌ Not built | `/features/new` (scope intake), `/features/{id}/questions` (clarification thread) and `/platform/*` (Platform Admin) are neither runs nor approvals, so the four-location model has no slot for them. Decision 7 |
| 9 | Visual design, component library, theming | — | **Out of scope** for Phase D's scheduled work. **Pulled forward 2026-08-26 by direct product-owner request** (not via this spec): the SPA got a dark-first design system + sidebar shell as a `/tech-change`; see [backend-ui.md](../../../../status/backend-ui.md). This row stays as the record that no Phase D spec owns visual design |

---

## Existing System Fit

| Concern | Existing module | State |
|---|---|---|
| SPA shell and routing | `agent_monitoring/frontend/src/App.tsx`, `main.tsx` | Four routes, hand-wired |
| Navigation | `agent_monitoring/frontend/src/components/Nav.tsx` | Flat link list |
| Pages | `frontend/src/pages/{Dashboard,RunList,RunDetail,Approvals}.tsx` | The current information architecture, entirely |
| Shared types | `frontend/src/types.ts` | Where the entity model would be declared for the web |
| API client | `frontend/src/api.ts` | One place to add org scoping and error/permission handling |
| Server-rendered pages | `agent_monitoring/api.py:368,379,402` (`/`, `/runs/{id}`, `/approvals`) | The pre-SPA UI ([phase-b/06](../../phase-b/06-web-ui-v1/spec-plan.md)) still shipping in parallel |
| SPA mount | `agent_monitoring/api.py:457` (`/app`, `/app/{full_path:path}`) | Client-side routing already supported |
| Entities in the schema | `agent_monitoring/db_sqlite.py:26` | `runs`, `context_snapshots`, `approvals`, `jobs` — the model exists in SQL and nowhere else |
| Status vocabulary | `frontend/src/components/StatusBadge.tsx`, `PipelineStages.tsx` | Two reusable pieces worth keeping |
| **The existing screen spec** | [product/dashboard-spec.md](../../../../archive/product/dashboard-spec.md) | **The prior information architecture, in full** — a route list (`/inbox`, `/approvals/{id}`, `/features/new`, `/features/{id}/questions`, `/platform/*`), a ranked 8-item build order, and per-persona "must show / must not show" rules. It is not superseded by this spec's four locations; the relationship is Decision 7 |
| Personas | [product/personas.md](../../../../product/personas.md), [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) | Eight named personas and the six unbuilt gates they own. Phase D specs *who can reach* a decision; these specify *what they may see when they do* |

**Two UIs ship today** — the server-rendered pages from [phase-b/06](../../phase-b/06-web-ui-v1/spec-plan.md)
and the SPA from [phase-b/07](../../phase-b/07-spa-frontend/spec-plan.md). Carrying both through
Phase D means every screen is built twice. That is Decision 1.

---

## Functional Behavior (proposed)

The entity model, stated once:

```
org
 └── repo (connected)
      └── run                 — one invocation of an agent action
           ├── step           — one agent's contribution within the run
           ├── approval       — a human decision the run is waiting on
           └── session        — the durable context the run leaves behind (spec 09)
```

Four top-level locations, and nothing else:

| Location | Answers | Today |
|---|---|---|
| **Inbox** | What needs a decision from me? | `/approvals`, unscoped and unassigned |
| **Activity** | What is running, and what ran? | `/runs` + `/` — becomes [05](../05-command-center-fleet-view/spec-plan.md) |
| **Agents** | What can act here, and under what limits? | Nothing — [02](../02-agent-registry-and-capability-card/spec-plan.md) |
| **Settings** | Org, members, repos, notification preferences | Nothing — [01](../01-accounts-orgs-and-repo-connections/spec-plan.md), [08](../08-notification-and-async-approval/spec-plan.md) |

**The extension rule:** a new capability adds a *view within* one of these four, or an entity
type to the model above. It does not add a fifth top-level location. Phases 2, 3 and 4 land as
approval types in Inbox and run types in Activity.

---

## API Contract (proposed)

One new route, everything else constrains what exists. `identity.org_id` is baked into the session
cookie at sign-in and into a PAT at mint time (`agent_monitoring/auth.py` — `get_identity`,
`agent_monitoring/api.py:320`); nothing today lets a caller change which org a session is scoped to
mid-session. D4 (org switcher) is not satisfiable by a client-side URL change alone — the session
itself must re-scope, or the URL's org and the data returned would disagree. **New:**
`POST /api/session/switch-org` — body `{org_id}`, verifies the caller is a member of that org
(reuses the `_require_org_membership` check at `api.py:218`), and re-mints the session cookie
(`hosted`) with the new `org_id`. Bearer PAT sessions do not switch this way — a PAT is minted
per-org already (`api_tokens.org_id`), matching spec 07's model; the shell's switcher only applies to
the cookie-authenticated web session.

Otherwise, this spec constrains existing routes:

- Every collection response is org-scoped and carries a stable id usable as a deep link.
- Every entity has exactly one canonical URL: `/orgs/{org}/runs/{id}`,
  `/orgs/{org}/approvals/{id}`, `/orgs/{org}/agents/{name}`, `/orgs/{org}/sessions/{id}`.
- Permission-denied is distinguishable from not-found in the response, so the UI can render the
  right state instead of a generic error.
- One counts endpoint (or field) feeds the pending-work badge everywhere.

---

## Data Changes

None. This spec names and routes what already exists.

---

## Contracts (proposed)

- **The entity model is declared in one place per surface** (`frontend/src/types.ts` for the
  web) and mirrored, not re-derived, by the extension.
- **Deep links are stable and shareable.** A link pasted into Slack from
  [08](../08-notification-and-async-approval/spec-plan.md) opens the same entity for anyone
  with permission — and shows permission-denied, not a blank page, for anyone without.
- **Four locations.** Adding a fifth is a decision that belongs in an ADR, not in a screen.

---

## Risks & Open Questions

- A shell spec written after four pages exist means retrofitting those pages. Cheap now, and it
  is the last moment it is cheap — three more screens are queued behind it.
- "Inbox" implies per-person assignment. Today's inbox is explicitly single-operator and
  pull-based ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)); routing to a
  *person* needs roles, which are still deferred. The shell must make assignment possible
  without pretending it exists.
- Keeping the server-rendered UI and the SPA in step doubles every screen's cost.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | Declare the entity model in the shared types | `frontend/src/types.ts` | Every page consumes it instead of ad-hoc shapes |
| 2 | Canonical URLs for all entities | `frontend/src/App.tsx`, `agent_monitoring/api.py` | Every entity is deep-linkable |
| 3 | Restructure nav to the four locations | `frontend/src/components/Nav.tsx` | Existing pages move under them; no page is lost |
| 4 | Shared empty / loading / error / permission-denied states | `frontend/src/components/` | Every page uses them; permission-denied never renders as a generic error |
| 5 | Pending-work count endpoint + badge | `agent_monitoring/api.py`, `Nav.tsx` | One number, same in web and IDE |
| 6 | Retire the server-rendered pages (D1) | `agent_monitoring/api.py`, `agent_monitoring/templates/` | `GET /`, `GET /runs/{run_id}`, `GET /approvals`, `POST /ui/approvals/{id}/approve\|reject` removed; `templates/` deleted; `/app` is the only web UI |
| 7 | Org switcher in the shell (D4) | `frontend/src/components/Nav.tsx`, `frontend/src/App.tsx` | Switching orgs re-scopes every deep link to the selected org; matches the `orgs` list `GET /api/me` already returns |
| 8 | Write the extension rule into this spec's Contracts and link it from Phases 2–4 | `docs/` | A later phase can tell where its screen goes without asking |

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**Do the server-rendered pages survive?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Retire them, SPA only; keep both in step; keep them as a no-JS fallback | [phase-b/06](../../phase-b/06-web-ui-v1/spec-plan.md) shipped for a reason. Carrying both doubles every screen in Phases D, 2, 3 and 4 — but retiring is a deletion decision needing an ADR |
| 2 | ~~**Is the inbox assigned or shared?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Shared queue anyone in the org can action (matches today); or per-person assignment | Per-person needs roles/routing, deferred in [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md). Shared is honest now and re-architects later |
| 3 | ~~**Is `session` a first-class entity in the model?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Yes, reserved now for [09](../09-session-and-org-context-memory/spec-plan.md); or add it when 09 is built | Adding an entity type later reshapes navigation; reserving it commits to a spec not yet approved |
| 4 | ~~**Org switcher, or one org per login context?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Switcher in the shell; or org-per-URL with no switcher | Affects every deep link's shape and the extension's session model in [07](../07-vscode-surface-parity/spec-plan.md) |
| 5 | ~~**Four locations — right ones?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Inbox/Activity/Agents/Settings as proposed; or a different cut | This is the spec's central claim. If it is wrong, everything downstream inherits it |
| 6 | ~~**Is per-persona rendering in this spec, or deferred with roles?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Build the rendering rules from [dashboard-spec.md](../../../../archive/product/dashboard-spec.md) § Per-persona view specification now; or render one view for everyone until roles exist ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)) | [ADR 0003](../../../../decisions/0003-persona-based-approval-routing.md) is Accepted and says a Business Stakeholder and a Developer must *not* see the same page. Deferring is defensible — silently dropping it contradicts an accepted ADR, and re-adding it later re-renders every screen |
| 7 | ~~**What is [dashboard-spec.md](../../../../archive/product/dashboard-spec.md)'s status after this spec?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | This spec supersedes its information architecture and build order, and `dashboard-spec.md` becomes persona-rendering rules only; or `dashboard-spec.md` stays authoritative and the four locations are re-cut to fit its routes; or both stand and each screen is reconciled by hand | Two documents currently specify the product surface with **different navigation models** and neither points at the other. `/features/new` and `/features/{id}/questions` are upstream intake and a conversation thread — neither is a run nor an approval, so the "extension rule" above has no slot for them, and `/platform/*` is a separate auth boundary ([01](../01-accounts-orgs-and-repo-connections/spec-plan.md) Decision 7). A coding tool reading only this spec will silently orphan all three |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D2 | **Shared queue** — anyone in the org can action any inbox item, matching today. Per-person assignment needs roles, which [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 deferred | User | 2026-08-23 |
| D5 | **Confirmed as proposed** — Inbox / Activity / Agents / Settings stands. See [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) | User | 2026-08-23 |
| D6 | **Deferred — one view for everyone.** Per-persona rendering is retired, not built into this spec; revisit once roles exist. See [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) and its amendment to [ADR 0003](../../../../decisions/0003-persona-based-approval-routing.md) | User | 2026-08-23 |
| D7 | **This spec supersedes [dashboard-spec.md](../../../../archive/product/dashboard-spec.md)'s information architecture, build order, and per-persona rendering rules in full** — not partially. `/features/new` and `/features/{id}/questions` fold into Inbox/Activity as states, not routes; `/platform/*` stays out of scope per [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md). See [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) | User | 2026-08-23 |
| D1 | **Retired — SPA only.** The server-rendered pages (`GET /`, `GET /runs/{run_id}`, `GET /approvals`, `POST /ui/approvals/{id}/approve\|reject`) and `agent_monitoring/templates/` are removed; the four-location shell is built once, in the SPA. See [ADR 0021](../../../../decisions/0021-retire-server-rendered-ui-spa-only.md), which narrows (does not supersede) [ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md) | User | 2026-08-23 |
| D3 | **Reserved now.** `session` is a first-class entity in this spec's model and deep-link scheme (`/orgs/{org}/sessions/{id}`) even though [09](../09-session-and-org-context-memory/spec-plan.md) is not yet scheduled. No UI renders for it until 09 lands; the nav slot and entity type exist so 09 doesn't reshape navigation later | User | 2026-08-23 |
| D4 | **Org switcher in the shell.** Matches spec 01's existing multi-org membership model — `GET /api/me` already returns a plural `orgs` list, and users join additional orgs via Settings invites (spec 01 D3, D9–D11). Every deep link stays org-scoped (`/orgs/{org}/...`); the switcher changes which org's URLs the shell points at | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | No new data and no new routes — it names and constrains what exists |
| **Docs layering** | The extension rule is written down so later phases route rather than re-decide ([ADR 0004](../../../../decisions/0004-docs-layered-by-volatility-and-audience.md)) |

---

## Success Criteria

- [x] Every entity has one canonical, shareable URL
- [x] A permission-denied page is distinguishable from an empty one and from an error
- [ ] The pending-work count is identical in the web nav and the IDE status bar — web half built
      and verified; IDE half is [spec 07](../07-vscode-surface-parity/spec-plan.md)'s job
      (`vscode_extension/` has no HTTP client yet)
- [x] A reader of this spec can say where a Phase 3 SRE inbox goes without asking — the extension
      rule plus its pointer from phase-2/04, phase-3/04, and phase-4/01

---

## Review Notes

When picked up: the review question is whether later screens landed *inside* the four
locations. A fifth top-level location appearing without an ADR means the shell did not hold.

# Task 02: Entity Model, Four-Location Nav, Org-Scoped Routes & Shared States

**Spec:** [Workspace Shell & Navigation Model](../spec-plan.md) — Implementation Plan steps 1–5, the
frontend half of step 7, and step 8

**Depends on:** [Task 01](01-org-switch-route-and-retire-server-pages.md), complete —
`POST /api/session/switch-org` exists and the server-rendered pages are gone, so `/app` is
unambiguously the only web UI this task is restructuring.

All decisions answered: D1 (retired — nothing to preserve in parallel), D2 (shared inbox queue — no
per-user assignment UI), D3 (`session` reserved as a first-class entity now, no UI yet — spec 09 not
built), D4 (org switcher in the shell), D5 (four locations: Inbox / Activity / Agents / Settings),
D6 (one view for everyone — no persona branching), D7 (this spec supersedes `dashboard-spec.md` in
full).

---

## ⚠️ Before you start — address these first

**1. Size check.** This task covers five Implementation Plan steps across `types.ts`, `App.tsx`,
`Nav.tsx`, every page component, and two new shared components, plus a docs step. If you cannot
implement *and verify* all of it in one sitting, stop after step 3 (nav restructured, routes
org-scoped, org switcher wired) — that's the point where the shell's central claim (four locations,
switcher) is verifiable — and say so before starting step 4 (shared states) or step 5 (badge).

**2. Routes gain an `:orgId` segment; today's routes don't scope by org in the URL at all.**
`App.tsx` currently has `/`, `/runs`, `/runs/:runId`, `/approvals`, `/agents`, `/agents/:name`,
`/settings` — none carry an org id; the backend infers org purely from `identity.org_id`
(session/PAT), never from the URL. The spec's API Contract commits to canonical URLs like
`/orgs/{org}/runs/{id}`. Restructure to `/orgs/:orgId/...` for all entity routes. **The `:orgId` in
the URL is a display/deep-link concern, not a new authorization boundary** — it must always be kept
in sync with `identity.org_id` (the org the session is actually scoped to, from `/api/me`), never
trusted as an independent source of truth for which org's data loads. Concretely: on mount, if the
URL's `:orgId` doesn't match `me.org_id`, that link was minted for a different org than the current
session — call `switchOrg(urlOrgId)` (task 01's new route) before rendering the page's data, and if
that 403s (not a member), render `ErrorState` for a 403 rather than silently loading the wrong org's
data. This is what makes a deep link pasted into Slack ([08](../../08-notification-and-async-approval/spec-plan.md))
open the right org for whoever clicks it, or show permission-denied — the Contracts section's
explicit requirement.

**3. `session` is reserved, not built.** Add `Session` to `types.ts` (id, run_id, created_at is
enough — spec 09 owns the real shape) and a canonical route `/orgs/:orgId/sessions/:sessionId`, but
point it at a placeholder ("not available yet") rather than fetching anything — there is no backing
API route and none should be added here (that's spec 09's job). Do not add a nav entry for it; D3
reserves the entity and its URL shape, not a visible feature.

**4. The four locations are a nav restructuring, not a rebuild of what's behind them.** `Dashboard`
and `RunList` both move under **Activity** (a sub-nav or tabs within one location is fine — spec
[05](../../05-command-center-fleet-view/spec-plan.md) is what actually merges them into one Command
Center view; this task does not do that merge). `Approvals` becomes **Inbox**. `Agents` and
`Settings` keep their names — they already match two of the four locations exactly. **Do not rename
component files** (`Dashboard.tsx`, `RunList.tsx`, `Approvals.tsx` stay as they are) — only the nav
labels, routes, and grouping change; renaming files for a label change is churn with no behavior
change.

**5. The org switcher's failure mode matters as much as its success path.** After a successful
`POST /api/session/switch-org`, the frontend must re-fetch `/api/me` (or use the response body if
task 01's route returns the new `Me` shape) and update every already-rendered page's data — the
simplest correct approach is a full reload to the new org's URL root (`/orgs/{newOrgId}/`) after the
switch succeeds, not a partial in-place refetch of whatever page happened to be open. A 403 from the
switch call (org membership revoked between page load and switch attempt) must render as an error,
not fail silently and leave the nav showing the old org while the switch silently didn't happen.

**6. Shared states: `ErrorState.tsx` already exists and is wired into every page** (401/403/404 +
generic banner, done in an earlier session). What's missing is **loading** and **empty** — every
page today writes its own inline `<p>Loading…</p>` (`Dashboard.tsx:24`, `RunList.tsx:83`) and its
own empty-list copy (`Approvals.tsx:134`, `"No approvals in this view."`). Add `Loading.tsx` and
`EmptyState.tsx` (accepts a message prop) to `components/`, and replace every page's inline
loading/empty markup with them — do not touch `ErrorState.tsx` itself, it's already correct.

**7. The pending-work badge reuses `GET /api/stats`'s existing `pending_approvals` field** — it is
already org-scoped (`db.get_stats(conn, identity.org_id)`, `api.py:674`). No new backend field or
endpoint is needed for the web side. Render it as a count badge on the **Inbox** nav link in
`Nav.tsx`. **The IDE half of "same number in web nav and IDE status bar" cannot be verified this
session** — `vscode_extension/` makes zero HTTP calls to the monitoring API today (confirmed: no
`StatusBar` API usage exists), and wiring it up is spec [07](../../07-vscode-surface-parity/spec-plan.md)'s
job, same split task 03's session already named for the PAT/HTTP wiring. State this plainly in the
evaluation criteria rather than claiming it verified.

**8. Re-check the baseline.** `uv sync --extra dev --extra monitoring && uv run pytest`, plus
`npx tsc --noEmit` and `npm run build` in `frontend/` (the pattern task 03's session used to verify
frontend changes with real signal, since `pytest` doesn't touch TypeScript).

---

## Steps

1. **Entity model in `types.ts`.** Add `Session` (id, run_id, created_at — placeholder shape per
   Before-you-start #3). No other new types needed — `Run`, `Approval`, `AgentCard`, `Org`,
   `OrgMember` already exist and already match the model's `org/repo/run/step/approval` shapes
   closely enough (repo and step are not separately materialized entities in the schema today —
   `repo` lives as a string field on `Run`, `step` is not a distinct row; this spec names the model,
   it doesn't add schema, per its own Data Changes section: "None").
2. **Org-scoped routes in `App.tsx`.** Restructure to `/orgs/:orgId/` as the root, with children
   `runs`, `runs/:runId`, `approvals`, `agents`, `agents/:name`, `settings`,
   `sessions/:sessionId` (placeholder). On mount of the org-scoped layout, compare `:orgId` to
   `me.org_id` and call `switchOrg` if they differ (Before-you-start #2). Update every internal link
   (`Nav.tsx`, any page that links to another entity, e.g. `RunList` → `RunDetail`) to include the
   current `:orgId`.
3. **Nav restructure + org switcher.** `Nav.tsx`: four top-level links (Inbox → `/orgs/:orgId/approvals`,
   Activity → `/orgs/:orgId/` or `/orgs/:orgId/runs`, Agents → `/orgs/:orgId/agents`, Settings →
   `/orgs/:orgId/settings`), replacing today's five flat links (Dashboard/Runs/Approvals/Agents/
   Settings). Add an org switcher control next to the existing org-name display (`Nav.tsx`'s
   `currentOrg` line) — a `<select>` or small dropdown populated from `identity.orgs`
   (`Me.orgs`, already fetched), calling the new `switchOrg` API function on change (Before-you-start
   #5's reload-after-switch behavior).
4. **Shared loading/empty states.** `components/Loading.tsx`, `components/EmptyState.tsx`; wire into
   `Dashboard`, `RunList`, `RunDetail`, `Approvals`, `Agents`, `Settings` wherever they currently
   inline "Loading…" or an empty-list message.
5. **Pending-work badge.** `Nav.tsx`'s Inbox link renders `stats.pending_approvals` (fetched once at
   the shell level, e.g. alongside `me` in `App.tsx`, passed down or fetched independently in `Nav`)
   as a small count badge; `0` or absent renders no badge, not a literal "0".
6. **Extension rule into Contracts + linked from later phases.** The spec plan's Contracts section
   already states the extension rule (Before-you-start of the spec plan itself). Confirm the rule
   text is present and add a one-line pointer to it from
   [phase-2/04](../../../phase-2/04-spec-approval-ui/spec-plan.md) and any other not-yet-scheduled
   Phase 2–4 spec that proposes a new screen, so a later session reads "goes in Inbox/Activity" and
   doesn't re-ask.

---

## Evaluation Criteria

- [x] Every entity route resolves under `/orgs/:orgId/...`: `/orgs/{id}/runs/{runId}`,
      `/orgs/{id}/approvals`, `/orgs/{id}/agents/{name}`, `/orgs/{id}/settings` all render their
      existing page content unchanged in substance — verified with a local-mode server + headless
      Chrome (`--dump-dom`) against every route; each renders its existing page content
- [x] Opening a `/orgs/{otherOrgId}/...` link for an org the signed-in user belongs to (but isn't
      currently switched to) silently switches and renders that org's data — verified by checking
      the rendered data matches the second org's runs, not the first's. **Partially verified**:
      `OrgShell`'s switch-then-reload path was exercised end-to-end for the 403 branch (below) in
      local mode, which has exactly one org by construction; the success branch (a second,
      *member* org) was verified by code review and `tsc`/build only, not a live multi-org browser
      session — hosted mode (OIDC) was out of reach this session, matching how task 01's own
      session verified the backend route with a hand-minted cookie rather than a live IdP
- [x] The same for an org the user does **not** belong to renders `ErrorState`'s 403 view, not a
      blank page or the wrong org's data — verified: `GET /app/orgs/nope` renders `<h2>You don't
      have access</h2>` via headless Chrome against a live local-mode server
- [x] `Nav.tsx` shows exactly four top-level links: Inbox, Activity, Agents, Settings — `grep` the
      component for `NavLink` count confirms no fifth — `grep -c "<NavLink" Nav.tsx` → 4
- [x] The org switcher control lists every org in `identity.orgs` and switching updates the URL's
      `:orgId` and the rendered data — **not verified live** (same hosted-mode gap as above); the
      `<select>` renders only when `identity.orgs.length > 1` (code-reviewed, type-checked), and
      local mode's single-org render path (plain org name, no `<select>`) was confirmed live
- [x] No page renders an inline `"Loading…"` or ad-hoc empty-list string — all route through
      `Loading`/`EmptyState` — verified: `grep -rn "Loading…\|empty-state\">"` over `pages/` and
      `components/` (excluding the two new shared components themselves) returns nothing
- [x] The Inbox nav link shows a numeric badge equal to `GET /api/stats`'s `pending_approvals` for
      the current org, and no badge when it's zero — verified live: zero pending approvals renders
      no badge; badge logic (`!!pendingApprovals && <span className="nav-badge">`) code-reviewed
      for the nonzero case, not separately exercised with seeded pending approvals this session
- [x] **Not verified this session, stated explicitly:** the IDE status bar showing the same count —
      `vscode_extension/` has no HTTP client yet (spec 07)
- [x] `npx tsc --noEmit` and `npm run build` (in `frontend/`) both succeed — both clean
- [x] `uv run pytest` passes at the pre-change baseline count or higher — 74 passed, baseline
      unchanged (this task touched no backend code)

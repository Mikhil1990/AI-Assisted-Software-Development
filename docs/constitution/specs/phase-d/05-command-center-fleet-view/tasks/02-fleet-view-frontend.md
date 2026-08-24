# Task 02: Fleet View Frontend — Live Feed, Row Controls, Persisted State, Command Palette

**Spec:** [Command Center — Multi-Run Fleet View](../spec-plan.md) — Implementation Plan steps 4–8
**Depends on:** `tasks/01` (implemented and verified 2026-08-24 — `GET /api/activity` exists,
org-scoped, unified `unified_status` vocabulary, SQL-side filters on `repo`/`agent`/`actor`/`status`).
D2 (SSE), D4 (replaces `Dashboard`+`RunList`), D5 (anyone in the org can cancel) are all closed —
see the spec plan's Verified Decisions.

## ⚠️ Before you start — address these first

**1. Split this into two sessions. Do not do all five steps in one pass.**

| Session | Steps | Stop when |
|---|---|---|
| **2a — Live transport + the fleet view page** | 4–5 | `/api/activity` streams live via SSE (with a polling fallback), and a new `Activity` page renders in-flight + history in one place, reachable at the org root route where `Dashboard` used to sit. `Dashboard.tsx` and `RunList.tsx` are removed, not left dead. `npx tsc --noEmit` and `npm run build` pass. Commit here. |
| **2b — Row controls, persisted view state, command palette** | 6–8 | Pause/resume/cancel work from the new page with a confirm on cancel; reload restores filters/grouping/scroll; ⌘K opens a palette that jumps to any run/repo/agent/approval or starts a run. |

Step 5 is a full page rewrite touching routing (`App.tsx`), nav (`Nav.tsx`), and two files' worth
of existing behavior (`Dashboard.tsx`'s stat tiles, `RunList.tsx`'s table+filters) folded into one
screen — verify that lands cleanly before layering controls, persistence, and a new component on
top of it in the same sitting.

**2. Record the baseline before touching anything.** `uv run pytest` (backend) and, if this
frontend has its own check script, `npx tsc --noEmit && npm run build` inside
`agent_monitoring/frontend/`. Note the results. Any failure after your first edit is yours.

**3. This is frontend scope. Backend changes are limited to exactly one new thing: the SSE route
in step 4.** Do not touch `db_sqlite.py`/`db_postgres.py`/other `api.py` routes beyond what step 4
needs — `tasks/01` already built and verified the data layer this consumes.

**4. `GET /api/activity`'s shape (from `tasks/01`) is the contract**: `id`, `unified_status`,
`repo`, `action`, `actor`, `started_at`/`submitted_at`, `run_id` (nullable), plus `limit`/`offset`
paging and `repo`/`agent`/`actor`/`status` query filters. Read `agent_monitoring/api.py`'s
`GET /api/activity` handler and `agent_monitoring/frontend/src/types.ts` before writing a new type
for it — check whether a `types.ts` entry already exists from `tasks/01` (it may not; `tasks/01`
was backend-only per its own Before-you-start #1, and may have skipped the frontend type).

**5. SSE must go through the same org-scoped identity check as every other route
(`Depends(get_identity)`), and it authenticates the same way `/api/activity` already does — via the
`agent_platform_session` cookie, sent automatically by `EventSource` on same-origin requests
(`credentials: "include"` is the browser default for `EventSource` same-origin; no code needed for
that part). Do not invent a second auth path (e.g. a token in the query string) for the stream.**

**6. Every write stays a POST through the existing endpoints** (`POST /api/jobs/{id}/pause|resume|cancel`,
already implemented at `api.py:1344,1354,1364`, both requiring `Depends(require_csrf_header)` — the
existing `request()` helper in `api.ts` already attaches the CSRF header/field on state-changing
calls, so route new calls through it, not a bare `fetch`). The SSE connection is read-only; it never
carries a write.

**7. `RepoLock` is not negotiable** (spec Contracts section). Nothing added here may reach into a
running job/process outside `orchestrator.py`'s existing lifecycle. If cancel/pause/resume ever
feel insufficient for something this task wants to do, that is a sign the task is out of scope, not
a sign to add a new control path — flag it instead of building around it.

**8. Do not add tests unless asked.** Run the existing checks (backend `pytest`; frontend
`tsc`/`build`, and any existing frontend test command if the project already has one — do not add a
new one).

---

## Steps (Session 2a)

**4. Live transport (SSE).**
   - New route, e.g. `GET /api/activity/stream`, in `agent_monitoring/api.py`, using FastAPI's
     `StreamingResponse` with `media_type="text/event-stream"`, org-scoped via
     `Depends(get_identity)` exactly like `GET /api/activity`.
   - Server pushes an event whenever the underlying `jobs`/`runs`/`approvals` rows this identity's
     org can see change status — the simplest correct implementation is a poll-and-diff loop inside
     the generator (query `list_activity` on an interval, e.g. every 2–3s, emit only rows whose
     `unified_status` or timestamp changed since the last tick) rather than a new pub/sub mechanism;
     this codebase has no message bus, and inventing one is out of scope for "the smallest real
     answer" D2 already chose. Close the generator cleanly on client disconnect
     (`await request.is_disconnected()`).
   - `frontend/src/api.ts`: a `subscribeToActivity(onEvent, onError)` helper wrapping
     `new EventSource("/api/activity/stream")` (relative path, same pattern as `BASE = "/api""`
     elsewhere in this file). Return an unsubscribe/close function.
   - Frontend fallback: if the `EventSource` errors (e.g. proxy strips SSE, connection drops), fall
     back to polling `GET /api/activity` on an interval — the spec's Contracts section requires this
     explicitly ("a dropped connection degrades to polling; the state is always re-derivable from
     the API"). Don't silently stop updating.

**5. Fleet view page replacing `Dashboard` + `RunList` (D4).**
   - New page, e.g. `frontend/src/pages/Activity.tsx`, mounted at the org index route in `App.tsx`
     (`<Route index element={<Activity />} />`, replacing `<Dashboard />`) — this is the org root,
     matching [04](../../04-workspace-shell-and-navigation/spec-plan.md)'s four-location nav where
     "Activity" is already a nav item (`Nav.tsx` already links `/orgs/${identity.org_id}/` to
     "Activity" — the label exists, the page behind it doesn't yet).
   - Remove `Dashboard.tsx`, `RunList.tsx`, and their routes/imports from `App.tsx` entirely — per
     Before-you-start #1, "removed, not left dead." Keep the `/runs/:runId` detail route
     (`RunDetail.tsx`) — this task only replaces the *list* views, not the detail page.
   - Layout per the spec's Functional Behavior section: an in-flight section (queued / running /
     waiting_on_human, live via step 4) above a history section (everything else), both reading from
     the same `/api/activity` data merged with the live stream — reuse `PipelineStages.tsx` in
     compact form per row for stage progress (Planned Scope item 3), and `StatusBadge.tsx` for the
     unified status.
   - Group and filter controls: by repo, by agent, by actor, by status — same filters
     `GET /api/activity` already supports server-side (`tasks/01` step 3) — no client-side filtering
     of an unfiltered fetch (the spec's named invariant applies here too, on the *initial* fetch;
     live-updated rows arriving via SSE naturally match whatever filter is active since the stream
     carries the same rows the filtered query would).
   - `npx tsc --noEmit` and `npm run build` pass with zero references to the removed files.

## Steps (Session 2b)

**6. Row controls wired to the existing job endpoints.**
   - Pause / resume / cancel buttons per in-flight row, calling the existing
     `POST /api/jobs/{id}/pause|resume|cancel` routes (add thin wrappers to `api.ts` alongside the
     existing `approveApproval`/`rejectApproval` pattern if none exist yet — check first).
   - Cancel requires a confirm (native `confirm()` or a small inline confirm state — match this
     codebase's existing convention; check whether `Approvals.tsx`'s reject flow already has a
     confirm pattern to reuse before inventing a new one) — the spec's Risks section calls this out
     explicitly: cancel kills a real subprocess.
   - Attribution: the action is attributed to the calling identity server-side already (every
     mutating route reads `identity` from `require_csrf_header`) — no extra frontend work needed
     beyond calling the right endpoint; don't invent a client-side attribution field.
   - "Anyone in the org can cancel" (D5) — no role check needed client-side; the button is always
     visible/enabled for org members, matching what the backend already allows.

**7. View state persisted per user.**
   - Filters, grouping, and scroll position survive a reload. Use `URLSearchParams` (via
     `useSearchParams`, the pattern `RunList.tsx` already used for its `?action=` deep link) for
     filters/grouping so they're shareable and back-button-safe, plus `sessionStorage` (not
     `localStorage` — per-tab, cleared naturally, no cross-device sync concern) for scroll position
     specifically, since that isn't meaningfully a URL concern.
   - "Restores where you left it" (Planned Scope item 6) means on a plain reload of the same URL,
     not necessarily across devices/sessions — don't build server-side persisted view state; the
     spec's Data Changes section says none is needed for this spec.

**8. Command palette.**
   - New component, e.g. `frontend/src/components/CommandPalette.tsx`, opened via ⌘K/Ctrl+K (a
     `keydown` listener at the app-shell level in `App.tsx` or a dedicated hook), absorbing the
     search deferred from [04](../../04-workspace-shell-and-navigation/spec-plan.md) scope item 8.
   - Jump targets: a run (`/orgs/:orgId/runs/:runId`), a repo (filter the Activity view to that
     repo — reuse step 7's URL-param filter state rather than a second filtering mechanism), an
     agent (`/orgs/:orgId/agents/:name`, already exists), an approval
     (`/orgs/:orgId/approvals`, filtered/deep-linked the way `PipelineStages.tsx` already does via
     `#run-${runId}`).
   - "Start a run": whatever the smallest existing entry point is — check whether any route already
     enqueues a job on demand (`fetchAgents`/`AgentDetail.tsx` may already have a "run" action to
     reuse) before adding a new form; if none exists, a minimal inline form (repo + agent picker)
     posting to `POST /api/jobs` is in scope, but don't build more UI than the palette needs.
   - Data source for palette entries: the already-loaded Activity feed for runs, plus a light fetch
     of `/agents`/`/orgs/:orgId/repos` for the repo/agent lists — no new backend endpoint needed for
     this.

---

## Evaluation Criteria

**Session 2a**
- [ ] `GET /api/activity/stream` is a `StreamingResponse` (`text/event-stream`), org-scoped via
      `Depends(get_identity)`, and closes cleanly on client disconnect
- [ ] Opening the Activity page and changing a job's status elsewhere (e.g. via a direct
      `db.update_job_status` call or a second browser tab pausing a job) reflects in the open page
      without a manual reload
- [ ] Killing the SSE connection (e.g. blocking the stream route) still shows status updates, via
      the polling fallback, within one polling interval
- [ ] `Dashboard.tsx` and `RunList.tsx` no longer exist in `frontend/src/pages/`, and `App.tsx`
      has no route or import referencing them
- [ ] The org index route (`/orgs/:orgId/`) renders the new Activity page showing both in-flight
      and historical rows in one view
- [ ] `npx tsc --noEmit` and `npm run build` both pass clean

**Session 2b**
- [ ] Clicking pause/resume on an in-flight row calls the existing job endpoint and the row's
      status updates (via the live stream or a refetch)
- [ ] Clicking cancel requires an explicit confirmation step before the `POST` fires
- [ ] Setting filters/grouping, then reloading the page (full browser reload, same URL), restores
      the same filters/grouping; scrolling down, then reloading, restores approximately the same
      scroll position
- [ ] ⌘K (or Ctrl+K) opens the command palette from anywhere inside the org shell; selecting a run,
      repo, agent, or approval entry navigates/filters to it correctly
- [ ] `uv run pytest` (backend) passes at the same or higher count than the recorded baseline;
      `npx tsc --noEmit` and `npm run build` pass clean

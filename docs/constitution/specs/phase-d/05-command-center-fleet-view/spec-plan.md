# Spec Plan: Command Center — Multi-Run Fleet View

**Phase:** D — Product Surfaces
**Sequence:** D2
**Depends on:** [03-actor-chain-and-attribution](../03-actor-chain-and-attribution/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md)
**Reference pattern:** Vorn — an agent command center: parallel runs with real-time status, session persistence across restarts, a command palette, and structured feedback sent into a running agent
**Status:** ✅ Built and fully verified 2026-08-26 — decisions closed 2026-08-24; `tasks/01`
(backend: unified feed) and `tasks/02` (sessions 2a and 2b: SSE transport + fleet view page
replacing `Dashboard`+`RunList`, row controls, persisted view state, command palette) all
implemented 2026-08-24; build/typecheck/pytest verified at the time. The four live-browser
Evaluation Criteria that two prior sessions had to defer (no browser-automation tool available)
were verified 2026-08-26 by bootstrapping Playwright (Python package, pointed at the host's
existing `google-chrome-stable`, isolated in a scratch venv — not added to project deps) against a
real `agent-cli serve` process on a fresh SQLite DB: SSE-driven row updates with no manual reload
(and the documented polling fallback when `EventSource` is forced closed client-side), pause/
resume working from row controls, cancel gated behind an actual `window.confirm()` (dismiss leaves
the job un-cancelled, accept moves it to History), filter/grouping state and scroll position both
surviving a real page reload via the same URL, and ⌘K opening the command palette with working
run/agent search and navigation. See
[phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s dated entry
for the full method and per-criterion evidence. Spec complete, no open work.

---

## Problem

The product already runs many agents concurrently — `agent_core/orchestrator.py`'s
`JobWorkerPool` has global and per-tenant concurrency limits, per-job timeouts, and
pause/resume/cancel — and the UI shows a **list of finished runs**. `RunList.tsx` renders
history; `Dashboard.tsx` renders aggregate stats from `get_stats`. There is no view of *what is
happening right now*.

Concretely missing:

- Jobs and runs are two separate screens' worth of data with no unified "in flight" view, even
  though `POST /api/jobs` and `GET /api/jobs` already expose queue state.
- The pause/resume/cancel controls that exist in the API (`api.py:293,303,313`) have no home in
  the SPA.
- Nothing is live. The UI polls or reloads; a run's stages advance without the operator seeing it.
- There is no way to say something to a run that is already going. Today the only feedback
  channel is the terminal approval gate at the end.

For a single developer this is an annoyance. For an org running the loop across several repos —
which [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) makes possible — it is the
difference between operating the system and hoping.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | One view of everything in flight — queued, running, waiting on a human | 🟡 Partial | The data exists across `/api/jobs` and `/api/runs`; the view does not |
| 2 | Live status, without a manual refresh | ❌ Not built | Today's UI is request/response |
| 3 | Per-run stage progress in the fleet view | 🟡 Partial | `PipelineStages.tsx` does this on run *detail* only |
| 4 | Group and filter — by repo, agent, actor, status | 🟡 Partial | `list_runs` filters by tenant and limit only |
| 5 | Pause / resume / cancel from the UI | 🟡 Partial | API exists (`api.py:293,303,313`); no UI control |
| 6 | Session persistence — the view restores where you left it | ❌ Not built | Vorn's "restores previous agent states on restart" |
| 7 | Command palette — jump to any run, repo, agent, approval; start a run | ❌ Not built | Absorbs the search deferred from [04](../04-workspace-shell-and-navigation/spec-plan.md) scope item 8 |
| 8 | Send structured feedback into a **running** agent | — | **Out of scope for v1** — deferred per D3. Approve/reject at the terminal gate stays the only feedback channel |
| 9 | Side-by-side output panes for parallel runs | — | **Out of scope.** Vorn is a desktop IDE with terminal grids; this is a web app over a job queue |
| 10 | Cost/token telemetry per run | — | Out of scope — [phase-b/11](../../phase-b/11-cost-and-prompt-telemetry/spec-plan.md) owns it |

---

## Existing System Fit

The orchestration this view controls is **fully built**. This spec is mostly a surface over it —
a second control path would be the regression.

| Concern | Existing module | What you call |
|---|---|---|
| Job queue with limits, timeout, lifecycle | `agent_core/orchestrator.py` | `JobWorkerPool`, `RepoLock`, `retry_with_backoff()` |
| Enqueue | `agent_monitoring/api.py:258` | `POST /api/jobs` |
| List / get jobs | `agent_monitoring/api.py:274,282` | `GET /api/jobs`, `GET /api/jobs/{id}` |
| Pause / resume / cancel | `agent_monitoring/api.py:293,303,313` | Already implemented, including killing a real running subprocess |
| Queue claiming with concurrency caps | `agent_monitoring/db_sqlite.py:358` | `claim_next_job(max_workers, max_per_tenant)` |
| Job state | `agent_monitoring/db_sqlite.py:26` | `jobs(job_id, tenant_id, action, args_json, status, priority, timeout_seconds, run_id, pid, error, submitted_at, started_at, completed_at)` |
| Run list | `agent_monitoring/history.py:140` | `list_runs(tenant_id, limit)` |
| Aggregate stats | `agent_monitoring/db_sqlite.py:253` | `get_stats(conn)` |
| Current screens | `frontend/src/pages/{Dashboard,RunList}.tsx` | What this view replaces or absorbs |
| Stage component | `frontend/src/components/PipelineStages.tsx` | Reuse in compact form per row |

**The one honest gap in the queue:** nothing automatically *submits* to it — Model B webhooks
still run synchronously per request
([status/not-built.md](../../../../status/not-built.md) § Orchestrator). A fleet view over a
queue nobody enqueues into shows an empty screen. Whether this spec also makes runs flow
through the queue is Decision 1, and it is the difference between a useful screen and a
decoration.

---

## Functional Behavior (proposed)

```
Open Activity
  → in-flight section: queued / running / waiting-on-human, live
      each row: repo · agent · actor (spec 03) · stage progress · elapsed
  → group by repo, or by agent, or by actor
  → row actions: pause · resume · cancel · open detail
  → history below, filtered by the same controls
  → ⌘K palette: jump to a run/repo/agent/approval, or start a run
  → reload the page: filters, grouping and scroll position come back
```

---

## API Contract (proposed)

| Method | Path | Change |
|---|---|---|
| `GET` | `/api/activity` | **New** — one merged, org-scoped feed of jobs + runs with a unified status vocabulary |
| `GET` | `/api/jobs`, `/api/runs` | Gain filters: `repo`, `agent`, `actor`, `status` |
| `POST` | `/api/jobs/{id}/{pause\|resume\|cancel}` | Unchanged — the UI calls what exists |
| — | live updates | **New** — SSE, per D2 |

---

## Data Changes

None. The merged feed is a query over `jobs` and `runs`. Item 8 (run-time feedback, and its
`run_feedback` table) is deferred per D3 — no data change for it in this spec.

---

## Contracts (proposed)

- **One control path.** Pause/resume/cancel go through the existing job endpoints. A second
  mechanism that reaches into a process directly would break `RepoLock`'s serialization
  guarantee.
- **`RepoLock` is not negotiable.** It exists because `agent-cli serve`'s approval-resume path
  raced a concurrent CLI invocation against the same checkout. Nothing this view offers may
  start git-mutating work outside it.
- **The view is read-mostly.** Its writes are exactly: enqueue, pause, resume, cancel, and
  (conditionally) feedback.
- **Live updates are an optimization, not the source of truth.** A dropped connection degrades
  to polling; the state is always re-derivable from the API.

---

## Risks & Open Questions

- Live transport (SSE, per D2) is the first long-lived connection in this codebase — auth,
  reconnection, and multi-worker fan-out are all new problems for a stack that is currently
  request/response.
- Cancel already kills a real subprocess. Exposing that to more people makes a destructive
  action one click away — it needs a confirm, and its own attribution.
- **Feedback into a running agent is deferred (D3), not solved.** The reference pattern's most
  distinctive feature is out of this spec's v1 — revisit only once an agent execution model
  exists that can poll for and act on mid-run input.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | ~~Resolve the decisions below~~ **Done — see Verified Decisions** | — | Answers recorded here |
| 1 | ~~Unified status vocabulary across jobs and runs~~ **Done 2026-08-24** | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | One set of states, documented (`db_sqlite.py::list_activity`'s docstring; [04-data-contracts.md](../../../product/map/04-data-contracts.md) §Status vocabularies) |
| 2 | ~~`/api/activity` merged feed, org-scoped~~ **Done 2026-08-24** | `agent_monitoring/api.py`, `db_*.py` | One request populates the view — verified: org-scoped, no cross-org leakage |
| 3 | ~~Filters on repo/agent/actor/status~~ **Done 2026-08-24** | `db_sqlite.py`, `db_postgres.py`, `api.py` | Filtering happens in SQL, not the client — verified against all four filters |
| 4 | Live transport (SSE, per D2) | `agent_monitoring/api.py`, `frontend/src/api.ts` | Status changes appear without a refresh; falls back to polling |
| 5 | Fleet view replacing/absorbing `RunList` + `Dashboard` | `frontend/src/pages/` | In-flight and history in one place |
| 6 | Row controls wired to the existing job endpoints | `frontend/src/pages/` | Cancel confirms, and is attributed |
| 7 | View state persisted per user | `frontend/src/` | Reload restores filters and grouping |
| 8 | Command palette | `frontend/src/components/` | Jump to any entity; start a run |

### The invariant to encode in code, not prompt

Filtering and merging happen **in the query**, not by fetching everything and filtering in the
browser. An org with a real run history will otherwise ship its entire audit trail to the client
on every page load.

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

**All decisions resolved 2026-08-24 — see Verified Decisions. This table is kept for the record of what was asked.**

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**Does Phase D make runs flow through the job queue?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Yes — webhook/UI-initiated runs enqueue; or no, and the view shows only what is manually enqueued | The queue is complete but has no automatic producer. Without this the fleet view is empty. Making webhooks enqueue changes the hosted execution model — the same question as [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) Decision 2 |
| 2 | ~~**Live transport**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | SSE (one-way, simple, proxy-friendly); WebSocket; polling only | First long-lived connection in the stack. Polling is honest and cheap; SSE is the smallest real answer; WebSocket is the largest commitment |
| 3 | ~~**Is mid-run feedback in v1?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Yes; or defer, leaving approve/reject at the gate as the only channel | It is the reference pattern's most distinctive feature and the deepest architectural change here — it requires an agent to accept input mid-execution, which no agent does today |
| 4 | ~~**Does this replace `Dashboard` and `RunList`, or sit beside them?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Replace both; absorb `RunList`, keep `Dashboard` stats; keep all three | Keeping all three re-creates the "three pages, no model" problem [04](../04-workspace-shell-and-navigation/spec-plan.md) exists to fix |
| 5 | ~~**Who can cancel?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Anyone in the org; only the initiator; needs a role | Cancel kills a running subprocess. Roles are deferred ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)), so "anyone in the org" is the only currently-implementable answer — and it should be a conscious one |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **Yes — runs flow through the job queue.** Webhook/UI-initiated runs enqueue rather than running synchronously; execution happens against the [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) cache model, not a credentialed hosted clone | User | 2026-08-23 |
| D2 | **SSE.** One-way server→client stream for status updates only; every write (enqueue/pause/resume/cancel) stays a POST through the existing job endpoints. No WebSocket infrastructure exists anywhere in the codebase today (confirmed by search) — SSE is the smallest real answer for a stack that has never had a long-lived connection, matches the spec's own framing, and needs no bidirectional channel since nothing here requires the client to push over the live connection itself. Falls back to polling `/api/activity` on a dropped connection, per the spec's Contracts section | User | 2026-08-24 |
| D3 | **Deferred.** Approve/reject at the terminal gate stays the only feedback channel into a run; scope item 8, the `POST /api/runs/{id}/feedback` route, the `run_feedback` table, and Implementation Plan step 9 are all cut from this spec's v1. No agent in this codebase polls for input mid-execution today — every agent is a batch process over `ContextBus` (confirmed by reading `agent_core/context/context_bus.py` and the orchestrator) — so shipping this would mean modifying every agent's execution loop, not adding a UI feature. Matches the minimal-slice pattern already set across specs 06/07/08/09 (defer the deepest, riskiest item; ship the working v1 slice) | User | 2026-08-24 |
| D4 | **Replaces both `Dashboard` and `RunList`** — they were the old three-page grammar [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) retires in favor of the four-location model | User | 2026-08-23 |
| D5 | **Anyone in the org** can cancel — the only implementable answer given [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 (no roles in v1) | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | A surface over `orchestrator.py` and the existing job API; no second control plane |
| **Attribution** | Every action taken here is attributed per [03](../03-actor-chain-and-attribution/spec-plan.md) |
| **Shell** | Lives inside Activity, one of [04](../04-workspace-shell-and-navigation/spec-plan.md)'s four locations |

---

## Success Criteria

- [ ] An operator can see every run in flight across the org in one view
- [ ] Status advances without a manual refresh, and degrades to polling cleanly
- [ ] Pause / resume / cancel work from the UI through the existing job endpoints
- [ ] Reloading restores filters, grouping, and position
- [ ] Filtering an org with thousands of runs does not ship them all to the browser

---

## Review Notes

When picked up: check that no second control path was introduced. Any code that touches a
running job outside `orchestrator.py`'s lifecycle — or starts git-mutating work outside
`RepoLock` — is the regression, and it reintroduces a race that was already fixed once.

---

## Start here

Decisions closed 2026-08-24 (D2, D3; D1/D4/D5 were already closed 2026-08-23) — see Verified
Decisions above. `tasks/01` (Implementation Plan steps 1–3: status vocabulary, `/api/activity`
merged feed, SQL-side filters) is **implemented and verified** — see
[phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s dated entry for
exactly which criteria were verified and how, and for a real pre-existing gap found and fixed along
the way: `jobs.run_id` was never populated anywhere in this codebase before this task (raised to and
resolved by the user mid-session — `agent_core/orchestrator.py::_run_job` now links it via a stdout
marker `agent_monitoring/instrumentation.py::start_run_record` prints).

Steps 4–8 (SSE transport, the fleet view UI replacing `Dashboard`+`RunList`, row controls, persisted
view state, command palette) are real frontend scope, tracked in
[tasks/02-fleet-view-frontend.md](tasks/02-fleet-view-frontend.md), written 2026-08-24 and split
into two sessions in its own Before-you-start block. **Session 2a** (steps 4–5) is **implemented**
2026-08-24 — see [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s
dated entry for exactly which criteria were verified and how, and the one criterion (live SSE
push observed end-to-end in a running browser) that could not be verified in that session's
sandbox. **Session 2b** (steps 6–8 — row controls, persisted view state, command palette) has not
started; the next session starts there.

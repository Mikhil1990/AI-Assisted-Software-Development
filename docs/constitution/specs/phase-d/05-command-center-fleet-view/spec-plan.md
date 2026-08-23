# Spec Plan: Command Center — Multi-Run Fleet View

**Phase:** D — Product Surfaces
**Sequence:** D2
**Depends on:** [03-actor-chain-and-attribution](../03-actor-chain-and-attribution/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md)
**Reference pattern:** Vorn — an agent command center: parallel runs with real-time status, session persistence across restarts, a command palette, and structured feedback sent into a running agent
**Status:** ❌ Not built — forward spec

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
| 8 | Send structured feedback into a **running** agent | ❌ Not built | The genuinely new capability, and the riskiest — see Decision 3 |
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
| — | live updates | **New** — SSE or WebSocket; see Decision 2 |
| `POST` | `/api/runs/{id}/feedback` | **New**, only if scope item 8 is in v1 — see Decision 3 |

---

## Data Changes

None required for items 1–7. The merged feed is a query over `jobs` and `runs`.

If run-time feedback (item 8) ships: a `run_feedback` table — `(run_id, actor, message,
created_at, consumed_at)` — in both backends. The `consumed_at` field matters: feedback that is
never picked up must be visibly unconsumed, not silently dropped.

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

- **The queue has no automatic producer.** Without Decision 1, this ships an empty screen.
- Live transport is the first long-lived connection in this codebase — auth, reconnection, and
  multi-worker fan-out are all new problems for a stack that is currently request/response.
- **Feedback into a running agent is the deepest change in Phase D.** The agents are batch
  processes over a `ContextBus`; mid-run steering means a running agent must poll for input and
  decide what to do with it. It also creates an un-audited influence path unless the message is
  attributed ([03](../03-actor-chain-and-attribution/spec-plan.md)) and stored.
- Cancel already kills a real subprocess. Exposing that to more people makes a destructive
  action one click away — it needs a confirm, and its own attribution.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | Unified status vocabulary across jobs and runs | `agent_monitoring/api.py` | One set of states, documented |
| 2 | `/api/activity` merged feed, org-scoped | `agent_monitoring/api.py`, `db_*.py` | One request populates the view |
| 3 | Filters on repo/agent/actor/status | `db_sqlite.py`, `db_postgres.py`, `api.py` | Filtering happens in SQL, not the client |
| 4 | Live transport | `agent_monitoring/api.py`, `frontend/src/api.ts` | Status changes appear without a refresh; falls back to polling |
| 5 | Fleet view replacing/absorbing `RunList` + `Dashboard` | `frontend/src/pages/` | In-flight and history in one place |
| 6 | Row controls wired to the existing job endpoints | `frontend/src/pages/` | Cancel confirms, and is attributed |
| 7 | View state persisted per user | `frontend/src/` | Reload restores filters and grouping |
| 8 | Command palette | `frontend/src/components/` | Jump to any entity; start a run |
| 9 | *(conditional)* run feedback path | `agent_core/`, `agent_monitoring/`, `frontend/` | Feedback is stored, attributed, and visibly consumed-or-not |

### The invariant to encode in code, not prompt

Filtering and merging happen **in the query**, not by fetching everything and filtering in the
browser. An org with a real run history will otherwise ship its entire audit trail to the client
on every page load.

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**Does Phase D make runs flow through the job queue?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Yes — webhook/UI-initiated runs enqueue; or no, and the view shows only what is manually enqueued | The queue is complete but has no automatic producer. Without this the fleet view is empty. Making webhooks enqueue changes the hosted execution model — the same question as [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) Decision 2 |
| 2 | **Live transport** | SSE (one-way, simple, proxy-friendly); WebSocket; polling only | First long-lived connection in the stack. Polling is honest and cheap; SSE is the smallest real answer; WebSocket is the largest commitment |
| 3 | **Is mid-run feedback in v1?** | Yes; or defer, leaving approve/reject at the gate as the only channel | It is the reference pattern's most distinctive feature and the deepest architectural change here — it requires an agent to accept input mid-execution, which no agent does today |
| 4 | ~~**Does this replace `Dashboard` and `RunList`, or sit beside them?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Replace both; absorb `RunList`, keep `Dashboard` stats; keep all three | Keeping all three re-creates the "three pages, no model" problem [04](../04-workspace-shell-and-navigation/spec-plan.md) exists to fix |
| 5 | ~~**Who can cancel?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Anyone in the org; only the initiator; needs a role | Cancel kills a running subprocess. Roles are deferred ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)), so "anyone in the org" is the only currently-implementable answer — and it should be a conscious one |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **Yes — runs flow through the job queue.** Webhook/UI-initiated runs enqueue rather than running synchronously; execution happens against the [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) cache model, not a credentialed hosted clone | User | 2026-08-23 |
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

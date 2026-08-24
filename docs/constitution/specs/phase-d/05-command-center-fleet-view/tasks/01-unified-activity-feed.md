# Task 01: Unified Status Vocabulary & `/api/activity` Merged Feed

**Spec:** [Command Center — Multi-Run Fleet View](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** Nothing new. D1 (runs flow through the job queue, [ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)),
D4 (replaces `Dashboard`+`RunList`), and D5 (anyone in the org can cancel — not exercised by this
task, it ships in the frontend task) are all already closed. D2 (SSE) and D3 (feedback deferred)
govern later steps, not this one.

## ⚠️ Before you start — address these first

**1. This is the backend half only.** Steps 4–8 (SSE transport, the fleet view page itself, row
controls, persisted view state, command palette) are frontend scope and get a second task file,
written once this one is verified working. Do not reach into `frontend/src/` in this task beyond
what's needed to keep existing pages compiling.

**2. Record the baseline before touching anything.** `uv run pytest` and note the count. Any
failure after your first edit is yours.

**3. `jobs` and `runs` are not the same status vocabulary, and there is no vocabulary for
"waiting on a human" at all — that's the actual design step here, not a detail.**

| Where | Values today | Source |
|---|---|---|
| `jobs.status` | `queued`, `running`, `paused`, `cancel_requested`, `cancelled`, `succeeded`, `failed` | `db_sqlite.py:326` (insert), `:382` (claim), `:410`/`:419` (pause/resume), `:436`/`:440` (cancel), `:397` (`complete_job` — terminal status is whatever the orchestrator passes at `agent_core/orchestrator.py:220,252`, always `succeeded`/`failed`) |
| `runs.status` | `running`, `succeeded`, `failed`, `rejected` | `history.py:62` (start, always `running`), `api.py:222,236,354` (complete, via `db.record_run_complete`) |
| "waiting on a human" | **Does not exist as a stored status anywhere.** It's a run in `running` state with an unresolved (`status='pending'`) row in `approvals` for that `run_id` | Derive by joining, don't invent a new stored value |

A job's terminal status and its resulting run's terminal status are set independently (two
`UPDATE`s, two tables) — they can theoretically disagree if something crashes between them. The
merged feed reads both and should prefer the run's status once a `run_id` exists on the job (the
run is the human-facing record; the job is queue plumbing), falling back to the job's own status
before a run exists yet (still `queued`).

**4. `agent_monitoring/db.py:30-61` and `:153-154` re-export every accessor by name, once per
backend.** Any new function this task adds to `db_sqlite.py`/`db_postgres.py` must be added to
both backends *and* both import lists there, or it breaks at import time for whichever backend
isn't re-exported — a failure mode already hit once in [phase-d/01](../../01-accounts-orgs-and-repo-connections/spec-plan.md).

**5. `jobs` has no `repo` column.** Only `runs.repo` (text, set at `record_run_start`) does. A job
before it has a `run_id` has no repo to filter or display by yet — that's expected, not a bug to
paper over with a fake value.

**6. Do not add tests unless asked.** Run the existing suite.

---

## Steps

1. **Unified status vocabulary.** Add one function — `unify_status(item: dict, pending_approval: bool) -> str`
   or equivalent — returning one of: `queued`, `running`, `waiting_on_human`, `paused`, `succeeded`,
   `failed`, `cancelled`, `rejected`. Put it somewhere both backends and `api.py` can import from
   without a circular import (e.g. a small module-level function in `agent_monitoring/db.py`, since
   that module already re-exports across both backends and is imported by `api.py`). Document the
   mapping table from step 3 above as its docstring — this is the one place the mapping is allowed
   to live; don't duplicate it in the frontend.

2. **`GET /api/activity` — new route in `agent_monitoring/api.py`, org-scoped like every other
   route here (`identity: Identity = Depends(get_identity)`, filtered by `identity.org_id`).**
   - Backing query joins `jobs` and `runs` (via `jobs.run_id`) and left-joins `approvals` (via
     `runs.run_id`, `status='pending'`) to compute `waiting_on_human` in SQL — not by fetching rows
     and checking in Python, which is the same anti-pattern step 3 below rules out for filters.
   - One row per job-or-run: a job with no `run_id` yet is one row (`queued`); once it has a
     `run_id` the run's data (repo, action, actor, stage progress) enriches the same logical item —
     don't emit two rows for one unit of work.
   - Response shape carries at minimum: `id`, `unified_status`, `repo`, `action` (this is what the
     spec's Functional Behavior section calls "agent" — there is no separate agent-registry table,
     [phase-d/02](../../02-agent-registry-and-capability-card/spec-plan.md) D1 confirmed capability
     cards are derived, not authored, so "agent" here just means `runs.action`/`jobs.action`),
     `actor` (`initiated_by`), `started_at`/`submitted_at`, `run_id` (nullable).
   - Pagination matches `list_runs`'s existing `limit`/`offset` pattern (`db_sqlite.py:151-169`) —
     don't invent a different paging convention for one endpoint.

3. **Filters on `repo`, `agent` (=`action`), `actor`, `status` — in the SQL `WHERE`, mirroring how
   `list_runs` already does `status`/`actor` (`db_sqlite.py:154-166`) and `list_jobs` does `status`
   (`db_sqlite.py:342-350`).** This is the Implementation Plan's named invariant ("Filtering and
   merging happen in the query, not by fetching everything and filtering in the browser") — treat
   it as a hard constraint on this task, not a style preference. `status` here is the *unified*
   vocabulary from step 1, so filtering on `waiting_on_human` must translate to the
   pending-approval-join condition, not a literal column match.

---

## Evaluation Criteria

- [ ] `GET /api/activity` returns one merged row per in-flight or historical unit of work, scoped to
      `identity.org_id`, with no cross-org leakage (verify against two orgs' fixtures)
- [ ] A `running` run with a `pending` approval reports `unified_status == "waiting_on_human"`; the
      same run with no pending approval reports `"running"`
- [ ] A queued job with no `run_id` yet appears exactly once, as `"queued"`, with no run fields
      populated
- [ ] Filtering by `repo`, `agent`, `actor`, or `status` produces a `WHERE`/`JOIN` clause containing
      the filter value — not a full unfiltered fetch — verifiable by reading the emitted SQL or by
      confirming row counts match a direct SQL count with the same predicate
- [ ] Both `db_sqlite.py` and `db_postgres.py` expose the same new function signatures, and both are
      re-exported in `agent_monitoring/db.py`
- [ ] `uv run pytest` passes at the same or higher count than the recorded baseline

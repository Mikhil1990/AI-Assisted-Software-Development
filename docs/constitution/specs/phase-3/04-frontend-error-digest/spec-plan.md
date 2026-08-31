# Spec Plan: Prod UX Error Digest (Frontend Runtime Agent)

**Phase:** 3 — Production Diagnostics & Remediation
**Case:** 8 — Prod UX Error Digest (Observability Watcher)
**Depends on:** **unit A6** — the observability connector family ([ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md), [unit-catalog](../../../../roadmap/unit-catalog.md)); [03-incident-alert-ingestion](../03-incident-alert-ingestion/spec-plan.md) (unit A2 — shares A6, the connector both stall on); a scheduler ([phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md))
**Status:** `on-hold` · 2026-08-24 · Decision 1 closed 2026-08-24 (hold); decisions 2–6 not yet asked — reopening restarts Mode A at Decision 2. The scheduler half of its blocker was built by phase-4/03; the real-production-traffic half stands

**Where this screen goes:** [phase-d/04](../../phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s
extension rule — a digest is a run type in **Activity** (not a decision, so not Inbox) or a view
within it, never a fifth top-level location. This closes Decision 3 below without asking:
[ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) states
*"Phases 2, 3 and 4 land as approval types in Inbox and run types in Activity"* — a digest is not an
approval, so it lands in Activity. Left open only pending Decision 1 like the rest.

---

## Problem

Case 8 is the only capability in the loop that is *scheduled and aggregate* rather than
event-driven and specific: watch Sentry/Datadog, and once a week tell the team which frontend
errors are trending and which routes they trace back to.

It is worth writing down as its own spec because it needs two things nothing else in the repo
has: a time-series observability source, and a recurring trigger.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Read error events from the observability family (Sentry / Datadog / App Insights / CloudWatch / GCP Error Reporting / Supabase) | ❌ Not built | Owned by **unit A6** as of 2026-08-31, not by this spec |
| 2 | Parse API error trends over a window | ❌ Not built | Aggregate, not per-event |
| 3 | Trace errors back to specific routes | ❌ Not built | `codebase-map.json` already carries `endpoints[]` — the trace target exists |
| 4 | Generate a weekly digest report | ❌ Not built | |
| 5 | Deliver to the operator inbox | 🟡 Partial | An inbox exists (Phase B); it holds approvals, not digests |
| 6 | Scheduled trigger | ❌ Not built | Shares the gap with Phase 4 — the job queue exists, no scheduler submits to it |

---

## Existing System Fit

| Concern | Existing module | What you call |
|---|---|---|
| Graph / map access | `agent_core/context/codebase_map.py:53` `CodebaseMap` | `trace_dependencies(modified_files, max_depth=2)`, `get_relevant_endpoints(files)`, `get_relevant_entities(files)`, `get_relevant_edges(files)`, `compute_degrees()`, `get_keystones(min_degree=8, limit=10)` |
| Map data model | same file, lines 11–51 | `Edge`, `Endpoint` (has `handler_file`), `Entity`, `CodebaseMapData` — `endpoints[]` and `entities[]` are already there |
| Rules source | same file, line 154 `ProductRules` | `extract_rules_for_files(files: List[str]) -> List[str]` |
| Agent base | `agent_core/agents/base.py` | `BaseAgent(llm_client: LLMClient)`; implement `execute(self, context: ContextBus) -> None` |
| Provider seam | `agent_core/models/client.py` | Depend on the `LLMClient` **protocol**, never a concrete client — provider choice is config-only |
| Run/report record | `AgentHistoryEngine`, `agent_monitoring/db.py` | Same `AgentRunRecord` shape as every other path |
| Scheduling | [phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md) | `enqueue_job(action, argv, tenant_id)` — this capability is a job action, not its own runner |

**`get_keystones()` and `compute_degrees()` already exist** — the reduction primitives this
capability needs are built. Note `CodebaseMap`'s methods are all *diff-scoped* (they take a
file set); a whole-repo consumer passes the full entity set rather than adding new methods.

**Determinism split ([ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)):**
deterministic computation and LLM narration are separate passes. A number that drifts between
runs on unchanged input is a bug, not a model quirk.

---

## Functional Behavior (proposed)

```
weekly trigger
  → query observability source for the window
  → group by error signature, rank by trend delta
  → map each group to a route via codebase-map.json endpoints[]
  → digest report → operator inbox
```

The route mapping is the part that makes this more than a Sentry dashboard: it connects a
runtime error to the handler file and, through the graph, to the code that would have to
change.

---

## Contracts (proposed)

A digest is **not** an approval. If it lands in the same inbox, it needs a distinct item type
that carries no approve/reject semantics — otherwise the inbox's meaning ("something is
waiting on a human decision") is diluted into a notification feed.

---

## Risks & Open Questions

- Where does a digest belong? The inbox is for decisions; a digest may want its own surface.
- Trend detection on sparse data produces noise dressed as signal.
- Requires a real production app with real traffic to be worth anything — the wedge has none.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions — **the reduction strategy is decision #1** | — | Answers recorded in this spec |
| 1 | Deterministic pass: compute candidate findings from the map alone | `agent_core/` (new module) | Same input → byte-identical output across runs, no LLM call |
| 2 | Rank/score findings deterministically | same module | Stable ordering; ties broken deterministically |
| 3 | Reduce to a bounded candidate set | same module | Output size is bounded and known **before** any model call |
| 4 | LLM pass: narrate only the reduced candidates | `agent_core/agents/` (new agent, extends `BaseAgent`) | Model sees candidates, never the repository |
| 5 | Persist the report + a comparable fingerprint | `agent_monitoring/db.py` (+ both backends) | Two consecutive runs can be diffed |
| 6 | Delta view — what changed since the previous run | same | Report leads with new/resolved, not a full listing |
| 7 | Deliver to the chosen surface | per Decision on surface | Distinguishable from pending decisions |
| 8 | Register as a job action | `agent_core/cli.py` | Runnable via `agent-cli` and enqueueable by the scheduler |

**File-count check:** ~2 new modules plus edits — inside the 5-file limit. Uses the existing
`LLMClient` seam, so no ADR is required unless the seam itself changes.

### Cost is a design constraint, not an afterthought

Step 3 exists because a whole-repo model call is not viable. **The deterministic pass must do
the reduction; the model sees candidate findings, not the repository.** Establish the bounded
cost per run before the first scheduled execution — an unattended weekly job with unbounded
context is the most expensive failure mode in the platform, and there is no cost telemetry
today to catch it ([phase-b/11](../../phase-b/11-cost-and-prompt-telemetry/spec-plan.md) is deferred).

---

## Data Changes

A report must be persisted to make the delta view (Success Criteria) possible — a report that
cannot be compared to last week's cannot show "new since last week".

```sql
CREATE TABLE IF NOT EXISTS audit_reports (
    report_id     TEXT PRIMARY KEY,
    tenant_id     TEXT NOT NULL DEFAULT 'local',
    run_id        TEXT REFERENCES runs(run_id),
    kind          TEXT NOT NULL,          -- 'compliance' | 'infra' | 'ux_errors'
    findings_json TEXT NOT NULL,          -- deterministic findings, stable ordering
    narrative     TEXT,                   -- LLM pass output; nullable by design
    fingerprint   TEXT NOT NULL,          -- hash of the deterministic findings only
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_reports_kind ON audit_reports(kind, created_at);
```

Add to **both** `agent_monitoring/db_sqlite.py` and `db_postgres.py`, via
`CREATE TABLE IF NOT EXISTS` — this repo has no migration framework and must not gain one.

`fingerprint` hashes **only** the deterministic findings, never the narrative. That is what
makes "nothing changed this week" a computable claim rather than a model opinion, and it is
the check that would catch a determinism regression in the reduction pass.

`narrative` is nullable so the deterministic half remains useful when the LLM pass fails —
the report degrades rather than disappearing.

---

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* Ask the user; do not pick a default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**Is this in scope at all right now?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Build; or hold | The spec notes this *"requires a real production app with real traffic to be worth anything — the wedge has none."* Building it against no traffic validates nothing |
| 2 | **Which observability source?** | Any member of the A6 family | **Narrowed 2026-08-31 by [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)**: the connector is no longer this spec's to choose or build — **unit A6** owns the family behind one frozen interface, so this decision reduces to which providers to enable, not which to implement. Still not asked while on hold |
| 3 | **Where does a digest land?** | Approval inbox with a non-decision item type; or its own surface | Not asked this session — moot while on hold, but **effectively pre-answered** by [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)/phase-d/04's extension rule: a digest is a run type in **Activity**, not the Inbox. Confirm this still holds when reopened, don't re-litigate it |
| 4 | **What counts as a trend?** | Absolute delta, rate-of-change, or statistical significance | Not asked this session — moot while on hold. *"Trend detection on sparse data produces noise dressed as signal"* — with low traffic, naive deltas are meaningless |
| 5 | **Route mapping when it fails** | Report the error ungrouped; or drop it | Not asked this session — moot while on hold. `endpoints[].handler_file` will not match every runtime error (minified frontend stacks especially). Silent dropping hides the errors you most need |
| 6 | **Frontend errors vs. `endpoints[]`** | Map via API calls the frontend makes; or accept partial coverage | Not asked this session — moot while on hold. Planned Scope item 3 assumes `codebase-map.json`'s `endpoints[]` is the trace target, but those are **backend** routes — a frontend console error may have no endpoint at all. This assumption needs testing before it is built on |

---

## Verified Decisions

**Decision 1 — in scope right now? RESOLVED: hold, 2026-08-24.** Two independent blockers stack:
(a) the spec's own text — *"requires a real production app with real traffic to be worth anything —
the wedge has none"* — building against no traffic validates nothing; (b) its scheduler dependency,
[phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md), is itself `❌ Not built`, so
there is nowhere to register this as a job action yet even if built. Closed with the user rather than
defaulted, since it is a scope/priority call. Decisions 2–6 were **not** asked this session — they
are contingent on 1 and would be wasted effort against a spec not being scheduled. **No task files
were written**; the two existing `tasks/` files predate this decision and are marked stale (see
below) rather than rewritten, since there is nothing decision-complete to write against yet.
Reopen this spec by re-running Mode A once either blocker clears (real traffic exists, or
phase-4/03 ships) — start from Decision 2, not from scratch.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Reuse the existing map's `endpoints[]` rather than a second route index |
| **Anti-bloat** | Do not overload the approval inbox with non-decisions |

---

## Success Criteria

- [ ] A digest ranks errors by trend, not raw count
- [ ] Each entry names a route and a handler file
- [ ] Digests are distinguishable from pending decisions in whatever surface holds them

---

## Review Notes

Nothing to review yet. Settle the surface question (inbox vs. its own view) before building —
though see *Verified Decisions*: ADR 0018 pre-answers this to Activity.

**2026-08-24:** Decision 1 closed to **hold**. The `tasks/01-observability-source.md` and
`tasks/02-route-mapping-and-digest.md` files in this spec's `tasks/` directory predate this
session, are phrased as forks against decisions that were never actually closed ("Confirm Decision
1 before writing code", "handle per Decision 5"), and are now marked stale at their top. Do not
implement from them as-is when this spec reopens — Mode A must re-run through Decisions 2–6 first
and the task files rewritten against the resolved text, per the pattern
[phase-3/05](../05-policy-guardrail-flow/spec-plan.md) used.

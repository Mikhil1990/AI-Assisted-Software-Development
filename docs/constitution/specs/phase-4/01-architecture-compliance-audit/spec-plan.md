# Spec Plan: Compliance & Architecture Audit

**Phase:** 4 — Operational & Compliance Audits
**Case:** 6 — Weekly Health Check
**Depends on:** Phase 0 Spec 03 (product constitution), Phase 1 Spec 01 (codebase map), [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md)
**Status:** ❌ Not built — forward spec

**Where this screen goes:** [phase-d/04](../../phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s
extension rule — a compliance report is a run type in **Activity**, not a decision, so not
Inbox, and never a fifth top-level location. Settle the inbox-vs-own-surface question (§
Decisions Required #3, shared with [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md))
within that constraint.

---

## Problem

Every other capability in the platform is triggered by a change. Case 6 inverts that: nothing
happened, and that is the point — architectural drift accumulates through individually
reasonable changes, and only shows up when someone looks at the whole.

The audit scans the entire codebase against the Product Constitution and reports violations
of the repo's own stated technology-decision boundaries.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Scan the whole codebase, not a diff | ❌ Not built | Every agent today is diff-scoped; this is the first whole-repo consumer |
| 2 | Check against the Product Constitution's guardrails | ❌ Not built | `product-rules.md`'s Never Do / Ask First tables are the rule source |
| 3 | Detect technology-decision-boundary violations | ❌ Not built | e.g. a parallel ORM, a new microservice, an unapproved dependency |
| 4 | Produce a violation scorecard | ❌ Not built | Ranked, not a flat list |
| 5 | Deliver to the operator inbox | 🟡 Partial | Inbox exists; holds decisions, not reports — same surface question as [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md) |
| 6 | Weekly scheduled trigger | ❌ Not built | See [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md) |
| 7 | Deterministic checks separated from LLM judgment | ❌ Not built | Should follow [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)'s split |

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
  → load codebase-map.json + product-rules.md
  → deterministic pass: structural violations computable from the graph
       (new top-level service, dependency cycles, layering breaches)
  → LLM pass: judgment-requiring violations, narrated
  → scorecard (severity-ranked, with file references)
  → operator surface
```

The two-pass split matters as much here as in Change Impact: a compliance number that drifts
between runs is not a compliance number.

---

## Contracts (proposed)

Whole-repo scanning cannot be a single model call on a large codebase. The deterministic pass
must do the reduction — the model sees candidate violations, not the repository.

---

## Risks & Open Questions

- Cost and context: naively, this is the most expensive capability in the platform.
- A weekly report nobody reads is worse than no report; needs a delta view ("new since last
  week") more than a full listing.
- Rules in `product-rules.md` are prose, not assertions — mechanically checking them is
  harder than the case description implies.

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
| 1 | **The reduction strategy** | Graph-structural only (cycles, layering, fan-in); dependency-manifest diffing; sampled file review; or a combination | The spec's Review Notes say plainly: *"the first design decision is the reduction strategy — everything else follows from it."* Steps 1–4 are unwritable until it is settled |
| 2 | **How are prose rules made checkable?** | Add machine-readable assertions to `product-rules.md`; keep rules prose and let the LLM pass judge; or check only structural rules | *"Rules in `product-rules.md` are prose, not assertions — mechanically checking them is harder than the case description implies."* Option (a) changes a Phase 0 artifact's format |
| 3 | **Where does a report land?** | The approval inbox with a non-decision item type; or its own surface | Shared with [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md). A digest is **not** an approval — putting it in the inbox dilutes "something is waiting on a human decision" into a notification feed |
| 4 | **Cost ceiling per run** | A hard token/cost budget; or unbounded | Success Criteria require *"cost per audit is bounded and known before the first scheduled run"*, and no cost telemetry exists to measure it |
| 5 | **Scope of the first audit** | One rule category proven end to end; or the full guardrail set | Anti-bloat favours the narrow version; the case description implies the broad one |
| 6 | **Does this ship before the scheduler?** | Manual `agent-cli` invocation first; or wait for [phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md) | A manually-run audit is testable and useful; "weekly" is not a hard requirement of the reasoning |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Determinism split** | [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) |
| **Simplicity** | Reduce with the graph before reasoning with the model |

---

## Success Criteria

- [ ] Deterministic violations reproduce exactly across runs
- [ ] Report shows delta since the previous audit, not just current state
- [ ] Cost per audit is bounded and known before the first scheduled run

---

## Review Notes

Nothing to review yet. The first design decision is the reduction strategy — everything else
follows from it.

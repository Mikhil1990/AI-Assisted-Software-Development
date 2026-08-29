# Spec Plan: Compliance & Architecture Audit

**Phase:** 4 — Operational & Compliance Audits
**Case:** 6 — Weekly Health Check
**Depends on:** Phase 0 Spec 03 (product constitution), Phase 1 Spec 01 (codebase map), [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md)
**Status:** `built` · 2026-08-25 · both tasks complete, see [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)

**Where this screen goes:** [phase-d/04](../../phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s
extension rule — a compliance report is a run type in **Activity**, not a decision, so not
Inbox, and never a fifth top-level location. This forecloses Decision 3 (below): the report gets
its own surface within Activity, not the approval inbox.

---

## ⚠️ Start here — how to run this spec

**Do not implement from this page.** It is the contract. The work is in [`tasks/`](tasks/), in
order, and each task file opens with its own "Before you start" block.

| Order | Task | Settle before starting |
|---|---|---|
| 1 | [01 — Deterministic Reduction Pass](tasks/01-deterministic-reduction.md) | ✅ **Done 2026-08-25.** `agent_core/audit.py`, `run_deterministic_pass()`. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)'s dated entry. |
| 2 | [02 — LLM Narration, Persistence, and Delta](tasks/02-llm-narration-and-report.md) | ✅ **Done 2026-08-25.** `agent_core/agents/audit.py::ArchitectureAuditAgent`, `audit_reports` table (revision `0013`), `agent-cli audit`. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)'s dated entry. |

Ships as a **manual `agent-cli` job action** (Verified Decision 6) — it does not need
[phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md)'s scheduler loop to be
useful or testable; wire it to the scheduler once that spec's remaining tasks land.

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
| 1 | Scan the whole codebase, not a diff | ✅ Built | `run_deterministic_pass` reads `codebase-map.json` whole, not a diff (Task 01) |
| 2 | Check against the Product Constitution's guardrails | 🟡 Partial by design (v1 scope) | Verified Decision 2: structural rules only for v1 — graph-structural keystone/layering concentration, not prose guardrail assertions |
| 3 | Detect technology-decision-boundary violations | 🟡 Partial by design (v1 scope) | Verified Decision 5: v1 ships one category (keystone/layering concentration) end to end, not the full violation taxonomy |
| 4 | Produce a violation scorecard | ✅ Built | Ranked, capped candidate findings (Task 01) narrated by `ArchitectureAuditAgent` (Task 02) |
| 5 | Deliver to the operator inbox | ✅ Built — not the inbox | Verified Decision 3: lands in **Activity** as a run (`AgentRunRecord`, `action="audit"`), not the approval inbox — closed from ADR 0018, not built as originally proposed here |
| 6 | Weekly scheduled trigger | ❌ Not built | Verified Decision 6: manual `agent-cli audit` first; scheduler wiring is [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md)'s own remaining work |
| 7 | Deterministic checks separated from LLM judgment | ✅ Built | `agent_core/audit.py` (Task 01, no LLM import) → `agent_core/agents/audit.py::ArchitectureAuditAgent` (Task 02, narrates only the capped candidates) per [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) |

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

**Via an Alembic revision** ([ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
— this repo's schema-change mechanism as of 2026-08-25; the table shape below is unchanged from
the original draft, only the delivery mechanism is corrected):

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

Add via a single Alembic revision modeled on `0012_schedules`
(`agent_monitoring/migrations/versions/`), with matching query helpers in **both**
`agent_monitoring/db_sqlite.py` and `db_postgres.py`.

`fingerprint` hashes **only** the deterministic findings, never the narrative. That is what
makes "nothing changed this week" a computable claim rather than a model opinion, and it is
the check that would catch a determinism regression in the reduction pass.

`narrative` is nullable so the deterministic half remains useful when the LLM pass fails —
the report degrades rather than disappearing.

---

## Decisions Required Before Implementation

All six rows closed this session (2026-08-25) — see **Verified Decisions** below. None rose to a
new ADR: all six are implementation-shape (reuse existing seams, scope a v1) rather than
introducing or changing a seam.

---

## Verified Decisions

| # | Decision | Answer | Why |
|---|---|---|---|
| 1 | **The reduction strategy** | **Graph-structural only** — cycles, layering breaches, fan-in/keystone concentration | `get_keystones()`, `compute_degrees()`, `get_relevant_edges()` (`agent_core/context/codebase_map.py:127-151`) already do exactly this, deterministically, with zero new infra. Dependency-manifest diffing needs data the map doesn't track; sampled file review is non-deterministic and violates [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)'s split |
| 2 | **How prose rules become checkable** | **Structural rules only** — mechanically check what's expressible as graph structure; prose judgment rules are out of scope for v1 | `extract_rules_for_files()` (line 171) does keyword/section text extraction today, not assertion evaluation. Implementation Plan step 4 already has the LLM narrating reduced candidates, not independently judging the repo — having it "judge" prose rules directly would contradict that design. Adding machine-readable assertions to `product-rules.md` is a larger lift (changes a Phase 0 artifact's format) deferred past v1 |
| 3 | **Where does a report land** | **Its own surface within Activity** (a run type, not an approval) | Pre-answered by [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) and this spec's own header — closed from existing evidence, not asked |
| 4 | **Cost ceiling per run** | **Structural bound via the candidate-set cap** — bounded by construction (fixed cap + one LLM call), not a metered dollar/token budget | No cost telemetry exists ([phase-b/11](../../phase-b/11-cost-and-prompt-telemetry/spec-plan.md) is deferred), so a metered ceiling can't be enforced. Step 3's bounded candidate set + a single LLM call over it satisfies the Success Criterion ("bounded and known before the first scheduled run") without needing telemetry |
| 5 | **Scope of the first audit** | **One category, proven end to end: keystone/layering-breach detection** | Anti-bloat favors narrow; [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md) was just held partly for scope exceeding the wedge's current maturity. Keystone/layering detection is the one category the existing primitives already fully support |
| 6 | **Ship before the scheduler?** | **Yes — manual `agent-cli` invocation first** | [phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md) is decisions-closed but only tasks 01 and 03 of 4 are done (loop + e2e validation still open); its own Verified Decision 4 already said this spec needs its own Mode A session and that its e2e validation will use a trivial no-op, not a real audit. Matches Implementation Plan step 8, which registers this as a standalone job action |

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

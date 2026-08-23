# Spec Plan: Actor Chain & Attribution Trail

**Phase:** D — Product Surfaces
**Sequence:** D1
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md), [02-agent-registry-and-capability-card](../02-agent-registry-and-capability-card/spec-plan.md)
**Reference pattern:** Uber, *Solving the agent identity crisis* — preserve the full actor chain (user → agent → sub-agent) instead of collapsing it into a service account, and attribute pull requests to the originating human
**Status:** ❌ Not built — forward spec

---

## Problem

When this product writes something outward — a PR comment, a patch, a draft PR, a status
check — the reader cannot tell **who caused it**. The run record
(`agent_monitoring/history.py:16`, `AgentRunRecord`) carries `run_id, tenant_id, repo,
pr_number, action, status…` and **no human at all**. There is no field for the person who
started the run, no field for which agent produced a given step, and nothing that survives into
the artifact.

Three concrete failures follow:

1. A reviewer reading a PR comment sees the bot, not the engineer who asked for it. Uber's post
   names this exactly: attribute to the originating user, not a generic service account.
2. In a six-agent loop, one run produces work from several agents in sequence — Product
   Understanding feeds Change Impact feeds Code Correction. The run detail page shows stages
   (`frontend/src/components/PipelineStages.tsx`) but not *who did what within them*.
3. An approval is resolved (`resolve_approval`, `db_sqlite.py:243`) with a status and a reason,
   and **no approver identity**. The audit trail records that something was approved, not by
   whom — which makes the HITL gate unauditable the moment a second person exists.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Every run records the human who initiated it | ❌ Not built | `AgentRunRecord` has no user field |
| 2 | Every step within a run records the acting agent | 🟡 Partial | `runs.action` names one action per run; sub-steps are not attributed |
| 3 | Tool/action calls attributed under their agent | ❌ Not built | The chain's leaf level: which agent invoked which tool |
| 4 | Every approval records who approved or rejected it | ❌ Not built | `resolve_approval(conn, approval_id, status, reason)` takes no actor |
| 5 | The chain is rendered in the UI as `human → agent → sub-agent → tool` | ❌ Not built | Run detail is the natural home (`frontend/src/pages/RunDetail.tsx`) |
| 6 | Outward artifacts carry the originating human | ❌ Not built | PR comments, patches, draft PRs |
| 7 | The chain is written into the append-only trail | ❌ Not built | Must go in the JSONL, per [ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md) |
| 8 | Filter/search runs by actor | ❌ Not built | Consumed by [05](../05-command-center-fleet-view/spec-plan.md) |
| 9 | Cryptographic identity propagation (JWT/STS per agent) | — | **Out of scope** — see [02](../02-agent-registry-and-capability-card/spec-plan.md) scope item 9; agents here are in-process steps, not networked services |

---

## Existing System Fit

| Concern | Existing module | State |
|---|---|---|
| Run record shape | `agent_monitoring/history.py:16` | `AgentRunRecord` — no actor field |
| Append-only trail | `agent_monitoring/history.py:92` `_append()`, `DEFAULT_HISTORY_PATH` | JSONL is the source of truth ([ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)); SQLite is a dual-write |
| Run rows | `agent_monitoring/db_sqlite.py:26` | `runs(run_id, tenant_id, repo, pr_number, action, deployment_model, status, started_at, completed_at, error, report_chars, comment_action)` |
| Stage rendering | `agent_monitoring/frontend/src/components/PipelineStages.tsx` | Renders pipeline stages — the place a chain would attach |
| Run detail | `agent_monitoring/frontend/src/pages/RunDetail.tsx` | The screen that gains the chain |
| Approval resolution | `agent_monitoring/db_sqlite.py:243` | `resolve_approval(conn, approval_id, status, reason=None)` — no actor parameter |
| Approve/reject handlers | `agent_monitoring/api.py:332`, `api.py:347` | Where an authenticated identity becomes available once [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) lands |
| Context snapshot | `agent_monitoring/db_sqlite.py:153` `save_context_snapshot` | The per-run `ContextBus` blob — agent-produced results already land here |
| Result models | `agent_core/context/context_bus.py` | `ProductUnderstandingContext`, `CodeCorrectionResult`, `FeaturePlanResult`, `FeatureBuildResult` — each is an agent's output with no producer stamp |

**The cheap version of this spec:** the `ContextBus` already segregates results by producing
agent (one model per agent). What is missing is (a) the initiating human, (b) an actor stamp on
each write, and (c) rendering. That is smaller than "build an audit system."

---

## Functional Behavior (proposed)

```
Ana starts a Change Impact run on repo X
  → run records initiator = Ana (org O)
  → Product Understanding step   → attributed: Ana → product-understanding
  → Change Impact step           → attributed: Ana → change-impact
  → posts a PR comment           → comment says it was produced for Ana
  → run pauses at the HITL gate
  → Ben approves from the inbox  → approval records approver = Ben, at time T
  → patch applied                → attributed: Ben → code-correction → apply-patch
```

Every one of those lines is readable on the run detail page and present in the JSONL trail.

---

## API Contract (proposed)

No new routes. Existing responses gain fields:

| Route | Added |
|---|---|
| `GET /api/runs`, `GET /api/runs/{id}` | `initiated_by` |
| `GET /api/runs/{id}/context` | Per-result `produced_by` |
| `GET /api/approvals` | `resolved_by` on resolved rows |
| `POST /api/approvals/{id}/approve` \| `/reject` | Records the authenticated caller as actor — request body unchanged |

Additive fields only; the SPA and the VS Code extension keep working against the old shape.

---

## Data Changes

- `runs.initiated_by` — additive column, both backends
- `approvals.resolved_by` — additive column, both backends. **Naming collision:** [product/dashboard-spec.md](../../../../product/dashboard-spec.md) § Build order item 1 specs this same field as `decided_by` and pairs it with a `persona` column. One column, two names, and the `persona` half belongs to [04](../04-workspace-shell-and-navigation/spec-plan.md) Decision 6 — settle both here before writing the migration
- `AgentRunRecord` gains `initiated_by` → flows into the JSONL automatically via `_append`
- Per-step attribution stored inside the existing `context_snapshots.context_json` blob rather
  than a new table — an actor stamp on each result model in `agent_core/context/context_bus.py`

All additive-column shaped, which keeps `init_db`'s "no migration framework" note intact.

---

## Contracts (proposed)

- **The JSONL trail is where attribution lives** ([ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)).
  If the chain is only in SQLite, it is not an audit trail.
- **Attribution is append-only.** An actor stamp is never rewritten — a corrected attribution is
  a new entry, matching how the trail already behaves.
- **A missing actor is `unknown`, never a default human.** A local CLI run with no signed-in
  user records the local operator or `unknown` — never a substituted identity, which would be
  a false audit record.
- **Outward artifacts do not impersonate.** "Produced for Ana" is attribution; committing as
  Ana is not, and is out of scope.

---

## Risks & Open Questions

- **Attribution that can be wrong is worse than no attribution**, because it is trusted. The
  `unknown` case must be visible, not smoothed over.
- The local CLI path has no signed-in human by design ([01](../01-accounts-orgs-and-repo-connections/spec-plan.md)
  Decision 5), so most runs today will attribute to a local operator identity at best.
- Sub-step attribution requires the agents to stamp their own output. That touches
  `agent_core/`, and the rule that no agent logic may assume the hosted platform exists still
  holds — the stamp must be a plain field, not a platform call.
- Writing "for Ana" into a public PR comment discloses who used the tool. Fine internally,
  a question for a hosted product with external contributors.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | `initiated_by` on `AgentRunRecord` and both backends | `agent_monitoring/history.py`, `db_sqlite.py`, `db_postgres.py` | It appears in the JSONL line and the row |
| 2 | Populate it from the authenticated caller; `unknown` when absent | `agent_monitoring/api.py`, `agent_core/cli.py` | No run is silently attributed to a wrong human |
| 3 | Actor stamp on result models | `agent_core/context/context_bus.py` | Each result names its producing agent |
| 4 | `resolved_by` on approvals; thread the caller through | `agent_monitoring/db_sqlite.py:243`, `db_postgres.py`, `api.py:332,347` | Approve/reject records who |
| 5 | Render the chain on run detail | `frontend/src/pages/RunDetail.tsx`, `components/PipelineStages.tsx` | `human → agent → tool` readable per step |
| 6 | Attribution line on outward artifacts | the PR-comment write path | A PR comment names the originating human |
| 7 | Filter runs by actor | `api.py`, `frontend/src/pages/RunList.tsx` | Consumed by [05](../05-command-center-fleet-view/spec-plan.md) |

### The invariant to encode in code, not prompt

The actor is captured **at the boundary where the request arrives**, once, and passed down. An
agent that looks up "who is the current user" mid-run is the regression — it couples
`agent_core/` to the hosted platform and produces a different answer on a resumed run.

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**What is the actor for a local CLI run?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | OS user; git `user.email`; literal `unknown` | Each is a different honesty/utility trade-off, and this is the majority of runs today |
| 2 | **Does attribution appear in public PR comments?** | Yes; internal-only; org-configurable | Discloses tool usage and identity outside the org — a product call, not a technical one |
| 3 | **How deep does the chain go?** | Run → agent; or run → agent → tool call | Tool-level is the reference pattern's real value and the larger instrumentation cost |
| 4 | **Does a resumed run re-attribute?** | Keep the original initiator; or record the resumer as a second actor | Approvals resume from persisted data with no live session ([phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) resume pattern) — so the "current user" at resume time is a different person, and the chain has to say which one acted |
| 5 | ~~**Is `initiated_by` a user id or a free-text label?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | FK to `users` from [01](../01-accounts-orgs-and-repo-connections/spec-plan.md); or a string | A FK is correct and makes local no-login runs awkward; a string is permissive and unqueryable |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | Actor for a local CLI run: **git `user.email`, falling back to the literal `unknown`** if unset | User | 2026-08-23 |
| D5 | **Nullable FK to `users` when the run is hosted/signed-in; free-text label (the D1 value) for local/anonymous runs.** A hard FK-only model is ruled out — it would make every local run un-attributable or force a fake account. See [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Audit trail** | [ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md) — the chain goes into the append-only trail, not beside it |
| **Anti-bloat** | Additive columns and an existing JSON blob; no new audit subsystem |
| **Agent independence** | Nothing in `agent_core/` learns about the hosted platform — the actor is passed in |

---

## Success Criteria

- [ ] Every run answers "who caused this?" without reading logs
- [ ] Every resolved approval answers "who decided?" and when
- [ ] The run detail page shows which agent produced each artifact
- [ ] A PR comment identifies the originating human, not a bot alone
- [ ] Runs with no known human read `unknown` rather than a plausible-looking default

---

## Review Notes

When picked up: check that the actor is captured once at the boundary and passed down. An
agent that resolves the current user itself is the failure mode — it re-couples `agent_core/`
to the platform and gives the wrong answer on resume.

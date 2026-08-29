# Spec Plan: Run History Store

**Status:** `built` · SQLite dual-write beside the JSONL trail

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1 — ✅ built 2026-08-10
**Depends on:** the existing JSONL audit trail (`agent_monitoring/history.py`)
**Blocks:** [02-read-api](../02-read-api/spec-plan.md), [03-approval-inbox](../03-approval-inbox/spec-plan.md), [09-orchestrator-job-queue](../09-orchestrator-job-queue/spec-plan.md)

---

## Problem

Before Phase B, the only record of an agent run was an append-only JSONL file, and the
`ContextBus` — everything the agents knew during the run — was in-memory and discarded on
process exit. Answering "what did the agent see when it wrote that report?" was impossible
after the fact.

The operator was already the first victim of this gap, which is the stated reason Phase B was
built ahead of having external users.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | `runs` table mirroring `AgentRunRecord` | ✅ Built | `agent_monitoring/db.py` — `tenant_id`, `status`, timestamps, `error` |
| 2 | `context_snapshots` table — the `ContextBus` at run completion | ✅ Built | `run_id` FK + JSON blob; previously discarded |
| 3 | `approvals` table | ✅ Built | See [03-approval-inbox](../03-approval-inbox/spec-plan.md) |
| 4 | **Dual-write, not replace** — JSONL stays untouched | ✅ Built | `AgentHistoryEngine.start_run`/`complete_run` write both; a SQLite failure is logged and swallowed, never breaking the JSONL path |
| 5 | No migration framework | ✅ Built | `CREATE TABLE IF NOT EXISTS`; single file, single tenant |
| 6 | Instrumentation wrapper for the CLI commands | ✅ Built | `agent_monitoring/instrumentation.py` wraps `cmd_review`/`cmd_impact`/`cmd_correct` |
| 7 | Dry-runs and early no-op exits are **not** recorded | ✅ Built | Recording starts only once real agent execution begins — deliberate |
| 8 | Native-skill runs recorded | ❌ Not built | The in-session `/change-impact` path doesn't reach the store; `agent-cli impact`/`correct` (CI, Model A/B) do |
| 9 | Cost/token and prompt-version capture | ❌ Not built | See [11-cost-and-prompt-telemetry](../11-cost-and-prompt-telemetry/spec-plan.md) |

---

## Functional Behavior

```
agent-cli <command>
  → instrumentation.start_run()   → JSONL append + SQLite insert
  → agents execute
  → instrumentation.complete_run() → JSONL append + SQLite update
                                    + ContextBus snapshot persisted
```

The dual-write is the whole risk posture of Phase B v1: SQLite is additive, so nothing that
worked before this shipped could break because of it.

---

## Contracts

- **JSONL remains the source of truth for audit** ([ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)).
  SQLite is a queryable projection, not a replacement.
- A storage failure must never fail a run.
- `tenant_id` on every row from day one, so multi-tenancy is later a policy problem, not a
  schema migration.

---

## Risks & Open Questions

- The native-skill path is invisible to run history — arguably the most-used path is the one
  least observed.
- No migration framework means the first genuinely breaking schema change is manual.
- Snapshots are stored as opaque JSON blobs; querying *into* context requires client-side
  parsing (which the SPA does).

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Storage seam** | [ADR 0007](../../../../decisions/0007-storage-backend-router.md) — swapping backends is config-only |
| **Simplicity** | No Alembic, no ORM, no second process |
| **Execution Enforcement** | Additive by construction; the tested path is untouched |

---

## Success Criteria

- [x] Every recorded run appears in both JSONL and SQLite
- [x] A SQLite failure leaves the JSONL write intact
- [x] The `ContextBus` is retrievable after the process exits
- [ ] Native-skill runs are recorded

---

## Review Notes

Check that the SQLite write is still inside the same try/except-and-log pattern — a raised
exception here would break runs that used to succeed. Also confirm dry-runs still don't
create run rows.

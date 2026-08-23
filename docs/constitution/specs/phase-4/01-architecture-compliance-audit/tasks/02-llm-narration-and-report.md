# Task 02: LLM Narration, Persistence, and Delta

**Spec:** [Compliance & Architecture Audit](../spec-plan.md) — Implementation Plan steps 4–8
**Depends on:** Task 01; Decisions 2–4

---

## Steps

1. Add the audit agent under `agent_core/agents/`, extending `BaseAgent`
   (`agent_core/agents/base.py`) with `execute(self, context: ContextBus) -> None`.
2. Depend on the `LLMClient` **protocol** (`agent_core/models/client.py`) — never a concrete
   client. Provider choice stays config-only.
3. **The model receives only the reduced candidate findings from Task 01 — never the
   repository, never the full map.** This is the cost constraint the whole design exists to satisfy.
4. Add the `audit_reports` table from the spec's **Data Changes** to both
   `agent_monitoring/db_sqlite.py` and `db_postgres.py`.
5. Persist findings, narrative, and fingerprint. `narrative` is nullable — a failed LLM pass
   degrades the report, it does not lose it.
6. Implement the delta view: compare against the previous report of the same `kind` and lead
   with new and resolved findings, not a full listing.
7. Register as an `agent-cli` action so it is runnable manually and enqueueable by the scheduler.

---

## Evaluation Criteria

- [ ] Deterministic findings are identical whether or not the LLM pass ran
- [ ] A failed LLM call still persists a usable report
- [ ] Two consecutive runs on an unchanged repo produce an empty delta
- [ ] Cost per run is measured and recorded before any scheduled execution
- [ ] The report is runnable via `agent-cli` without a scheduler

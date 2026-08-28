# Task 02: LLM Narration, Persistence, and Delta

**Spec:** [Compliance & Architecture Audit](../spec-plan.md) — Implementation Plan steps 4–8
**Depends on:** Task 01. All decisions closed 2026-08-25, see the spec's *Verified Decisions*

---

## ⚠️ Before you start

Per Verified Decision 6, this ships as a **manual `agent-cli` action**, standalone — do not wire
it into [phase-4/03](../../../phase-4/03-scheduled-audit-runner/spec-plan.md)'s scheduler in this
task. It only needs to be `enqueue_job`-able by name; the scheduler wiring is that spec's own
work once its remaining tasks land.

Per Verified Decision 3, the report needs no new UI surface — it lands as a run in **Activity**
via the existing `AgentHistoryEngine`/`AgentRunRecord` path every other action already uses
(same pattern as `cmd_impact` in `agent_core/cli.py`). Do not add a new API route or dashboard
section for this task.

Per Verified Decision 4, the model call's cost is already bounded by Task 01's
`MAX_CANDIDATES` cap — there is no separate budget check to add here beyond passing exactly the
capped findings, never the full map or repository, to the LLM.

---

## Steps

1. Add the audit agent under `agent_core/agents/`, extending `BaseAgent`
   (`agent_core/agents/base.py`) with `execute(self, context: ContextBus) -> None`.
2. Depend on the `LLMClient` **protocol** (`agent_core/models/client.py`) — never a concrete
   client. Provider choice stays config-only via `build_llm_client(load_config(...))`.
3. **The model receives only Task 01's capped, ranked findings — never the repository, never
   the full map, never `ProductRules` text.** This is the cost constraint the whole design
   exists to satisfy (Verified Decisions 1, 4, 5).
4. Add the `audit_reports` table from the spec's **Data Changes** section via an Alembic
   revision (this repo's schema-change mechanism per
   [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
   — not raw `CREATE TABLE IF NOT EXISTS`; the spec's SQL block predates that ADR). Model the
   revision on `0012_schedules` (`agent_monitoring/migrations/versions/`), and add matching
   query helpers to both `agent_monitoring/db_sqlite.py` and `db_postgres.py`.
5. Persist findings, narrative, and fingerprint via the new table. `narrative` is nullable — a
   failed LLM pass degrades the report, it does not lose it.
6. Implement the delta view: compare `fingerprint` and the finding set against the previous
   `audit_reports` row of the same `kind`, and lead the report with new and resolved findings,
   not a full listing.
7. Register `agent-cli audit` (`agent_core/cli.py`, alongside `cmd_impact`/`cmd_correct`) using
   the `start_run_record`/`finish_run_record` pattern so the run appears in Activity like every
   other action. Passing `--dry-run` (matching `cmd_impact`'s flag) should run Task 01's
   deterministic pass and print findings without an LLM call or persistence — useful for
   verifying determinism without spending a call.

---

## Evaluation Criteria

- [ ] Deterministic findings are identical whether or not the LLM pass ran
- [ ] A failed LLM call still persists a usable report (`narrative` null, findings intact)
- [ ] Two consecutive runs on an unchanged repo produce an empty delta
- [ ] The LLM call receives only the capped candidate set — never the full map or repo text
- [ ] `agent-cli audit` runs standalone without the scheduler and produces an `AgentRunRecord`
      visible via the same path as `agent-cli impact`/`correct`
- [ ] `agent-cli audit --dry-run` runs with no LLM call and no `audit_reports` write

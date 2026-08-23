# Task 01: Identity Tables & Tenant Backfill

**Spec:** [Accounts, Organizations & Repo Connections](../spec-plan.md) — Implementation Plan steps 1–2
**Depends on:** Decisions 1, 3 and 4 answered

---

## Steps

1. Add `users`, `orgs`, `org_members`, and `repo_connections` to `init_db` in **both**
   `agent_monitoring/db_sqlite.py` and `agent_monitoring/db_postgres.py`, following the existing
   `CREATE TABLE IF NOT EXISTS` pattern.
2. Add `tenant_id TEXT` to the `approvals` table in both backends — the gap
   [phase-2/04](../../../phase-2/04-spec-approval-ui/spec-plan.md) § Data Changes flagged.
3. Write the backfill: create a default org, map every existing `tenant_id` value (today
   `'local'`) to it, and populate `approvals.tenant_id` from each approval's parent run.
4. Per Decision 4, either introduce the migration tool that was chosen, or add the backfill as a
   one-off script with the `init_db` docstring updated to say the "no migration framework"
   position no longer holds unqualified.
5. Add tenant-scoped accessors alongside the existing ones — `list_runs` already accepts
   `tenant_id` (`agent_monitoring/history.py:140`); extend the same shape to approvals and jobs.

---

## Evaluation Criteria

- [ ] Both backends create the same tables; neither is ahead of the other
- [ ] Existing run history is still visible after the backfill — no row orphaned
- [ ] Every `approvals` row has a `tenant_id` after the backfill
- [ ] A fresh install with no prior data initializes without a backfill step
- [ ] `uv run pytest` passes

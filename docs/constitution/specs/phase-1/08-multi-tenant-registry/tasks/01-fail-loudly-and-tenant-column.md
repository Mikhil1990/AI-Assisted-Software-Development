# Task 01: Fail Loudly, and `approvals.tenant_id`

**Spec:** [Multi-Tenant Registry & Scope](../spec-plan.md) — Implementation Plan steps 1–2
**Depends on:** Decision 3
**Note:** Worth doing regardless of whether the registry is ever replaced.

---

## Steps

1. In `agent_core/tenant_registry.py`, validate at **load** time: malformed entries, duplicate
   repo→tenant mappings, and duplicate installation ids raise immediately with the offending
   entry named. Today a typo in a repo name silently routes to no tenant and surfaces as a
   webhook 404 — a config error masquerading as a missing resource.
2. *(Decision 3 permitting)* Add `tenant_id TEXT NOT NULL DEFAULT 'local'` to `approvals` in
   both `agent_monitoring/db_sqlite.py` (line ~58) and `db_postgres.py` (line ~74), plus
   `idx_approvals_tenant`.
3. Set `tenant_id` in `create_approval` and `create_patch_approval` in both backends.
4. Verify an existing database picks up the column without losing rows.

---

## Evaluation Criteria

- [ ] A duplicate repo mapping raises at load time, naming the entry
- [ ] A malformed registry fails at startup, not at first webhook
- [ ] Every newly created approval carries a `tenant_id`
- [ ] An existing database survives the change with all rows intact
- [ ] Nothing uses `tenant_id` for an authorization decision

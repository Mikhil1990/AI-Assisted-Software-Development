# Task 03 — Fail loudly + `tenant_id ≡ org_id` validation

**Spec:** [Multi-Tenant Registry & Scope](../spec-plan.md) · **Unit P7** · [ADR 0065](../../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
**Stream:** `deployment` · **Mode B** · **Depends on:** tasks 01–02

## ⚠️ Before you start

- Tasks 01–02 merged.
- Read the spec's **§ The invariant this spec exists to protect** and **§ Review Notes** — this
  task must not turn `tenant_id` into an authorization check. It only makes an unresolvable
  `tenant_id` fail loudly instead of silently 404-ing later.
- Read [ADR 0065](../../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
  §5.
- Baseline: `uv run pytest`.

## Steps

1. **File path (`config/tenants.json`).** In `agent_core/tenant_registry.py`, validate at load
   time — not at first webhook:
   - a malformed / schema-invalid entry raises, naming the entry;
   - a repo full-name mapped to more than one tenant raises, naming both;
   - a `github_installation_id` mapped to more than one tenant raises;
   Today these surface as a webhook `404` (a config error masquerading as a missing resource).
2. **Hosted path.** When `TenantRegistry` resolves an `org_id` through the API, a `404`/empty
   result from `get_org_runtime_config` (the org does not exist, or has no runtime config)
   raises a distinct, logged error naming the `org_id` — never a silent `None` that becomes a
   downstream `404`. A repo/installation that resolves to no org does the same.
3. Keep the *lookup-miss* case (a genuinely unknown repo on a legitimately empty registry)
   returning `None` → `404` as today — that is not a config error. The new raises are for
   **contradictory or broken** config only.
4. Add a one-line note to `docs/status/deployment.md` (or wherever the runbook lives) that a
   startup crash here means a bad registry entry, not a bug.

## Evaluation Criteria

- [ ] `uv run pytest` ≥ baseline; new validation tests pass
- [ ] A `config/tenants.json` with a duplicate repo mapping → `TenantRegistry()` raises at
      construction, message names the repo and both tenant ids
- [ ] A malformed entry → raises at construction, not at `lookup_by_repo`
- [ ] Hosted path: `lookup_by_tenant_id("org_does_not_exist")` → raises a named error, not `None`
- [ ] A legitimately unknown repo against an empty registry still returns `None` (→ caller `404`)
- [ ] `git grep` confirms no code path uses the `TenantRegistry` result to decide *who may read
      what* — `tenant_id` still only scopes queries (Review Notes)

## Where the next session starts

Task 04 — `GET /api/tenants` + the SPA switcher + the written onboarding sequence. Closes the spec.

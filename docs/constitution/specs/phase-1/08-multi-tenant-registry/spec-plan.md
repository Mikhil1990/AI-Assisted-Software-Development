# Spec Plan: Multi-Tenant Registry & Scope

**Phase:** 1 — Change Impact Analysis (formerly "Spec 10 — Multi-Tenant Scope")
**Depends on:** [07-serverless-webhook-adapters](../07-serverless-webhook-adapters/spec-plan.md)
**Status:** `partial` · JSON file store built and in use; production registry deferred

---

## Problem

Model B serves more than one customer from one deployment. Something has to answer, per
incoming webhook: which tenant is this, which artifacts describe their repo, whose LLM key
pays for it, and where do their secrets live.

Phase 0 shipped the smallest thing that answers that — a JSON file. This spec is the record
of what that stub is, and what replacing it actually requires.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Tenant config schema (cloud environment, artifact URIs, credentials) | ✅ Built | `TenantEnvironment` / `TenantConfig` in `agent_core/models/tenant.py` — Azure/AWS/GCP fields |
| 2 | Lookup by repository or installation id | ✅ Built | `agent_core/tenant_registry.py`; example at `config/tenants.example.json` |
| 3 | Env-var override of the registry path | ✅ Built | `TENANT_REGISTRY_PATH`, default `config/tenants.json` |
| 4 | Per-tenant secret store binding | ✅ Built (2026-08-17) | `aws.secrets_manager_arn` / `gcp.secret_manager_project` / `azure.key_vault_uri` — schema fields that finally have a reader |
| 5 | `tenant_id` carried on every run and approval record | 🟡 Partial | `runs` (`db_sqlite.py:33`) and `jobs` (`:75`) carry it. **`approvals` does not** (`:58` — columns are `id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at`); an approval's tenant is reachable only by joining `run_id` → `runs`, and is unknowable when `run_id` is NULL |
| 6 | Per-tenant concurrency capping | ✅ Built (2026-08-17) | `JobWorkerPool`'s `max_per_tenant` — see [phase-b/09](../../phase-b/09-orchestrator-job-queue/spec-plan.md) |
| 7 | Install-time onboarding flow (App installed → tenant provisioned) | ❌ Not built | Registry entries are hand-edited JSON |
| 8 | Durable production registry (database-backed) | ❌ Not built | Deliberately deferred; the JSON stub is honest about being a stub |
| 9 | Tenant switcher in the UI | ❌ Not built | `RunList.tsx` has a text filter; no `GET /api/tenants` endpoint exists to populate a dropdown |
| 10 | RBAC / tenant isolation enforcement | ❌ Not built | See [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) — no auth anywhere yet |

---

## Existing System Fit

The stub being replaced, and the shapes that must survive the replacement:

| Concern | Existing module | Contract |
|---|---|---|
| Registry | `agent_core/tenant_registry.py:14` `TenantRegistry` | Lookup by repo full-name and by installation id; example at `config/tenants.example.json`; path from `TENANT_REGISTRY_PATH` (default `config/tenants.json`) |
| Tenant model | `agent_core/models/tenant.py:38` `TenantConfig` | `tenant_id`, `deployment_model: Literal["A","B","A-prime"]`, `github_installation_id: int`, `repos: List[str]`, `codebase_map_uri`, `constitution_uri`, `environment: TenantEnvironment` |
| Cloud bindings | same file, lines 6–35 | `TenantEnvironment.cloud_provider` + per-cloud sub-models carrying the secret-store binding |
| Secret resolution | `agent_core/secrets.py` `SecretResolver` | `resolve(name, env_var=None, tenant_env=None)` — reads `key_vault_uri` / `secrets_manager_arn` / `secret_manager_project` off `TenantEnvironment` |
| Webhook-side lookup | `adapters/azure_functions.py:188` `_lookup_tenant` | The one call site pattern any replacement must keep working |
| Concurrency capping | `agent_core/orchestrator.py` | `JobWorkerPool(max_per_tenant=1)`; `claim_next_job(conn, max_workers, max_per_tenant)` |
| Tenant-stamped rows | `agent_monitoring/db_sqlite.py` | `runs.tenant_id` (line 33), `jobs.tenant_id` (line 75) — **`approvals` has none** |

**A database-backed registry is a swap behind `TenantRegistry`, not a reshape.** Keep the
class's method signatures and every caller — the webhook handler, the pipeline, the CLI —
continues to work unchanged. That is the whole reason this deferral was safe.

---

## API Contract

The immediately useful piece, and the one Planned Scope item 9 is blocked on:

| Method | Path | Returns |
|---|---|---|
| `GET` | `/api/tenants` | `200 [{tenant_id, deployment_model, repos[], cloud_provider}]` |

This is what populates the SPA's tenant switcher — `RunList.tsx` currently has a free-text
filter because no endpoint exists to enumerate tenants. It reads the existing JSON registry
and needs no schema work.

**Never return secret-store bindings or credentials in this payload** — `key_vault_uri`,
`secrets_manager_arn`, and `secret_manager_project` are configuration, not display data, and
this API has no authentication.

---

## Data Changes

Two independent changes; do not conflate them.

**1. `approvals.tenant_id` (small, and correcting a real gap):**

```sql
ALTER TABLE approvals ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'local';
CREATE INDEX IF NOT EXISTS idx_approvals_tenant ON approvals(tenant_id);
```

Add to both `db_sqlite.py` and `db_postgres.py`, and set it in `create_approval` /
`create_patch_approval`. Without it, no per-tenant approval filtering or isolation check is
expressible — an approval's tenant is currently only inferable by joining `run_id` → `runs`,
and is unknowable when `run_id` is NULL.

**2. A durable `tenants` table** — deliberately **not** specified here. It is gated on
Decision 1 below; writing the DDL before that decision would be the speculative
future-proofing `90-spec-synthesizer.md` forbids.

---

## Functional Behavior

```
webhook → repo full-name or installation_id
        → tenant_registry lookup
        → TenantConfig { artifact URIs, environment, secret store binding }
        → handler runs the pipeline in that tenant's context
        → run/approval/job records stamped with tenant_id
```

Data is already tenant-stamped end to end. What is missing is everything that would make the
stamp *enforceable* rather than descriptive.

---

## Contracts

`tenant_id` is present on `runs` and `jobs`, which is what makes a future migration to a real
registry a data-layer change rather than a schema reshape for those tables. **`approvals` is
the exception** and would need the column added before any per-tenant approval behaviour. Nothing today *checks* that a
caller is entitled to a tenant's rows — the single-operator trust model is doing that work.

---

## Risks & Open Questions

- The JSON registry is a single point of manual error; a typo in a repo name silently routes
  to no tenant (404) rather than failing loudly at config-load time.
- No isolation enforcement: the read API would happily serve any tenant's runs to any caller
  if it were ever exposed beyond localhost. This is the reason it binds `127.0.0.1`.
- Onboarding a real second tenant is a manual, undocumented sequence.

---

## Implementation Plan

Ordered by value per unit of risk. Steps 1–2 are worth doing independently of whether the
registry is ever replaced.

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions with the user | — | Answers recorded in this spec |
| 1 | Fail loudly on registry load | `agent_core/tenant_registry.py` | A malformed entry or duplicate repo mapping raises at **load** time, not as a webhook 404 |
| 2 | `approvals.tenant_id` in both backends + creators | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | Every new approval row carries a tenant |
| 3 | `GET /api/tenants` | `agent_monitoring/api.py` | Returns tenants with no credential fields |
| 4 | Tenant switcher in the SPA | `agent_monitoring/frontend/src/RunList.tsx` | Dropdown replaces the free-text filter |
| 5 | Document the manual onboarding sequence | `docs/status/` | The undocumented sequence is written down before it is automated |
| 6 | *(gated on Decision 1)* Durable registry behind `TenantRegistry` | `agent_core/tenant_registry.py` | Every existing caller works unchanged |
| 7 | *(gated on Decision 2)* Install-time onboarding | new module | App installed → tenant provisioned, no hand-edited JSON |

**File-count check:** steps 1–5 edit existing files only. Steps 6–7 introduce a datastore
dependency and should be a **separate approval** under the anti-bloat limits.

### The invariant this spec exists to protect

**Nothing may treat `tenant_id` as an authorization decision.** It is descriptive today, not
enforceable: no caller is authenticated, and the read API binds `127.0.0.1` precisely because
of that. Code that trusts `tenant_id` to decide who may read what would be a real
vulnerability the moment the dashboard is exposed. Enforcement arrives with auth
([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)), not with this spec.

---

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* Ask the user; do not pick a default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **Is the JSON registry actually failing yet?** | Keep the file; or move to a table | The Constitutional Alignment states the rule: *"a file until a file demonstrably fails."* The spec is honest that the stub is a stub — replacing it before it fails is the bloat this constitution forbids. **Answer this before steps 6–7** |
| 2 | **Automate onboarding, or document it?** | Build install-time provisioning; or write down the manual sequence | Onboarding a second tenant is currently *"a manual, undocumented sequence."* Documenting it is cheap and may be sufficient |
| 3 | **Does `approvals` get `tenant_id` now?** | Yes (recommended — small, and closes a real gap); or defer with the rest | It is a genuine correction, but it is also a schema change to a shipped table |
| 4 | **Is tenant isolation in scope here or in phase-b/10?** | Here; or there | Both specs claim it. Two implementations would be worse than one late one |
| 5 | **How many tenants must this support?** | One (today's reality); a handful; or true multi-tenancy | Determines whether steps 6–7 are ever justified |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | A file until a file demonstrably fails — no database provisioned for one tenant |
| **Execution Enforcement** | The gap is written down as a gap, not implied to be built |

---

## Success Criteria

- [x] Lookup by repo and by installation id both resolve
- [x] Unknown tenant returns 404, not a crash
- [ ] Every run/approval/job row carries `tenant_id` — **`approvals` does not**; corrected 2026-08-23
- [ ] A tenant can be onboarded without hand-editing JSON
- [ ] A caller cannot read another tenant's runs

---

## Review Notes

Check that nothing has started *assuming* tenant isolation is enforced — code that trusts
`tenant_id` for an authorization decision would be a real vulnerability today, since nothing
authenticates the caller.

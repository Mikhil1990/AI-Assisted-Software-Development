# Task 02: Live Cloud Queries and Drift Detection (Azure, Presence/Absence)

## ⚠️ Before you start

- **Decisions 4 and 5 are closed** (Mode A, 2026-08-25, see spec-plan.md's Verified Decisions):
  **Azure only** for live queries — Bicep (Task 01) declares Azure resources, so the diff only
  makes sense against Azure's live state; AWS/GCP are out of scope for this slice, not a
  fallback to add "for completeness." Drift is **presence/absence only** — declared-but-missing
  and present-but-undeclared. No property-level diffing (SKU, tier, region, config values) —
  that is a separate, unopened decision if wanted later.
- **This is a separate approval from Task 01**, per `99-execution-enforcement.md`'s anti-bloat
  limits (Implementation Plan step 5–7 split) — do not fold it into a Task 01 change.
- **Read-only by construction is the design line**, not a convention to remember: use read-only
  Azure SDK clients and credentials scoped to a read-only role, so a write is impossible, not
  merely unused.
- **Running this task against a real Azure subscription still needs a customer who has agreed to
  grant read credentials** (Verified Decision 3's original concern) — that's an operational
  precondition for *exercising* the code, not a reason to hold the task file itself. Build and
  verify with a mocked/stubbed Azure client; do not block writing this task on a real grant.
- Read [Task 01](01-iac-template-parsing.md) first — this task consumes its
  `DeclaredResource` output.

**Spec:** [Infra & Messaging Digest](../spec-plan.md) — Implementation Plan steps 5–7
**Depends on:** Task 01 (`agent_core/infra_audit.py::run_template_parsing`,
`DeclaredResource`)

---

## Steps

1. Add `agent_core/integrations/azure_resource_query.py` (new file — the credential-boundary
   line: this is the only module allowed to import an Azure SDK). Implement a read-only query
   of live Azure resources scoped to one `TenantEnvironment.azure.subscription_id` +
   `resource_group`, normalized to the same `(resource_type, symbolic_name)` shape
   `DeclaredResource` uses so the two sides are directly comparable. Use a read-only Azure SDK
   client (`azure-mgmt-resource`, `ResourceManagementClient.resources.list`) — no client or
   credential scope that can issue a write call.
2. Resolve Azure credentials only via `agent_core/secrets.py::SecretResolver` +
   `TenantEnvironment.azure` (`key_vault_uri` names the store; do not add new
   `TenantEnvironment` fields — `subscription_id`/`resource_group`/`key_vault_uri` already
   exist).
3. Add `agent_core/infra_audit.py::diff_declared_vs_actual(declared, actual)` — pure function,
   no I/O — returning two lists: `missing` (declared, not found live) and `undeclared` (live,
   not declared). Presence/absence only; do not compare any other resource property.
4. Add `agent_core/infra_audit.py::run_live_drift_check(repo_root, tenant_env)` orchestrating
   Task 01's `run_template_parsing` → step 1's live query → step 3's diff → persists to
   `audit_reports` (`kind='infra'`, reuse the existing table, same as Task 01 — no second
   table).
5. Register `agent-cli infra-audit --live` (extends Task 01's subcommand with a flag, not a new
   command) — when set, calls `run_live_drift_check`; without it, behaves exactly as Task 01
   (template-only, zero cloud credentials required, unchanged).
6. Narrate drift via the existing `LLMClient` protocol (`agent_core/models/client.py`) with a
   prompt describing `missing`/`undeclared` items generically (resource type, name, file) — no
   Azure-specific vocabulary in the prompt text itself, so the prompt module stays reusable if
   a future Decision 4 reopening adds AWS/GCP.

---

## Evaluation Criteria

- [ ] `agent_core/integrations/azure_resource_query.py` is the only file in the repo importing
      an Azure SDK for resource queries — verified by `grep -rl "azure.mgmt" agent_core/` returning
      exactly that one path (plus `agent_core/secrets.py`'s existing Key Vault import, which is a
      separate, already-approved credential path)
- [ ] No method call anywhere in `azure_resource_query.py` can mutate a resource — verified by
      reading every SDK call site; only `.list()`/`.get()`-shaped read calls, none named
      `create`, `update`, `delete`, `begin_*`
- [ ] `diff_declared_vs_actual` returns presence/absence only — its return shape has no field
      for a property-level value comparison; verified by reading the function and its tests
- [ ] `agent-cli infra-audit --repo-path . ` (no `--live`) still runs with zero cloud
      credentials configured and produces identical output to Task 01's existing behavior —
      verified by running it against the scratch DB with no Azure env vars set, exit 0
- [ ] `agent-cli infra-audit --repo-path . --live` with mocked/stubbed Azure client credentials
      persists a report with both `missing` and `undeclared` populated from a fixture with
      known drift
- [ ] Narration prompt text contains no Azure-specific vocabulary (`grep -inE
      "azure|arm template|resource group"` against the prompt string returns nothing beyond
      generic terms like "resource")

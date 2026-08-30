# Task 04 — `GET /api/tenants` + SPA switcher, onboarding doc

**Spec:** [Multi-Tenant Registry & Scope](../spec-plan.md) · **Unit P7** · [ADR 0065](../../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
**Stream:** `deployment` · **Mode B** · **Depends on:** tasks 01–03 · **Closes the spec**

## ⚠️ Before you start

- Tasks 01–03 merged.
- Read the spec's **§ API Contract** — the payload must carry **no** credential or secret-store
  binding (`key_vault_uri`, `secrets_manager_arn`, `secret_manager_project`). This API has no
  authentication and binds `127.0.0.1`.
- Baseline: `uv run pytest`.

## Steps

1. `GET /api/tenants` in `agent_monitoring/api.py` — follow the `/api/runs` route shape. Resolves
   through `TenantRegistry` (so it works on both the file and hosted paths). Returns
   `[{tenant_id, deployment_model, repos[], cloud_provider}]` — **and nothing else**.
2. Replace the free-text tenant filter in `agent_monitoring/frontend/src/RunList.tsx` with a
   dropdown populated from the endpoint. Keep free-text as a fallback when the list is empty or
   the endpoint errors.
3. Write the tenant/org onboarding sequence into a dated `docs/status/deployment.md` entry:
   org signs up (Auth0) → admin connects a repo → admin sets runtime config (task 01 UI) →
   webhook fires → runtime resolves via `GET /api/orgs/{id}/runtime-config`. Include the
   single-tenant / self-hosted `config/tenants.json` path as the alternative.
4. **Close the loop:** flip the spec's **Status** line to `built <date>`; reconcile
   `map/05-surface-map.md` (new routes `GET /api/tenants`, `GET|PUT /api/orgs/{id}/runtime-config`),
   `map/04-data-contracts.md` (the new store + `TenantConfig` wire shape), `map/02-module-graph.md`
   if a new edge appears (`tenant_registry` → `hosted_client`); append the implementation-log
   entry; update `docs/status/not-built.md` (strike the P7 residual rows) and let the Stop hook
   regenerate the status rollups.

## Evaluation Criteria

- [ ] `uv run pytest` ≥ baseline; endpoint test asserts the response has no `*_uri` / `*_arn` /
      `*_project` / credential key
- [ ] The switcher lists real tenants and filters the run list; with an empty/unreadable registry
      it degrades to free-text, no crash
- [ ] A reader can onboard a second org from the written steps alone, no source-diving
- [ ] `map/04` and `map/05` rows match the shipped routes and store; `--check` on the status
      rollup is clean
- [ ] Spec Status line reads `built`; `specs/README.md` + `not-built.md` + `unit-catalog.md`
      generated blocks regenerate without drift

## Where the next session starts

Spec closed. The GitHub-App-installation auto-provisioning flow (Planned Scope item 7) is a
distinct future unit, not P7 — see [ADR 0065](../../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
§4 / VD5.

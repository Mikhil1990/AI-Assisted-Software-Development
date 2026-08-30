# Task 02 — `GET /api/orgs/{id}/runtime-config` + `TenantRegistry` dual-source

**Spec:** [Multi-Tenant Registry & Scope](../spec-plan.md) · **Unit P7** · [ADR 0065](../../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
**Stream:** `deployment` · **Mode B** · **Depends on:** task 01

## ⚠️ Before you start

- Task 01 is merged and its store exists in both backends.
- Read [ADR 0044](../../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
  (the scoped-PAT runtime→hosted-API pattern) and
  [ADR 0060](../../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
  (the runtime holds no DB credentials; tenant resolution is in-memory in the catcher).
- Re-read `agent_core/tenant_registry.py` and `agent_core/hosted_client.py` in full, and every
  caller of `TenantRegistry` (`pipeline`, `scheduler`, `orchestrator`, `cli`, the serverless
  adapters) — the method signatures listed in the spec's § Existing System Fit are the contract
  that must not change.
- Baseline: `uv run pytest`.

## Steps

1. `GET /api/orgs/{org_id}/runtime-config` in `agent_monitoring/api.py` — bearer scoped PAT (the
   `POST /api/runs` / `POST /api/jobs` auth dependency), the PAT's org must equal `{org_id}` or
   `403`. Returns a **`TenantConfig`-shaped** JSON body (reuse `agent_core/models/tenant.py` —
   `deployment_model`, `github_installation_id`, `repos` from the org's `repo_connections`,
   `environment` built from the task-01 store). **Never** include a resolved secret — only the
   binding reference, exactly as stored.
2. `agent_core/hosted_client.py`: add `get_org_runtime_config(org_id, *, api_url, pat, timeout)`
   — stdlib `urllib` only, same shape as `post_run` / `post_job`, raising `HostedClientError`.
3. `TenantRegistry` dual-source, **behind the existing method signatures**:
   - when `AGENT_PLATFORM_API_URL` **and** a PAT are present in the environment, resolve through
     `hosted_client.get_org_runtime_config`, caching the result for the life of the process/run
     (a run is short-lived — a simple dict cache keyed by `org_id` is enough; no TTL);
   - otherwise read `config/tenants.json` exactly as today.
   - `lookup_by_repo` / `lookup_by_installation` / `lookup_by_ado_project` on the hosted path:
     resolve `repo → org_id` via a hosted lookup (the `find_repo_connections_by_remote_url` /
     installation-id path already exists server-side — add a thin endpoint or extend the
     runtime-config one to accept a repo/installation query), then fetch that org's config.
4. Leave the fail-loud validation to task 03 — this task just makes both sources work.

## Evaluation Criteria

- [ ] `uv run pytest` ≥ baseline; new endpoint + dual-source tests pass
- [ ] With `AGENT_PLATFORM_API_URL` unset, every existing `TenantRegistry` test passes unchanged
      (file path is the default)
- [ ] With it set (pointed at a test server), `lookup_by_repo` / `lookup_by_installation` /
      `lookup_by_tenant_id` return a `TenantConfig` built from the hosted store
- [ ] The endpoint response contains no `*_uri` / `*_arn` / `*_project` value that is a resolved
      secret — only the reference; a caller with the wrong org's PAT gets `403`
- [ ] `git grep` shows **no** change to any `TenantRegistry` public method signature and no
      change at any call site
- [ ] A second `lookup_*` call in the same process for the same org makes no second HTTP request
      (cache assertion)

## Where the next session starts

Task 03 — fail-loud load and `tenant_id ≡ org_id` validation, on top of both sources.

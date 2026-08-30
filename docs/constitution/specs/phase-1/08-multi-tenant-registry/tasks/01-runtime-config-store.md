# Task 01 — Hosted-DB per-org runtime-config store + onboarding fields

**Spec:** [Multi-Tenant Registry & Scope](../spec-plan.md) · **Unit P7** · [ADR 0065](../../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
**Stream:** `deployment` · **Mode B**

## ⚠️ Before you start

- Read the spec's **§ Start here** and **§ Verified Decisions**, and
  [ADR 0065](../../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
  in full, plus [ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  (secret-store bindings are **references**, never credentials) and
  [ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
  (the `admin` role gates config mutation).
- Read the last two entries of [direction-wedge.md](../../../../../status/direction-wedge.md) and
  `docs/status/deployment.md`'s newest entry.
- Record the test baseline: `uv sync --extra dev --extra monitoring && uv run pytest` — expect
  **280 passed**. Say so if it differs.
- **Decide first, and write the choice into the spec's § Data Changes:** a new `org_runtime_config`
  table (one row per `org_id`) vs. additive columns on `orgs` or `repo_connections`. Default to a
  **new table** unless the columns clearly belong on an existing row — a table keeps the runtime
  concern separate from the identity/onboarding concern and matches how `repo_connections` already
  isolates `cache_config`. This is a seam-adjacent shape choice — if you pick the column-add,
  note why in the impl log.

## Steps

1. Schema. One Alembic revision (next free number — head is `0025`-era after D2/D3/R11). The store
   holds, per `org_id`: `deployment_model` (`A｜B｜A-prime`, default `B`), `cloud_provider`
   (`azure｜aws｜gcp`), the per-cloud secret-store binding **reference** (`key_vault_uri` /
   `secrets_manager_arn` / `secret_manager_project` — exactly one non-null, matching
   `cloud_provider`), `github_installation_id` (nullable int), `ado_organization` / `ado_project`
   (nullable). **No** `codebase_map_uri` / `constitution_uri` — a hosted org's artifacts come from
   the per-run cache (ADR 0015). Add to `db_sqlite.py` and `db_postgres.py` schema blocks and to
   the Alembic `upgrade`/`downgrade`.
2. Store functions in **both** backends: `get_org_runtime_config(conn, org_id)`,
   `upsert_org_runtime_config(conn, org_id, ...)`. Mirror the existing `repo_connections` helpers'
   shape and the `org_id`-scoped query pattern.
3. Write path in `agent_monitoring/api.py`: `PUT /api/orgs/{org_id}/runtime-config`, **admin-only**
   (reuse the existing admin-role dependency the config routes already use — see S1 / phase-b/10).
   Validate: `cloud_provider` matches which binding field is set; `deployment_model` in the literal
   set. Reject a plaintext-looking secret in a binding field (a binding is a URI/ARN, not a token).
4. Onboarding UI: add the fields to the existing connect-a-repo / org-settings view in
   `agent_monitoring/frontend/src/`. Admin-only controls; non-admins see the values read-only
   (ADR 0037 display-open pattern).
5. Do **not** wire the runtime to read this yet — that is task 02. This task only makes the store
   exist and be writable.

## Evaluation Criteria

- [ ] `uv run pytest` ≥ baseline (280); new store/route tests pass (K7 granted at synthesis)
- [ ] `alembic upgrade head` then `alembic downgrade -1` both succeed against a SQLite copy with
      existing rows — no row loss (`uv run alembic -c agent_monitoring/alembic.ini …` or the
      project's migration test harness)
- [ ] `PUT /api/orgs/{id}/runtime-config` as a non-admin member → `403`; as an admin → `200` and
      the row round-trips through `get_org_runtime_config`
- [ ] A request with `cloud_provider="aws"` but only `key_vault_uri` set → `422`/`400`
- [ ] No column in the new store can hold a resolved secret — only a binding reference; assert in
      a test with an obviously-a-token value
- [ ] `db_sqlite.py` and `db_postgres.py` schemas are identical in column set for the new store

## Where the next session starts

Task 02 — the read endpoint and `TenantRegistry` dual-source. It needs this store populated for at
least one non-`local` org in a fixture.

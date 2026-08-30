# R6 · tasks/01 — Read-only cloud-query foundation (AWS + GCP adapters, one dispatch)

## ⚠️ Before you start

- Read the spec plan's *Decisions* (VD1–VD3) and *Review Notes*. Read
  `agent_core/integrations/azure_resource_query.py` **in full** — it is the exact pattern to
  mirror (lazy SDK import inside the function, one `list` call, named `ValueError` on missing
  creds). Read `agent_core/secrets.py::SecretResolver._resolve_aws` and `_resolve_gcp`.
- **This task writes no agent and no CLI change.** Adapters + dispatch + extras + one test only.
  If you start editing `agent_core/agents/` or `cli.py`, stop — that is `tasks/02`.
- Record the `uv run pytest` baseline before the first edit. Expected: **161 passed** (the working
  tree carries the uncommitted phase-b/20 tests).
- K7: you may add the one read-only grep test named below (VD2) — it is an acceptance criterion, not
  net-new coverage. No other tests without asking.

## Steps

1. **`agent_core/integrations/cloud_query.py`** — move `LiveResource` here (re-export from
   `azure_resource_query.py` for back-compat so phase-4/02 imports still resolve). Add
   `query_live_resources(tenant_env, resolver=None) -> list[LiveResource]` that dispatches on
   `tenant_env.cloud_provider` to the Azure / AWS / GCP adapter and raises `ValueError` for an
   unset/unknown provider.
2. **`agent_core/integrations/aws_resource_query.py`** — `query_live_resources_aws(tenant_env,
   resolver=None)`. Resolve `aws-access-key-id` / `aws-secret-access-key` / `aws-region` (env vars
   `AGENT_AWS_ACCESS_KEY_ID` / `AGENT_AWS_SECRET_ACCESS_KEY` / `AGENT_AWS_REGION`, else the tenant
   secret store). Lazy `import boto3`; call **`resourcegroupstaggingapi` `get_resources`** (paginate);
   map each ARN to `LiveResource(resource_type=<service:resource-type from the ARN>,
   symbolic_name=<resource name from the ARN>)`. Sort deterministically. Named `ImportError` telling
   the operator to `uv sync --extra aws-mgmt`; named `ValueError` on missing creds.
3. **`agent_core/integrations/gcp_resource_query.py`** — `query_live_resources_gcp(tenant_env,
   resolver=None)`. Resolve GCP creds (`AGENT_GCP_*` / tenant store) + the project from
   `tenant_env.gcp.secret_manager_project` or a new resolve of `gcp-project-id`. Lazy
   `from google.cloud import asset_v1`; call **`AssetServiceClient.list_assets`** (content type
   RESOURCE) or `search_all_resources`; map `asset.asset_type` → `resource_type`, the short name →
   `symbolic_name`. Named `ImportError` → `uv sync --extra gcp-mgmt`; named `ValueError` on missing
   creds/project.
4. **`pyproject.toml`** — add `aws-mgmt = ["boto3>=1.34"]` and `gcp-mgmt =
   ["google-cloud-asset>=3.25"]` to `[project.optional-dependencies]`, alongside `azure-mgmt`.
   `uv sync --extra dev --extra monitoring` still resolves (do **not** add them to `dev`).
5. **`tests/agent_core/test_cloud_query_readonly.py`** (VvD2) — one test that opens each of the
   three `*_resource_query.py` files and asserts a regex for
   `create_|update_|delete_|put_|begin_|modify_|start_|stop_|terminate_` finds **nothing**; plus a
   dispatch test that `query_live_resources` routes a stub `TenantEnvironment` per `cloud_provider`
   (monkeypatch each adapter to a sentinel).

## Evaluation Criteria

1. `uv run python -c "from agent_core.integrations.cloud_query import query_live_resources,
   LiveResource; from agent_core.integrations.azure_resource_query import LiveResource as L2;
   print(LiveResource is L2)"` → `True` (no import break for phase-4/02).
2. `uv run pytest tests/agent_core/test_cloud_query_readonly.py -q` → passes; the grep assertion is
   real (temporarily add `client.create_bucket(` to `aws_resource_query.py` → the test **fails** →
   revert).
3. `grep -nE "create_|update_|delete_|put_|begin_|modify_|start_|stop_|terminate_"
   agent_core/integrations/{aws,gcp,azure}_resource_query.py` → no match.
4. `uv run python -c "import agent_core.integrations.aws_resource_query,
   agent_core.integrations.gcp_resource_query"` → exits 0 **without** boto3 / google-cloud-asset
   installed (imports are lazy).
5. Each adapter, called with a `TenantEnvironment` missing its cloud sub-model, raises `ValueError`
   with the credential names in the message (unit-tested).
6. `uv run pytest` → **161 passed** (baseline unchanged apart from the +1 file above) · `uv sync
   --extra dev --extra monitoring` exits 0.
7. `agent_core/agents/` and `agent_core/cli.py` are **unchanged** (`git diff --stat`).

## Where tasks/02 picks up

`tasks/02` builds `InfrastructureAgent` on top of `cloud_query.query_live_resources`, adds the
`--cloud` / `--question` CLI surface, and wires the Activity digest.

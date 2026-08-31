# A6 · tasks/03 — GCP Error Reporting + Cloud Logging adapter

## ⚠️ Before you start

- `tasks/01`–`02` are done: Azure Monitor and CloudWatch adapters exist and are green. Read
  `agent_core/integrations/gcp_resource_query.py` **in full** before writing anything — this
  adapter's credential pattern (Application Default Credentials, project resolved from
  `AGENT_GCP_PROJECT_ID` or `tenant_env.gcp.secret_manager_project`, `google-cloud-asset` lazy
  import) is exactly what to mirror, applied to `google-cloud-logging` /
  `google-cloud-error-reporting` instead.
- This task adds **one** provider branch. No new `TenantEnvironment` field — reuse
  `gcp.secret_manager_project` for the project id, exactly as `gcp_resource_query.py` already
  does, per VD2.
- No inbound receiver, no CLI change, no `IncidentLearningAgent` wiring (ADR 0072).
- Record the `uv run pytest` baseline before the first edit (state `tasks/02`'s post-task count).
- K7: only the fixture test and the read-only-test extension below.

## Steps

1. Add `agent_core/integrations/observability/gcp_errors.py`: one function issuing a single bounded
   Error Reporting `listEvents` (or Cloud Logging `list_log_entries`, filtered to one error group
   and time window) call for one incident's detail. Credentials: Application Default Credentials,
   project resolved the same way `gcp_resource_query.py` resolves it (`gcp-project-id` via
   `SecretResolver`, falling back to `tenant_env.gcp.secret_manager_project`).
2. Lazy-import `google.cloud.errorreporting` / `google.cloud.logging` inside the function;
   `ImportError` names `uv sync --extra gcp-observability`.
3. Split into `_map_response(raw: dict) -> ObservabilitySignal` and the thin SDK-calling function.
   Record one realistic response under
   `tests/fixtures/observability/gcp/sample_query_result.json`; unit-test `_map_response` against
   it.
4. Wire `"gcp"` into `query_observability`'s dispatch.
5. Extend `test_observability_readonly.py`'s adapter-file list to include `gcp_errors.py`.
6. Add the `gcp-observability` extra to `pyproject.toml` (`google-cloud-logging`,
   `google-cloud-error-reporting`).

## Evaluation Criteria

- [ ] `query_observability("gcp", "<fixture incident id>")`, run against the recorded fixture (no
      live call), returns an `ObservabilitySignal`.
- [ ] `import agent_core.integrations.observability` succeeds with `google-cloud-logging` and
      `google-cloud-error-reporting` **not** installed.
- [ ] `test_observability_readonly.py` now parametrizes over `[azure_monitor.py, cloudwatch.py,
      gcp_errors.py]` and fails if any of the three gains a mutation-verb method name.
- [ ] The Azure and AWS branches/fixture tests from `tasks/01`–`02` are unchanged and still pass.
- [ ] No new `TenantEnvironment` field was added by this task.
- [ ] `uv run pytest` passes at or above `tasks/02`'s post-task count.

## Out of scope for this task

- Supabase adapter (`tasks/04`).
- Any change to `base.py`'s three types or `to_postmortem_dict()`'s key set.
- Any inbound webhook route.

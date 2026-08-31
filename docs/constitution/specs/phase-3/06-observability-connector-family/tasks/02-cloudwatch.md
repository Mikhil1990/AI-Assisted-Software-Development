# A6 · tasks/02 — CloudWatch adapter (Logs Insights + Metrics)

## ⚠️ Before you start

- `tasks/01` is done: `base.py`, the frozen dispatch, and the Azure Monitor adapter exist and are
  green. Read `agent_core/integrations/observability/azure_monitor.py` and
  `agent_core/integrations/aws_resource_query.py` **in full** before writing anything — this
  adapter mirrors both: Azure's task-01 split (`_map_response` / SDK-calling function / fixture
  test) applied to AWS's credential pattern (`region`/`access_key`/`secret_key`/`session_token`
  via `SecretResolver`, `boto3` lazy-imported).
- This task adds **one** provider branch to the existing dispatch — it does not touch the Azure
  branch, `base.py`'s types, or the read-only test's structure beyond appending to its parametrize
  list.
- No inbound receiver, no CLI change, no `IncidentLearningAgent` wiring (ADR 0072 — out of scope
  for the whole spec, not just this task).
- Record the `uv run pytest` baseline before the first edit (should be `tasks/01`'s post-task
  count — state it before starting).
- K7: only the fixture test and the read-only-test extension below. No other tests without asking.

## Steps

1. Add `agent_core/integrations/observability/cloudwatch.py`: one function issuing a single bounded
   Logs Insights query (or a CloudWatch Metrics `get_metric_data` call for a metric-shaped alert —
   pick whichever the fixture below models; do not build both query shapes in this task) for one
   alarm's detail window. Credentials via `SecretResolver` for `aws-region`/`aws-access-key-id`/
   `aws-secret-access-key`/`aws-session-token`, exactly as `aws_resource_query.py` resolves them.
   No new `TenantEnvironment` field (VD2) — the log group / metric namespace is named by the alert
   payload's `alert_ref`, not stored per-tenant.
2. Lazy-import `boto3` inside the function; `ImportError` names `uv sync --extra
   aws-observability`.
3. Split into `_map_response(raw: dict) -> ObservabilitySignal` and the thin `boto3`-calling
   function. Record one realistic Logs Insights (or Metrics) response under
   `tests/fixtures/observability/aws/sample_query_result.json`; unit-test `_map_response` against
   it.
4. Wire `"aws"` into `query_observability`'s dispatch (replace its current `ValueError` branch for
   `aws` with a real call to this adapter).
5. Extend `test_observability_readonly.py`'s adapter-file list to include `cloudwatch.py`.
6. Add the `aws-observability` extra to `pyproject.toml` (`boto3`).

## Evaluation Criteria

- [ ] `query_observability("aws", "<fixture alarm id>")`, run against the recorded fixture (no live
      call), returns an `ObservabilitySignal`.
- [ ] `import agent_core.integrations.observability` succeeds with `boto3` **not** installed.
- [ ] `test_observability_readonly.py` now parametrizes over `[azure_monitor.py, cloudwatch.py]`
      and fails if either file gains a mutation-verb method name.
- [ ] The Azure branch and its fixture test from `tasks/01` are unchanged and still pass.
- [ ] No new `TenantEnvironment` field was added by this task (grep the diff against
      `agent_core/models/tenant.py` — it should not appear).
- [ ] `uv run pytest` passes at or above `tasks/01`'s post-task count.

## Out of scope for this task

- GCP or Supabase adapters (`tasks/03`–`04`).
- Any change to `base.py`'s three types or `to_postmortem_dict()`'s key set.
- Any inbound webhook route.

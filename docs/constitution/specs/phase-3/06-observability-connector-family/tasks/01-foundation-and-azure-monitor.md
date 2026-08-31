# A6 · tasks/01 — Foundation (`base.py` + dispatch) and the Azure Monitor / App Insights adapter

## ⚠️ Before you start

- Read the spec plan's **Verified Decisions** (VD1–VD4) and **Review Notes** in full. Read
  `agent_core/integrations/cloud_query.py` and `agent_core/integrations/azure_resource_query.py`
  **in full** — this task's dispatch and adapter are the same shape, one level deeper (a
  response-mapping function, not just a pass-through).
- Read `agent_core/agents/incident_learning.py::_parse_postmortem` and
  `agent_core/context/context_bus.py::IncidentRecord` before writing `base.py` — VD1's dict shape
  is not negotiable in this task.
- **This task ships no inbound receiver, no CLI change, no wiring into `IncidentLearningAgent`.**
  If you find yourself editing `agent_core/agents/`, `cli.py`, or anything under
  `cloud_deployment/`, stop — that is out of scope for all of A6 (ADR 0072), not deferred to a
  later task.
- Record the `uv run pytest` baseline before the first edit. Expected: **341 passed**.
- K7: you may add the fixture test and the read-only grep test named in Evaluation Criteria below —
  they are acceptance criteria, not net-new coverage. No other tests without asking.

## Steps

1. Create `agent_core/integrations/observability/__init__.py` and
   `agent_core/integrations/observability/base.py` with `ErrorEvent`, `LogWindow`,
   `ObservabilitySignal` per the spec's *Contracts* section, including
   `ObservabilitySignal.to_postmortem_dict()`.
2. Add the frozen dispatch `query_observability(provider, alert_ref, resolver=None)` (in
   `base.py` or a sibling `dispatch.py` — pick one and match `cloud_query.py`'s single-file
   pattern if you keep it to one file). Dispatch on `provider in {"azure", "aws", "gcp",
   "supabase"}`; `ValueError` naming all four for anything else, even though only `"azure"` has an
   adapter yet.
3. Add `agent_core/integrations/observability/azure_monitor.py`: one function that issues a single
   bounded KQL query against Log Analytics for one alert's detail window, using
   `tenant_env.azure.log_analytics_workspace_id` (the new field — add it to `AzureEnvironment` in
   `agent_core/models/tenant.py`) and `SecretResolver` for `azure-tenant-id`/`azure-client-id`/
   `azure-client-secret` (reuse the exact resolve calls `azure_resource_query.py` makes — same
   credential, different SDK). Lazy-import `azure.monitor.query` inside the function; `ImportError`
   names `uv sync --extra azure-observability`.
4. Split the adapter into a pure `_map_response(raw: dict) -> ObservabilitySignal` function and the
   thin SDK-calling function that produces `raw`. Record one realistic KQL response under
   `tests/fixtures/observability/azure/sample_query_result.json` and unit-test `_map_response`
   against it — no live call, no mocked SDK client needed for this test.
5. Add `tests/agent_core/test_observability_readonly.py`, parametrized (Track C style) over the
   adapter file list — for this task, just `[azure_monitor.py]` — asserting no mutation-verb-shaped
   method name appears in the file.
6. Add the `azure-observability` extra to `pyproject.toml` (`azure-identity`,
   `azure-monitor-query`).

## Evaluation Criteria

- [ ] `ObservabilitySignal(...).to_postmortem_dict()` returns exactly the keys `title`, `date`,
      `severity`, `summary`, `body`, `files` — no `commit` key, verified by `set(d.keys())`.
- [ ] `query_observability("azure", "<fixture alert id>")`, run against the recorded fixture (no
      live call, no network), returns an `ObservabilitySignal`.
- [ ] `query_observability("nope", "x")` raises `ValueError` whose message names `azure`, `aws`,
      `gcp`, and `supabase`.
- [ ] `import agent_core.integrations.observability` succeeds with `azure-monitor-query` **not**
      installed (no adapter is imported at package-init time).
- [ ] `test_observability_readonly.py` fails if a mutation-verb method name is inserted into
      `azure_monitor.py` (verify by temporarily inserting one and confirming the test fails, then
      removing it — do not leave the mutation in).
- [ ] `uv run pytest` passes at or above 341.

## Out of scope for this task (do not drift into it)

- Any second provider adapter (`tasks/02`–`04`).
- Any inbound webhook route (ADR 0072, out of scope for the whole spec).
- Wiring `IncidentLearningAgent` to call `query_observability` (A2's job, not A6's).

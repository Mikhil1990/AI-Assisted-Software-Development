# A6 · tasks/04 — Supabase logs/errors adapter and family finalization

## ⚠️ Before you start

- `tasks/01`–`03` are done: Azure Monitor, CloudWatch, and GCP Error Reporting adapters exist and
  are green. This is the last task in the chain — it also finalizes the family-wide read-only test
  and closes out the spec.
- Supabase is **scoped to logs and error queries only** (ADR 0068's explicit exclusion —
  Supabase as a general application-database connector is a separate, unqueued future unit). Do
  not build anything beyond a bounded log/error query.
- Reuses the existing `supabase` extra (`psycopg[binary]`) — **do not add a new extra** for this
  adapter; that would contradict VD2.
- No inbound receiver, no CLI change, no `IncidentLearningAgent` wiring (ADR 0072).
- Record the `uv run pytest` baseline before the first edit (state `tasks/03`'s post-task count).
- K7: only the fixture test and the finalized read-only test below.

## Steps

1. Add `agent_core/integrations/observability/supabase_logs.py`: one function issuing a single
   bounded Postgres query (via `psycopg`) against Supabase's log/error tables for one incident's
   detail window. Credentials via `SecretResolver` only — name the exact secret keys used (e.g.
   `supabase-db-url` or equivalent) and follow the existing `supabase` extra's connection pattern
   used elsewhere in this repo (check `agent_core/secrets.py` / `agent_monitoring/db_postgres.py`
   for the established `psycopg` connection idiom before inventing a new one).
2. Lazy-import `psycopg` inside the function; `ImportError` names `uv sync --extra supabase`.
3. Split into `_map_response(raw) -> ObservabilitySignal` and the thin query-calling function.
   Record one realistic row set under
   `tests/fixtures/observability/supabase/sample_query_result.json`; unit-test `_map_response`
   against it.
4. Wire `"supabase"` into `query_observability`'s dispatch. Every one of the four `ValueError`
   branches from `tasks/01` is now a real adapter call.
5. Finalize `test_observability_readonly.py`: parametrize over all four adapter files
   (`azure_monitor.py`, `cloudwatch.py`, `gcp_errors.py`, `supabase_logs.py`) in one file list,
   mirroring `tests/agent_core/test_cloud_query_readonly.py`'s `_QUERY_MODULES` structure exactly.
6. Update `docs/constitution/product/map/` per the docs-sync hook's named sections for the new
   package, module edges, and the `AzureEnvironment` field added in `tasks/01`.
7. Flip this spec's **Status** line to `built`, append the `docs/status/agent-context.md` (or the
   phase-3 implementation log, per §2.3.1) dated entry, and regenerate the status rollups.

## Evaluation Criteria

- [ ] `query_observability("supabase", "<fixture ref>")`, run against the recorded fixture (no live
      call), returns an `ObservabilitySignal`.
- [ ] `import agent_core.integrations.observability` succeeds with `psycopg` **not** installed.
- [ ] `test_observability_readonly.py` parametrizes over all four adapter files and fails if any
      gains a mutation-verb method name (`INSERT`/`UPDATE`/`DELETE` SQL keywords included in the
      Supabase adapter's case, not just Python method names — extend the regex/check accordingly
      and note the extension in the PR/commit).
- [ ] `pyproject.toml` gained **no new extra** for Supabase (`supabase` is reused, diff should show
      only `azure-observability`, `aws-observability`, `gcp-observability` as new across the whole
      spec).
- [ ] All three prior adapters' fixture tests still pass unchanged.
- [ ] `agent_core.integrations.observability` has zero HTTP routes, zero `FastAPI` router
      registrations, and zero files under `cloud_deployment/` (grep confirms it).
- [ ] `uv run pytest` passes at or above `tasks/03`'s post-task count.
- [ ] The spec-plan's Status line reads `built` with today's date and this task's test count.

## Out of scope for this task

- Any inbound webhook route or `IncidentLearningAgent` wiring — those remain A2's job
  (ADR 0072), not something this "final" task should pull forward just because it is closing out
  the spec.

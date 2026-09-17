# Spec Plan: The observability connector family

**Unit:** A6 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) (the observability

**Status:** `built` · 2026-09-01 · unit A6 · tests 377 · stream `agent-context` ·
[ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md),
[ADR 0072](../../../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md).
All four tasks built and verified 2026-09-01. `tasks/01` (`base.py` three types +
`to_postmortem_dict`, frozen `query_observability` dispatch, Azure Monitor / App Insights KQL
adapter, read-only grep test, `azure-observability` extra, `AzureEnvironment.log_analytics_workspace_id`).
`tasks/02` (CloudWatch `filter_log_events` adapter, `aws` dispatch branch, `aws-observability`
extra). `tasks/03` (GCP Error Reporting `gcp_errors.py` — `ErrorStatsServiceClient.list_events`
adapter, `gcp` dispatch branch, `gcp-observability` extra). `tasks/04` (Supabase `supabase_logs.py`
— one read-only parameterized `SELECT` via `psycopg`, `supabase` dispatch branch reusing the
existing `supabase` extra, fixture + `_map_response`, family-wide read-only test finalized over
all four adapters with an added SQL-mutation-statement check). Ships no inbound receiver (ADR 0072).

---

## Start here

The observability connector family provides a frozen dispatch function `query_observability` with thin, read‑only adapters for Azure Monitor, CloudWatch, GCP Error Reporting/Logging, and Supabase logs. Each adapter returns one of three normalized types (`ErrorEvent`, `LogWindow`, `ObservabilitySignal`) that can be converted to the exact dict shape expected by `IncidentLearningAgent`. No inbound webhook receiver is shipped in this unit – the first live route lives in unit A2. All adapters are tested against recorded provider‑response fixtures and a consolidated read‑only grep test. New extras (`azure-observability`, `aws-observability`, `gcp‑observability`) are added and `AzureEnvironment` gains an optional `log_analytics_workspace_id` field.

---

## Review Notes

Regressions that pass a naive reading of the Success Criteria — read these before reviewing.

1. **A `to_postmortem_dict()` that includes a fabricated `commit` key is wrong even if empty
   string.** `IncidentLearningAgent` treats a present-but-empty `commit` differently from an absent
   one only at the `str(data.get("commit") or "")` call site today, so this happens not to break —
   but the type contract is "no key," not "empty key." Check the actual dict, not just downstream
   behavior.
2. **An adapter that calls the live SDK inside its unit test is a regression even if the test
   passes once.** The whole point of VD3 is a fixture-only test path; a test that happens to have
   working credentials in CI and calls out anyway defeats "verifiable without a live cloud
   account."
3. **A dispatch function that imports all four SDKs at module load time breaks the whole
   "importing the package never requires any of them" guarantee**, even if every extra happens to
   be installed in the dev environment. Import errors must only surface inside the branch that
   needs that provider, exactly like `cloud_query.query_live_resources`.
4. **Any file under `agent_core/integrations/observability/` that opens an HTTP route, a
   `FastAPI` router, or a `cloud_deployment/` adapter is out of scope** (ADR 0072) — even a "just a
   stub for A2 to fill in later" one. Flag it and stop rather than merge it.
5. **A new `TenantEnvironment` field beyond `AzureEnvironment.log_analytics_workspace_id`
   (VD2) is scope creep**, not a helpful extra — AWS and GCP were deliberately kept to existing
   fields; adding one "just in case" for symmetry reopens a decision this session closed.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD2 | New extras `azure-observability` (`azure-identity` + `azure-monitor-query`), `aws-observability` (`boto3`), `gcp-observability` (`google-cloud-logging` + `google-cloud-error-reporting`), mirroring Track C's one-extra-per-capability convention even where packages overlap with `*-mgmt`/`*-secrets`. Supabase reuses the existing `supabase` extra (`psycopg[binary]`) unchanged. `AzureEnvironment` gains `log_analytics_workspace_id: Optional[str]`; no other new `TenantEnvironment` fields | Session 2026-09-01, rejected collapsing into `*-mgmt` extras (a customer wanting only observability would otherwise pull in resource-management SDKs) |

## Success Criteria

- `agent_core.integrations.observability.base.ObservabilitySignal(...).to_postmortem_dict()`
  returns a dict with exactly the keys `_parse_postmortem` produces (`title`, `date`, `severity`,
  `summary`, `body`, `files`) and no `commit` key.
- `query_observability("azure", ...)`, `("aws", ...)`, `("gcp", ...)`, `("supabase", ...)` each
  return an `ObservabilitySignal` when called against that adapter's recorded fixture, with no
  network call made during the test.
- `query_observability("unknown-provider", ...)` raises `ValueError` naming the accepted providers.
- Importing `agent_core.integrations.observability` (the package, not a specific adapter module)
  succeeds with **none** of `azure-monitor-query`, `boto3`, `google-cloud-logging`,
  `google-cloud-error-reporting` installed.
- The consolidated read-only grep test fails if any adapter file references a mutation-verb-shaped
  method name (`create_`, `update_`, `delete_`, `put_`, `start_`, …), matching
  `test_cloud_query_readonly.py`'s pattern.
- `uv run pytest` passes at or above the recorded baseline after each task.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.

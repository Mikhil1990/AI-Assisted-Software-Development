# Spec Plan: The observability connector family

**Phase:** 3 — Production Diagnostics & Remediation (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** A6 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) (the observability
connector family)
**Depends on:** [phase-3/01](../01-incident-learning-agent/spec-plan.md) (`IncidentLearningAgent`,
`_parse_postmortem`, `IncidentRecord` — the shape this family normalizes onto) ·
[phase-b/21](../../phase-b/21-cloud-query-foundation/spec-plan.md) / unit R6 (`cloud_query.py`, the
adapter pattern this family copies)
**Enables:** [phase-3/03](../03-incident-alert-ingestion/spec-plan.md) (unit A2, the inbound alert
route — customer-driven, does not gate this spec) · [phase-3/04](../04-frontend-error-digest/spec-plan.md)
(unit A3, the prod UX error digest — on hold, does not gate this spec)
**Governing ADRs:** [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(the family shape — read in full before this spec) · [ADR 0072](../../../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md)
(A6 ships no receiver)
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

- **What this delivers, in one sentence:** a frozen dispatch entry point, `query_observability`,
  over four thin read-only per-provider adapters (Application Insights/Azure Monitor, CloudWatch,
  GCP Error Reporting + Cloud Logging, Supabase logs/errors), each returning one of three
  normalized types in `base.py` that a bounded enrichment query fills in on receipt of an inbound
  alert — with no inbound receiver anywhere in this unit.
- **Read before writing anything:** [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
  in full, [ADR 0072](../../../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md),
  [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
  (the enqueue-then-enrich topology this family's *caller* will use — A6 itself has no queue),
  `agent_core/integrations/cloud_query.py` and `agent_core/integrations/azure_resource_query.py`
  **in full** — the exact adapter pattern to mirror (frozen dispatch, lazy SDK import inside the
  function, named `ValueError` on missing creds, `ImportError` naming the extra),
  `agent_core/agents/incident_learning.py::_parse_postmortem` and
  `agent_core/context/context_bus.py::IncidentRecord` — the shape every normalized signal must be
  convertible to, this spec's **Review Notes**, and the last two entries of
  [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **341 passed**
  (2026-09-01, after unit X3). If yours differs, say so before starting.
- **Task split — one adapter group per task, dependency order:** `tasks/01` — `base.py`'s three
  normalized types, the frozen dispatch `query_observability`, the read-only grep test scaffold,
  and the **Azure Monitor / Application Insights** adapter (KQL over Log Analytics). `tasks/02` —
  the **CloudWatch** adapter (Logs Insights + Metrics). `tasks/03` — the **GCP Error Reporting +
  Cloud Logging** adapter. `tasks/04` — the **Supabase** logs/errors adapter and the family-wide
  consolidated read-only test. Each task is independently mergeable; the family works (with fewer
  members) if the chain stops after any task.
- **Out of scope (named so a task does not drift into them):** any inbound webhook route or
  handler (ADR 0072 — that is unit A2, phase-3/03, customer-driven); wiring
  `IncidentLearningAgent.execute` to call this family (A2's job — it owns the enqueue-then-enrich
  worker step that calls `query_observability`); a scheduled/periodic call of any kind (ADR 0068 —
  no component here may poll); Sentry/Datadog/PagerDuty/New Relic/Opsgenie adapters (named
  first-class members of the same interface in ADR 0068, added on demand — not this spec); Supabase
  as a general application-database connector (ADR 0068's explicit exclusion — logs/errors only).

---

## Problem

The reactive arc of the loop — Incident Learning (F2) → Code Correction (F4) — is code-complete
and has no live production input; `IncidentLearningAgent` reads only hand-written
`<repo>/incidents/*.md` postmortems. [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
settled that the missing piece is a connector family, built to the Track C adapter pattern,
push-triggered and pull-enriched, never polled. This spec is that family's Mode A + task
breakdown; no code before this session.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | `base.py`: three normalized types (`ErrorEvent`, `LogWindow`, `ObservabilitySignal`) | ✅ Built | `tasks/01` (commit `c78732a`). See *Verified Decisions* VD1. |
| 2 | Frozen dispatch `query_observability(provider, ...)` | ✅ Built | `tasks/01`; all four branches (`azure`/`aws`/`gcp`/`supabase`) live as of `tasks/04` |
| 3 | Azure Monitor / Application Insights adapter (KQL) | ✅ Built | `tasks/01` — `query_workspace` over Log Analytics |
| 4 | CloudWatch adapter (Logs Insights + Metrics) | ✅ Built | `tasks/02` — `filter_log_events` (Logs path; `start_query` avoided for the read-only grep) |
| 5 | GCP Error Reporting + Cloud Logging adapter | ✅ Built | `tasks/03` — `ErrorStatsServiceClient.list_events` (Error Reporting read path; the write-capable `error_reporting.Client` deliberately not imported) |
| 6 | Supabase logs/errors adapter | ✅ Built | `tasks/04` — `supabase_logs.py`, one read-only `SELECT` via `psycopg` (`conn.read_only = True`), reuses the `supabase` extra |
| 7 | One consolidated read-only grep test over the whole family | ✅ Built | `tasks/04` — `test_observability_readonly.py` parametrizes all four adapter files over both the Python mutation-verb check and an added SQL-mutation-statement check |
| 8 | Recorded raw-response fixtures + a pure mapper function per adapter | ✅ Built | `tasks/04` — `supabase/sample_query_result.json` + `_map_response` complete the set. See VD3 |
| 9 | Inbound receiver of any kind | — | **Explicitly out of scope** — [ADR 0072](../../../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md) |

## Existing System Fit

| Concern | Existing module | What you reuse |
|---|---|---|
| Frozen dispatch precedent | `agent_core/integrations/cloud_query.py::query_live_resources` | Dispatch on a tenant/provider field, `ValueError` on unknown provider, per-provider import deferred to inside the branch |
| Adapter thickness precedent | `agent_core/integrations/azure_resource_query.py` | Lazy SDK import inside the function, `SecretResolver`-only credentials, named `ValueError`/`ImportError` with the exact `uv sync --extra …` remediation |
| Read-only grep test precedent | `tests/agent_core/test_cloud_query_readonly.py` | Parametrize a mutation-verb regex over the adapter file list; extend the list, not the pattern, per task |
| Credentials | `agent_core/secrets.py::SecretResolver.resolve(name, env_var=None, tenant_env=None)` | Reuse; do not re-invent. New tenant fields only where VD2 names one |
| Tenant environment | `agent_core/models/tenant.py::TenantEnvironment` | `AzureEnvironment` gains one new optional field (VD2); AWS/GCP adapters reuse existing fields, mirroring how R6's AWS/GCP adapters already do |
| Normalization target | `agent_core/agents/incident_learning.py::_parse_postmortem`, `agent_core/context/context_bus.py::IncidentRecord` | The dict shape (`title`, `date`, `severity`, `summary`, `body`, `files`, `commit`) every `ObservabilitySignal` must be convertible to — see VD1 |
| Enqueue-then-enrich topology (for A2 to reuse, not built here) | [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) | A2's future worker step calls `query_observability` for one incident's detail — A6 supplies the call, not the queue |

---

## Functional Behavior (proposed)

```
(a future A2 receiver, out of scope here) enqueues a thin alert payload
  → worker step calls query_observability(provider, alert_ref) -> ObservabilitySignal
      → dispatch to the per-provider adapter
      → adapter issues ONE bounded read query (KQL / Logs Insights / Cloud Logging / Postgres)
      → adapter maps the raw response to ObservabilitySignal via a pure _map_response() function
  → ObservabilitySignal.to_postmortem_dict() -> the exact dict shape _parse_postmortem() returns
  → (a future consumer, out of scope here) feeds it wherever a postmortem dict is consumed today
```

Nothing in this diagram is a periodic loop. Every arrow left of `query_observability` is another
unit's job.

---

## Contracts (proposed)

`base.py` (new module, `agent_core/integrations/observability/base.py`):

```python
@dataclass(frozen=True)
class ErrorEvent:
    signature: str            # stable grouping key across occurrences
    message: str
    service: str
    severity: str
    occurred_at: str          # ISO 8601
    count: int                # occurrences in the query window
    external_id: str          # provider's own alert/incident id
    source_provider: str      # "azure" | "aws" | "gcp" | "supabase"
    stack_trace: Optional[str] = None

@dataclass(frozen=True)
class LogWindow:
    lines: List[str]
    since: str                # ISO 8601
    until: str                # ISO 8601
    source_provider: str

@dataclass(frozen=True)
class ObservabilitySignal:
    title: str
    severity: str
    occurred_at: str          # ISO 8601
    summary: str
    source_provider: str
    external_id: str
    events: List[ErrorEvent] = field(default_factory=list)
    log_window: Optional[LogWindow] = None
    files: List[str] = field(default_factory=list)   # best-effort; may be empty

    def to_postmortem_dict(self) -> Dict[str, Any]:
        """The exact dict shape `_parse_postmortem` returns: title, date, severity,
        summary, body, files. No `commit` key — a live signal has none; a consumer
        with no `files` and no `commit` hits the same blind-spot path a hand-written
        postmortem with neither would."""
```

`query_observability(provider: str, alert_ref: str, resolver: Optional[SecretResolver] = None) ->
ObservabilitySignal` — the frozen dispatch, one call per received alert, never a sweep.

---

## Data Changes

- `agent_core/models/tenant.py::AzureEnvironment` gains one new optional field:
  `log_analytics_workspace_id: Optional[str] = None`. No other `TenantEnvironment` field changes —
  AWS resolves its log group per-query (the alert payload names it); GCP reuses
  `gcp.secret_manager_project`, exactly as R6's GCP adapter already does.
- No new migration, no new table. This unit touches no persisted state.

---

## Risks & Open Questions

- An alert payload's `alert_ref` shape differs per provider (an Azure alert-rule fired-time
  correlation id, a CloudWatch alarm ARN + state-change time, a GCP incident id, a Supabase log
  cursor) — each adapter's `alert_ref` parameter is provider-specific by necessity; this is
  accepted, not a defect, since A2 (whichever provider it targets first) is the only caller and it
  knows which provider it is calling.
- Fixture staleness: a recorded raw-response fixture can drift from what the live API actually
  returns as a provider's schema evolves. Accepted for the same reason Track C accepted it — no
  live cloud account is available to re-record against, and a schema-drift bug surfaces the first
  time A2 or a real org exercises the path, at which point the fixture is updated.

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 1 | `base.py` — three normalized types + `to_postmortem_dict()` | `agent_core/integrations/observability/base.py` (new) | Unit-testable with no adapter written yet |
| 2 | Frozen dispatch | `agent_core/integrations/observability/__init__.py` or `dispatch.py` (new) | Raises `ValueError` for an unknown provider, matching `cloud_query`'s message shape |
| 3 | Azure Monitor / App Insights adapter | `agent_core/integrations/observability/azure_monitor.py` (new), fixture under `tests/fixtures/observability/azure/` | Maps a recorded KQL result to `ObservabilitySignal` with no live call in the test |
| 4 | CloudWatch adapter | `agent_core/integrations/observability/cloudwatch.py` (new), fixture under `tests/fixtures/observability/aws/` | Same, for Logs Insights + Metrics |
| 5 | GCP adapter | `agent_core/integrations/observability/gcp_errors.py` (new), fixture under `tests/fixtures/observability/gcp/` | Same, for Error Reporting + Cloud Logging |
| 6 | Supabase adapter | `agent_core/integrations/observability/supabase_logs.py` (new), fixture under `tests/fixtures/observability/supabase/` | Same, reusing the existing `supabase` extra |
| 7 | Consolidated read-only grep test | `tests/agent_core/test_observability_readonly.py` (new) | Parametrized over all four adapter files by `tasks/04` |
| 8 | Extras | `pyproject.toml` | `azure-observability`, `aws-observability`, `gcp-observability` added; `supabase` extra reused unchanged |

**File-count check:** ~9 new files across four tasks (base, dispatch, 4 adapters, 1 test file, plus
fixtures), roughly 2–3 files per task — inside `99-execution-enforcement.md`'s per-session limit.

---

## Decisions Required Before Implementation

*(none — all closed below)*

## Verified Decisions

| # | Decision | Source |
|---|---|---|
| VD1 | `base.py` defines three types — `ErrorEvent`, `LogWindow`, `ObservabilitySignal` — with `ObservabilitySignal.to_postmortem_dict()` producing exactly `_parse_postmortem`'s dict shape (`title`/`date`/`severity`/`summary`/`body`/`files`), omitting `commit` entirely rather than inventing one | Session 2026-09-01, recommended in favor of a flat single type or reusing `IncidentRecord` directly (rejected: couples `agent_core/integrations` to `agent_core/context`, a dependency Track C's adapters don't have) |
| VD2 | New extras `azure-observability` (`azure-identity` + `azure-monitor-query`), `aws-observability` (`boto3`), `gcp-observability` (`google-cloud-logging` + `google-cloud-error-reporting`), mirroring Track C's one-extra-per-capability convention even where packages overlap with `*-mgmt`/`*-secrets`. Supabase reuses the existing `supabase` extra (`psycopg[binary]`) unchanged. `AzureEnvironment` gains `log_analytics_workspace_id: Optional[str]`; no other new `TenantEnvironment` fields | Session 2026-09-01, rejected collapsing into `*-mgmt` extras (a customer wanting only observability would otherwise pull in resource-management SDKs) |
| VD3 | Each adapter is fixture-tested against a **recorded raw provider-response JSON** file (`tests/fixtures/observability/<provider>/*.json`), split into a pure `_map_response(raw) -> ObservabilitySignal` function tested against the fixture, plus a thin SDK-calling function covered only by the read-only grep test — going one level deeper than Track C's own tests (which monkeypatch the adapter function directly, e.g. `test_infrastructure_agent.py`'s `_FIXTURE` list), because these adapters do real response-mapping Track C's barely do | Session 2026-09-01, per [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s own "fixture-testable against recorded provider responses" language |
| VD4 | A6 ships no inbound receiver of any kind; the first live alert route is unit A2 (phase-3/03), customer-driven | [ADR 0072](../../../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md) |

---

## Constitutional Alignment

- `N9` — no new service; four new modules under an existing package plus one new subpackage,
  mirroring Track C's own file layout.
- `N2` — a code-discovery/grep test only; no graph re-index needed for this spec.
- `A13` / `N3` — every credential resolves through `SecretResolver`; no adapter reads an env var
  directly.
- `K1` — no seam is opened; the family sits entirely inside `agent_core/integrations/`, called by
  future consumers exactly like `cloud_query.query_live_resources` is today.
- `K7` — tests only where this spec's Evaluation Criteria name them (the fixture tests and the
  read-only grep test).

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

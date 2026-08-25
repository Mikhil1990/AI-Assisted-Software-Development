# 0027. Azure Monitor OpenTelemetry provides request telemetry for the hosted dashboard

**Status:** Accepted
**Date:** 2026-08-26

## Context

`infra/dashboard/main.bicep` provisions Application Insights and passes
`APPLICATIONINSIGHTS_CONNECTION_STRING` to the App Service container as an app setting, but nothing
in `agent_monitoring/` ever read it — confirmed by querying `AppRequests` in the linked Log Analytics
workspace for zero rows across 24h. The resource has been provisioned but inert since the hosted
deploy shipped.

This surfaced as a concrete gap during live verification of app.vyomgrid.com: `POST /api/tokens`
returned a 403 CSRF failure, and there was no server-side way to see what headers the browser had
actually sent — only client-side DevTools inspection of one browser session, which could not rule out
that session's own state as the cause (docs/status/backend-ui.md, 2026-08-26 entries).

Wiring in real telemetry adds a new dependency family (`azure-monitor-opentelemetry` and its
OpenTelemetry transitive tree) and app-wide middleware in `agent_monitoring/api.py::create_app` —
K2 (new dependency) and adjacent to K1 in spirit even though request telemetry isn't on the named
seam list, since it now threads through every request in the process.

## Decision

**`agent_monitoring/telemetry.py::configure_azure_monitor` wires `azure-monitor-opentelemetry` (the
current Microsoft-recommended SDK, not the older `opencensus-ext-azure`) into `create_app`, gated
entirely on `APPLICATIONINSIGHTS_CONNECTION_STRING` being set.** When unset — every local/CLI/non-Azure
deployment — the import and configuration are skipped entirely; the dependency sits in the
`monitoring` extra unused. `configure_azure_monitor()` plus `FastAPIInstrumentor().instrument_app(app)`
are the two calls the SDK's own docs specify for a FastAPI app; no custom span/metric code is added on
top.

The same module also carries `configure_debug_capture`, a second and independent env-gated piece:
when `AGENT_MONITORING_DEBUG_CAPTURE` is truthy, a `@app.middleware("http")` handler logs every
request's method, path, and header names/values (secrets redacted — `Cookie` and `Authorization` are
logged as `<redacted>`, everything else including `X-CSRF-Token` logged verbatim since it isn't itself
a bearer credential). This is a temporary diagnostic aid for a specific live-repro window, not a
permanent verbose-logging mode — default off, and meant to be turned off again once the repro is
captured.

### Rejected alternatives

- **`opencensus-ext-azure`.** Works, but Microsoft has moved recommended guidance to
  `azure-monitor-opentelemetry`; picking the deprecated path here would just move the same decision
  to a future session.
- **A custom middleware writing directly to Application Insights via the exporter API**, skipping the
  `configure_azure_monitor()` convenience wrapper. Rejected — more code to maintain for the same
  outcome the SDK's documented entry point already gives for a FastAPI app that has no other
  telemetry pipeline of its own to preserve.

## Consequences

Server-side request telemetry (path, status, duration, exceptions) now reaches Application Insights
whenever the hosted deployment's connection string is set — no behavior change for local/CLI. The
`monitoring` extra grows by one dependency family; every other deployment shape pays only install
size, never runtime cost, since the import is inside the gated function. Debug-capture mode gives a
direct, redacted view into exactly what headers a live browser sends, closing the observability gap
that made the CSRF-mint failure unreproducible last session. Explicitly deferred: no custom spans,
metrics, or sampling configuration beyond the SDK's defaults — if request volume or cost ever
justifies tuning that, it is a separate decision.

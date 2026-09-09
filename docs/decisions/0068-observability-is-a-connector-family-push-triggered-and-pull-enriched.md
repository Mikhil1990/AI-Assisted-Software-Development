# 0068. Observability is a connector family, push-triggered and pull-enriched

**Status:** Accepted
**Date:** 2026-08-31

## Context

The reactive arc of the loop — Incident Learning (F2) → Code Correction (F4) — is code-complete and
has no live production input. `IncidentLearningAgent` reads only `<repo>/incidents/*.md`: someone
must write a postmortem by hand before the loop can run. The two specs that would close that gap
are both stalled — [phase-3/03](../constitution/specs/phase-3/03-incident-alert-ingestion/spec-plan.md)
(live incident ingestion) is `not-built` and deferred, and
[phase-3/04](../constitution/specs/phase-3/04-frontend-error-digest/spec-plan.md) (prod UX error
digest) is `on-hold` — and both stall on the *same* missing piece. phase-3/04 already records the
dependency in prose: *"shares the observability connector."* That connector does not exist, is
owned by neither spec, and has no unit.

Meanwhile Track C solved a structurally identical problem for cloud resources. `cloud_query.py`
(unit R6, [ADR 0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md))
is a **frozen dispatch interface** over thin per-provider adapters (`azure_resource_query.py`,
`aws_resource_query.py`, `gcp_resource_query.py`), each returning one normalized shape, each SDK a
lazy import behind its own `pyproject` extra, read-only by construction and grep-enforced by a single
consolidated test, with credentials resolved through `SecretResolver` + `TenantEnvironment`. That
pattern is proven in this repo and applies directly.

The remaining question was the **trigger**: poll the provider on a schedule, or be notified.

## Decision

**Observability is a connector family under `agent_core/integrations/observability/`, built to the
Track C adapter pattern, and it is push-triggered and pull-enriched — it never polls.**

Three parts:

**1. The family.** A frozen dispatch entry point `query_observability(provider, ...)` over
per-provider adapters, all returning one normalized shape (`ErrorEvent` / `LogWindow` /
`ObservabilitySignal` in `base.py`) **normalized to the existing `incidents/*.md` parse result**, so
`IncidentLearningAgent` consumes a live signal and a hand-written postmortem through the same path.
First members: Application Insights / Azure Monitor (KQL over Log Analytics), CloudWatch (Logs
Insights + Metrics), GCP Error Reporting + Cloud Logging, and Supabase (log drains / Postgres
queries). **The family is broad and open by construction** — Sentry, Datadog, PagerDuty, New Relic
and Opsgenie are first-class members of the same interface, added on demand, not a separate
"someday" category. Each SDK is a lazy import behind its own extra; the family is read-only by
construction with one consolidated no-mutating-call grep test; credentials resolve via
`SecretResolver` + `TenantEnvironment`.

**2. Push-triggered, pull-enriched, never polled.** The trigger is always **inbound**: the
monitoring tool notifies us (an Azure Monitor alert rule, a CloudWatch alarm, a GCP alerting policy,
a Sentry/Datadog webhook). It is not a scheduled sweep, and **no component in this family may run a
periodic poller.** But an alert payload is thin — a rule name, a severity, a resource id, a
timestamp — and carries none of the stack trace, surrounding log lines or request context that
Incident Learning needs. So on receipt, the family makes a **bounded enrichment query** for that one
incident's detail. This is exactly the shape
[ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) already
settled for the ticketing/PR side: **the handler receives and enqueues the payload only; enrichment
runs in the worker.** Observability reuses it rather than inventing a second ingestion topology.

**3. Ownership.** The family is its own unit — **A6**, stream `agent-context` — and it is the shared
substrate its two consumers were both waiting on. phase-3/03 (unit A2) is the inbound alert route;
phase-3/04 (unit A3) is the digest consumer. Both now depend on A6; neither owns it.

**A6 is authorized as a speculative build**, on the same basis as Track C: it is not gated on a
signed org running one of these stacks. Per
[ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) as amended the
external-org counter is a marker, not a brake, and a pull-forward is authorized by an ADR — this is
that ADR.

Rejected: **scheduled polling** — it burns API quota against every connected org continuously to
discover nothing most of the time, and the user's explicit constraint was not to keep calling an
API. Rejected: **event-only, with no enrichment adapter** — the alert payload alone is not
actionable, so the loop would receive incidents it cannot reason about. Rejected: **each consuming
spec builds its own connector** — that is the status quo, and it is why the connector exists in
neither.

## Consequences

- **Easier.** The reactive arc gets a live production input for the first time. A6's adapters are
  fixture-testable against recorded provider responses, so the family is verifiable without a live
  cloud account. A new provider is one file against a frozen interface.
- **A3's scheduler reads stored signals, not the provider.** phase-3/04 is a *scheduled* digest;
  under this ADR its recurring pass aggregates incident signals that were already pushed in and
  persisted — it must not become the poller this decision forbids.
- **Enrichment is a per-incident call, bounded.** One query per received alert, for that incident's
  window. Not a sweep, not a cron.
- **Harder / deferred.** Each customer must configure an alert rule in their own tenant before
  anything arrives — a real onboarding step, and a documentation obligation for X1. The inbound
  route itself is not A6: A6 ships the enrichment substrate and normalized types, and A6's Mode A
  settles whether the first alert route ships with it or with A2.
- **Ruled out.** Supabase here is scoped to **logs and error queries only**; Supabase as a general
  application-database connector is a separate future unit.

## Amendment (2026-09-08) — the credential clause is narrowed by ADR 0079

[ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) made
federated, credential-free resolution the **primary** path for cloud-reading adapters, with
`SecretResolver` + `TenantEnvironment` as the fallback and local-mode path. New members of this family
take a `CloudCredential`, not a resolver string. Push-triggered, pull-enriched, never-polled — the
family's actual decision — is untouched, as is ADR 0072's answer that the first alert route is A2's.

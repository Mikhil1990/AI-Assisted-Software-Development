# 0124. A8 enriches postmortems in place; it does not wait on A2

**Status:** Accepted
**Date:** 2026-09-13
**Unit:** A8 — wire `query_observability` (A6) into the incident path · spec
[phase-3/08](../constitution/specs/phase-3/08-postmortem-observability-enrichment/spec-plan.md) ·
stream `agent-context`
**Builds on:** [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(push-triggered, pull-enriched, never polled), [ADR 0072](0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md)
(A6 ships no receiver; the first live alert route is A2), [ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
(enrichment is a bounded, per-incident pull), [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(credential resolution stays inside each adapter, federated-first).
**K1 record for:** a new dependency edge, `IncidentLearningAgent` → `agent_core.integrations.observability`.
**Closes:** **G3.1** from [the context-sharing audit](../status/context-sharing-audit-2026-09-12.md)
(`query_observability` built, tested, zero production callers).

## Context

A6 (the observability connector family) is built, fixture-tested, and read-only by
construction — and has never been called outside its own test suite. The audit's #1 gap by
value, G3.1, names the reason: *"The push-alert → enrich → learn path is not connected;
incidents enter only as hand-written markdown."*

The obvious wiring — call `query_observability` when a live alert arrives — does not exist to
call from. [ADR 0072](0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md) settled
that A6 ships no inbound receiver of any kind, and the only live alert route is unit **A2**
(spec [phase-3/03](../constitution/specs/phase-3/03-incident-alert-ingestion/spec-plan.md)),
which stays `not-built`, deferred until a customer needs it. A8 cannot be "the push-alert path
plugged into A6" without silently re-deriving A2 under a different name — the unit catalog
already names this as a legitimate possible outcome ("A8 may turn out to be gated on A2").

It is not, once the trigger is separated from the word "push." `IncidentLearningAgent` already
has a trigger that fires on every run of `plan`, `plan-context`, `context`, `correct`, `impact`,
`build`, `dossier` and the PR-review path: it reads `<repo>/incidents/*.md` from disk, once per
invocation, not on a schedule. That read is not a poll — it happens because the postmortem file
already exists, exactly the way [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s
"pull-enriched" half describes an enrichment query firing off an already-known incident, not off
a clock. The missing half is smaller than the alert route: **a postmortem naming which live
signal to pull, and one bounded call when it does.**

## Decision

**`IncidentLearningAgent` makes one bounded `query_observability` call per postmortem that names
a provider, when that postmortem is read — never on a schedule, never sweeping a provider's
event stream. A8 does not wait on A2.**

### 1. Frontmatter carries the reference, not a new ingestion path

Two new optional YAML fields, alongside the existing `files` / `commit`:

```yaml
---
title: Checkout 500s spike
date: 2026-09-10
files:
  - agent_core/checkout.py
observability_provider: azure_monitor   # azure | aws | gcp | supabase
observability_ref: alert-rule-id-1234   # opaque, provider-interpreted (A6's existing alert_ref)
observability_binding: ws-guid-5678     # optional; only Azure Monitor requires a binding today
---
```

`observability_provider` maps to `query_observability`'s existing `provider` argument
(`base.py:66`) — `azure`/`aws`/`gcp` today, `supabase` once A6 grows a fourth dispatch branch (out
of scope here). `observability_ref` maps straight to `alert_ref`, exactly as A6 defined it: "the
CloudWatch Logs log group name," "the GCP Error Reporting group id," an Azure Monitor query
target. Both fields are flat and optional, matching `files`/`commit`'s existing shape — a human
authoring a postmortem is not required to fill either in, and a postmortem with neither behaves
exactly as it does today.

`observability_binding` exists because only one adapter needs it: `query_azure_monitor` hard-requires
`tenant_env.azure.log_analytics_workspace_id` before it will run a KQL query at all
(`azure_monitor.py:93-95`) — a *target*, not a credential. CloudWatch's binding is the `alert_ref`
itself (the log group name); GCP resolves its project via `SecretResolver`/env var with
`tenant_env` only as a fallback. So `observability_binding` is read by the agent only when
`observability_provider: azure_monitor`, and is otherwise ignored — no new field is invented for
AWS or GCP because their adapters do not need one.

### 2. `IncidentLearningAgent` builds its own `TenantEnvironment`, in-process

No org id, no tenant registry lookup, no new plumbing across the eight call sites that construct
a `ContextBus`. `cmd_context`/`cmd_plan_context` (`native.py`) are the plugin-facing, local,
tool-agnostic entry points by design ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md))
— they carry no org/tenant identity today, and giving Incident Learning one would couple a local
run to hosted tenant config for a value the postmortem already states. Instead, when a postmortem
names a provider, the agent constructs the minimal `TenantEnvironment` locally, exactly as
`agent_core/cli/_common.py::_tenant_env_for_cloud` already does for Track C's `--cloud` reads:

```python
TenantEnvironment(
    tenant_id="local",
    cloud_provider="azure",
    azure=AzureEnvironment(log_analytics_workspace_id=data.get("observability_binding")),
)
```

Credentials are untouched — `query_azure_monitor`/`query_cloudwatch`/`query_gcp_errors` already
try `resolve_cloud_credential` first and fall back to `SecretResolver` (env var, then
`tenant_env`-scoped store) per [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md).
`tenant_id="local"` means the federated leg returns `None` (no grant is registered for a
synthetic tenant id) and every call falls through to `SecretResolver`'s env-var path — the same
path a developer running `agent-cli correct` locally already relies on for every other secret.
A hosted job that happens to run this same code inherits nothing extra and loses nothing: the
federated leg was never reachable from a local `tenant_id`, so this is not a regression against
any grant-bearing path, because no such path is being built here.

### 3. Failure is a blind spot, never an exception

`query_observability` raises `ValueError` for a missing/invalid provider or ref, and each adapter
raises its own `ValueError`/`ImportError` when a binding or credential is missing (no SDK
installed, no workspace id, no env var set). `IncidentLearningAgent` catches exactly those and
appends one line to the existing `context.metadata["incident_blind_spots"]` list — the same
mechanism it already uses when a postmortem's `files`/`commit` can't be resolved
(`incident_learning.py:93-98`) — and proceeds without that incident's enrichment. This mirrors
[ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
§5's framing of this agent exactly: *"Incident Learning is deterministic and takes no client...
an absent `incidents/` directory yields an empty list rather than an error."* A missing
credential or an unreachable provider is the same shape of absence, at a narrower scope: one
incident's enrichment is missing, not the whole path.

### 4. The enriched detail lands on a new field, not the summary

`IncidentRecord` (`agent_core/context/context_bus.py:82`) gains:

```python
enrichment: Optional[dict] = None
```

populated with `ObservabilitySignal.to_postmortem_dict()`'s content (`base.py:52` —
`title`/`date`/`severity`/`summary`/`body`/`files`, no `commit` key: a live signal has none) only
when the query succeeds. `IncidentRecord.summary` stays exactly what the human wrote in the
postmortem; `enrichment` is the machine-fetched supplement, kept structurally separate so a
prompt template can render "human account" and "live signal" as two things, and so provenance is
never ambiguous about which one produced which sentence — the same separation
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
draws between an `observed` draft and a human ratification, applied here at agent-to-agent scale
instead of agent-to-human.

### 5. Scope: Azure Monitor first, the dispatch stays open

The task file implements and verifies against `azure_monitor` (the only adapter with a hard
binding requirement to prove the field earns its place) and wires the dispatch generically enough
that `aws`/`gcp` need no further agent-side change — `observability_provider`/`observability_ref`
alone are enough for `query_cloudwatch`/`query_gcp_errors` today. Verifying all three lives with
real fixtures is not required to close G3.1; the *caller* existing at all is the gap this closes.

## Alternatives rejected

- **Wait for A2.** Rejected as the honest fallback, not the answer: it re-derives a live alert
  route this repo has twice deferred (phase-3/03 `not-built`, phase-3/04 `on-hold`) under a new
  name, and leaves A6 unused for another undated interval. The postmortem-triggered path needs
  none of A2's scope (signature verification, webhook packaging, tenant resolution from a payload)
  and closes the actual audit gap — a built connector family with no caller.
- **Thread `org_id`/`tenant_id` through the eight `ContextBus`-constructing call sites and resolve
  `TenantEnvironment` via `TenantRegistry`.** Real plumbing exists for this (`lookup_by_tenant_id`
  already returns a full `TenantConfig.environment`), but it couples every local, tool-agnostic
  invocation of Incident Learning to hosted tenant config for a value (the workspace id) the
  postmortem file already states, for no consumer that needs it yet. If a future need arises for
  Incident Learning to prefer a real federated grant over `SecretResolver`, that is exactly the
  `org_id`-threading change, made then, against a caller that already exists.
- **A generic `observability: {provider, ref, binding, ...}` nested block** instead of three flat
  fields (the option the frontmatter-shape decision considered and rejected in this same session,
  for consistency with `files`/`commit`'s existing flat shape).
- **Fold the enriched detail into `IncidentRecord.summary`.** Rejected for the same reason ADR
  0047 keeps `observed` and ratified text apart: an LLM consumer reading `past_incidents` needs to
  tell a person's account from a live system's, and a concatenated string erases that.

## Consequences

- **Easier.** No new receiver, no new CLI flag, no tenant plumbing. The only new dependency edge
  is `IncidentLearningAgent` → `agent_core.integrations.observability`, and it is read-only by
  construction on both sides (A6's own grep test, and this agent already takes no client).
- **A2, when it ships, is a pure addition.** It enqueues a live alert as a synthetic postmortem
  dict (`ObservabilitySignal.to_postmortem_dict()` already produces that shape) or writes one to
  `incidents/`; this agent's enrichment step then runs on it exactly as it runs on a hand-written
  one that happens to name a provider. Nothing here needs to change when A2 lands.
- **Harder / deferred.** A postmortem author must know their provider's `alert_ref` shape (a KQL
  target, a log group name, an Error Reporting group id) — a documentation gap for whoever writes
  the next postmortem with a live reference, not a code gap.
- **Ruled out.** No scheduled sweep of any kind is added anywhere in this change — [ADR
  0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s boundary
  is untouched. `SecretResolver`/`cloud_credentials` gain no new call sites' worth of contract
  change — every adapter is called exactly as A6 and ADR 0079 already shaped it.

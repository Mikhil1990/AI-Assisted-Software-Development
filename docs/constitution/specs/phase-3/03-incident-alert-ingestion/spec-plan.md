# Spec Plan: Live Incident Ingestion (the observability connector family)

**Phase:** 3 — Production Diagnostics & Remediation
**Case:** 3 — the trigger half of Post-Incident RCA
**Depends on:** [01-incident-learning-agent](../01-incident-learning-agent/spec-plan.md); **unit A6** — the observability connector family ([ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md), [unit-catalog](../../../../roadmap/unit-catalog.md))
**Status:** `not-built` · deferred until a customer needs it — the agent exists, the live trigger does not

---

## Problem

Case 3 begins "incident alert triggers." Incident Learning begins "someone wrote a
postmortem." The gap between those is this spec.

It is deferred deliberately: pasted postmortems prove the reasoning, and a paging integration
proves nothing about reasoning while adding an on-call-critical dependency. The trigger is a
customer who wants live ingestion — not a milestone in this repo.

**Scope narrowed 2026-08-31 ([ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)).**
The provider adapters this spec used to imply are **not** its scope — they are **unit A6**, the
observability connector *family* (`agent_core/integrations/observability/`: Application Insights /
Azure Monitor, CloudWatch, GCP Error Reporting + Cloud Logging, Supabase, with Sentry, Datadog,
PagerDuty, New Relic and Opsgenie first-class on the same interface, added on demand). A6 is
authorized as a speculative build and is shared with
[phase-3/04](../04-frontend-error-digest/spec-plan.md) (unit A3). **This spec is unit A2 — the
inbound alert route only**: receive, verify, enqueue payload-only, and let the worker enrich through
A6, per [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md).
Ingestion is **push-triggered and pull-enriched; nothing here polls a provider.** This spec stays
`not-built` and customer-driven; A6 does not wait on it.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Receive an incident webhook from any family member (Azure Monitor alert rule, CloudWatch alarm, GCP alerting policy, Supabase, Sentry, Datadog, PagerDuty, Opsgenie, …) | ❌ Not built | The route is this spec (A2); the per-provider adapters are **A6** |
| 2 | Normalize to the same shape local postmortems produce | ❌ Not built | The existing `incidents/*.md` parse result is the target shape — owned by **A6**'s `base.py`, consumed here |
| 3 | Correlate the incident timeline against recent deployments | 🟡 Partial | Git-history correlation exists; deployment-event correlation does not |
| 4 | Produce an RCA report | ❌ Not built | Would reuse the Change Impact reasoning path |
| 5 | Enqueue rather than run synchronously | ❌ Not built | Required, not optional — payload-only enqueue, enrichment in the worker ([ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)) |
| 6 | Credentials via `SecretResolver` | — | Reuse, do not re-invent — resolved inside **A6**'s adapters |
| 7 | **No polling** | — | A boundary, not a preference ([ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)) |

---

## Existing System Fit

The adapter pattern to copy is the cloud webhook trio — one handler, thin per-provider shims.
Read `GitHubWebhookHandler` before designing anything here.

| Concern | Existing module | What you reuse |
|---|---|---|
| Webhook handler precedent | `cloud_deployment/agent_serverless/adapters/azure_functions.py:30` `GitHubWebhookHandler` | `handle_request(body_bytes: bytes, signature: str) -> Dict[str, Any]` — signature validation → parse → filter → tenant lookup → pipeline |
| Per-cloud shims | `adapters/aws_lambda.py`, `gcp_functions.py` | Thin: normalize the cloud event, call the one handler. ~30 lines each. Match this thickness |
| Tenant resolution | `agent_core/tenant_registry.py` `TenantRegistry` | `_lookup_tenant` (azure_functions.py:188) is the precedent |
| Credentials | `agent_core/secrets.py` `SecretResolver` | `resolve(name, env_var=None, tenant_env=None)` — env var, then tenant-scoped store. **Reuse; do not re-invent** |
| Job submission | `agent_core/orchestrator.py:255` | `enqueue_job(action, argv, tenant_id=..., timeout_seconds=...) -> str`; `argv` is verbatim CLI args |
| Local testing without a cloud | `cloud_deployment/agent_serverless/local_runner.py` | `simulate_webhook(...)` — build the equivalent for this provider so it is testable offline |
| Run telemetry | `AgentHistoryEngine` | Every path must emit the same `AgentRunRecord` shape |

**Signature validation is not optional.** `handle_request` validates before parsing, and
returns an error without touching the body on failure. Any new receiver does the same, using
that provider's scheme (Jira/Linear/PagerDuty each differ). A webhook endpoint that parses
before verifying is the security bug this section exists to prevent.

---

## Functional Behavior (proposed)

```
alert fires → provider webhook → adapter → normalized Incident
  → enqueue_job("rca", ...)
  → Incident Learning correlates timeline ↔ git history ↔ deployments
  → RCA report → operator inbox
  → [optional] recommended guardrail → phase-3/05
  → [optional] approved finding → Code Correction (Case 9)
```

---

## Contracts (proposed)

Normalize to the **existing** internal incident shape rather than inventing a live-incident
type. If a live-ingested incident and a written postmortem produce different structures,
every downstream consumer forks — the same failure the cloud webhook adapters avoided by
sharing one handler.

---

## Risks & Open Questions

- On-call blast radius: a broken integration during an incident is worse than no integration.
- Alert volume is orders of magnitude higher than postmortem volume; without filtering this
  floods the context with noise.
- Deployment-event correlation needs a deployment source the repo does not have.

---

## Implementation Plan

**One provider only.** The spec's success criteria require exactly one provider working end to
end before a second adapter exists — build the second and you have violated the spec, not
exceeded it.

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions with the user (**which provider** is decision #1) | — | Answers recorded in this spec |
| 1 | Define the normalized model | `agent_core/models/` (new module) | Pydantic model; no provider field leaks into it |
| 2 | Provider client — read one record by id | `agent_core/integrations/<provider>.py` (new) | Fetches and maps to the normalized model |
| 3 | Credentials via `SecretResolver` | reuse `agent_core/secrets.py` | No new credential-handling code exists |
| 4 | Receiver with signature validation | `cloud_deployment/agent_serverless/` | Invalid signature rejected before the body is parsed |
| 5 | Filter — which events are worth acting on | receiver module | Ignored events return 200 and do nothing |
| 6 | Submit via `enqueue_job()` | receiver module | Produces a `jobs` row; nothing runs synchronously |
| 7 | Local simulator | `cloud_deployment/agent_serverless/` | Testable with no cloud account and no live provider |
| 8 | Write-back (if in scope) | `agent_core/integrations/<provider>.py` | Result posted back to the source system |

**File-count check:** roughly 3 new files (model, integration, receiver) plus edits. Inside
`99-execution-enforcement.md`'s 5-file limit — but note step 6 makes this the queue's **first
automatic submitter**, which the anti-bloat rules treat as a significant commitment. Confirm it.

### The failure this plan exists to prevent

A provider-specific field reaching agent code. The normalized model is the boundary: if
`feature_planning.py` or `incident_learning.py` ever reads a raw provider payload, the
adapter pattern has failed and every future provider forks the agent logic — exactly what the
three cloud adapters avoided by sharing one handler.

---

## Data Contract — normalize to the *existing* incident shape

**Do not invent a live-incident type.** The target is what `_parse_postmortem` already
produces for `agent_core/agents/incident_learning.py`, which builds `IncidentRecord`
(`agent_core/context/context_bus.py:28`). If a live-ingested incident and a written postmortem
produce different structures, every downstream consumer forks.

The existing pipeline (`incident_learning.py:63–110`) reads `<repo>/incidents/*.md`, and for
each postmortem resolves the implicated files from either:

- the postmortem's own `files` frontmatter, or
- a referenced `commit`, via `_files_from_commit(repo_root, commit)`

An incident with **neither** is not dropped silently — it is recorded as a *blind spot* with an
explanatory message. A live-ingestion path must preserve that behaviour: an alert that cannot
be correlated to files is a blind spot, not a discarded event.

So the adapter's real job is: **alert payload → the same fields `_parse_postmortem` returns**
(`title`, `date`, `files`, `commit`, body). The cheapest correct implementation writes a
normalized markdown postmortem into `incidents/` and lets the existing agent do the rest —
verify that against Decision 3 before assuming it.

**No database change.**

---

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* Ask the user; do not pick a default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **Is the trigger condition met?** | Build now; or hold | This spec is *"deferred on purpose, not overlooked"* — its stated trigger is **a customer who wants live ingestion**, not a milestone. Confirm that customer exists before writing any code |
| 2 | **Which provider first?** | PagerDuty, Opsgenie, or Azure Monitor | Same one-provider-first discipline as the cloud adapters |
| 3 | **Materialize as a file, or in memory?** | Write a normalized postmortem into `incidents/`; or pass an `IncidentRecord` directly | Determines whether this reuses `incident_learning.py` untouched or requires refactoring its file-scanning entry point |
| 4 | **Which alerts are worth agent context?** | Severity threshold, service allowlist, or manual promotion | The spec's own Review Notes call this *"the design question to settle first"* — alert volume is orders of magnitude above postmortem volume and unfiltered ingestion floods the context with noise |
| 5 | **Deployment-event correlation** | Drop it from v1; or add a deployment source | Planned Scope item 3 needs *"a deployment source the repo does not have"* |
| 6 | **Failure posture during an incident** | Degrade silently to postmortem-only; or alert loudly | *"A broken integration during an incident is worse than no integration"* — but silent degradation during an outage is its own hazard |

> **⚠️ The drafted `tasks/01`–`02` are STAMPED STALE (2026-09-07).** They were written before
> this table's decisions were asked and bake in answers to Decisions 2–3 (tasks/01) and 4/6
> (tasks/02) — including an "either/or" fork on open Decision 3. They are quarantined records,
> not build instructions: when this spec reopens, rewrite them from the resolved decisions
> (phase-3/04's stamped tasks are the precedent).

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Reuse the existing incident shape and webhook-adapter pattern |
| **Execution Enforcement** | Deferred with a stated trigger condition, not left ambiguous |

---

## Success Criteria

- [ ] A real alert produces the same context shape a postmortem does
- [ ] Noise filtering keeps low-severity alerts out of agent context
- [ ] Ingestion failure degrades to postmortem-only, never breaks the loop

---

## Review Notes

Nothing to review yet. The design question to settle first is filtering — which alerts are
worth agent context at all.

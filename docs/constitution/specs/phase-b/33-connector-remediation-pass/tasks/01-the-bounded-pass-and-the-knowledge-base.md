# R15 · tasks/01 — The bounded pass, the knowledge base, and T1 Guide

## ⚠️ Before you start

- **R13 must be built** — the pass dispatches on the failure class and must never re-derive one.
  R14 `tasks/01` should be built too, since the named-steps surface renders inside its flow.
- Read [ADR 0083](../../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
  §1, §2, §3, §6, §7 and this spec's [§Review Notes](../spec-plan.md#review-notes) 1, 2, 5, 6, 9, 10.
- **This is the first LLM call reachable from the hosted platform.** That is a seam, and it is why
  ADR 0083 exists. Two structural rules make it a bounded precedent rather than an eroding one, and
  both are criteria below: the implementation lives in `agent_core/` behind `LLMClient`, and its
  inputs are a closed enumerated set.
- Read all three `docs/help/*field*.md` records. They are the knowledge base's seed corpus and the
  reason a rule table alone cannot cover the case that motivates this unit.
- **Settle the telemetry question before you start** (Review Note 10). This is the first LLM call
  outside a `runs` record, and unit P6's prompt-version and cost telemetry keys on runs. Decide where
  it lands and record it — emitting nothing is a regression against P6.
- No external lookup in this task — `tasks/02` owns egress. This task uses the KB and the model's own
  reading, nothing more.
- K7: ask before adding tests. A fixture-driven suite over the field records' captured errors is the
  natural verification.

## Steps

1. **The knowledge base.** A curated, versioned store of failure signatures and their remediations,
   seeded from the three field records: the GCP `SERVICE_DISABLED` / `iamcredentials.googleapis.com`
   case, IAM/ARM propagation lag, the partially-run GCP script, the AWS name collision, the GCP
   paste-back project-number-vs-id mismatch. Each entry carries the class it applies to, the
   remediation text, and — where one exists — the exact command. It is data, editable without touching
   the pass, and it is what T3 grows.

2. **The pass, in `agent_core/`.** A module next to `cloud_credentials.py`, depending on the
   `LLMClient` protocol in `agent_core/models/client.py` and never on a concrete client. Its inputs
   are the closed set of ADR 0083 §2 — the class and the provider's raw text, the grant's non-secret
   reference fields, the requested scopes, the artifact we generated, the pre-flight declaration, the
   KB — passed as an explicit structure. **No database handle, no cloud credential, no tool loop, no
   ability to call the customer's cloud.**

3. **T1 Guide.** Produce the cause in the customer's terms and the exact command or console step that
   fixes it. When the KB has a matching signature the remediation is taken from it and the model's
   role is narrowed to phrasing; when it does not, the model reads the provider's text against our
   artifact and proposes one, marked as such.

4. **The bounded output contract.** A typed result the surface renders: the class (echoed from R13,
   never changed), the customer-facing explanation, an optional exact command, whether a retry is
   offered, and a confidence-or-provenance marker distinguishing a KB hit from a model proposal. **The
   model cannot return a class, a security assertion, or a rendered artifact.** Enforce this in the
   type, not in the prompt.

5. **Named steps.** A deterministic step list drives what the customer sees while the pass runs.
   Steps are chosen by the class, not authored by the model, and no model output is streamed.

6. **Fail open.** Model unreachable, timed out, or returning something that does not fit the contract
   ⇒ the flow proceeds on R13's classification plus the KB answer, and says the detailed diagnosis is
   unavailable. Never a blocked connect.

7. **The hosted call site.** `agent_monitoring/` invokes the `agent_core` module the way it already
   invokes `cloud_credentials` — no prompt text, no provider knowledge, no LLM import.

8. **Telemetry**, per the Before-you-start decision.

9. Reconcile the doc sections the hook names, plus
   [`map/02-module-graph.md`](../../../../product/map/02-module-graph.md) (the new module edge) and
   [`map/03-runtime-flows.md`](../../../../product/map/03-runtime-flows.md) (the diagnosis flow).

## Evaluation Criteria

1. `grep -rn "LLMClient\|llm\|anthropic\|fireworks\|openai\|prompt" agent_monitoring/*.py` returns no
   hit introduced by this task. `agent_monitoring/` stays LLM-free.
2. `grep -rn "LLMClient" <the pass module>` shows dependence on the protocol; `grep -rn
   "AgentSDKClient\|anthropic\.\|requests.post(.*fireworks" <the pass module>` returns nothing — no
   concrete client.
3. The pass's input structure has exactly the fields of ADR 0083 §2, asserted by a test against the
   literal expected field set, so widening it fails until deliberately updated.
4. The pass holds no database handle and no credential: assert its signature and that constructing it
   requires neither.
5. With the model stubbed to raise, a connect failure still returns R13's class and the KB
   remediation, and the flow is not blocked. Show the response.
6. With the model stubbed to return a *different* class than R13 produced, the returned class is
   **R13's**. Review Note 2 — the pass cannot override classification.
7. With the model stubbed to return a CloudFormation template or an IAM policy in any field, nothing
   is rendered or stored as an artifact. Review Note 3.
8. A GCP `service_disabled` failure yields the exact `gcloud services enable
   iamcredentials.googleapis.com …` line from the KB, with the model contributing phrasing only.
   Show the output and show the KB entry it came from.
9. A `not_propagated` failure yields *wait and retry* with a retry offered, and no remediation
   guidance on the first failure.
10. The named-steps list is derived from the class. `grep` the surface for any streamed or raw model
    field; expect none (VD11).
11. An `unclassified` failure returns the provider's exact text, byte-equal to the input, with an
    explicit statement that we do not recognise it.
12. No egress: `grep -rniE "requests\.|httpx|urllib|search|serpapi|bing|google\.com" <the pass module>`
    shows only the LLM client call. External lookup is `tasks/02`.
13. `grep -rniE "schedule|cron|interval|apscheduler" <the pass module>` returns nothing. ADR 0068.
14. Telemetry: a completed pass produces a prompt-version and cost record at the location decided in
    the Before-you-start step. Show it, or state explicitly why none is emitted.
15. `uv run pytest` — count before and after. Frontend build exits 0 if the surface changed.

## Out of scope for this task

External lookup, redaction and the cache (`tasks/02`); T2 re-render and T3 escalation (`tasks/03`);
any customer-cloud write; promoting the pass to an agent; classification.

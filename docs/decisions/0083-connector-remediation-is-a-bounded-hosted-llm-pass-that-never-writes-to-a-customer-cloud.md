# 0083. Connector remediation is a bounded hosted LLM pass that guides, re-renders and escalates — and never writes to a customer cloud

**Status:** Accepted — **built** (unit R15, spec phase-b/33, 2026-09-04; amended by [0086](0086-customer-pasted-cli-output-is-a-session-only-diagnostic-input.md), how changed by [0089](0089-the-t3-escalation-git-gh-side-effects-are-an-injectable-publisher-off-by-default.md))
**Date:** 2026-09-03
**Unit:** R15 — the connector remediation pass · spec
[phase-b/33](../constitution/specs/phase-b/33-connector-remediation-pass/spec-plan.md) ·
stream `deployment`
**Depends on:** [ADR 0081](0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
(the typed failure class this pass dispatches on — **this ADR is unbuildable without it**) ·
[ADR 0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) (the flow it repairs)
**Narrows:** [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
— restates read-and-propose for a component whose name ("auto-remediation") invites the opposite
reading, and adds a second boundary: it may not write to *our* production state either.
**Bound by:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (the hosted app
never executes — §2 explains why an LLM *call* is not execution) ·
[ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(the input-gated-LLM-pass pattern this follows) ·
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(failure-triggered, never swept) ·
[ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)
(the `pr_review` gate §5 reuses) ·
[ADR 0074](0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md)
(slot-gated approval — the routing §5 follows)

## Context

Connecting a cloud fails for reasons that are mostly *known* and mostly *small*: an API that is not
enabled, an IAM plane that has not propagated, a script that half-ran, a value pasted into the wrong
field, a name that already exists. The customer experiences all of them as an opaque provider error,
usually in a console they were told to visit by a company they have not started trusting yet. That
moment is where onboarding is lost.

These failures also change underneath us. Cloud providers rename roles, deprecate APIs, alter error
strings, and add required services. When they do, **our generated artifact becomes wrong for every
customer at once**, and today nothing notices except a support conversation. This is not a rare event
on a three-cloud surface; it is the steady state of integrating with three vendors.

A deterministic rule table handles the first paragraph well and the second not at all: by
construction it only knows what someone already taught it. A model that can read the provider's exact
text, our own field evidence, and the artifact we generated can recognise a failure it has never seen
— which is precisely the case a rule table cannot cover.

The obvious design is also the dangerous one. "Automatically fixes the connection" reads, to almost
everyone including a future implementer, as *the agent goes into the customer's cloud and repairs it*.
It must never do that, and the reason is the product's central claim: we hold no credential, the
customer's IAM is the authority, and every read is a short-lived token minted against a trust the
customer can revoke without telling us
([ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md),
[ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).
An agent that repairs a customer's IAM would void that claim entirely, and it would do so on the one
screen built to make the claim legible.

## Decision

**Connector remediation is a bounded, input-gated LLM pass that runs on a classified failure and
produces one of exactly three outcomes.** It changes nothing about the customer's cloud, and nothing
about our production state, without a human acting.

### 1. Three tiers, and nothing outside them

| Tier | On what | What it produces | Who acts |
|---|---|---|---|
| **T1 — Guide** | any classified failure | the cause in the customer's words, the **exact** command or console step that fixes it, and a retry | the customer, in their own console |
| **T2 — Re-render** | `scope_mismatch`, `resource_conflict`, `input_invalid`, a provider-shape change | a corrected artifact for **this** grant, with a diff against the one they ran | the customer, by re-running the artifact |
| **T3 — Escalate** | a failure the pass concludes is ours, not theirs | a PR against **our** connector renderers, behind a human gate (§5) | an sre_ops approver |

There is no fourth tier. In particular there is **no tier that mutates a customer's cloud**, and no
tier that silently changes our own production behaviour. If a failure fits none of the three, the
outcome is `unclassified` from ADR 0081: the provider's exact text, unedited, and an honest statement
that we do not recognise it.

T2 re-renders **for one grant** and drops it back to `pending`, because the deployed role does not
change until the customer re-runs the artifact. Presenting a re-rendered artifact as though it had
already taken effect is the same class of lie as widening scopes in our UI (playbook F9).

### 2. The pass runs hosted, and its code lives in `agent_core`

This is the first LLM call reachable from the hosted platform, and it needs to be, because **at
connect time there is frequently no repository, no runtime and no execution host** — the customer has
signed up and is trying to connect a cloud. Deferring the diagnosis to the runtime would make it
unavailable exactly when it is needed.

[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) is not violated: it forbids the
hosted app from *executing the customer's code or workloads*. Calling a model with a redacted error
string is not execution, holds no customer credential, and touches no customer resource.

Two structural constraints keep this from becoming a precedent that erodes:

- **The pass implementation lives in `agent_core/`,** behind the existing `LLMClient` protocol
  (`agent_core/models/client.py`), and the hosted app calls it the way it already calls
  `agent_core.cloud_credentials`. `agent_monitoring/` gains **no** LLM logic, no provider knowledge and
  no prompt text. The seam that says provider choice is config-only
  (`agent_core/cli_config.py::load_config`) is preserved unchanged; Fireworks is already the
  configured default in `agent_core/models/providers.py`, so the model is a config value here, not an
  integration.
- **The pass is input-gated,** following ADR 0048. Its inputs are a closed, enumerated set: the
  classified failure and the provider's raw text, the grant row's non-secret reference fields, the
  scopes requested, the artifact we generated, the pre-flight declaration, and the curated knowledge
  base (§4). It has no free-form tool access, no database handle, no cloud credential, and no ability
  to call the customer's cloud.

### 3. The model explains; deterministic code adjudicates

The classification in ADR 0081 §3 is deterministic and testable, and it stays that way. The model
does not decide what class a failure is, does not decide whether a denial is evidence of least
privilege, and does not author any string that asserts a security property. Those are the claims that
must never be probabilistic, and ADR 0081 §5 is the mechanism.

What the model does is bounded to: producing the customer-facing explanation, selecting and filling
the remediation command from the knowledge base, judging whether an unrecognised failure is ours or
theirs, and drafting the T3 change description.

Correspondingly, **T2's re-render is deterministic**: the model may decide *that* a re-render is
warranted and *which* parameters are wrong, but the artifact is produced by the existing renderers
(`render_aws_cloudformation_template`, `render_gcp_grant_template`, `render_azure_grant_template`)
from structured values. A model never emits a CloudFormation template, an IAM policy, or a role
binding into a customer's account. Those are security artifacts, and a hallucinated action name in
one is an over-grant nobody reviews.

### 4. External lookup is redacted, cached, and demotable

The pass may consult the web for a failure the knowledge base does not cover, under three conditions,
all of which are mechanical rather than advisory:

1. **Redaction before egress.** Account ids, ARNs, project ids and numbers, tenant and subscription
   GUIDs, resource-group names, service-account emails, the grant's `audience` and `external_id`, and
   org identifiers are stripped and placeholdered before any external call. Redaction is a
   deterministic function with its own tests, applied at the boundary — never a prompt instruction
   telling the model to be careful.
2. **The resolution is cached as a shared rule**, keyed by failure class plus a redacted signature.
   The second org to hit the same failure gets the answer with **no egress at all**. Over time the
   knowledge base grows and the lookup path narrows — which is the intended trajectory, since this is
   an onboarding-time event, not a hot path.
3. **It is switchable off per deployment**, and a deployment with it off degrades to knowledge-base
   answers plus `unclassified`. Some customers will require that, and the feature must not be
   load-bearing for the flow to work at all.

### 5. T3 escalation goes through the existing `pr_review` gate, to sre_ops

When the pass concludes a provider changed something and our renderer is now wrong, it opens a PR
against this repository and a `pr_review` approval row — the machinery R11 already built
([ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)) —
routed to the **sre_ops** persona slot, the way
[ADR 0074](0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md)
routes release sign-off. No new approval type, no new gate, no migration.

Two boundaries on T3, because it is the one tier that touches the product itself:

- **It never merges, and never deploys.** ADR 0064's rule holds: the gate governs the outward signal
  and a human decision is what publishes anything. A merged renderer change reaches every customer's
  security artifact, so it is precisely the wrong thing to automate.
- **It is rate-limited and deduplicated by failure signature.** A provider change breaks every org
  simultaneously; without deduplication the first hour of an outage produces one PR per affected org.
  One signature, one open escalation.

### 6. The customer sees named steps and a result, never raw model text

While the pass runs the customer sees the concrete step in progress — *"reading the error your cloud
returned"*, *"checking whether the IAM Service Account Credentials API is enabled in your project"*,
*"preparing a corrected script"* — followed by the classified cause and the exact fix.

**No model output is streamed to the customer unreviewed.** This screen makes security claims, and
unreviewed prose on it is the playbook's trap 14 in its most expensive form. Named steps come from
the deterministic step list; the model's contribution appears only in the bounded slots §3 allows.

### 7. Failure-triggered, never swept

The pass runs when a connect, validate or first-use read fails. It is never scheduled, never run
across every connected org on a timer, and never used to "keep grants fresh" — that is the poller
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) forbids, and
it is the exact shape a well-meaning convenience would take here.

## Consequences

- The hosted platform gains an outbound LLM dependency on a customer-visible path. It must fail
  **open**: if the model is unreachable, the flow degrades to ADR 0081's deterministic classification
  and the knowledge-base answer. A connector flow that cannot proceed because an LLM is down is worse
  than no remediation at all.
- Model latency and cost land on an interactive screen. This is acceptable specifically because
  connecting a cloud is a once-per-org event, not a hot path — the justification does not transfer to
  any other surface.
- The knowledge base becomes a maintained asset seeded from the three field records, and T3 is how it
  grows without a human noticing the provider changed first.
- `agent_monitoring/` calling into an LLM-backed `agent_core` module is a new module edge and must be
  added to `map/02-module-graph.md`; the T3 PR path is a new runtime flow for `map/03`.
- Prompt-version and cost telemetry (unit P6) should cover this pass like any other LLM call; it is
  the first one that runs outside a `runs` record, and the spec must say where its telemetry lands.

## Explicitly deferred — not rejected

- **A first-class Onboarding agent.** This pass is deliberately *not* an agent: it has no persona, no
  place in the six-agent loop, no skill, and cannot make a decision. Promoting it later is a real
  option and would give it run history and cost telemetry for free; it is not worth the surface today,
  on the one screen where saying something untrue about security is most expensive.
- **Remediation for the ticketing, docs and chat connectors.** The tiers and the taxonomy are
  connector-generic; only the three cloud grants are wired here.
- **Auto-applying fixes on our own side without asking** (backfilling a region, re-minting config,
  retrying with adjusted parameters). Rejected for now: in a security-adjacent flow the audit story is
  worth more than the saved click, and T2 already covers the useful cases with the customer in the loop.

## Alternatives considered

- **A curated rule table with no model.** Predictable and auditable, and it cannot handle the case that
  motivates the unit — a provider change nobody has taught us about yet. Retained as the *cache* (§4),
  not as the whole design.
- **Full web search on the raw provider error.** Best recall, and it puts customer cloud identifiers
  into a third-party search provider's logs. Rejected as an enterprise blocker; §4 keeps the recall and
  drops the identifiers.
- **Letting the pass apply fixes in the customer's cloud with a write-scoped grant.** Rejected
  outright — it would void ADR 0057, ADR 0078's credential-free claim, and the product's main
  differentiator, in exchange for a convenience the customer's own IAM policy would likely refuse anyway.
- **Streaming the model's reasoning to the customer.** Rejected in §6.

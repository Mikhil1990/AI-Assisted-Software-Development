# Spec Plan: The connector remediation pass

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** R15 — the connector remediation pass —
[roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `deployment`
**Depends on:** [phase-b/31](../31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) /
unit R13 — **hard dependency**, the pass dispatches on the failure class and must never re-derive it ·
[phase-b/32](../32-guided-connect-experience/spec-plan.md) / unit R14 (the flow it repairs and the
surface it reports into) · [phase-b/28](../28-hosted-webhook-hitl-gate/spec-plan.md) / unit R11
(the `pr_review` approval machinery T3 reuses unchanged) ·
[phase-b/11](../11-cost-and-prompt-telemetry/spec-plan.md) / unit P6 (cost + prompt-version telemetry)
**Enables:** an onboarding flow that survives a cloud provider changing something without a support
conversation. Materially de-risks **X1**.
**Governing ADRs:**
[ADR 0083](../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
(**read in full before this spec**) ·
[ADR 0081](../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
(the taxonomy — deterministic, and it stays that way) ·
[ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(read-and-propose — narrowed by ADR 0083, never relaxed) ·
[ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) ·
[ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(the input-gated pattern) ·
[ADR 0064](../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)
(the gate T3 reuses) ·
[ADR 0074](../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md)
(slot-gated routing) ·
[ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(failure-triggered, never swept)
**Status:** `built` · 2026-09-04 · unit R15 — UNIT R15 COMPLETE · decisions closed 2026-09-03,
[ADR 0083](../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
+ [ADR 0086](../../../../decisions/0086-customer-pasted-cli-output-is-a-session-only-diagnostic-input.md),
VD1–VD12. **`tasks/01` built 2026-09-04** — the curated knowledge base
(`agent_core/knowledge/connector_remediation_kb.json`, 7 seed signatures from the three field
records), the input-gated pass `agent_core/connector_remediation.py` behind the `LLMClient`
protocol (`RemediationInput` = exactly ADR 0083 §2's six fields, module-guarded; no DB handle, no
cloud credential, no tool loop, no egress), T1 Guide, the typed `RemediationResult` (class echoed
from R13, never model-set; `_sanitise_command` drops template/policy-shaped text; deterministic
per-class `steps`), fail-open (model unreachable/timed-out/off-contract ⇒ R13's class + KB answer),
the hosted call site in `api_validate_cloud_grant` (`agent_monitoring/` gains no model vocabulary —
first LLM call reachable from the hosted platform), `ConnectCloud.tsx::RemediationGuide`, and
telemetry in the new `model_pass_telemetry` table (migration `0036`; the first LLM call outside a
`runs` record — Review Note 10). pytest `512 passed` → `512 passed` (no new tests — K7, user chose
script-only; one existing assertion updated for the `remediation` response field). **`tasks/02`
built 2026-09-04** — deterministic redaction at the one egress boundary (`redact_text` /
`_redact_document`, VD7: known-value substitution over the grant's reference fields + a shape-based
regex catch-all for AWS ARNs/account ids, GCP project numbers/service-account emails, Azure
tenant/subscription GUIDs, and the 48-hex opaque `audience`/`external_id` shape), the sole call site
(`ConnectorRemediationPass._egress_call`) typed to accept only `RedactedText` (a bare `str` raises
`TypeError`), the org-wide `connector_remediation_cache` (migration `0037`, keyed on failure class +
a redacted signature, no `tenant_id`, injected as a `RemediationCache` protocol the way `llm_client`
is — `agent_monitoring/api.py::_DbRemediationCache` is the concrete adapter), and the per-deployment
switch (`CONNECTOR_REMEDIATION_EXTERNAL_LOOKUP`) that degrades a KB/cache miss to `unclassified`'s
shape rather than blocking the connect flow. Verified script-only (K7, user's explicit choice again):
redaction over every real identifier shape from the three field records (before/after per cloud, one
call site enforced structurally, prompt text carries no redaction instruction of its own), the cache
demonstrated with a genuine live Fireworks call (a second org with a different AWS account id served
from cache with zero further egress and no identifier leak), the switch demonstrated off (zero calls,
KB still answers `service_disabled`, an unmatched signature returns `unclassified`'s shape), no
scheduling in the new cache code. pytest `512 passed` → `512 passed` (no new tests). **`tasks/03`
built 2026-09-04** — T2 deterministic re-render (`agent_core/connector_escalation.py::render_correction`:
fires for `scope_mismatch`/`resource_conflict`/`input_invalid` with no model call, by re-invoking the
same renderer that produced the artifact the customer ran; the grant drops to `pending` via a new
lifecycle-only `db.set_org_cloud_grant_status`, `audience`/`external_id` never re-minted) and T3
escalation (`judge_escalation` — the one added bounded LLM call, its own prompt pair — may return
`"rerender"`, T2's fourth trigger, or `"renderer_bug"`, T3's; `api.py::_maybe_escalate_connector_failure`
dedups by `connector_remediation.cache_signature_and_redacted_text` across every org, rate-limits,
opens a branch + one evidence-only commit + `gh pr create` against this repository, and creates a
**second producer** of R11's `pr_review` approval — `persona="sre_ops"`, resolved `assigned_to`,
**no new approval type, no migration** — gated on resolution by the new
`_require_pr_review_escalation_approver`; approving grows the shared
`connector_remediation_cache` — `agent_core/connector_escalation.py` itself makes no git/`gh`/cloud-SDK
call). Verified script-only (K7, user's standing choice): 21 checks against a real migrated sqlite DB
with the model and `gh`/git stubbed, covering all 13 spec criteria — byte-identical renderer output
even with the model stubbed to emit security-artifact-shaped text (Criteria 1–2), grant demotion
without re-minting (Criterion 3–4), ten orgs/one escalation (Criterion 7) and eight distinct
signatures capped at the rate limit (Criterion 8), sre_ops-only resolution (Criterion 6), no new
approval type or migration (Criterion 5), an approved escalation answered from cache with zero
further model calls (Criterion 10), and both grep criteria (9, 11) clean. **Genuinely owed:** a live
end-to-end T3 run (a real pushed branch, PR and sre_ops approval) — this session's verification
stubbed `gh`/git throughout, stated honestly rather than claimed. pytest `512 passed` → `512 passed`
(no new tests). Frontend `tsc -b && vite build` exits 0 (`types.ts` + `ConnectCloud.tsx::RendererCorrection`
changed). **This closes unit R15 and the whole R13 → R14 → R15 connector-experience chain.** Baseline
`512 passed` (2026-09-04).

---

## Start here

**What this unit is.** A bounded LLM pass that runs when a connector fails, explains the failure in
the customer's terms, produces the exact fix, re-renders our artifact when ours was wrong, and
escalates to a human when a cloud provider has changed something under us. **It never writes to a
customer's cloud, and it never changes our production behaviour without a human acting.**

**What it is not.** It is not an agent. It has no persona, no place in the six-agent loop, no skill,
and it cannot make a decision. That is deliberate and is stated in ADR 0083's deferred section.

**Read before any code, in this order:**

1. [ADR 0083](../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
   in full. Every Verified Decision below restates part of it.
2. [ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
   and [ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
   §7 — the boundary the unit's own name invites you to cross.
3. All three field records in [`docs/help/`](../../../../help/) — they are the seed corpus for the
   knowledge base, and the reason a rule table alone is not enough.
4. This spec's [§Review Notes](#review-notes).
5. The last two entries of [direction-wedge.md](../../../../status/direction-wedge.md).

### Task split — dependency order

| Task | What it closes | Why it is its own session |
|---|---|---|
| [tasks/01](tasks/01-the-bounded-pass-and-the-knowledge-base.md) ✅ **built 2026-09-04** | T1 Guide — the input-gated pass, the knowledge base, the named-steps surface, fail-open | The core seam: first LLM reachable from the hosted platform. It must land and be verified before anything is built on it |
| [tasks/02](tasks/02-redacted-lookup-and-the-shared-cache.md) ✅ **built 2026-09-04** | Redaction, external lookup, the org-wide cache, the per-deployment switch | Redaction is a security boundary with its own test surface; it deserves an undivided session |
| [tasks/03](tasks/03-t2-re-render-and-t3-escalation.md) ✅ **built 2026-09-04** | T2 re-render, T3 `pr_review` escalation to sre_ops, dedup + rate limit | The only tier that touches the product itself; reuses R11's gate and must add no new one |

### Out of scope — named so a task does not drift into them

- **Any write to a customer's cloud.** There is no tier for it and no flag that enables it. See
  Review Note 1.
- **Auto-applying fixes on our own side** — backfilling a region, re-minting config, retrying with
  adjusted parameters, without asking. Rejected by ADR 0083.
- **Merging or deploying a T3 PR.** The gate governs the signal; a human decision publishes.
- **Promoting the pass to an agent** — no persona, no skill, no `_HITL_ROWS` entry, no block doc.
- **Classification.** R13 owns it. This unit consumes classes and never re-derives one.
- **Remediation for the ticketing / docs / chat / observability connectors.** Generic by design,
  wired only for the three cloud grants.
- **A scheduled anything.** ADR 0068. See Review Note 8.

---

## Problem

Connector failures are mostly *known* and mostly *small*: an API that is not enabled, an IAM plane
that has not converged, a script that half-ran, a value in the wrong field, a name that already
exists. The customer experiences every one of them as an opaque provider error, in a console they
were told to open by a company they have not started trusting yet. That is where onboarding is lost.

They also change underneath us. Cloud providers rename roles, deprecate APIs, alter error strings and
add required services; when they do, **our generated artifact is wrong for every customer at once**
and nothing notices except a support conversation. On a three-vendor surface that is the steady
state, not an event.

A deterministic rule table handles the first paragraph and cannot handle the second — by construction
it only knows what someone already taught it. The failure that matters most is the one nobody has
taught us about yet, and recognising it requires reading the provider's exact text against our own
artifact and field evidence.

The design risk is the unit's own name. "Auto-remediation" reads to almost everyone — including a
future implementer skimming for the happy path — as *the agent goes into the customer's cloud and
repairs it*. It must never do that. We hold no credential, the customer's IAM is the authority, and
every read is a short-lived token against a trust they can revoke without telling us. An agent that
repaired a customer's IAM would void that claim on the exact screen built to make it legible.

## Planned Scope

| # | Requirement | State |
|---|---|---|
| 1 | Input-gated pass in `agent_core/`, behind `LLMClient`; no LLM logic in `agent_monitoring/` | ✅ `tasks/01` |
| 2 | T1 Guide: cause in the customer's words + the exact command + retry | ✅ `tasks/01` |
| 3 | Curated knowledge base seeded from the three field records | ✅ `tasks/01` |
| 4 | Named-steps surface; **no raw model text reaches the customer** | ✅ `tasks/01` |
| 5 | Fail-open: model unreachable ⇒ deterministic classification + KB answer | ✅ `tasks/01` |
| 6 | Telemetry: prompt version + cost recorded for a pass outside a `runs` record | ✅ `tasks/01` (new `model_pass_telemetry` table, migration `0036`) |
| 7 | Deterministic redaction at the egress boundary | ✅ `tasks/02` |
| 8 | Org-wide cache keyed by class + redacted signature | ✅ `tasks/02` (`connector_remediation_cache`, migration `0037`) |
| 9 | Per-deployment switch; degrades cleanly when off | ✅ `tasks/02` (`CONNECTOR_REMEDIATION_EXTERNAL_LOOKUP`) |
| 10 | T2: deterministic re-render for one grant, demoted to `pending`, with a diff | ✅ `tasks/03` |
| 11 | T3: PR + `pr_review` approval routed to sre_ops; no new gate, no migration | ✅ `tasks/03` |
| 12 | T3 dedup by failure signature + rate limit | ✅ `tasks/03` |
| 13 | Failure-triggered only; nothing scheduled | ✅ `tasks/01`–`03` |

## Existing System Fit

| Surface | Today | After |
|---|---|---|
| `agent_monitoring/` | **zero `LLMClient` reach** (`staleness.py` says so explicitly) | still zero — it calls an `agent_core` module, as it already calls `cloud_credentials` |
| `agent_core/models/client.py` | the `LLMClient` protocol every agent depends on | unchanged; the pass depends on the protocol, never a concrete client |
| `agent_core/models/providers.py` | Fireworks is the configured default | unchanged — the model is a config value, not an integration |
| R13's taxonomy | deterministic classification | consumed; never re-derived |
| R11 `pr_review` approvals | opened by `cli.cmd_impact_pr` | a second producer, same type, same gate |
| `docs/help/*field*.md` | dated internal evidence | additionally the knowledge base's seed corpus |

**The seam that does not move:** provider choice stays config-only
(`agent_core/cli_config.py::load_config`), and no agent logic may assume the `claude` CLI is present.
**The seam that does move**, and therefore needed ADR 0083: the hosted platform gains an outbound LLM
dependency on a customer-visible path.

## Functional Behavior (proposed)

**A failure occurs** — connect, validate, or a first-use read inside a run. R13 classifies it
deterministically. The pass is invoked with a closed input set: the class, the provider's raw text,
the grant's non-secret reference fields, the requested scopes, the artifact we generated, the
pre-flight declaration, and the knowledge base.

**T1 — Guide.** The customer sees named steps (*"reading the error your cloud returned"*, *"checking
whether the IAM Service Account Credentials API is enabled in your project"*), then the cause in
their terms and the exact command to run. For `service_disabled` that is a one-line
`gcloud services enable …`. For `not_propagated` it is *wait and retry*, with the retry.

**T2 — Re-render.** When the artifact we generated was wrong for this grant — `scope_mismatch`,
`resource_conflict`, `input_invalid`, a provider-shape change — the existing renderers produce a
corrected artifact from structured values, shown as a diff against the one they ran, and the grant
drops to `pending`. **The model never emits the template.**

**T3 — Escalate.** When the pass concludes the provider changed and our renderer is now wrong, it
opens one PR against this repository and one `pr_review` approval routed to sre_ops, deduplicated by
failure signature so one provider change produces one escalation rather than one per affected org.

**Nothing matched.** `unclassified`: the provider's exact text, unedited, and an honest statement
that we do not recognise it.

**The model is unreachable.** The flow proceeds on R13's classification and the knowledge base. A
connector flow that cannot proceed because an LLM is down is worse than no remediation at all.

## Verified Decisions

**VD1 — three tiers and nothing outside them** (ADR 0083 §1). No tier mutates a customer's cloud; no
tier silently changes our production behaviour.

**VD2 — the pass runs hosted, and its implementation lives in `agent_core/`.** `agent_monitoring/`
gains no LLM logic, no provider knowledge and no prompt text.

**VD3 — ADR 0015 is not violated.** It forbids the hosted app executing the customer's code or
workloads. Calling a model with a redacted error string is not execution, holds no customer
credential and touches no customer resource.

**VD4 — the pass is input-gated to a closed, enumerated input set** (ADR 0083 §2). No free-form tool
access, no database handle, no cloud credential, no ability to call the customer's cloud.

**VD5 — the model explains; deterministic code adjudicates.** It does not classify, does not decide
whether a denial is evidence of least privilege, and authors no string asserting a security property.

**VD6 — T2's re-render is deterministic.** The model may decide *that* a re-render is warranted and
*which* parameters are wrong; the artifact comes from `render_aws_cloudformation_template`,
`render_gcp_grant_template`, `render_azure_grant_template`. **A model never emits a CloudFormation
template, an IAM policy or a role binding into a customer's account.**

**VD7 — redaction is a deterministic function at the boundary, with its own tests** — never a prompt
instruction telling the model to be careful. Account ids, ARNs, project ids and numbers, tenant and
subscription GUIDs, resource-group names, service-account emails, `audience`, `external_id` and org
identifiers are stripped before any external call.

**VD8 — resolutions are cached org-wide** by class + redacted signature, so the second org hitting a
failure gets the answer with no egress. External lookup is switchable off per deployment and the flow
still works with it off.

**VD9 — T3 reuses R11's `pr_review` gate, routed to sre_ops.** No new approval type, no new gate, no
migration. It never merges and never deploys.

**VD10 — T3 is deduplicated by failure signature and rate-limited.** A provider change breaks every
org at once; without dedup the first hour of an outage is one PR per affected org.

**VD11 — named steps only.** No model output is streamed to the customer. Steps come from a
deterministic list; the model's contribution appears only in the bounded slots VD5 allows.

**VD12 — the customer may paste local CLI output as an additional diagnostic input, held in memory
for the session only and never persisted** ([ADR 0086](../../../../decisions/0086-customer-pasted-cli-output-is-a-session-only-diagnostic-input.md)).
No database row, no log line, no evidence entry. Scrubbed of obvious secret-shaped strings before it
reaches the model; treated as untrusted data, never as instructions; grants the pass no capability
beyond ADR 0083 §1's existing three tiers.

## Review Notes

Read these **now**. Each names a regression that passes a naive reading of the criteria.

1. **"Remediation" invites writing to the customer's cloud.** There is no tier, no flag and no
   configuration that enables it. If an implementation appears to need a cloud write to be useful,
   that is the signal to stop — it would void ADR 0057, ADR 0078's credential-free claim, and the
   product's main differentiator, on the one screen built to make them legible.
2. **Do not let the model classify.** The taxonomy is R13's and it is deterministic because
   classification gates a security claim. A pass that "improves" a class, overrides one, or infers a
   class when R13 returned `unclassified` breaks ADR 0081 §5 from the outside.
3. **Do not let the model emit a security artifact.** A hallucinated action name in an IAM policy is
   an over-grant nobody reviews, in a customer's account, under our instructions. VD6.
4. **Do not implement redaction as a prompt instruction.** "Do not include account ids" in a system
   prompt is not a boundary. It is a deterministic function at the egress boundary with tests, and
   the tests use real identifier shapes from the field records.
5. **Do not stream model output to the customer.** This screen makes security claims; unreviewed
   prose on it is playbook trap 14 in its most expensive form.
6. **Do not fail closed.** If the model is unreachable the flow degrades to R13's classification and
   the KB. A customer blocked from connecting because our LLM provider is down is a worse product
   than one with no remediation.
7. **Do not let T3 open one PR per org.** One provider change breaks everyone simultaneously.
   Dedup by signature, and rate-limit, before the first live failure — not after.
8. **Do not add a scheduled anything.** "Re-check known-broken grants hourly", "warm the cache
   nightly", "sweep for provider changes" all look reasonable in a diff and are the poller ADR 0068
   forbids. Failure-triggered, always.
9. **Do not let cost and latency justify themselves elsewhere.** This runs on an interactive screen
   only because connecting a cloud is a once-per-org event. The justification does not transfer.
10. **Telemetry has nowhere obvious to land.** This is the first LLM call outside a `runs` record, and
    unit P6's prompt-version and cost telemetry keys on runs. `tasks/01` must decide where it lands
    and say so — silently emitting no telemetry is a regression against P6.

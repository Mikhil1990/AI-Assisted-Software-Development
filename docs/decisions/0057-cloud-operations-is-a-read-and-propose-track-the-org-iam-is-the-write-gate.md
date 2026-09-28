# 0057. Cloud operations is a read-and-propose track; the org's cloud IAM is the write gate

**Status:** Accepted — Amended by [0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md) — R1's "all handlers" is the GitHub handler only; the ADO handler is retired.
**Date:** 2026-08-30

## Context

Two things converged while reconciling the deployment units (R1, R3) in the
[unit catalog](../roadmap/unit-catalog.md):

1. **R1 was overloaded.** The catalog described R1 as "close the deploy packaging gap for the
   three cloud webhook adapters," but the cloud adapters actually play two unrelated roles.
   Role A is the **inbound event receiver** — GitHub/ADO webhooks land, get validated, filtered,
   tenant-resolved, and enqueued (`GitHubWebhookHandler`, `AdoBoardsWebhookHandler`; three
   trigger roles across two handler classes — see the corrected `map/03` *Hosted webhook path*
   flow). Role B is a
   **cloud-resource access layer**: through an org's connected Azure / GCP / AWS, the platform
   could answer infrastructure questions from live state, help make configuration changes, and
   work with the org's own deployment pipelines (read and re-run existing ones, author new ones).

2. **Role B exceeds the written vision.** [objective.md](../vision/objective.md) names an
   *Infrastructure Agent* and a *DevOps Agent*, but both are scoped to **review** ("pipeline
   review, deployment review, release validation, environment configuration review").
   [product-vision.md §6.4](../vision/product-vision.md) frames the entire after-the-code half as
   **ratification and staleness** over sections 07 and 11 — "not a separate product bolted on."
   Today the only agent code that reaches a live cloud is `agent_core/infra_audit.py` +
   `agent_core/integrations/azure_resource_query.py`: **Azure only, read-only**, presence/absence
   drift of Bicep-declared resources, with a deliberate credential boundary (that spec's Verified
   Decision 3) — no cloud SDK loads unless one explicit function is called.

The question forced: **does the platform execute cloud mutations on an org's behalf?** Executing
would move `infra_audit`'s credential boundary, pull write-capable cloud tokens into our runtime,
and contradict both the review-only agent framing and
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md).

The user's answers (2026-08-30): (1) Role B is **its own track**, R1 stays webhook-only;
(2) the layer is **read-only, plus it may hand the user the exact commands** to make a change —
"limit auto run by LLM, since the org controls who can do what in the cloud."

## Decision

**Cloud operations is a distinct track ("Track C"), and its cloud-resource layer is
read-and-propose: agents read live cloud state with read-only credentials held only in the
execution runtime, and when a change is wanted they emit an explicit change plan and the exact
commands for a human to run — the LLM never applies a cloud mutation itself.**

Specifically:

- **R1 is narrowed** to Role A only: package and deploy the inbound webhook receiver (all
  handlers, all three clouds). Role B moves to Track C (unit-catalog units **R6–R9**, numbered in
  the `R` series). R1's Mode A additionally owns writing the adapter/trigger contract table into
  [map/05-surface-map.md](../constitution/product/map/05-surface-map.md)
  and correcting the stale `map/03` *Hosted webhook path* flow, because packaging cannot be specified against a wrong model of
  what the adapters do.
- **Credentials.** Track C holds **read-only** cloud credentials, in the execution runtime
  (plugin / `agent-cli` / an org-run worker) — never in the hosted app
  ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md),
  [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)). No
  write-capable cloud token enters our infrastructure in v1. This extends `infra_audit`'s
  Azure-only read boundary to GCP and AWS rather than replacing it.
- **Propose, don't execute.** For a configuration change or a pipeline change (existing or new),
  the agent produces a reviewable artifact — a diff, a change plan, a pipeline definition, and the
  literal commands — as output, in the same "agent proposes, human disposes" shape as
  `agent-cli plan-context` / `apply-patch`. A human with the org's own cloud IAM permissions runs
  it. The org's cloud RBAC is the real write gate; our HITL approval gate (the **SRE / Ops
  persona**, shared with unit D4) reviews the proposed plan before that human acts.
- **This extends the vision:** the after-the-code agents may **propose actionable changes**, not
  only review — but stop short of execution. "Author a new pipeline" is in scope as *authoring*
  (produce the definition + commands), not as *deploying* it.

## Consequences

- **Easier:** `infra_audit`'s single-boundary, read-only credential model is the pattern for all
  three clouds; blast radius stays bounded; no secrets-management or cloud-write-token work is
  needed for Track C v1. R1 shrinks back to a genuinely one-to-three-session packaging unit.
- **Complementary to D4, not overlapping:** a proposed cloud change opens an approval assigned to
  SRE / Ops; the sign-off object, `ratified_against_version`, and staleness on sections 07 / 11
  remain D4's mechanics. Track C produces the work those sections describe.
- **Deferred / ruled out** (each needs a new ADR to revisit): agent-executed cloud mutations;
  hosted-app-held cloud credentials; auto-run of any generated cloud command; property-level
  (not just presence/absence) infra drift as a write trigger.
- **Track C needs its own Mode A** — `spec-plan.md` + `tasks/` under `docs/constitution/specs/`,
  no code — before anything is built. Its units are seeded in the unit catalog. `phase-4/02`
  (infra audit) is the code it starts from.
- **A recurring `infra_audit` extension question is now settled:** extending live-query to GCP/AWS
  is additive under this ADR's boundary and does not need its own ADR; anything that writes does.

## Amendment (2026-09-08) — the credential-location clause is narrowed by ADRs 0078/0079/0083

[ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§7 and [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
narrowed "read-only cloud credentials, held in the execution runtime, never in the hosted app": cloud
access is now **federated and credential-free** — customer-created trust grants, short-lived credentials
resolved through the `cloud_credentials` seam, exercisable from the hosted worker. What is untouched and
re-affirmed: **read-only, propose-only** — agents never apply a cloud mutation; the org's IAM and a
human gate are the write boundary. [ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
narrowed it again for the remediation pass. The "hosted-app-held cloud credentials" ruled-out line above
predates federation and is superseded on that specific point.

## Amendment (2026-09-28) — ADR 0226 retires the ADO ticket chain

[0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md): work enters only through the web app and Claude Code. The ADO ticket chain (`/ado-webhook`,
`AdoBoardsWebhookHandler`, `plan --from-ticket`, the ticket `feature_intent` mint, the spec
write-back, the ADO Boards client, the lookup by ADO project) is removed. The parts of this ADR that
describe it are historical; everything else here stands.

# 0061. Cloud operations is three agents — two solution-proposers and one problem-finder — proposing through a terminal the human drives

**Status:** Accepted
**Date:** 2026-08-30
**Implements:** [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
**Extends:** [ADR 0036](0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md) (to CI systems)
**Relates:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md), [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md); unit **D4**

## Context

[ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
split "reach the org's cloud" out of the webhook receiver into **Track C** — units R6–R9 in the
`R` series — and set its boundary: read-only cloud credentials in the execution runtime only,
agents **propose** a plan plus the exact commands and **never apply** a cloud mutation, the org's
own cloud IAM plus an SRE/Ops approval gate are the write controls. It named candidate agents
Infrastructure / DevOps / SRE (SRE new — a persona today, not an agent) and said *"the whole group
needs its own Mode A before any code."*

That Mode A ran 2026-08-30. It had to settle: the agent split and the Infra-vs-SRE overlap; how
"propose, don't execute" works concretely once a human has to run the command; which CI systems are
in scope; the read-only credential model for GCP and AWS; and the spec structure.

The starting code is `agent_core/infra_audit.py` + `agent_core/integrations/azure_resource_query.py`
(phase-4/02): **Azure only, read-only**, Bicep-declared-resource presence/absence drift, with a
deliberate single-boundary credential model — one `list` call, no write method referenced, the cloud
SDK import lazy inside one function. `agent_core/secrets.py::SecretResolver` and
`agent_core/models/tenant.py::TenantEnvironment` already carry all three clouds
(`azure`/`aws`/`gcp` sub-models, `cloud_provider`, Key Vault / Secrets Manager / GCP Secret Manager).

## Decision

### 1. Three agents — two roles

| Agent | Role | Answers / proposes | Units |
|---|---|---|---|
| **Infrastructure** | *solution-proposer* | infra-state Q&A from live cloud state; config-change proposals | R6, R7 |
| **DevOps** | *solution-proposer* | pipeline-operations Q&A; existing-pipeline re-run proposals; new-pipeline authoring | R8, R9 |
| **SRE** | *problem-finder* | surfaces reliability problems and release-risk posture; **proposes no remediation**; feeds unit **D4** (§11 Risks sign-off) | R10 (new) |

- **Routing principle:** an infra-state question goes to Infrastructure; a pipeline-operations
  question goes to DevOps; grey-zone questions may be handled by either. This is a routing
  convenience, not a hard partition.
- **Infra-vs-SRE is resolved by role, not domain:** both touch reliability, but Infrastructure
  *proposes the fix* and SRE *names the problem and stops*. The SRE agent never emits a change plan
  or a command to run.
- **The SRE agent and the SRE/Ops persona coexist** — the standard
  [§6.3](../vision/product-vision.md) pair. The **agent** drafts reliability findings; the
  **persona** (the human) ratifies §07 Deployment View and §11 Risks (unit D4) and is the approver
  on every R7 / R8 / R9 proposal gate ([ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
  ADR 0057). Making the SRE agent does not make the persona redundant, and the agent's output is
  never a signature.
- This ADR **is the seam ADR for all three agents** (K1). Each still gets its own
  `map/02-module-graph.md` row and agent-registry / capability-card entry when it is built (Mode B).

### 2. Execution model — the instrumented terminal is the coding tool's terminal

No proposal is ever auto-applied — restating ADR 0057, and making it concrete:

- A proposal is a **change plan + the literal commands** (`az` / `gcloud` / `aws`, or the
  pipeline-system command) needed to apply it, plus a set of **read-only `expected_check`
  commands** that confirm the change landed.
- The human runs the command in the **coding tool's own terminal** (Claude Code / the VS Code
  extension) — the same session the agent proposed from. The execution runtime captures the
  command's stdout and exit code and runs the `expected_check` commands, feeding the result back to
  the agent and to the approval gate. This closes the loop (did it work?) without the platform ever
  issuing the mutating call.
- **The platform itself only ever issues read-only cloud calls** — for Q&A, for the pre-proposal
  read, and for `expected_check`. This is the phase-4/02 "read-only by construction" line extended
  to all of Track C.
- **A dedicated hosted terminal pane is out of scope.** The hosted app never executes
  ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)); a hosted PTY surface, if
  ever wanted outside a coding tool, is its own unit and its own ADR.

### 3. IaC-declared resources — propose the template edit *and* the commands

When a resource involved in a config-change proposal is declared in an IaC template in the repo
(Bicep, Terraform, …), the Infrastructure agent proposes **both**:

- an **edit to that template** as a **draft PR** — the platform's existing sanctioned write path
  (draft PR against code, human merges), so the change gets CI and review and the template stays in
  sync with reality; and
- the equivalent **cloud CLI commands**, which is what actually applies the change before/without
  the pipeline, and the only option for a resource that is not IaC-declared (console / click-ops).

### 4. All three pipeline systems are first-class

**GitHub Actions, Azure Pipelines, and AWS (CodePipeline / CodeBuild)** are all first-class for
R8 / R9 — the same reasoning as [ADR 0036](0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)
for deploy targets, applied to CI systems. The specs use an **adapter-per-system** shape (mirroring
`cloud_deployment/agent_serverless/adapters/`): GitHub Actions is built first as the reference
adapter, the other two implement the same read/propose interface. Agent logic is shared; per-system
code is thin.

### 5. Read-only credential model for GCP and AWS

- The customer supplies a credential **pre-scoped to a read-only role** — Azure **Reader**, AWS
  **`ReadOnlyAccess`** (or `ViewOnlyAccess`), GCP **`roles/viewer`**. The required role per cloud is
  documented in `cloud_deployment/README.md`.
- Read-only is **also asserted by construction**: the new query modules call only `list` / `get` /
  `describe` SDK methods, grep-enforced in tests exactly as phase-4/02's success criterion
  ("grepped clean of `create`/`update`/`delete`/`begin_*`").
- Credentials resolve through the existing `SecretResolver` + `TenantEnvironment` path — no new
  secrets plumbing. This is the additive extension of `infra_audit`'s Azure-only boundary that
  ADR 0057 already authorised without a new ADR; recorded here for completeness.

### 6. Units and specs

| Unit | Agent | Capability | Spec |
|---|---|---|---|
| **R6** | Infrastructure | live infra Q&A, all three clouds (extends `infra_audit`) | `phase-b/21` |
| **R7** | Infrastructure | config-change proposals as a reviewable artifact + SRE/Ops gate | `phase-b/22` |
| **R8** | DevOps | existing-pipeline read + re-run proposal, all three CI systems | `phase-b/23` |
| **R9** | DevOps | new-pipeline authoring (never deploy); pairs with D4 / D5 | `phase-b/24` |
| **R10** | SRE | reliability-posture / problem-detection digest; feeds D4 | `phase-b/25` |

Dependency order: **R6 → R7 → R8 → R9**, and **R6 + R8 → R10**. R6 builds the shared read-only
cloud-query foundation the others inherit; R7 builds the proposal-artifact + gate helper R8 / R9
reuse.

## Consequences

- **Three new agent seams**, authorised here; each gets its `map/` row + registry entry at build
  time. `agent_core/agents/` grows from six to nine agents.
- **The SRE agent ships now** producing a reliability digest as a run type in **Activity**
  ([ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)); the wiring into D4's
  §11 sign-off is a documented seam D4 picks up when it is built. R10 does **not** wait on D4.
- **Complementary to D4, not overlapping** (as ADR 0057 already said): a proposal opens an approval
  assigned to the SRE/Ops persona; the sign-off object, `ratified_against_version`, and staleness on
  §07 / §11 stay D4's mechanics. Track C produces the content those sections describe.
- **Deferred / ruled out** (each needs a new ADR to revisit): agent-executed cloud mutations (still,
  per ADR 0057); a hosted terminal pane; a multi-turn conversational endpoint for R6 (v1 is a
  parameterised query + narration); property-level infra drift as a write trigger (still ADR 0057);
  a fourth "reliability lead" persona beyond SRE/Ops.
- **Not scheduled ahead of a signed org's requirement** ([ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
  as amended). The specs are written and `decisions-closed`; they wait in the catalog.

## Amendment (2026-09-08) — §5's static-credential model is reversed by ADRs 0078/0079

[ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
explicitly rejects this ADR §5's pre-scoped static read-only roles (Azure Reader, AWS
`ReadOnlyAccess`/`ViewOnlyAccess`, GCP `roles/viewer`) as over-privileged, and replaces static keys with
customer-created federated trust grants; [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
moves resolution out of `SecretResolver` into the dedicated `cloud_credentials` seam. A session
implementing Track C from §5 alone would re-derive the dead model — read 0078 §5's per-feature
least-privilege scopes and 0079's seam instead. The agent split (two proposers + SRE problem-finder),
propose-never-apply, and the human's-terminal execution model are unchanged.

## Amendment (2026-09-17) — §3's draft PR is opened from a developer's runtime, never by our servers

[ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§4: a template edit stays a proposal in the app; the draft PR is opened from a developer's own Claude
Code session with their own git credentials. Hosted jobs refuse `open_draft_pr`. Decided, not built (unit R19).

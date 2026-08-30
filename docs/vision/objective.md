This document frames the platform at a **long-term** level — the full ~20-agent, multi-cloud
vision: **what** the platform is made of. For **why** it exists at all — the thesis about specs
replacing code as the unit stakeholders manage — see [product-vision.md](product-vision.md); for
**how** intent is represented and negotiated, see [spec-ontology.md](spec-ontology.md).

It is **not** the near-term build spec: for what's actually being built now, and the
exceptions pulled forward from this vision, see
[status/direction-wedge.md](../status/direction-wedge.md) and
[roadmap/implementation-plan.md](../archive/roadmap/implementation-plan.md).

---

## Platform delivery strategy

The platform is **not** a choice between “deployable product” and “SDK.” It is four layers that work together:

| Layer | What it is | Purpose |
|-------|-----------|---------|
| **SDK core** (`agent-platform`) | Agents, pipeline, context bus, integrations | Single source of agent logic; extended by us and power users |
| **Deployment templates** | Per-cloud zip + IaC + env schema | One-click or guided deploy to Azure Functions, AWS Lambda, GCP Cloud Functions |
| **Agent templates** | Declarative YAML per use case (Cases 1–9) | Agent builder catalog — triggers, artifacts, outputs, monitoring hooks |
| **Monitoring platform** | Orchestrator + history + evaluation | Run tracking, performance feedback, drift detection — regardless of where the agent runs |

**Rule for implementation:** Business logic lives in the SDK. Cloud-specific code is a thin adapter (~event normalization + HTTP wrapper). Git-provider-specific code is a swappable integration (webhook, diff fetch, PR comment). Never fork agent logic per cloud or per customer.

### Two different “deploy” concepts

Do not conflate these — they produce different artifacts in different places:

| Concept | Entry point | What is produced | Where it lives |
|---------|-------------|------------------|--------------|
| **Repo onboarding** | `agent-cli onboard-repo --repo-url` | `codebase-map.json`, product constitution | **Customer repo** (knowledge + Model A trigger) |
| **Agent runtime** | Serverless deploy (Model B) or customer CI (Model A) | Python package + env config + tenant routing | **Customer CI** or **vendor cloud** |

Repo onboarding prepares **knowledge artifacts** agents need. Runtime deployment packages **executable agents** that consume those artifacts.

### Deployment models (trust boundaries)

Customers adopt under different trust models. All three remain first-class — see [specs/phase-0/06-ci-trigger/spec-plan.md](../constitution/specs/phase-0/06-ci-trigger/spec-plan.md).

| Model | Who runs compute | Typical trigger | Agent IP / prompts |
|-------|------------------|-----------------|-------------------|
| **A — Customer-hosted** | Customer (GitHub Actions, ADO Pipeline, their Function App) | Workflow in customer repo | Customer may inspect; runs in their boundary |
| **B — Vendor-hosted** | Our platform (Azure / AWS / GCP serverless) | Git provider webhook → our endpoint | Closed-source in our environment |
| **A′ — Hybrid** | Our platform | Customer CI calls our HTTP API | Customer trigger, vendor compute |

Implementation shares one pipeline (`prepare_tenant_artifacts` → PU → CIA → output) across local CLI, Model A CI, and Model B webhook.

### Artifact taxonomy

Every agent run depends on three artifact classes:

**1. Knowledge artifacts (per repo / tenant)**

- `codebase-map.json` — dependency graph from graphify
- `constitution/product/product-rules.md` — product rules and decisions
- Future: architecture constitution, review policies

Model A: committed in repo. Model B: referenced by URI (blob storage), fetched at runtime.

> **Vision update 2026-08-29 — intended placement, not built.** The list above is the *current*
> onboarding shape. [knowledge-placement.md](knowledge-placement.md) replaces it in intent: Product
> Understanding is **one hosted object per product** (a product may have many repos; the brain is not
> copied into each). Git keeps **code** and a **thin per-repo file**. Our process never lands in
> customer git. Org-wide knowledge is deferred. `decisions/` and specs are left drifting until the
> current implementation set completes.

**2. Runtime package (per deployment)**

- `agent-platform` Python package — agents, pipeline, monitoring hooks
- Thin cloud adapter (`azure_functions.py`, future `aws_lambda.py`, `gcp_cloud_functions.py`)
- Environment: LLM keys, webhook secrets, Git App credentials, tenant registry

**3. Telemetry artifacts (per run)**

- `AgentRunRecord` — standardized run event (tenant, repo, status, latency, tokens, errors)
- Append-only history (JSONL today; orchestrator queue later)
- Feeds Agent Evaluation Engine for drift, cost, and reliability tracking

All deployment paths must emit the same telemetry shape so monitoring works whether the agent ran locally, in customer CI, or in our cloud.

### Multi-cloud delivery

Target clouds: **Azure Functions**, **AWS Lambda**, **GCP Cloud Functions / Cloud Run**.

```
Agent template (YAML)  →  agent-platform SDK  →  cloud adapter  →  monitoring sink
                              ↑                      ↑
                         shared pipeline      zip + IaC per cloud
```

Each cloud gets the same core zip and a different wrapper. IaC (Bicep / SAM / Terraform) is generated from agent templates — not hand-written per customer.

Triggers supported over time: HTTP/webhook, queue/bus, timer/scheduler. Phase 0–1 validates HTTP webhook (PR opened); later phases add cron and queue triggers for Cases 3, 6, 7.

### Git provider adapters

GitHub is the Phase 0 reference. Azure DevOps and others follow the same adapter pattern — swap integrations, not agent logic:

| Concern | GitHub (today) | Azure DevOps (future) |
|---------|----------------|----------------------|
| Trigger | GitHub App webhook / Actions | ADO Service Hook / Pipeline YAML |
| Diff fetch | GitHub REST / `gh` CLI | ADO REST API |
| Output | Sticky PR comment | ADO PR thread |
| Model A CI | `.github/workflows/` | `azure-pipelines.yml` calling `agent-cli` |

### Agent templates (agent builder vision)

Each minimum viable case ([minimum-viable-cases.md](minimum-viable-cases.md)) maps to a declarative agent template:

- `agent_type` — which agents run (e.g. PU + CIA + PR Review)
- `triggers` — webhook events, schedule, manual CLI
- `artifacts` — map and constitution URIs or repo paths
- `outputs` — PR comment, inbox, ticket update
- `monitoring` — history sink, metrics to collect

Templates are the catalog for an agent builder UI and the input to the serverless deployer. New use cases add a template + SDK agent module — not a new deployment architecture.

### What to build when (alignment with phases)

| Phase | Delivery focus |
|-------|----------------|
| **0** | SDK + local CLI + repo onboarding + Model A scaffold + Model B handler (code-complete) |
| **1** | Live Model B on Azure; AWS/GCP adapters; VS Code thin client; extend telemetry fields |
| **2+** | Agent templates for spec/build cases; orchestrator; evaluation engine |
| **4** | Timer/queue triggers for scheduled audit agents |

---

# 0. Standalone Command Center (tool-agnostic dashboard)

### Goal

A standalone application, independent of any single coding tool's plugin ecosystem, that gives
a team one dashboard and approval layer over AI coding activity — starting with **Claude Code,
Cursor, and GitHub Copilot**. This platform's own six-agent loop is one connector among several,
not the center: a team gets value from the dashboard even if none of those agents have run.

### Responsibilities

* **Tool connectors** — ingest session/run activity from each coding tool, normalized into the
  same `AgentRunRecord` shape used internally (see Artifact taxonomy above)
* **Unified run history** — every session/PR/diff, across tools, in one timeline
* **Cross-tool approval inbox** — the Platform 3 approval/escalation model, scoped to any
  connected tool's proposed change, not only this platform's own agents
* **Cross-tool analytics** — adoption, override rate, and outcome per tool, team, and repo
* **Governance surface** — policy and guardrails applied uniformly regardless of source tool

Long-term scope, like Platforms 1–3 below — not part of the near-term wedge.
[roadmap/implementation-plan.md § Phase B](../archive/roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui)
is the nearest built thing today, with exactly one connector (this platform's own agents).

---

# 1. Software Development Platform

### Goal

Continuously understand, maintain, improve, and build software systems with minimal human involvement.

All agents below run through the **SDK core** and are delivered via **Model A, Model B, or local CLI** depending on customer trust model. Agent-specific logic never depends on a single cloud or git provider.

### Product Understanding Agent

**Goal:** Become the long-term brain of the product.

Responsibilities:

* Maintain Product Constitution
* Track business rules
* Track customer-specific behavior
* Track architectural decisions
* Update knowledge from PRs, incidents, and feature releases
* Provide context to all other agents

---

### Frontend Runtime Agent

**Goal:** Maintain production frontend health.

Responsibilities:

* Console log review
* Network/API analysis
* User experience issue detection
* Error trend analysis
* Improvement recommendations

---

### Frontend Architecture Agent

**Goal:** Maintain frontend code quality and architecture.

Responsibilities:

* Code review
* Dependency review
* Framework usage review
* Technical debt identification
* Constitution updates from code changes

---

### Backend Architecture Agent

**Goal:** Maintain backend system quality.

Responsibilities:

* Service review
* API review
* Design review
* Dependency analysis
* Constitution updates from code changes

---

### Database Agent

**Goal:** Maintain data health and performance.

Responsibilities:

* Schema review
* Query optimization
* Data consistency analysis
* Storage growth monitoring
* Migration review

---

### Infrastructure Agent

**Goal:** Maintain platform reliability.

Responsibilities:

* Infra review
* Event Hub review
* Service Bus review
* Background service review
* Reliability recommendations

---

### DevOps Agent

**Goal:** Maintain delivery pipeline quality.

Responsibilities:

* Pipeline review
* Deployment review
* Build optimization
* Release validation
* Environment configuration review

---

### Change Impact Analysis Agent

**Goal:** Predict consequences before changes occur.

Responsibilities:

* Dependency impact analysis
* API impact analysis
* Service impact analysis
* Database impact analysis
* Customer impact analysis
* Release risk generation

This becomes one of the most important agents.

---

### PR Review Agent

**Goal:** Prevent bad changes entering the system.

Responsibilities:

* PR analysis
* Architecture validation
* Constitution compliance
* Security review
* Quality review

---

### Code Correction Agent

**Goal:** Automatically remediate identified issues.

Responsibilities:

* Generate fixes
* Create patch proposals
* Submit corrections
* Human approval workflow

---

### Feature Planning Agent

**Goal:** Convert business intent into implementation plans.

Responsibilities:

* Analyze PBI
* Ask clarification questions
* Generate specifications
* Generate implementation plan
* Generate task breakdown

---

### Feature Build Agent

**Goal:** Deliver implementation from approved plans.

Responsibilities:

* Build features
* Create tests
* Update documentation
* Raise PRs
* Coordinate with review agents

---

### Incident Learning Agent

**Goal:** Ensure failures permanently improve the system.

Responsibilities:

* Incident analysis
* Root cause discovery
* Link incidents to code and PRs
* Update constitutions
* Update review policies
* Update planning policies

---

# 2. Agent Monitoring Platform

### Goal

Operate hundreds or thousands of agents safely and reliably — **across all deployment models and clouds**.

Every agent run, whether local, customer CI, or vendor serverless, reports into the same monitoring spine. Deployment choice must not fragment observability.

Responsibilities:

* Agent orchestration
* Context sharing
* Workflow coordination
* Objective tracking
* Retry management
* Feedback loops
* Agent termination
* Agent dependency management
* **Cross-cloud run ingestion** — standardized `AgentRunRecord` from every adapter
* **Performance tracking** — latency, token cost, success rate per tenant / agent type / cloud

---

### Agent Evaluation Engine

**Goal:** Determine whether agents are improving or degrading.

Responsibilities:

* Agent scoring
* Drift detection
* Reliability tracking
* Prompt effectiveness tracking
* Model effectiveness tracking
* Regression detection

This is likely your long-term moat. It closes the loop: run telemetry → evaluation → constitution and prompt updates → better agents.

---

### Agent History Engine

**Goal:** Maintain operational memory.

Responsibilities:

* Decision history
* Action history
* Context history
* Agent lineage
* Investigation support
* Historical comparisons

Phase 0 ships JSONL append-only audit. Production extends the same schema to durable storage and the orchestrator.

---

# 3. Agent Human Platform

### Goal

Create a controlled collaboration layer between humans and agents.

Responsibilities:

* Human approvals
* Escalations
* Agent supervision
* Analytics
* Governance

---

### Constitution Management

**Goal:** Continuously improve organizational knowledge.

Responsibilities:

* Product constitution updates
* Architecture constitution updates
* Review policy updates
* Engineering policy updates

---

### Feedback Intelligence

**Goal:** Learn from human interventions.

Responsibilities:

* Analyze overrides
* Identify recurring mistakes
* Detect weak prompts
* Detect missing context
* Recommend improvements

---

### Agent Performance Reviews

**Goal:** Measure agent effectiveness.

Responsibilities:

* Reliability tracking
* Success rate tracking
* Cost tracking
* Human intervention tracking
* Trend analysis

---

## Strategic differentiators

The unique pieces are not generic coding agents. Those will become commodities.

The differentiators are:

1. **Product Understanding Agent** — long-term product brain and context supplier
2. **Change Impact Analysis Agent** — blast-radius prediction before merge
3. **Incident Learning Agent** — failures permanently improve policy and constitution
4. **Code Correction Agent** — closes the loop from flagged risk to proposed safeguard, not just a warning
5. **Agent Evaluation Engine** — closed-loop quality and drift detection from run telemetry (long-term; not part of the near-term wedge)

Pulled forward alongside 1–4 as of 2026-08-16, closing the cycle from analysis to a built change:

6. **Feature Planning Agent** — turns a plain-language feature request into a scoped spec + task breakdown, using Product Understanding's repo context
7. **Feature Build Agent** — implements an approved task file, self-checks its own diff through Change Impact Analysis, and opens a draft PR for human approval

8. **Standalone Command Center** (§0 above) — a tool-agnostic dashboard and approval layer that
   works across Claude Code, Cursor, Copilot, and this platform's own agents alike, not
   generic coding-agent output itself; long-term, not part of the near-term wedge

The near-term wedge builds **1–4, 6, 7**; everything else here — the Agent Evaluation Engine,
multi-tenant/RBAC/orchestrator monitoring, the full agent template/multi-cloud delivery layer —
is long-term, grown out of the wedge once it has real users. See
[status/direction-wedge.md](../status/direction-wedge.md) for what's pulled forward and why.

The delivery layer (SDK + templates + multi-cloud adapters) is how these differentiators reach
customers at scale, long-term. It is not itself the moat — implementation effort should stay on
agent quality, not redeployment plumbing.

Implementation must not:

* Fork agent logic per cloud (Azure vs AWS vs GCP)
* Fork agent logic per git provider (GitHub vs ADO)
* Ship a new deployment architecture per use case (use agent templates instead)
* Build monitoring only for vendor-hosted runs (telemetry is universal)

Implementation must:

* Keep `agent-platform` as the single SDK core
* Add cloud and git adapters as thin wrappers
* Emit standardized run records from every entry point (CLI, CI, webhook)
* Map each minimum viable case to one agent template over time

---

## The document layer the agents work inside

The agents in §1–§3 above are executors. What they execute against is a **live architecture
description**: one product-level arc42 baseline, plus a per-feature change set against it (a *Feature
Dossier*), with each arc42 section accountable to a named persona rather than the document as a whole
belonging to anyone. Agents draft sections; personas ratify them. Correspondence between sections is
what makes cross-feature impact visible, and staleness propagation across those links — when an
upstream section moves, what is now ratified against a version that no longer holds — is the
capability an approval queue cannot provide.

Formalized in [spec-ontology.md](spec-ontology.md), built on ISO/IEC/IEEE 42010 and arc42 rather than
on a coding-tool artifact model. It names **five** gaps in this document's agent catalog: nothing drafts
architecture sections (02, 04, 08, 09); nothing owns post-QA business validation or post-release
go-to-market; two personas the catalog implies but never names — Security / Compliance and
SRE / Ops — are accountable for sections no current agent produces; and (added 2026-08-27,
[ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md))
**nothing triages a stalled decision queue.** Every agent above operates on repository artifacts; triage
operates on people and pending decisions, which is a different shape. §3 *Agent Human Platform* names
escalation as a platform responsibility, but no agent does it. Deliberately not created — the queue's
visible behaviour (ageing, colour, urgency with a reason) is deterministic and needs no model;
**assignment is an admin act, not an inference**
([ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)); and an
uncovered or stalled slot already has a defined fallback
([ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)). Long-term framing, same status as
the rest of this document — not the near-term build spec.

## Open questions and debate

Unresolved judgment calls and comparable-tool discussion that bear on this document's framing
have moved to [open-questions.md](open-questions.md), split out 2026-08-22 to keep this
document to the platform's actual shape. Not tracked gaps — those live in
[status/current-implementation.md](../status/current-implementation.md) and
[roadmap/implementation-plan.md](../archive/roadmap/implementation-plan.md).

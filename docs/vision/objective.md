This is how we frame the platform at a **long-term** level — the full ~20-agent, multi-cloud vision. It is **not** the near-term build spec. For what to actually build right now, see [status/current-implementation.md § Direction: Claude Code ecosystem wedge](../status/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority): a **six-agent closed loop** (Product Understanding, Change Impact Analysis, Incident Learning, Code Correction, and — pulled forward 2026-08-16 — Feature Planning, Feature Build) built on the **Claude Agent SDK** and distributed as a **Claude Code skill/plugin** — not the multi-cloud SDK/deployment-template/agent-template/monitoring-platform layering described below, and not the GitHub Actions / Azure Functions distribution models described below. Those remain the long-term direction once the wedge has real users, not a prerequisite for it. **Exception, decided 2026-08-10:** the backend/UI slice of §2 (Agent Monitoring Platform) and §3 (Agent Human Platform) below — run history, an approval inbox — is pulled forward as [roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui), scoped to a single-tenant v1 that fits the wedge; the multi-tenant/RBAC/orchestrator parts of those sections stay long-term (v2+ in Phase B). **Exception, decided 2026-08-16:** the GCP Cloud Functions adapter (part of §"Multi-cloud delivery" below) and a Supabase/Postgres storage backend for Phase B are also pulled forward near-term, scoped to reaching the wedge's first external tester (deploys on Google Cloud + Supabase) rather than general multi-cloud support — see [status/current-implementation.md § Deployment target: GCP + Supabase](../status/current-implementation.md#deployment-target-gcp--supabase-2026-08-16). **Also decided 2026-08-16:** Fireworks AI is a formally supported alternate model provider for wedge agents, swappable via the existing `LLMClient` protocol config (not inside the Claude Agent SDK's own `claude` CLI subprocess, which stays Anthropic-only) — see [status/current-implementation.md § Model provider: Fireworks](../status/current-implementation.md#model-provider-fireworks-as-a-first-class-option-2026-08-16). See [roadmap/implementation-plan.md](../roadmap/implementation-plan.md) for phase ordering.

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
| **Repo onboarding** | `agent-cli deploy --repo-url` | `codebase-map.json`, product constitution, CI workflow, demo branch | **Customer repo** (knowledge + Model A trigger) |
| **Agent runtime** | Serverless deploy (Model B) or customer CI (Model A) | Python package + env config + tenant routing | **Customer CI** or **vendor cloud** |

Repo onboarding prepares **knowledge artifacts** agents need. Runtime deployment packages **executable agents** that consume those artifacts.

### Deployment models (trust boundaries)

Customers adopt under different trust models. All three remain first-class — see [specs/phase-0/06-ci-trigger/spec-plan.md](../../specs/phase-0/06-ci-trigger/spec-plan.md).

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

One standalone application that a team installs regardless of which AI coding tools they
already use — a control plane and dashboard that sits *above* individual coding assistants,
not inside one of them.

This platform's own six-agent loop is **one connector among several**, not the center of this
platform. The dashboard's value comes from aggregating and governing agent activity across
whatever tools an org has actually adopted — starting with **Claude Code, Cursor, and GitHub
Copilot** — not from requiring an org to standardize on this platform's own agents first. A
team gets value from day one even if none of the six SDLC agents above have ever run.

This reframes, rather than duplicates, Platforms 2 and 3 below: the monitoring spine and the
human-approval layer they describe are the same spine this Command Center runs on — but fed
by many external connectors, with this platform's own agents as the reference connector
rather than the only source.

### Responsibilities

* **Tool connectors** — ingest session/run activity from Claude Code, Cursor, GitHub Copilot,
  and (over time) other coding tools, each normalized into the same `AgentRunRecord` telemetry
  shape already used internally (see Artifact taxonomy above) so one dashboard, one approval
  inbox, and one analytics view work regardless of source tool
* **Unified run history** — every session/PR/diff a connected tool touched, in one timeline,
  not one dashboard per tool
* **Cross-tool approval inbox** — the same approval/escalation model as Platform 3 (Agent
  Human Platform), but scoped to *any* connected tool's proposed change, not only this
  platform's own agents
* **Cross-tool analytics** — adoption, override rate, and outcome tracking per tool, per team,
  per repo — the basis for an eventual "which coding tool is actually working for us" view
* **Governance surface** — policy and guardrails that apply uniformly regardless of which
  underlying coding tool produced the change

### Why standalone, not a plugin

A plugin lives inside one tool's ecosystem (see "Two ways work arrives here" and the plugin
distribution model in [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)).
A standalone application is not scoped to any one tool's plugin marketplace — it is the layer
an org runs once, and every connector (including this platform's own plugin) reports into it.
The plugin distribution decided in ADR 0011 is how this platform's *own* agents reach a
developer's editor; the Command Center is the separate, longer-lived surface that outlives any
single tool's plugin API.

### Relationship to the near-term wedge

Long-term scope, like Platforms 1–3 below — **not** part of the near-term wedge (see banner at
top of this document). Phase B's single-tenant backend/UI
([roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui))
is the nearest built thing to this today, but it has exactly one connector (this platform's own
agents) and no tool-agnostic ingestion. See [open-questions.md](open-questions.md) for the
unresolved question of whether Phase B becomes this Command Center's first connector or stays
a separate product.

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

The near-term wedge (see [status/current-implementation.md](../status/current-implementation.md)) builds **1–4, 6, 7** on the Claude Agent SDK (with Fireworks AI as a formally supported alternate model provider — see the banner above), as a Claude Code skill. The Agent Evaluation Engine and the multi-tenant/RBAC/orchestrator parts of the monitoring/human platforms are still long-term — they grow out of the wedge once it has real users. The single-tenant backend/UI slice of those platforms (run history, approval inbox) is the exception: planned now as [roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui) rather than deferred, since it removes real operator friction (reading JSONL directly, approving via bare `gh pr` commands) before the wedge has any users beyond its own operator. Feature Planning/Build are scoped narrow (single-repo, draft PR only, human-approved) rather than the long-term Cases 4/5 SaaS workflow — see [roadmap/implementation-plan.md § Phase 2](../roadmap/implementation-plan.md#phase-2-ai-powered-specs--code-generation-skus-cases-4--5).

**Delivery layer** (SDK + templates + multi-cloud adapters) is how those differentiators reach customers **at scale, long-term** — it is not itself the moat, but it must stay thin and consistent so implementation effort stays on agent quality, not redeployment plumbing. It is explicitly **not** the near-term delivery path (see banner at top of this document).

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

## Open questions and debate

Unresolved judgment calls and comparable-tool discussion that bear on this document's framing
have moved to [open-questions.md](open-questions.md), split out 2026-08-22 to keep this
document to the platform's actual shape. Not tracked gaps — those live in
[status/current-implementation.md](../status/current-implementation.md) and
[roadmap/implementation-plan.md](../roadmap/implementation-plan.md).

This is how we frame the platform at a **long-term** level — the full ~20-agent, multi-cloud vision. It is **not** the near-term build spec. For what to actually build right now, see [current-implementation.md § Direction: Claude Code ecosystem wedge](current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority): a four-agent closed loop (Product Understanding, Change Impact Analysis, Incident Learning, Code Correction) built on the **Claude Agent SDK** and distributed as a **Claude Code skill/plugin** — not the multi-cloud SDK/deployment-template/agent-template/monitoring-platform layering described below, and not the GitHub Actions / Azure Functions distribution models described below. Those remain the long-term direction once the wedge has real users, not a prerequisite for it. See [implementation-plan.md](implementation-plan.md) for phase ordering.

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

Customers adopt under different trust models. All three remain first-class — see [specs/phase-0/06-ci-trigger/spec-plan.md](../specs/phase-0/06-ci-trigger/spec-plan.md).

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

The near-term wedge (see [current-implementation.md](current-implementation.md)) builds **1–4** first, on the Claude Agent SDK, as a Claude Code skill. The Agent Evaluation Engine and the full monitoring/human platforms are long-term — they grow out of the wedge once it has real users.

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

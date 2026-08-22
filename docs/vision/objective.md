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

## Open Questions

Not tracked gaps (those live in [status/current-implementation.md](../status/current-implementation.md) and
[roadmap/implementation-plan.md](../roadmap/implementation-plan.md)) — these are unresolved judgment calls
that change what gets built next, kept here because they bear on the platform's framing,
not just its task list. Deliberately short: only items that would change direction if
answered differently, not a general risk list.

### Monetization × enterprise SDLC adoption, with a focus on MCP

1. **No pricing/monetization model is written down anywhere in this document**, despite
   this section's own header naming monetization as the goal. Is the paid product the
   hosted Model B / Phase B backend (multi-tenant SaaS), a licensed/enterprise tier of an
   MCP server, support-and-integration services on top of an open core, or something else?
   This determines which layer (SDK core vs. hosted backend vs. MCP packaging) is worth
   building next — right now nothing in the plan is sequenced *because* it earns money,
   only because it unblocks the next feature.
   **Working precedent found 2026-08-12:** [GrapeRoot](https://github.com/kunal12203/GrapeRoot)
   (1,016 stars, ~6 months old) runs exactly one version of this split today — an Apache-2.0
   CLI launcher (open) wrapping a proprietary graph-engine package sold via PyPI, installed
   across 12 different AI coding tools with one command. Not a hypothetical shape to weigh;
   a real, currently-operating comparable for "open launcher, closed/paid engine."
   **Two more concrete pricing comparables, also found 2026-08-12:** Macroscope's usage-based
   pricing is fully itemized, not just "usage-based" in the abstract — $0.01/Agent-credit
   (1,000 free/month/workspace), $0.05/KB for code review (min $0.50/review), $0.05/commit
   for status updates, with default spend caps ($10/review, $50/PR) and $100 free credit to
   start; no per-seat fee at all. Spiderbrain instead gates a free core tool behind a paid
   "Pro" tier for team-shared "Blueprints" (shared graph/context config) and hosted memory
   encryption — monetizing *team collaboration and security posture* on top of an otherwise-
   free single-user tool, a third distinct shape from GrapeRoot's proprietary-engine split.
   **Parked 2026-08-22:** still no decision — deliberately left open, not a prerequisite for the
   wedge. Revisit once there are real users to price for.
2. **The wedge distributes as a Claude Code plugin only.** `codebase-memory-mcp` — the
   tool this platform already depends on for code-graph queries — proves that a single
   MCP server reaches 43 different agent client surfaces (Cursor, Windsurf, Copilot, etc.)
   with one build, not just one editor's plugin ecosystem. Enterprises standardizing SDLC
   agents don't standardize on one client. Should Change Impact Analysis / Incident
   Learning / Code Correction (read-only query and propose-only actions, not the
   apply/test/push step) also ship as MCP tools, not just Claude Code skills — and does
   that supersede the plugin distribution or sit alongside it?
3. **If MCP becomes the distribution surface, does the differentiation still read as
   differentiated at the point of discovery?** This document's own "Strategic
   differentiators" section (above) names the incident-learning/governance loop as the
   moat, not generic code intelligence — but an MCP marketplace listing competes on tool
   names and one-line descriptions, the same shelf `codebase-memory-mcp` already occupies
   for code graphs. Losing on discoverability against a well-funded, single-purpose,
   already-trusted competitor is a real risk this document doesn't currently address.
   **Resolved 2026-08-22, see [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md):**
   questions #2 and #3 no longer apply to the primary distribution path. Distribution is plugins for
   popular coding tools (Claude Code, Cursor, Codex, and similarly popular tools), not a single MCP
   server reaching every client — MCP is scoped to individual agents shipping as MCP tools, not the
   ecosystem-wide surface. The discoverability risk in #3 still applies, narrower, to whichever
   individual agents get an MCP wrapper — that set is not yet decided.
4. **Enterprises installing an MCP server broadly expect the trust/security packaging
   `codebase-memory-mcp` itself demonstrates** — signed and checksummed releases, SLSA 3,
   OpenSSF Scorecard, every release artifact scanned and published with a 0/N-malicious
   VirusTotal result. Nothing in this platform's delivery layer addresses supply-chain
   trust signals today. Is that a blocker to monetizing an MCP-distributed path directly,
   or something a hosted SaaS wrapper (Model B) can absorb instead — i.e. sell the hosted
   version to enterprises and let the local/MCP path stay lower-trust-bar, open-source-only?
   **Resolved 2026-08-22:** the hosted SaaS (Model B) absorbs trust/security packaging. The
   local/plugin-distributed path stays lower-trust-bar, open-source-only — not a blocker to plugin
   distribution. Consistent with question #1's monetization split remaining otherwise undecided.

### Comparable-tool patterns worth weighing (found 2026-08-12, via GrapeRoot)

5. **Push vs. pull context delivery.** `codebase-memory-mcp` and this platform's own
   agents are both "pull": an agent calls a tool on demand and explores. GrapeRoot is
   "push": it ranks and pre-loads the relevant files into the prompt *before* the model
   sees the question, using a graph plus a per-session memory of what's been read/edited/
   queried — no exploration turns spent. `ProductUnderstandingAgent` already does a
   one-shot version of this (scopes context to modified files before the Change Impact
   LLM call), but doesn't persist or compound across turns/runs the way GrapeRoot's does.
   Worth asking directly: does our per-PR/per-diff analysis shape even benefit from a
   compounding session cache the way an interactive IDE assistant does, or is push-style
   pre-loading solving a problem (many-turn interactive sessions) we don't have?
   **Parked 2026-08-22:** deliberately not resolved now. Current behavior is confirmed as the
   intended near-term shape — per-PR/per-diff analysis based on that PR's diff, not a compounding
   cross-session cache. Kept here as a problem to revisit later, not abandoned.
6. **No mechanism updates the Product Constitution from agent activity.** This document's
   own Product Understanding Agent responsibilities (above) already name "update knowledge
   from PRs, incidents, and feature releases" as a goal, but nothing implements it —
   `constitution/product/product-rules.md` today is a static file a human edits by hand.
   GrapeRoot's `context-store.json` (persistent decisions/tasks/facts that evolve per
   project across sessions, separate from its code graph) is a concrete, working pattern
   for closing this gap, not just aspirational prose. Cost/implementation sizing of this
   is deliberately not assessed here yet — noted as a pattern to weigh, not a build decision.

### From the 2026-08-12 session (docs graph, connectors, native rewrite)

7. **Is the Docs↔Code Bridge Index (Phase C) worth building now**, or should it wait for a
   concrete failure case — an agent giving a wrong or incomplete answer specifically
   because it couldn't see a doc-to-code link — before spending the (now understood to be
   small) effort to build it?
   **Moot — built 2026-08-16:** this question was overtaken by events; see
   [roadmap/phase-c-docs-code-bridge.md](../roadmap/phase-c-docs-code-bridge.md). Left here, marked
   resolved, rather than deleted, so the original judgment call stays visible.
8. **The wedge still has no defined "proven itself" threshold.** Every long-term-phase
   item in this document and the implementation plan is gated on "once the wedge has real
   users," but nothing specifies what that means concretely — N real runs, one external
   adopter, a specific measured outcome. Left deliberately undefined as of 2026-08-12 at
   the user's choice, but it will eventually block a real go/no-go on the long-term phases
   without one.
   **Reaffirmed 2026-08-22:** stays deliberately undefined, by choice — not an oversight.
9. **Native-path monitoring parity is an accepted gap, not a decision.** The 2026-08-12
   native SDK skill rewrite means change-impact/code-correction runs invoked as Claude
   Code skills don't appear in the Phase B run history/approval inbox — only the
   subprocess-based `agent-cli impact`/`agent-cli correct` paths do. Fine while usage is
   low; worth revisiting once native invocation is the common path, not the exception.

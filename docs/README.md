# Build Requirements — Component Index

This folder breaks down [objective.md](objective.md) into build requirements for each component.

**Minimum viable cases** (one task per customer type, which agents to keep): [minimum-viable-cases.md](minimum-viable-cases.md)

**Current implementation** (specs vs code, mermaid diagrams): [current-implementation.md](current-implementation.md)

**Flow chart plan:** [flow-charts.md](flow-charts.md)

## Platform 1: Software Development Platform

Agents that understand, maintain, review, plan, and build software with minimal human involvement.

| Component | File |
|-----------|------|
| Product Understanding Agent | [product-understanding-agent.md](components/product-understanding-agent.md) |
| Frontend Runtime Agent | [frontend-runtime-agent.md](components/frontend-runtime-agent.md) |
| Frontend Architecture Agent | [frontend-architecture-agent.md](components/frontend-architecture-agent.md) |
| Backend Architecture Agent | [backend-architecture-agent.md](components/backend-architecture-agent.md) |
| Database Agent | [database-agent.md](components/database-agent.md) |
| Infrastructure Agent | [infrastructure-agent.md](components/infrastructure-agent.md) |
| DevOps Agent | [devops-agent.md](components/devops-agent.md) |
| Change Impact Analysis Agent | [change-impact-analysis-agent.md](components/change-impact-analysis-agent.md) |
| PR Review Agent | [pr-review-agent.md](components/pr-review-agent.md) |
| Code Correction Agent | [code-correction-agent.md](components/code-correction-agent.md) |
| Feature Planning Agent | [feature-planning-agent.md](components/feature-planning-agent.md) |
| Feature Build Agent | [feature-build-agent.md](components/feature-build-agent.md) |
| Incident Learning Agent | [incident-learning-agent.md](components/incident-learning-agent.md) |

## Platform 2: Agent Monitoring Platform

Infrastructure to run hundreds of agents safely and measure their effectiveness.

| Component | File | Description |
|-----------|------|-------------|
| Agent Orchestration & Runtime | [agent-monitoring-platform.md](components/agent-monitoring-platform.md) | Central orchestration of workflows and lifecycles |
| Agent Serverless Framework | [agent-serverless-framework.md](components/agent-serverless-framework.md) | Cloud-agnostic serverless deployment (Azure/AWS/GCP) with multi-triggers |
| Agent Evaluation Engine | [agent-evaluation-engine.md](components/agent-evaluation-engine.md) | Quality scoring, regression, and drift detection |
| Agent History Engine | [agent-history-engine.md](components/agent-history-engine.md) | Decision storage and audit trail tracking |

## Platform 3: Agent Human Platform

Controlled collaboration between humans and agents.

### Two human layers (keep separate in product)

| Layer | Who | What they approve | Component |
|-------|-----|-------------------|-----------|
| **Tenant operations** | Client's people | PR reports, specs, fix PRs, their constitution | [Agent Human Platform](components/agent-human-platform.md) |
| **Platform operations** | Your company | Core prompts, agent templates, eval rollouts, platform templates | [Platform Operations](components/platform-operations.md) |

Do **not** build one inbox or one approval flow for both. Different auth, UI, and data boundaries.

| Component | File | Audience | Description |
|-----------|------|----------|-------------|
| Human Collaboration Layer | [agent-human-platform.md](components/agent-human-platform.md) | Client | Core inbox and approval console for operations |
| VS Code Extension (Thin Client) | [agent-vscode-extension.md](components/agent-vscode-extension.md) | Client (Devs) | IDE-integrated workspace webview and annotations |
| Platform Operations | [platform-operations.md](components/platform-operations.md) | Internal | Global prompt management and global configurations |
| Constitution Management | [constitution-management.md](components/constitution-management.md) | Both | Editing and managing product rules and policies |
| Feedback Intelligence | [feedback-intelligence.md](components/feedback-intelligence.md) | Both | Machine learning of overrides and direct reviews |
| Agent Performance Reviews | [agent-performance-reviews.md](components/agent-performance-reviews.md) | Client / Internal | Quality, latency, cost, and usage metrics |

## Strategic differentiators

Per the objective, highest long-term value concentrates in:

1. Product Understanding Agent
2. Change Impact Analysis Agent
3. Incident Learning Agent
4. Agent Evaluation Engine

Build these with extra depth early.

## Multi-app / cloud environments

With multiple cloud applications (e.g. 3 apps), **most agents stay the same**. Only agents that connect to **live runtime, infra, or observability** need per-app config via an `AppEnvironment` registry (repos, cloud IDs, creds, pipeline IDs).

| Category | Agents | Notes |
|----------|--------|-------|
| **Per-app adapters** | Infrastructure, DevOps, Database, Frontend Runtime | Different cloud accounts, pipelines, DB endpoints, RUM/error tools per app |
| **Scoped data, shared logic** | Change Impact Analysis, Incident Learning, Backend Architecture, Product Understanding | Same agent code; graphs, rules, and knowledge tagged with `app_id` |
| **Cloud-agnostic** | All others (PR Review, Feature Build, Architecture review, Human Platform, etc.) | Work on git, constitution, and process only |

**Rule of thumb:** needs cloud credentials → per-app adapter. Needs git + constitution only → unchanged.

See each affected agent doc for what differs per environment.

## Planning docs

| Doc | Purpose |
|-----|---------|
| [objective.md](objective.md) | Three-platform vision |
| [implementation-plan.md](implementation-plan.md) | Phase roadmap by use case |
| [phase-0-bootstrapping.md](phase-0-bootstrapping.md) | Phase 0 CLI flows |
| [item-list.md](item-list.md) | Open architecture decisions |
| [flow-charts.md](flow-charts.md) | Diagram scope & index |
| [current-implementation.md](current-implementation.md) | Specs vs built code (narrative + links) |
| [diagrams/](diagrams/README.md) | Mermaid diagram sources (`.mmd`) |

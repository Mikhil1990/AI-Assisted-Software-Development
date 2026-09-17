# Agent Serverless Framework

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).
> **Model A / Model B below are retired** — [ADR 0149](../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) replaced the deployment split: our servers do all reading and non-code work, a developer's Claude Code writes code.


**Goal:** Enable developers to build trigger-agnostic agents locally and deploy them instantly to Azure Functions, AWS Lambda, or GCP Cloud Functions with support for multiple operational triggers.

---

## Architectural Isolation: Core SDK vs. Cloud Deployment

To support dual-trust models (Model A Customer-Hosted vs. Model B Vendor-Hosted) and keep local developer iteration extremely fast, the platform is structured into two completely decoupled and separate package spaces:

```
AI-Assisted-Software-Development/
│
├── agent_core/             # 🧠 THE CORE SDK (agent-platform)
│   ├── agents/             # Core agent brains (PU, CIA, PR Review, etc.)
│   ├── context/            # Codebase Map & Context Bus
│   ├── integrations/       # Git Provider clients (PR fetches, diff utilities)
│   ├── models/             # LLM Client configurations & Tenant schemas
│   └── cli.py              # Local CLI entrance
│
└── cloud_deployment/       # ☁️ CLOUD DEPLOYMENT PLATFORM (agent-platform-cloud)
    ├── agent_serverless/
    │   ├── adapters/       # Cloud adapters (e.g. Azure Functions webhook receiver)
    │   ├── deployer/       # IaC generators (Terraform / Bicep)
    │   └── local_runner.py # Webhook event local simulator (Model B)
    └── pyproject.toml      # Separate setuptools package definition
```

### 1. The Core SDK (`agent-platform`)
This contains the core agent logic, cognitive workflows, context schemas, and local execution pipelines.
- **Zero Cloud Leakage:** No serverless framework libraries, trigger bindings, or cloud SDKs are imported or required.
- **Local First:** Local developers iterate, test prompts, and run the `agent-cli` entirely within this clean space.
- **Model A Compliant:** Enterprise customers who run the PR analysis inside their own private runners (Model A CI) install *only* this core SDK—ensuring zero vendor-hosted deployment or webhook receiver code enters their boundary.

### 2. The Cloud Deployment Platform (`agent-platform-cloud`)
This contains serverless function adapters, event wrappers, webhook signature verifiers, and IaC generation templates.
- **Downstream Dependency:** It imports from `agent_core` and `agent_monitoring` to run the agent pipelines, but never leaks deployment adapters back into the core.
- **Thin Cloud Wrappers:** Cloud adapters are simple translation layers (~20 lines of code) that normalize cloud-specific event formats (e.g. AWS APIGatewayProxyRequest, GCP CloudEvent, Azure FunctionHttpRequest) into a standard payload and trigger the core SDK pipeline.
- **Model B Compliant:** Webhook-based, vendor-hosted tenants run inside this clean cloud environment.

---

## Core Capabilities

- **Unified Adapter Interface** — Abstract the core business logic of the agent away from the cloud environment. Adapters normalize external triggers into a unified standard event format before passing them to `agent_core.pipeline`.
- **Multi-Trigger Engine** — Support registering multiple trigger bindings as entry points:
  - *HTTP / Webhook trigger* (for real-time PR open/synchronize webhooks)
  - *Queue / Bus trigger* (for async decoupled workloads, e.g., Azure Service Bus, AWS SQS, GCP Pub/Sub)
  - *Timer / Scheduler trigger* (for scheduled audits, e.g., weekly compliance checks)
- **Local Runner Simulator** — A simulator (`cloud_deployment/agent_serverless/local_runner.py`) that mimics serverless triggers locally via signature-encrypted mock HTTP requests to allow fast offline debugging of the webhook pipeline.
- **Serverless Deployer (IaC Generator)** — Automated packaging scripts inside `cloud_deployment/agent_serverless/deployer/` that compile the deployment zip and generate target-specific resources (e.g., Azure ARM templates/Bicep, AWS SAM, or GCP Deployment Manager/Terraform).

---

## Inputs & Outputs

### Inputs Required
- **Local Agent Business Logic:** Python modules residing inside `agent_core/`.
- **Trigger Configuration:** YAML/JSON specifying webhook paths, queues, and cron patterns.
- **Environment Context:** Environment variables (`FIREWORKS_API_KEY`, `GITHUB_APP_PRIVATE_KEY`) or Key Vault mappings.

### Outputs Produced
- **Deployable Zip Artifacts:** For Azure Functions, AWS Lambda, or GCP Cloud Functions.
- **Auto-generated Infrastructure as Code (IaC):** Ready-to-deploy cloud infrastructure files.
- **Standardized Execution Telemetry:** Emitted through `agent_monitoring` to ensure telemetry is uniform whether run locally or in serverless environments.

---

## Build Checklist
- [x] Create clean separation of packages between root repository (`agent_core`) and `cloud_deployment/`.
- [x] Implement Azure Functions webhook adapter with HMAC signature verification.
- [x] Build local serverless simulator (`local_runner.py`) for webhook debugging.
- [ ] Implement AWS Lambda inbound adapter wrapper (`aws_lambda.py`).
- [ ] Implement GCP Cloud Functions inbound adapter wrapper (`gcp_cloud_functions.py`).
- [ ] Complete IaC generator templates for Bicep, SAM, and Terraform.

---

## Success Criteria
An agent can be written entirely locally within the Core SDK, tested offline using multiple mock serverless event triggers via `local_runner.py`, and deployed to Azure Functions, AWS Lambda, or GCP Cloud Functions with zero modifications to its core business logic.

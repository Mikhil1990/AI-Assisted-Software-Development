# Comprehensive Questions & Decisions List for Phase 0 & Phase 1

> # ⛔ FULLY SUPERSEDED (2026-08-27) — historical record only
>
> Every question below has since been answered elsewhere, or belongs to a path that was decided
> against. **Do not treat any question here as open**, and do not answer one from this file.
>
> | This file's part | Where it was actually settled |
> |---|---|
> | Part 1–2 (guinea pig repo, LLM provider, map generator, constitution storage) | [specs/phase-0/](../constitution/specs/phase-0/) 01–03; [ADR 0005](../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md) (provider is a seam, not a choice), [ADR 0010](../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) (graphify replaced) |
> | Parts 3, 5, 7–10 (Azure Functions / multi-cloud / VS Code / GitHub Actions distribution) | [ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md), [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md), [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md), [ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md); [specs/phase-1/07](../constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md) built the adapters |
>
> Genuinely open questions live in [open-questions.md](open-questions.md). This file is kept only so
> the original framing of Phase 0/1 stays visible.

> **⚠️ Legacy / deferred.** These questions are about the Azure Functions / multi-cloud / VS Code extension / GitHub Actions distribution path (Model A/B). That path is **not** the near-term build — the current priority is a Claude Agent SDK + Claude Code skill wedge (see [status/current-implementation.md § Direction](../status/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority)), which needs none of Parts 3, 5, 7, 8, 9, or 10 below. Part 1–2 (guinea pig repo, LLM provider, graphify, constitution storage) are still relevant background. Revisit the rest only when the wedge has proven itself and the platform expands to hosted/multi-cloud distribution. **2026-09-17:** the Model A/B split itself is retired by [ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md).

To make sure we capture 100% of the details needed to execute Phase 0 and Phase 1, we must resolve these specific architectural and deployment questions. Answering these will form our complete, unambiguous build spec.

---

## Part 1: Guinea Pig Repository & LLM Engine

### 1. Guinea Pig Repository Selection
Which language/ecosystem matches what you and your colleague are most comfortable working with?
* **A.** Python (FastAPI Full-Stack Template - robust database models, routes, schemas)
* **B.** Node.js (RealWorld Express App - SQL/NoSQL backend API)
* **C.** Next.js (Taxonomy - Prisma schema, Next.js App Router, React frontend)
* **D.** Other (Please specify)

### 2. LLM Provider and Specific Models
Which LLM provider and models should the local scripts and agents target for Phase 0 and Phase 1?
* *Examples: Anthropic Claude (Sonnet 3.5), OpenAI (GPT-4o), Gemini 1.5 Pro, or standard local models?*

---

## Part 2: Product Understanding & Graphify Strategy

### 3. The `graphify` Mapping Tool
To build the "Product Understanding" graph memory, we need a structural map of files, imports, and endpoints.
* **A.** Do you have a specific VS Code extension, npm package, or AST-parser tool in mind for `graphify`?
* **B.** Or should we write a simple, custom AST-parser script in Phase 0 (e.g., Python `ast` module or TS Compiler API) to generate this `codebase-map.json` file representing dependencies?

### 4. Product Constitution Storage
Where should the generated Product Constitution and metadata live during development and runtime?
* **A.** Checked directly into the cloned repo under `constitution/product/` (Git-native and versioned).
* **B.** Stored in a database/blob storage (better for multi-tenant, but adds early infra overhead).

---

## Part 3: Local-to-Azure Serverless Deployment

### 5. Serverless Language & Runtime Model
Since we want agents built locally and deployed easily to Azure Functions (with extension to AWS/GCP):
* Which programming model and language should we use for the serverless functions?
  * *Option A:* Python v2 Programming Model (`azure-functions` decorator-based)
  * *Option B:* TypeScript v4 Programming Model (`@azure/functions` module-based)

### 6. Local Serverless Emulator & Debugging
How should developers test the serverless triggers locally before publishing to cloud?
* **A.** Use official Azure Functions Core Tools CLI (`func start` with local endpoints) (Recommended).
* **B.** Use a custom mock Python/TS script runner that parses trigger event payloads locally.

### 7. Deployment Method from Local Env
How should local-to-cloud deployments be executed from the local machine?
* **A.** VS Code Azure Functions Extension (GUI-click, excellent for individual devs).
* **B.** Azure Functions Core Tools CLI (`func azure functionapp publish <AppName>` - automated, scriptable).
* **C.** Infrastructure-as-Code (Terraform or Azure Bicep deploying pre-zipped build artifacts).

### 8. Cloud Secrets & API Key Management
How should LLM API keys and credentials be injected securely when deployed to Azure Functions?
* **A.** App Settings (environment variables) stored directly in the Function App config.
* **B.** Bound to Azure Key Vault (more secure, enterprise-grade, but requires more setup).

---

## Part 4: Trigger-Based Architecture (Multi-Triggers)

### 9. Handling Multiple Triggers in Business Logic
We want our agents to support multiple trigger types (e.g., HTTP Webhook, Message Queue, Cron/Timer). How should the agent code handle these?
* **A.** **Unified Entry Point (Router Pattern):** The Azure Function has separate trigger triggers (HTTP, Service Bus Queue, Timer) but they all convert their payloads to a unified `AgentEvent` and call a single central class:
  `AgentExecutor.run(event)`
* **B.** **Decoupled Functions:** Separate Azure Function directories/functions for each trigger type, each housing unique trigger-handling code.

### 10. Which Specific Triggers are Needed for Phase 1?
To prove the MVP workflow, which triggers must be implemented first?
* **[ ] HTTP Trigger:** For immediate on-demand analysis triggered from the VS Code extension sidebar.
* **[ ] Webhook Trigger:** Listening to GitHub/GitLab webhook events on Pull Requests.
* **[ ] Cron/Timer Trigger:** For scheduled codebase audits/compliance checks.
* **[ ] Queue Trigger (Azure Service Bus / SQS):** For async, decoupled PR checks.

---

## Part 5: Secure VS Code Integration (Thin Client)

### 11. VS Code Extension to Azure Function Communication
To keep the agent prompts and core logic secure (closed-source):
* **A.** **Direct HTTP Connection:** The VS Code extension talks directly to the deployed Azure Function's HTTPS endpoint with an `x-functions-key` API key header.
* **B.** **Gateway Router:** A thin intermediate Node.js gateway server that authenticates users, hides the Azure Function URL, and proxies requests.

---

## Part 6: Change Impact Analysis & PR Automation

### 12. Change Impact Output details
What details should the final markdown report include when posted on the PR? (Select all that apply)
* **[ ] Downstream API Impact:** Which API routes are broken or modified.
* **[ ] Database/Schema Impact:** Breaking migrations or table changes.
* **[ ] Code Quality/Lints:** General linter warnings or style deviations.
* **[ ] Severity Score:** Visible scale (🔴 High / 🟡 Medium / 🟢 Low).

---

## Part 7: CI / GitHub Actions Secrets

### 13. LLM API Key in GitHub Actions (Phase 0 / Phase 1 CI)
The `run_check.py` script running inside GitHub Actions needs the LLM API key at runtime. How should this be stored?
* **A.** GitHub Repository Secret (stored in repo Settings → Secrets, injected as an env var into the runner). Simplest.
* **B.** GitHub Environment Secret (scoped to specific deployment environments like `staging`, `production`).

---

## Part 8: GitHub Webhook Validation

### 14. Webhook Payload Signature Verification
When the Azure Function acts as a GitHub webhook receiver (instead of GitHub Actions), GitHub signs each request with a `X-Hub-Signature-256` header using a shared webhook secret.
* Should the Azure Function validate this signature on every incoming request?
  * **A.** Yes — validate the HMAC signature to reject any non-GitHub payloads (more secure).
  * **B.** No — rely solely on the Azure Function's access key for auth (simpler but weaker).

---

## Part 9: GitHub Actions → Azure Function Transition Path

### 15. Phase 0 vs Phase 1 Runner Model
Phase 0 uses `run_check.py` running directly inside a GitHub Actions runner. Phase 1 production ideally uses Azure Functions as the actual webhook listener (not GitHub Actions).
* Where exactly does this transition happen?
  * **A.** Phase 0 only: GitHub Actions runner. Phase 1 Case 1: switch fully to Azure Function as webhook endpoint, drop the GitHub Actions runner.
  * **B.** Keep GitHub Actions as the trigger permanently. GitHub Actions calls the deployed Azure Function's HTTP endpoint to do the heavy LLM work (Actions = trigger only, Azure Function = logic only).
  * **C.** Both modes coexist: GitHub Actions for repos that can't register webhooks externally, Azure Function for repos that can.

---

## Part 10: VS Code Extension Distribution

### 16. Extension Publication Model
Given the IP protection requirement (core agent logic must stay closed-source):
* How will the VS Code extension be distributed?
  * **A.** Published publicly to the VS Code Marketplace as open source (only the thin client UI — no prompts or logic inside).
  * **B.** Kept as a private `.vsix` file distributed manually to clients.
  * **C.** Published to a private extension registry (e.g., Azure DevOps extension feed).

---

## Part 11: Multi-Tenant Scope for Phase 1

### 17. Single-Tenant vs Multi-Tenant Design
For Phase 1, should the system be designed to serve a single team/repo or be multi-tenant-ready?
* **A.** Single-tenant prototype — one forked guinea pig repo, one team, one LLM key. Focus on proving the core logic. Multi-tenancy deferred to Phase 2+.
* **B.** Multi-tenant from Phase 1 — each client team gets isolated context (separate `graphify` maps, separate Product Constitutions, separate LLM quota).

---

Once we have answers to these points, we will have 100% of the specifications captured to write pristine, aligned, production-grade code.

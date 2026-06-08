# MVP & Extended Implementation Plan

This plan outlines the roadmap for building the AI-Assisted Software Development platforms, leveraging team strengths in **Component Creation** (Colleague) and **Workflow/Interaction Design** (User), now updated to support **IP-protected VS Code integration** and a **multi-trigger Serverless deployment model**.

---

## Phase 0: Project Bootstrapping & Developer Sandbox
**Goal:** Establish a common, highly reproducible testing environment and local serverless runtime wrapper before writing any agent logic.

### Tasks:
*   **Create a Developer Sandbox Repo (Joint Focus):** Build a mock application codebase containing:
    *   An API layer with dependencies.
    *   A database migration script.
    *   A couple of simple architectural rules.
*   **Implement Serverless SDK Adapter Core (Colleague Focus):** Write the abstract base class and decorators that allow local Python/TypeScript agents to execute using a cloud-agnostic "Event payload" model.
*   **Seed Deliberate Failure Cases (Colleague Focus):** Create a series of branches with specific problem changes (e.g., breaking API contract, circular dependency, missing DB index) to serve as a benchmark test suite for your agent logic.

---

## Phase 1: MVP (The "Git-Native" & IDE Change Impact SKU)
**Goal:** Deliver a rich, pre-merge Change Impact Report on every PR using existing Git infrastructure AND display it inside a safe, IP-protected VS Code extension.

### 1. The Git-Native & VS Code Spine (User Focus)
*   **Orchestration:** A GitHub Action runner triggered on `pull_request` creation and updates.
*   **IP-Protected VS Code Extension (Thin Client):** Build a basic VS Code extension that:
    *   Connects securely to a closed-source API/Gateway.
    *   Displays Change Impact Reports in a sidebar webview (keeping the underlying prompts and agent logic entirely secure and hidden on the backend).
    *   Decorates local files in the editor gutter based on their impact score.
*   **Human Interface & Approvals:** Reports delivered directly inside the VS Code Sidebar webview or as PR comments. Status checks controlled by PR labels or specific VS Code webview commands.
*   **History Engine:** Raw agent execution telemetry and logs saved as JSON files in an `.agent-history/` folder.

### 2. MVP Agents & Local Runtime (Colleague Focus)
*   **Local Serverless Runner Simulator:** Create a CLI utility (`agent-run`) to execute agents locally using mock triggers (e.g., mock git diff payload) to speed up local testing.
*   **Change Impact Analysis (CIA) Agent:** Core agent logic to analyze the diff (files, schemas, dependencies) and run prompts to predict blast radius.
*   **PR Review Agent (Thin):** A reporter script that parses the CIA output JSON and translates it into a beautiful, scannable markdown report.

---

## Phase 2: Strategic Differentiators (Extended Items)
**Goal:** Deepen the platform's intelligence and move toward autonomous improvements.

### 1. Product Understanding Agent (High Priority)
*   **Colleague:** Build the knowledge graph/vector store logic to track business rules and architectural decisions.
*   **User:** Design the feedback loop where PRs, incidents, and documentation updates continuously feed this "brain."

### 2. Incident Learning Agent
*   **Colleague:** Build integrations with observability tools (Sentry, Datadog) and RCA logic.
*   **User:** Design the workflow for converting an incident into a "Permanent Fix Proposal" or a new "Constitution Rule."

### 3. Agent Evaluation Engine
*   **Colleague:** Implement scoring logic and drift detection for agent outputs.
*   **User:** Design the "Platform Operations" dashboard to monitor agent performance across the entire fleet.

---

## Phase 3: Serverless Scale & Autonomous Build (Enterprise Scaling)
**Goal:** Transition from "Reporting" to "Executing" changes, introducing custom platforms and cloud serverless deployment.

### 1. Serverless Deployment & Multiple Triggers (Colleague Focus)
*   **Azure/AWS/GCP Adapters:** Auto-package local agent definitions and the Adapter Core into serverless deployment packages (Azure Functions, AWS Lambda, or GCP Cloud Functions).
*   **Multi-Trigger Routing:** Enable agents to react to multiple triggers inside their business logic (e.g., an HTTP webhook from VS Code, a Message Queue event from Azure Service Bus, or a scheduled Cron timer).

### 2. Custom Platform Expansion (User Focus)
*   **Agent Monitoring Platform:** Transition the Git-native CI orchestration to a dedicated containerized orchestration engine.
*   **Agent Human Platform:** Launch a standalone, cross-tenant dashboard/Inbox for managing high-scale approvals and escalations.

### 3. Feature Planning & Build Agents (Colleague Focus)
*   *Feature Planning:* Convert tickets (Jira/ADO) into technical specs and task breakdowns.
*   *Feature Build:* Take approved plans and write code/tests in isolated workspaces.

### 4. Code Correction Agent (Colleague Focus)
*   Automatically generate and test remediation patches from incidents or architecture violations.

---

## Team Collaboration Model

| Task Type | Primary Owner | Responsibility |
|-----------|---------------|----------------|
| **Agent Internals** | Colleague | LLM prompting, domain-specific logic, data parsing, tool integrations, Serverless Adapters. |
| **System Orchestration** | User | Git-native workflows, CI triggers, VS Code extension interfaces, API boundaries. |
| **Human Interaction** | User | VS Code extension Webview design, markdown formatting, developer response loops, feedback triggers. |
| **Architecture/Constitution** | Joint | Defining the core guidelines that govern agent behavior. |

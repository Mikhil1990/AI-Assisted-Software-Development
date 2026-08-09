# Implementation Plan (Use-Case Aligned)

This roadmap is structured entirely around the **Minimum Viable Cases** (defined in `docs/minimum-viable-cases.md`). Instead of building abstract platform modules, each phase delivers a concrete, production-ready developer or operator SKU.

> **Near-term priority override:** see [current-implementation.md § Direction: Claude Code ecosystem wedge](current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority). Incident Learning and Code Correction (Phase 3 below) are pulled forward and built alongside Change Impact Analysis as a four-agent closed loop, distributed as a Claude Code skill/plugin rather than the GitHub Action/Azure webhook SaaS model this document otherwise assumes. Feature Planning/Build (Phase 2) stays deferred. This document remains the reference for the longer-term SaaS phase sequence once the wedge has proven itself.

---

## Phase 0: Bootstrapping the Dev Sandbox & Product Understanding
**Goal:** Establish PR Review (offline from PR link) and Deployment (onboard from repo URL) entry points, plus Product Understanding as context supplier.
*(Refer to [`phase-0-bootstrapping.md`](phase-0-bootstrapping.md) for exact flows.)*

*   **Deploy Agent:** `agent-cli deploy --repo-url` — fork, graphify map, constitution, CI workflow, victim branch.
*   **PR Review Agent:** `agent-cli review --pr-url` — offline PR review with merge recommendation (PU + CIA pipeline).
*   **CI mode:** `agent-cli impact` or GitHub Action — runs on checked-out repo in customer CI.

---

## Phase 1: "Change Impact Analysis" SKUs (Cases 1 & 2)
**Goal:** Deliver deep blast-radius prediction before merging. Focuses on read-only access to code diffs backed by Product Understanding context.

### Case 1: Skeptical Eng Lead (The Automated PR Report)
*   **Workflow:** Developer opens PR -> **offline** `agent-cli review --pr-url` locally OR CI runs composite action with `pr_url` -> **PR Review Agent** (PU + CIA) -> markdown report -> posted as sticky PR comment.
*   **Colleague Focus:** 
    - Build the **Product Understanding Agent** sub-module to index, query, and deliver scoped architectural metadata based on modified file paths.
    - Write prompt instructions for the **Change Impact Agent** to trace database/API dependencies using the PU context.
*   **User Focus:** Set up the custom GitHub Action workflow and format the final markdown report to look highly readable and actionable.

### Case 2: Bold Team / Anti-Bot (On-Demand IDE Check)
*   **Workflow:** Developer runs `uv run agent-cli review --pr-url ...` or `agent-cli impact --local` before pushing.
*   **Colleague Focus:** Ensure local credentials protection and fast context-retrieval performance.
*   **User Focus:** Package the VS Code plugin (thin client) to call the local script, render the markdown in a sidebar Webview, and add gutter decorations highlighting high-impact lines of code based on PU dependency results.

---

## Phase 2: "AI-Powered Specs & Code Generation" SKUs (Cases 4 & 5)
**Goal:** Transition from analysis to active creation, converting business requirements into specifications and then into pull requests.

### Case 4: Product Manager Spec Engine (PBI to Technical Spec)
*   **Workflow:** PM inputs a ticket description (Jira/ADO) -> Feature Planning Agent interrogates the Product Constitution -> Outputs a detailed Spec Plan and Task File.
*   **Colleague Focus:** Build the Feature Planning Agent. Standardize its questioning workflow (progressive clarification, no huge questionnaires).
*   **User Focus:** Set up the ticketing system webhooks and design the specification approval UI where the PM can click "Approve and Build."

### Case 5: Move-Fast Code Build (Plan to Draft PR)
*   **Workflow:** Approved Task File -> Feature Build Agent writes code + tests -> Submits a draft PR.
*   **Colleague Focus:** Build the Feature Build Agent to parse Task Files, modify files, write corresponding tests, and run local linter checks.
*   **User Focus:** Manage the workspace lifecycle and automatically trigger CI tests on the newly pushed draft branch.

---

## Phase 3: "Production Diagnostics & Remediation" SKUs (Cases 3, 8 & 9)
**Goal:** Connect live runtime and error observations directly to automated code fixes.

### Case 8: Prod UX Error Digest (Observability Watcher)
*   **Workflow:** Watch observability logs (Sentry/Datadog) -> Generate a weekly frontend error trend digest.
*   **Colleague Focus:** Build the Frontend Runtime Agent to parse API error trends and trace them back to specific routes.
*   **User Focus:** Schedule the ingestion script and format the error digest report for the operator inbox.

### Case 3: Post-Incident RCA (SRE Root Cause Analysis)
*   **Workflow:** Incident alert triggers -> Incident Learning Agent matches the incident timeline against recent deployments and git history -> Produces a root-cause report + recommended constitution policy guardrail.
*   **Colleague Focus:** Connect incident logs to code diffs. Produce the RCA reasoning prompt.
*   **User Focus:** Integration with incident alert systems (e.g., PagerDuty) and design the policy update approval flow.

### Case 9: "Fix It For Me" (Automatic Patch Proposals)
*   **Workflow:** An approved RCA or error finding is selected -> Code Correction Agent generates a patch branch -> Opens a fix PR.
*   **Colleague Focus:** Build the Code Correction Agent to execute narrow, targeted file edits that solve specific error outputs.
*   **User Focus:** Ensure these fixes follow the "Constitutional Implementation Mode" to prevent any code drift or architectural bloat.

---

## Phase 4: "Operational & Compliance Audits" SKUs (Cases 6 & 7)
**Goal:** Run scheduled, high-level checks against infrastructure and code quality guidelines to detect architectural drift.

### Case 6: Compliance & Architecture Audit (Weekly Health Check)
*   **Workflow:** Weekly cron job runs -> Backend Architecture Agent scans the entire codebase against the Product Constitution -> Generates a compliance report.
*   **Colleague Focus:** Build the Architecture Audit prompts. Ensure it detects violations of your repository's technology decision boundaries.
*   **User Focus:** Design the scheduler trigger and output the clean violation scorecard to the Human Platform Inbox.

### Case 7: Infra & Messaging Digest (Platform Health)
*   **Workflow:** Daily scan -> Infrastructure Agent inspects IaC templates and cloud resources (queues, event hubs, drift) -> Generates an operational health digest.
*   **Colleague Focus:** Build the cloud-agnostic Infrastructure Agent prompts.
*   **User Focus:** Wrap these scripts into lightweight Azure Functions triggered via cron/timer bindings, verifying multi-trigger support.

---

## Use-Case Ownership Matrix

| Phase | SKU (Use Cases) | Colleague Focus | User Focus |
|-------|-----------------|-----------------|------------|
| **Phase 0** | Bootstrap & Product Brain | Benchmark failure cases, write PU Agent scoped-context queries | Set up Forked Repo, run `graphify` map, script runner wrapper |
| **Phase 1** | Change Impact (Cases 1 & 2) | Blast-radius LLM logic, dependency parsing, PR Agent prompts | Git actions, VS Code extension Webviews & gutters |
| **Phase 2** | Spec & Build (Cases 4 & 5) | Feature Planning & Build agent logic | Ticket webhook glue, approval UX flow |
| **Phase 3** | Diagnostic & Fix (Cases 3, 8, 9) | Sentry trace links, incident RCA prompts, narrow patch gen | Alert triggers, SRE inbox, safety guardrail enforcement |
| **Phase 4** | scheduled Audits (Cases 6 & 7) | Compliance prompt rule checkers, IaC scanners | Cron scheduler triggers, Azure Function deployment wrappers |

# Problem Statement: Building an Organizational State Model for Software Engineering

## Background

Modern software organizations generate an enormous amount of information throughout the software development lifecycle. This information spans multiple systems including source code repositories, issue trackers, documentation platforms, architecture documents, deployment pipelines, production monitoring, pull requests, and team discussions.

Although each system captures valuable information, they exist as isolated silos with little semantic connection between them.

As a result, software engineers spend significant time reconstructing context rather than solving engineering problems.

The challenge is no longer finding information—it is understanding how information across different systems relates to the current software state.

---

# The Problem

Today's software engineering knowledge is fragmented both **across lifecycle systems** and **across repository boundaries**.

Modern software systems are rarely contained within a single code repository. Microservices, service-oriented architectures, and package-module divisions mean that a single business feature is frequently implemented across several repositories (e.g., a frontend app, a gateway service, an authentication service, and a database schema migration package).

A simple feature implementation or debugging effort may involve information spread across multiple systems and repositories:

```text
Customer Requirement
        ↓ (Confluence / JIRA Feature)
Multi-Repository Architectural Design
   ┌────┴──────────────────────────┐ (Integration Contracts)
   ▼                               ▼
Source Code (Repo A: Frontend)  Source Code (Repo B: API Backend)
   │ (HTTP API / gRPC Method)      │
   ▼                               ▼
Pull Request (Repo A)           Pull Request (Repo B)
   │                               │
   ▼                               ▼
Deployment (Repo A)             Deployment (Repo B)
   └────┬──────────────────────────┘
        ▼ (Shared Metrics / Outage Logs)
Production Performance & Incidents
```

Each artifact represents a different perspective of the same software capability. However, these artifacts are rarely connected in a machine-understandable way. 

### The Integration Blindspot

Static analysis and AST tools inside existing coding systems operate exclusively on a single-repository scope. They successfully build call graphs *inside* a repository, but are completely blind to **system integrations**:
* They do not see that a call site in Repo A communicates via an HTTP REST endpoint implemented in Repo B.
* They cannot connect a pub/sub message publisher in Repo A to its consumers in Repos B and C.
* They cannot align a high-level system architectural document (describing how services connect) with the actual code endpoints.

As a result, engineers repeatedly ask cross-repository and cross-domain questions that no single tool can answer:

* **Cross-Repo Ownership**: Which business feature or service owns this specific API endpoint?
* **Blast Radius Analysis**: If I change this API contract in Repo B, what functions in Repo A (and other client repositories) will break?
* **Feature Traversals**: Which user story or requirement introduced this cross-repo interface?
* **Temporal Tracing**: Which architectural decision and commit in Repo A led to the integration pattern used in Repo B?
* **Operational Implication**: What customer workflows across our multiple repositories depend on this service's health?

Current development tools cannot answer these questions reliably because they lack a unified representation of software knowledge that spans repository boundaries and aligns with business requirements.

---

# Current State of Existing Solutions

Existing tools primarily focus on understanding a single source of information.

## 1. Repository Understanding Tools

Examples include:

* Graphify
* Understand Anything
* Sourcegraph
* Various code graph tools

These systems analyze source code using techniques such as:

* Abstract Syntax Trees (AST)
* Dependency analysis
* Call graphs
* Static analysis
* LLM-generated summaries

They successfully answer questions like:

* Where is this function defined?
* Which classes depend on this module?
* Which methods call this API?
* What does this file do?

Their representation is centered around the repository.

```text
Repository
    ↓
Packages
    ↓
Files
    ↓
Classes
    ↓
Methods
```

### Limitation

The repository represents only the implementation of software.

It does not explain:

* why the implementation exists,
* which feature it supports,
* who owns it,
* which customer requested it,
* which incidents affected it,
* how it behaves in production.

---

## 2. Documentation Systems

Examples include:

* Confluence
* Notion
* SharePoint

These systems capture architectural decisions and product knowledge.

However, documentation is disconnected from implementation and gradually becomes outdated.

There is no reliable mechanism linking documents to the actual evolving software system.

---

## 3. Issue Tracking Systems

Examples include:

* Azure DevOps
* Jira
* GitHub Issues

These systems capture:

* Features
* Epics
* Bugs
* Tasks

They provide planning information but have limited understanding of the resulting implementation.

Once development completes, relationships between requirements and software quickly disappear.

---

## 4. Observability Platforms

Examples include:

* Grafana
* Datadog
* Azure Monitor

These systems understand runtime behavior.

They answer questions such as:

* Which service failed?
* Which API is slow?
* Which deployment caused an outage?

However, they have no understanding of:

* feature ownership,
* business workflows,
* architectural intent,
* implementation rationale.

---

## 5. AI Coding Assistants

Examples include:

* GitHub Copilot
* Cursor
* Claude Code
* Continue

These systems excel at generating or modifying code.

Most rely on combinations of:

* repository indexing,
* vector search,
* LLM reasoning,
* repository summaries.

Their primary objective is code generation rather than software understanding.

They typically operate on the current repository state without maintaining a persistent understanding of software evolution or organizational knowledge.

---

## 6. Knowledge Graph and Visualization Tools

Examples include:

* Understand Anything
* Graphify
* Sourcegraph code intelligence

These tools represent the closest existing attempt at building a connected software knowledge graph.

They successfully produce:

* file and function dependency graphs,
* architectural layer tagging,
* plain-English summaries of code,
* visual dashboards with dependency path finding.

### Limitation

Despite producing a graph, these tools have a fundamental UI and data gap.

**UI gap — dashboard-only access:**

The knowledge graph is accessible only through a separate browser-based or webview dashboard.

Engineers must leave their editor, open the dashboard, manually search for a node, and then return to the editor.

There is no inline integration. No information surfaces at the point where the engineer is working.

The graph exists, but it is not where the developer is.

**Data gap — single-repo boundaries and static code-only snapshots:**

These tools ingest source code and explicit document links within a single repository context.

They do not ingest or represent:

* **Cross-Repository Integrations**: They are blind to API contracts (OpenAPI/Swagger), RPC boundaries (Protobuf/gRPC), and message queues (Pub/Sub) that define how repositories connect.
* **Temporal and Intent Signals**: They miss git commit history, commit categorization, authorship, and structural evolution data.
* **Operational and Build Feedback**: They ignore compiler/test build failures and which files are actively breaking.
* **Real-time Session Context**: They are unaware of live IDE state, cursor positioning, and active file trails that signal immediate developer attention.

As a result, the graph remains a static dependency diagram. It cannot answer:

* What is the blast radius of modifying this API endpoint across our client repositories?
* What is the change risk of saving this function right now based on its commit history and caller paths?
* Which files in my current multi-repo workspace session are structurally and integrationally related?
* Which cross-repo features have the highest bug-fix commit ratios?
* What broke across our integration boundaries recently and why?

The graph shows single-repo structure. It does not show multi-repo integration, change risk, temporal intent, or developer session relevance.

---

# Fundamental Limitation of Existing Approaches

Current solutions optimize for understanding **one information source at a time**.

For example:

Repository tools understand code.

Documentation tools understand documents.

Issue trackers understand planning.

Monitoring tools understand runtime.

Each system maintains its own isolated representation.

There is no persistent model that captures how all of these artifacts relate to each other.

---

# Missing Capability

Software organizations lack a continuously evolving representation of their complete engineering knowledge.

Existing systems answer questions within their own domain.

Very few systems can answer questions that require reasoning across domains.

For example:

```text
Requirement
        ↓
Architecture
        ↓
Implementation
        ↓
Deployment
        ↓
Runtime
        ↓
Incident
```

This chain rarely exists as a connected graph.

Instead, developers manually reconstruct it every time.

---

# Why Current AI Approaches Are Insufficient

Large Language Models significantly improve information retrieval and reasoning.

However, they primarily operate on retrieved context.

Without an explicit representation of organizational knowledge, AI systems repeatedly reconstruct relationships during every query.

This leads to:

* repeated processing,
* inconsistent reasoning,
* missing relationships,
* high inference costs,
* limited long-term memory.

The problem is not simply answering questions better.

The problem is the absence of a persistent machine-understandable model describing the software organization itself.

---

# Core Problem Statement

Current software engineering tools model isolated aspects of the development lifecycle rather than the software organization as a whole. Source code, requirements, architecture, documentation, runtime behavior, and operational knowledge remain disconnected despite representing different views of the same system. As a result, engineers repeatedly reconstruct context, AI assistants repeatedly infer relationships that are never persisted, and organizational knowledge remains fragmented across tools. The absence of a unified, continuously evolving representation of software limits both human productivity and the effectiveness of AI-assisted software engineering.

# Feature Planning Agent

> **🟢 This agent is built — but this page is its *long-term spec*, not what the code does.**
> For the as-built description: [`architecture/blocks/feature-planning.md`](../../architecture/blocks/feature-planning.md).
> Capabilities below go well beyond the current implementation.


**Goal:** Convert business intent into implementation plans.

## What to build

### Core capabilities
- **PBI analyzer** — Parse product backlog items, specs, and stakeholder notes.
- **Clarification engine** — Generate targeted questions when requirements are ambiguous.
- **Spec writer** — Produce technical specification aligned with product constitution.
- **Implementation planner** — Break work into tasks, dependencies, and acceptance criteria.
- **Impact pre-check** — Invoke Change Impact Analysis for planned touch points.

### Inputs required
- PBIs/tickets, Product Constitution, codebase context, existing APIs and schemas.

### Outputs produced
- Clarification Q&A thread
- Technical specification document
- Task breakdown with estimates and ordering
- Risk notes and suggested test plan

### Integrations
- Product Understanding Agent (business rules, customer context)
- Change Impact Analysis Agent
- Feature Build Agent (handoff of approved plan)
- Agent Human Platform (stakeholder approval of spec)

### Build checklist (short)
- [ ] Ticket/PBI ingestion (Jira, Azure DevOps, Linear)
- [ ] Interactive clarification UI or async Q&A
- [ ] Spec template tied to constitution
- [ ] Task graph with dependency edges
- [ ] Plan versioning and approval workflow

### Success criteria
Approved plans are complete enough for autonomous implementation with minimal rework.

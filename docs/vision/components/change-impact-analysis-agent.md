# Change Impact Analysis Agent

> **🟢 This agent is built — but this page is its *long-term spec*, not what the code does.**
> For the as-built description: [`architecture/blocks/change-impact-analysis.md`](../../architecture/blocks/change-impact-analysis.md).
> Capabilities below go well beyond the current implementation.


**Goal:** Predict consequences before changes occur. **Highest strategic priority.**

## What to build

### Core capabilities
- **Dependency graph engine** — Code, service, API, DB, and customer-config dependency maps.
- **Change diff analyzer** — Parse proposed changes (PR, migration, infra) and walk the graph.
- **Blast radius calculator** — Enumerate affected services, APIs, tenants, and data paths.
- **Risk scorer** — Combine technical, customer, and historical incident signals into release risk.
- **What-if simulator** — Optional dry-run against staging or synthetic traffic patterns.

### Inputs required
- PR diffs, API specs, service graph, schema migrations, customer feature flags/configs, incident history.

### Outputs produced
- Impact report (dependency, API, service, DB, customer dimensions)
- Release risk score with rationale
- Required reviewers / tests checklist

### Integrations
- Product Understanding Agent (customer-specific behavior)
- All architecture/runtime agents (source graphs)
- PR Review Agent (gate high-risk changes)
- Feature Planning Agent (plan validation)
- Incident Learning Agent (historical failure patterns)

### Build checklist (short)
- [ ] Unified dependency graph model
- [ ] PR → graph traversal pipeline
- [ ] Customer/tenant impact mapping
- [ ] Risk scoring with configurable weights
- [ ] Human-readable impact summaries for PR comments

### Success criteria
Teams know who and what breaks before merge; release risk is quantified and actionable.

## Multi-app / cloud environment

**Scoped data, shared logic.** Traversal and risk scoring stay the same; graphs are per app.

| Per-app scope | Examples |
|---------------|----------|
| Dependency graph | Services, APIs, DBs belonging to this app |
| Customer config | Feature flags, tenant overrides for this product |
| Incident history | Past failures scoped to this app's stack |

Tag all graph nodes with `app_id`; no separate agent instance needed.

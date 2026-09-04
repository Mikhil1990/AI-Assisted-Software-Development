# Product Understanding Agent

> **🟢 This agent is built — but this page is its *long-term spec*, not what the code does.**
> For the as-built description: [`architecture/blocks/product-understanding.md`](../../architecture/blocks/product-understanding.md).
> Capabilities below go well beyond the current implementation.


**Goal:** Become the long-term brain of the product.

## What to build

### Core capabilities
- **Knowledge graph / product memory** — Structured store for business rules, customer behaviors, architecture decisions, and feature history.
- **Ingestion pipelines** — Pull and parse PRs, incidents, releases, docs, and config to update knowledge automatically.
- **Context API** — Serve relevant product context to every other agent on demand (RAG + structured queries).
- **Constitution authoring** — Maintain and version the Product Constitution; propose updates when new facts appear.

### Inputs required
- Git repos, PR metadata, release notes, incident reports, customer configs, existing constitutions.

### Outputs produced
- Product Constitution (versioned)
- Context bundles for agents (scoped by task)
- Change proposals when knowledge conflicts with code or incidents

### Integrations
- All other agents (context consumer)
- Constitution Management (human approval for major updates)
- Agent History Engine (audit trail of knowledge changes)
- Incident Learning Agent (incident → knowledge updates)

### Build checklist (short)
- [ ] Schema for business rules, customer overrides, ADRs
- [ ] Event-driven ingest from PR/merge/release webhooks
- [ ] Semantic search + structured query layer
- [ ] Conflict detection (code vs documented behavior)
- [ ] Versioned constitution with diff and rollback

### Success criteria
Other agents can answer “what does this product do and why?” without re-scanning the entire codebase.

## Multi-app / cloud environment

**Scoped data, shared logic.** Knowledge model and Context API stay the same; content is partitioned per app.

| Per-app scope | Examples |
|---------------|----------|
| Constitution slice | Business rules and ADRs for this product |
| Customer behavior | Tenant-specific overrides for this app |
| Ingestion sources | Repos, releases, incidents tagged to this app |

All knowledge entries carry `app_id`; one agent serves all apps with scoped queries.

> **Vision update 2026-08-29 / 2026-09-04.** "Per-app" means **per product**. The product constitution
> is one **shared file set** every repo of that product uses — not a copy in each repo, and not
> merged from each repo’s old `product-rules.md`.
> [knowledge-placement.md](../knowledge-placement.md),
> [future-activities.md](../future-activities.md) B2. Not built.

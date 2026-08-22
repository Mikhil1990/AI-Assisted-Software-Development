# Database Agent

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Maintain data health and performance.

## What to build

### Core capabilities
- **Schema inspector** — Inventory tables, indexes, constraints, and relationships.
- **Query analyzer** — Identify slow queries, missing indexes, N+1 patterns from logs and ORM traces.
- **Consistency checker** — Run or suggest checks for referential integrity and business invariants.
- **Growth monitor** — Track storage, partition needs, and retention policy compliance.
- **Migration reviewer** — Validate migrations for safety (locks, downtime, rollback).

### Inputs required
- DB connection (read-only), migration files, query logs, ORM models, schema history.

### Outputs produced
- Performance and schema health reports
- Migration risk assessments
- Optimization recommendations (indexes, query rewrites)

### Integrations
- Change Impact Analysis Agent (schema/data impact)
- Backend Architecture Agent (data access layer)
- PR Review Agent (migration gate)
- Incident Learning Agent (data-related outages)

### Build checklist (short)
- [ ] Read-only connectors for Postgres, SQL Server, etc.
- [ ] Migration diff and risk scoring
- [ ] Slow query ingestion and ranking
- [ ] Schema drift detection vs code models
- [ ] Safe recommendation format (no auto-destructive DDL)

### Success criteria
Data layer performance and integrity issues are caught before production; migrations are reviewed systematically.

## Multi-app / cloud environment

**Must change per app.** Each app may use a different database instance or engine.

| Per-app config | Examples |
|----------------|----------|
| Connection | Read-only host, port, database name |
| Engine | Postgres, SQL Server, Cosmos DB |
| Query logs | Slow-query source (Azure SQL insights, RDS logs) |
| Migrations | Repo path and migration history for that app |

Same schema/query analysis logic; register one DB connector config per app.

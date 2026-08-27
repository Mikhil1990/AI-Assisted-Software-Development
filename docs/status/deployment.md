# Stream ledger: deployment

One of the four session streams ([CLAUDE.md §10](../../CLAUDE.md)). Dated ledger —
append, never rewrite.

**Scope:** hosting, packaging, and release — Azure SWA + App Service, the SQLite/Postgres
choice, `cloud_deployment/`, the cloud webhook adapters, plugin publishing, GCP/AWS
packaging. Docs-lane only here: deployment decisions, ADRs, runbook notes. Config and
infra code changes run locally through `/tech-change`.

**Authoritative state lives elsewhere; this tracks stream work:**
- How it's deployed (arc42) → [docs/architecture/07-deployment-view.md](../architecture/07-deployment-view.md)
- Live dashboard status → auto-memory `project_vyomgrid_dashboard_deployment`
- Deploy-time migration behaviour → [ADR 0025](../decisions/0025-init-db-serializes-alembic-with-a-process-lock.md), [ADR 0028](../decisions/0028-migrations-run-once-per-process-not-per-connection.md)

## Entries

### Stream opened (2026-08-27)
Created alongside the §10 session model. No open items yet — see
[backlog.md](backlog.md).

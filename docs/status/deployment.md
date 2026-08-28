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

### 2026-08-29 — Unit P1 spec written (Mode A); Auth0 chosen as the hosted IdP
A Mode A decision session closed unit P1 and wrote
[phase-b/12 — Retire the Anonymous Local Auth Path](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md)
(`tasks/01`–`03`). Deployment-stream consequences:

- **[ADR 0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md): Auth0**
  is the OIDC provider for `app.vyomgrid.com`. A new vendor + recurring cost line (free tier to
  start). Two Auth0 applications needed — production (`app.vyomgrid.com` callback) and local dev.
- **`app.vyomgrid.com` runs `AGENT_MONITORING_AUTH_MODE=local` today** (`infra/dashboard/main.bicep`,
  `runbook.md`) — no authentication at all. `tasks/02` provisions Auth0 and wires config; `tasks/03`
  cuts the live deployment over and removes the `local` setting from Bicep and the App Service.
- After task 01 ships, this stack **refuses to boot without OIDC config** — fails safe, cannot revert
  to no-auth. Sequencing in `tasks/03`: set config, confirm, then deploy the build; previous
  container revision is the rollback.
- **Open sub-item for the cutover:** existing `app.vyomgrid.com` runs/jobs/approvals all carry
  `tenant_id="local"`. Post-cutover, real users in personal orgs won't see that history. `tasks/03`
  records whether a one-off backfill to a named org is wanted or the history is written off.
- Not yet done: Auth0 account/tenant creation (a billing decision — `tasks/02` Before-you-start #1).

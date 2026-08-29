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

### 2026-08-29 (later session) — Unit P1 task 01 built (Mode B): `local` auth mode deleted

`AGENT_MONITORING_AUTH_MODE=local` is gone from the code. `agent_monitoring/auth.py` now requires
OIDC issuer/client id/secret + a ≥32-byte session secret unconditionally and **refuses to boot
without them** (verified: `AuthConfigError` raised with all four unset). `get_identity` /
`require_csrf_header` hoisted to module scope in `api.py`; fail-closed 503 on a credential-verification
DB error ([ADR 0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md)).
SPA drops every `auth_mode` read. Tests: 122 → 126 (`+4` auth-boundary tests in
`tests/agent_monitoring/test_auth_boundary.py`, no dependency override; the rest of the monitoring
suite moved onto a `dependency_overrides[get_identity]` fixture in `tests/agent_monitoring/conftest.py`).
Frontend `tsc --noEmit` + `npm run build` pass.

- **`app.vyomgrid.com` is untouched** — still the pre-cutover build with `AGENT_MONITORING_AUTH_MODE=local`
  in `infra/dashboard/main.bicep` (~L130). It will **break on the next deploy of this code** until
  OIDC config is set. Do not deploy `main` to that App Service before `tasks/02`+`tasks/03`.
- **Next:** `tasks/02` — needs an Auth0 account first (billing decision, still open).
- Full detail: [phase-b-implementation-log.md](phase-b-implementation-log.md).

### 2026-08-29 (later session) — Unit P1 task 02 built (Mode B): Auth0 provisioned, OIDC config wired

The user created the Auth0 tenant `vyomgrid` (EU, issuer `https://vyomgrid.eu.auth0.com/`) with two
Regular Web Applications — `vyomgrid-prod` (client id `9Vq7FcTtwJ0ndzu2x4df5MLCJq5ZrGYN`, callback
`https://app.vyomgrid.com/auth/callback`) and `vyomgrid-local` (client id
`z846Yt2RPuRWh4mem27KLekeL1cgegsP`, callback `http://localhost:8000/auth/callback`). Free tier, $0.

- **`infra/dashboard/main.bicep`**: `oidcIssuer` / `oidcClientId` param defaults repointed from the
  Entra ID login app to Auth0 `vyomgrid-prod`. The OIDC param plumbing, App Service settings, and
  Key Vault references (`oidc-client-secret`, `session-secret`) **already existed** — a prior deploy
  session (commit `e983889`, ~2026-08-26) had already converted the bicep to `AGENT_MONITORING_AUTH_MODE=hosted`
  with full Entra OIDC wiring. The P1 spec + the task-01 ledger entries above (written 2026-08-29
  from a stale reading) say the bicep still sets `…=local` at ~L130 — **it does not; it sets
  `hosted`**. `tasks/03` still owns removing that now-inert `AGENT_MONITORING_AUTH_MODE` line and the
  live deploy.
- **Prod Key Vault secrets are NOT yet populated** — `oidc-client-secret` / `session-secret` in
  `vyomgriddashboardkv` still hold the Entra-era values (or none). `tasks/03` sets them at deploy
  time. `app.vyomgrid.com` remains untouched — do not deploy `main` there before `tasks/03`.
- **Local config**: `config/local.json` `auth.oidc` block (issuer + `vyomgrid-local` client id);
  `config/config.example.json` gets a documented `auth` block; client + session secrets are env
  vars (`AGENT_MONITORING_OIDC_CLIENT_SECRET`, `AGENT_MONITORING_SESSION_SECRET`). Session secret
  generated with `openssl rand -base64 32`. How-to: `local-dev-auth.md` in the spec dir.
- **Verified locally**: OIDC discovery doc resolves; `agent_monitoring.api.create_app` boots with
  the dev config; `GET /auth/login` → 302 to `https://vyomgrid.eu.auth0.com/authorize` with
  authorization-code + PKCE S256 and the local client id; `GET /api/me` unauthenticated → 401;
  `uv run pytest` still 126. **Full round trip verified in a browser** against `vyomgrid-local`:
  Auth0 login → session cookie → `/api/me` returns `{user_id, org_id, orgs}` (no `auth_mode`),
  personal org auto-created on first sign-in, returning user matched on `sub` (same `user_id`, no
  duplicate).
- **Next:** `tasks/03` — live cutover (deploy the build to `app.vyomgrid.com`, populate Key Vault,
  drop `AGENT_MONITORING_AUTH_MODE` from bicep, verify prod sign-in + PAT + 401).

### 2026-08-29 (decision only) — `tenant_id="local"` history: backfill to `vyomgrid-prod`

The open sub-item above is closed. The user decided the pre-cutover `tenant_id="local"`
runs/jobs/approvals are **backfilled to the `vyomgrid-prod` org** during `tasks/03` — a one-off
reassignment of the `orgs.id="local"` rows to the real production org id, so the history stays
visible in the connected-org view. Not orphaned, not deleted. Recorded as **VD8** in the P1 spec
plan; `tasks/03` gained a step 10b for the backfill (capture per-table row counts) and its
Before-you-start #4 / last eval criterion updated. The `orgs.id="local"` seed row stays in place.
No code changed this session.

### 2026-08-29 — phase-b/12 task 03: `app.vyomgrid.com` cut over to Auth0 (P1 complete)

**Discovery on arrival:** the cutover was further along than the prior ledger entries assumed.
`infra/dashboard/main.bicep` already had **no** `AGENT_MONITORING_AUTH_MODE` line (removed before this
session). The live App Service already carried `AGENT_MONITORING_AUTH_MODE=hosted`, the Auth0
`vyomgrid-prod` issuer/client-id, and **non-empty** `oidc-client-secret` / `session-secret` in
`vyomgriddashboardkv` (updated 2026-08-28). The user confirmed the hosted-only build is deployed and
Auth0 sign-in + PAT → VS Code were tested.

**What this session did:**
- **Removed the now-inert `AGENT_MONITORING_AUTH_MODE=hosted` setting** from the live App Service
  (`az webapp config appsettings delete`). Code has ignored the value since task 01; the eval
  criterion requires it absent. Remaining `AGENT_MONITORING_*` settings: `DB_PATH`, `OIDC_ISSUER`,
  `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `SESSION_SECRET`.
- **Backfill (VD8 / step 10b): no-op.** Via the App Service SSH console, queried the prod SQLite DB
  (`/home/data/agent_monitoring.db`): `runs`, `jobs`, `approvals`, `dossiers`, `schedules`,
  `audit_reports` — **0 rows each, total and `tenant_id='local'`**. Nothing to reassign. `orgs` holds
  the `local`/`Local` seed row (left in place) and the real prod org
  `21fb7204-78dc-4a5f-bee7-bcc75bfee683` ("mikhil.shetty@vyomgrid.com's Org").

**Prod verification (live):** anonymous `curl https://app.vyomgrid.com/api/runs` → **401**;
`/api/me` → **401**; `/app` → 200 (SPA shell, client-side sign-in on 401); `/auth/login` → **302** to
`https://vyomgrid.eu.auth0.com/authorize` with `client_id=9Vq7FcTt…` (vyomgrid-prod) and
`code_challenge_method=S256`. Full sign-in → personal org and PAT → VS Code: user-verified.

**Not verified by this session:** the "incomplete config → failed deploy, not an unauthed site" path
was not exercised (no staging slot) — it holds by construction: `auth.load_auth_config` raises on
missing OIDC values and `create_app` will not boot.

**P1 is complete.** Spec Status → *built 2026-08-29*; `specs/README.md` row updated.

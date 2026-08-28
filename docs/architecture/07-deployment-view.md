# 7. Deployment View

*arc42 section 7.*

## Today — a hosted app over a local runtime

The **product** is the hosted web app ([ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md));
the **execution** is always local, because [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
forbids the hosted app from running agents on its own compute against a durable clone. `agent-cli`
(Python) plus the Claude Code plugin (`claude_plugin/`, six skills) run on a developer's machine or in
customer CI, and that path also still works entirely standalone — no cloud deployment and no login
required. The dashboard (`agent-cli serve`) binds to `127.0.0.1` only and runs in
`AGENT_MONITORING_AUTH_MODE=local` (the default) — no login, every request resolves the pre-existing
default org. A `hosted` mode with a real OIDC session/PAT boundary exists (`agent_monitoring/auth.py`,
see [02-constraints.md](02-constraints.md)) for a non-local deployment; it is not what a fresh local
checkout runs by default, though a hosted instance is now live — see the next section.

```
Developer's machine / CI runner
├── claude_plugin/            # Claude Code skills — six agents
├── agent_core/                # SDK core, invoked by the skills or by agent-cli directly
├── agent_monitoring/
│   ├── db.py → db_sqlite.py   # default: local SQLite file
│   └── api.py + frontend/     # dashboard — agent-cli serve → http://127.0.0.1:PORT
└── constitution/               # local markdown — product rules, synced docs
```

## Hosted — app.vyomgrid.com (Azure App Service)

A second, hosted deployment of `agent_monitoring` (API + built React SPA, single process,
same-origin) now runs on Azure, alongside the existing `website/` static site in the same
resource group. Reused rather than duplicated: `AGENT_MONITORING_AUTH_MODE=hosted`,
`agent_monitoring/auth.py`'s OIDC boundary, `db_sqlite.py` (SQLite stays the store — no
managed Postgres for this target), and phase-d/01's org-scoped multi-tenancy.

- **Resource group**: `rg-vyomgrid-prod`, region **`centralindia`** (matches the group's actual
  region — not `eastasia`, which an earlier plan draft assumed before checking).
- **Compute**: App Service Plan `vyomgrid-dashboard-plan` (B1 Linux, always-on — avoids
  cold-start latency on approval actions) running the "Web App for Containers" site
  `vyomgrid-dashboard`, IaC in [`infra/dashboard/main.bicep`](../../infra/dashboard/main.bicep).
- **Image**: built by [`Dockerfile`](../../Dockerfile) (multi-stage: `node:20-slim` builds the
  frontend, `python:3.12-slim` + `uv sync --extra monitoring` runs it), pushed to
  `ghcr.io/mikhil1990/agent-monitoring-dashboard` (public, no registry credentials needed to
  pull) by [`.github/workflows/deploy-dashboard.yml`](../../.github/workflows/deploy-dashboard.yml)
  on every push to `main` touching `agent_monitoring/`, `agent_core/`, `agent_human/`, or the
  Dockerfile. The workflow authenticates to Azure via OIDC federated credential (app
  `vyomgrid-dashboard-deploy`, trusts `repo:Mikhil1990/AI-Assisted-Software-Development:ref:refs/heads/main`) —
  no long-lived Azure secret stored in GitHub.
- **Persistence**: SQLite file at `/home/data/agent_monitoring.db` — App Service's `/home` mount
  survives restarts and redeploys; anywhere else on the container filesystem does not.
- **Identity provider**: Entra ID app `VyomGrid Dashboard` (single-tenant, redirect URI
  `https://app.vyomgrid.com/auth/callback`), generic OIDC per `agent_monitoring/auth.py` (issuer +
  client id/secret, scope `openid email profile`). The `email` optional claim is explicitly
  enabled on the app registration — Entra ID does not include it by default.
- **Health probe**: `GET /healthz` (`agent_monitoring/api.py`) — plain `{"status": "ok"}`, no
  auth/DB dependency, added specifically because `/` 302-redirects to `/app` and 404s until the
  SPA is built, which a platform health check can't use.
- **SSH access** (`az webapp ssh` / VS Code "Azure App Service" attach) — the container runs
  `sshd` on port 2222 (App Service's documented convention for custom Linux containers), started
  by [`docker-entrypoint.sh`](../../docker-entrypoint.sh) alongside uvicorn. Root login uses a
  fixed password (`Docker!`, Microsoft's own quickstart pattern) — safe only because port 2222 is
  reachable exclusively through the platform's authenticated SCM/Kudu tunnel, never the public
  internet. Used for scratch live-editing/debugging inside the running container — see
  [docs/operations/pod-testing-workflow.md](../operations/pod-testing-workflow.md); anything
  edited this way must still be committed through the normal path to persist past a redeploy.
- **Key Vault** (`vyomgriddashboardkv`, Standard tier) — secret **names and purpose** for agent
  reference; values are never committed or logged:
  | Secret name | Purpose | Consumed by |
  |---|---|---|
  | `oidc-client-secret` | Entra ID app's client secret for the OIDC authorization-code flow | App Service setting `AGENT_MONITORING_OIDC_CLIENT_SECRET`, via `@Microsoft.KeyVault(...)` reference |
  | `session-secret` | Signs the long-lived session cookie (`agent_monitoring/auth.py`); generated once via `openssl rand -base64 32`, ≥32 bytes per `auth.py`'s boot check | App Service setting `AGENT_MONITORING_SESSION_SECRET` |

  The App Service's system-assigned managed identity holds `get`/`list` access; no other
  principal has standing access by default — a deploy session that needs to rotate a secret
  grants itself `set` temporarily rather than leaving broad access configured.
- **Application Insights** (`vyomgrid-dashboard-ai`, linked to Log Analytics workspace
  `vyomgrid-dashboard-logs`) — the connection string was an app setting from the first deploy, but
  nothing in the process read it until [ADR 0027](../decisions/0027-azure-monitor-opentelemetry-for-hosted-request-telemetry.md):
  `agent_monitoring/telemetry.py::configure_azure_monitor` wires `azure-monitor-opentelemetry` into
  `create_app` whenever `APPLICATIONINSIGHTS_CONNECTION_STRING` is set, giving real server-side
  request/exception telemetry. No-op (and the dependency unused) on local/CLI runs, where the env
  var is never set. The same module also carries `configure_debug_capture`, gated on
  `AGENT_MONITORING_DEBUG_CAPTURE` — a temporary, redacted request-header logger for a live-repro
  window, meant to be turned off again once used (default off).
- **DNS**: `vyomgrid.com` is *not* on Azure DNS — it's managed at the registrar (Hostinger).
  `app.vyomgrid.com` is a CNAME to `vyomgrid-dashboard.azurewebsites.net`, verified by a TXT
  record at `asuid.app.vyomgrid.com`, with the App Service's free managed certificate for TLS.
- **Cost**: ~$14–17/month (B1 plan ~$13, Key Vault ~$1, App Insights ~$0–3; the Entra ID app and
  public GHCR image are both $0).
- **Non-secret identifiers** (not secrets, but not discoverable by reading code — recorded here so
  a future session doesn't have to re-run `az` to find them):

  | Identifier | Value | Where it's used |
  |---|---|---|
  | Azure tenant ID | `749804a2-0e3b-4948-9a96-f692566fc8cb` | `infra/dashboard/main.bicep`'s `oidcIssuer` default; GitHub secret `AZURE_TENANT_ID` |
  | Azure subscription ID | `bad15a45-0303-4974-8c5c-560b6071d1e4` | GitHub secret `AZURE_SUBSCRIPTION_ID`; scope for the deploy identity's role assignment |
  | Entra ID app — `VyomGrid Dashboard` (OIDC login) | appId `2c093197-5041-437e-9a06-444001c6749a` | `infra/dashboard/main.bicep`'s `oidcClientId` default; has a client secret (Key Vault `oidc-client-secret`) and the `email` optional claim set |
  | Entra ID app — `vyomgrid-dashboard-deploy` (CI/CD identity) | appId `792a5823-72b6-42e5-a88a-38cf9df556e2` | GitHub secret `AZURE_CLIENT_ID`; passwordless — trusts `repo:Mikhil1990/AI-Assisted-Software-Development:ref:refs/heads/main` via a federated credential, Contributor on `rg-vyomgrid-prod` only |

## First external-tester target — GCP + Supabase

Decided once a real external tester (deploying on Google Cloud + Supabase) needed a shared,
non-local target:

- **GCP Cloud Functions adapter** (`cloud_deployment/agent_serverless/adapters/gcp_functions.py`) —
  Gen2 HTTP entry point, delegates to the same cloud-agnostic `GitHubWebhookHandler` the Azure adapter
  uses. Known gap: no automated packaging step for GCP's `requirements.txt`-based dependency
  resolution against this repo's unpublished local package.
- **Supabase/Postgres storage backend** (`agent_monitoring/db_postgres.py`) — same schema and function
  signatures as SQLite, config-only swap (`AGENT_MONITORING_DB_BACKEND=postgres`). This is what lets
  the dashboard serve more than one real user's run/approval history.
- **Not in scope yet:** multi-tenant RBAC, Supabase Auth integration, treating GCP as the primary
  cloud target.

## Long-term — multi-cloud (deferred)

Azure Functions and AWS Lambda adapters exist in code (`cloud_deployment/agent_serverless/adapters/`)
following the same thin-adapter pattern, but are not the near-term target. The full multi-cloud
delivery model (agent templates → SDK → cloud adapter → monitoring sink, one IaC template per cloud)
is described in [../vision/objective.md](../vision/objective.md) § Multi-cloud delivery.

## Secrets and sandboxing (cross-cutting to every deployment)

- **Secrets** (`agent_core/secrets.py::SecretResolver`) — falls back from env vars to a managed store
  (AWS Secrets Manager / GCP Secret Manager / Azure Key Vault / Vault) per-tenant, additive to existing
  env-var resolution.
- **Sandboxed test execution** (`agent_core/sandbox.py::run_test_command()`) — Docker (opt-in, real
  isolation) or a credential-stripped subprocess fallback (default, no Docker dependency) for every
  `--test-command` invocation Code Correction/Feature Build run before opening a PR.

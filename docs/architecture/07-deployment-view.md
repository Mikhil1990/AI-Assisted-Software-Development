# 7. Deployment View

*arc42 section 7.*

## Today — a hosted app over a local runtime

The **product** is the hosted web app ([ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md));
reading runs on our servers in a per-run clone and never executes customer code ([ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md), rewritten 2026-10-18); code is written by a developer's Claude Code.

> **[ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md), decided 2026-09-17.** ADR 0015 was rewritten to match: our servers
> do all repo reading and non-code agent work, and code is written only by a developer's Claude
> Code, which submits to the app. There is no company-wide `deployment_model` and no per-repo
> `execution_mode` — **unit R19 session C (spec phase-d/30 `tasks/04`, 2026-09-17) dropped both
> switches**, the `org_runtime_config.deployment_model` and `repo_connections.execution_mode`
> columns, and the local-runtime onboarding path they gated (`report_over_http`,
> `local_onboard_command`, `awaiting_runtime`). Onboarding a repository is hosted-only now: it
> always runs as a job on our servers, with no local-command alternative and nothing to run
> yourself. **Session D (`tasks/05`, 2026-09-17) built the shared clone helper**,
> `agent_core/cli/_clone.py::per_run_checkout(org_id, repo_connection_id)` — a context manager
> that clones into `tempfile.mkdtemp()` and `shutil.rmtree`s it on exit, including when the block
> raises (ADR 0015's no-checkout-at-rest rule, once amended by
> [ADR 0193](../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md),
> unit R22: the worker may keep one per-connection git object store at rest for at most 24 h as the
> source these throwaway checkouts are cloned from; each job still gets its own work tree, deleted
> on exit, and any cache failure falls back to this exact fresh-clone path). `level-2`, `plan`
> (given `--repo-connection-id`) and `open-dossier` clone through it; `audit`'s hosted path does
> too (`--repo-connection-id`, no `--repo-path`); a replay or recycle whose
> stashed argv names only a local `--repo-path` (a pre-R19 native run) is refused with a reason
> rather than run against `/app`. **Not yet
> wired to the same helper:** `sre-digest`, `infra-audit`, `pipeline-audit` still default
> to `--repo-path "."` when given no path — no enqueue site in this codebase fires them that way
> today, so nothing currently runs them against `/app`, but they don't yet share the helper
> either. Sessions E–F of the same unit still owe the runtime-context read and plan submission —
> see [unit-catalog](../roadmap/unit-catalog.md) for what's left. **This is the one standing
> statement of that posture** — other docs link here. How
> the target works step by step: [06 Scenario H](06-runtime-view.md) (repos) and
> [Scenario B](06-runtime-view.md) (work). `agent-cli`
(Python) plus the Claude Code plugin (`claude_plugin/`, six skills) run on a developer's machine or in
customer CI. The `agent-cli` execution path (`impact` / `plan` / `build` / …) still works standalone — it
writes run history through the direct-DB path, not `/api/*`. The dashboard has no no-login mode — `create_app` refuses to boot without OIDC config
([02-constraints.md](02-constraints.md)); cutover history: [status/backend-ui.md](../status/backend-ui.md)
§ 2026-08-29; local dev: [local-dev-auth.md](../constitution/specs/phase-b/12-retire-anonymous-local-path/local-dev-auth.md).

```
Developer's machine / CI runner
├── claude_plugin/            # Claude Code skills — six agents
├── agent_core/                # SDK core, invoked by the skills or by agent-cli directly
├── agent_monitoring/
│   ├── db.py → db_sqlite.py   # default: local SQLite file
│   └── api.py + frontend/     # dashboard — agent-cli serve → http://127.0.0.1:PORT
└── constitution/               # local markdown — product rules, synced docs
```

**Native-skill run reporting (phase-b/13, [ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)).**
The native path (`change-impact` / `code-correction` / `feature-build` / `incident-learning` skills,
executed in the calling Claude Code session, not a subprocess) reports each completed run to the
hosted backend via `agent-cli report-run` → `POST /api/runs`. Two optional environment variables
gate it:

| Variable | Meaning |
|---|---|
| `AGENT_PLATFORM_API_URL` | Base URL of the hosted app, e.g. `https://app.vyomgrid.com` |
| `AGENT_PLATFORM_PAT` | A revocable personal access token minted from the web app's Settings screen (same credential class as the VS Code extension, [ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)) |

**This row describes a developer's own machine only.** Since unit R21
([ADR 0191](../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)),
`AGENT_PLATFORM_PAT` names **two different credentials** depending on who sets it: a developer's own
human token here, or — inside a hosted job's subprocess environment only, injected by
`JobWorkerPool._run_job` at dispatch, never set by hand — the platform's own internal, per-org
admission credential. Nobody mints the second one through Settings; it never appears there.

Both unset ⇒ native runs spool locally to `~/.agent-platform/spool/runs.jsonl` and never reach the
backend (the developer has not opted in — no warning). With them set, reporting is **fail-open**: any
network/auth failure appends the record to that spool and the skill still exits `0`; the next
`agent-cli report-run` flushes the spool oldest-first before posting. This is a deliberate departure
from [ADR 0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md)'s
fail-closed posture, scoped to the execution runtime only — the API's auth boundary is unchanged.
The spool is a plain JSONL file; deleting it discards unsent records, and the next successful
`agent-cli report-run` drains it.

**Repo onboarding is hosted-only** (unit R19, [ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md), spec phase-d/30 `tasks/04`, 2026-09-17) — both switches dropped, migration `0057` (the deleted X3 local-runtime machinery: [phase-b implementation log](../status/phase-b-implementation-log.md)). The hosted worker has DB access and no PAT by design, so the onboarding outputs (baseline sections, documentation mirror, interview answers) are stored
**in-process** through the same `agent_monitoring/api/_helpers.py::ingest_*` functions the ingest
routes call — never spooled inside the container, whose filesystem outside `/home` does not survive
a restart ([ADR 0131](../decisions/0131-the-hosted-worker-stores-runtime-ingest-in-process-through-the-routes-own-function.md)).
A per-provider credential (`agent_core/git_credentials.py` frozen dispatch: GitHub App installation
token, or a `SecretResolver` PAT for ADO/GitLab/Bitbucket) is resolved and injected via
`GIT_ASKPASS` — never persisted, never in argv or `.git/config`.
**The hosted clone/index/docs-bridge span is sandboxed** (`tasks/03` Step 8, built 2026-09-01):
`RepoOnboarder.materialize()` (clone + map + docs-bridge) runs inside `agent_core/sandbox.py` as a
subprocess — `_sandboxed_env()` (no `ANTHROPIC_*`, `GITHUB_APP_*`, `DATABASE_URL`), rlimits, a
timeout, and its own explicit network policy (the sandbox's `DEFAULT_NETWORK="none"` is untouched).
Baseline derivation (`_finish()`) runs after, unsandboxed, since it needs LLM credentials (D1 /
ADR 0048) — it still hard-fails without one. Not yet exercised against a live private repo (no
provider credentials in the build/dev environment) — a live GitHub/ADO onboard is the unit's
done-condition and belongs to a session with real accounts.

## Hosted — app.vyomgrid.com (Azure App Service)

A second, hosted deployment of `agent_monitoring` (API + built React SPA, single process,
same-origin) now runs on Azure, alongside the existing `website/` static site in the same
resource group. Reused rather than duplicated: `agent_monitoring/auth.py`'s OIDC boundary
(the only auth path since phase-b/12 — there is no auth-mode setting any more), `db_sqlite.py`
(SQLite stays the store — no managed Postgres for this target), and phase-d/01's org-scoped
multi-tenancy.

App Service closes a connection that sends nothing for 230 s, so the two server-sent-event routes
(`/api/activity/stream`, `/api/changes/stream`) send a `: keep-alive` line every 10 s ([ADR 0265](../decisions/0265-open-pages-learn-of-changes-through-one-org-change-stream-and-re-read-through-their-own-routes.md)).

- **Resource group**: `rg-vyomgrid-prod`, region **`centralindia`** (matches the group's actual
  region — not `eastasia`, which an earlier plan draft assumed before checking).
- **Compute**: App Service Plan `vyomgrid-dashboard-plan` (B1 Linux, always-on — avoids
  cold-start latency on approval actions) running the "Web App for Containers" site
  `vyomgrid-dashboard`, IaC in [`infra/dashboard/main.bicep`](../../infra/dashboard/main.bicep).
- **Image**: built by [`Dockerfile`](../../Dockerfile) (multi-stage: `node:20-slim` builds the
  frontend, `python:3.12-slim` + `uv sync --extra monitoring --extra aws-mgmt` (plus the gcp/azure
  mgmt+observability extras and `supabase`) runs it, with apt `git`, the `codebase-memory-mcp` 0.10.8
  binary baked at `/opt/cbm` (`CODEBASE_MEMORY_MCP_BIN`, needed by hosted onboarding),
  `config/config.example.json` (ADR 0116's class table, per [ADR 0130](../decisions/0130-a-target-repos-config-file-never-shadows-the-platform-llm-table-or-redirects-a-platform-key.md)) and `claude_plugin/skills/`
  (wiki seeding) — no `gh` CLI: hosted PR merges/comments go through the GitHub App API —
  `aws-mgmt` is `boto3`, which the hosted side needs to exercise a customer's federated AWS
  cloud grant ([ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
  §7; without it every AWS grant validates as `invalid` on the lazy-import error. GCP and
  Azure extras join it with unit R12's `tasks/03` and `tasks/04`), pushed to
  `ghcr.io/mikhil1990/agent-monitoring-dashboard` (public, no registry credentials needed to
  pull) by [`.github/workflows/deploy-dashboard.yml`](../../.github/workflows/deploy-dashboard.yml)
  on every push to `main` touching `agent_monitoring/`, `agent_core/`, `agent_human/`, the
  Dockerfile/`.dockerignore`, `config/config.example.json` or `claude_plugin/skills/`. The same
  workflow sets the non-secret app settings (`AGENT_LLM_PROVIDER`, `AGENT_MONITORING_APP_BASE_URL`,
  `AGENT_MONITORING_FOUNDER_EMAILS`, the baseline-deriver overrides, and — since 2026-09-15 —
  `AGENT_LLM_MAX_TOKENS_{BASELINE_DERIVER,REPO_PROFILE_DERIVER,ONBOARDING_INTERVIEW}=12000`, the ADR 0122
  ceiling for the three reasoning-model onboarding passes (a cut-off reply now raises, [ADR 0132](../decisions/0132-any-reply-the-provider-marks-as-cut-off-raises-at-the-client.md)); only a **per-agent**
  setting beats the shipped `config.example.json`'s `llm.max_tokens: 4000`). The workflow authenticates to Azure via OIDC federated credential (app
  `vyomgrid-dashboard-deploy`, trusts `repo:Mikhil1990/AI-Assisted-Software-Development:ref:refs/heads/main`) —
  no long-lived Azure secret stored in GitHub.
- **Persistence**: SQLite file at `/home/data/agent_monitoring.db` — App Service's `/home` mount
  survives restarts and redeploys; anywhere else on the container filesystem does not. **The cbm
  graph store does not join it.** A 2026-09-16 attempt to persist it at `/home/data/cbm-cache`
  (`CBM_CACHE_DIR`) broke onboarding outright — cbm's cache-private security check validates the
  ownership of every ancestor directory of the cache path and refuses the cache if any fails; `/home`
  on App Service Linux is an Azure Files (SMB) mount with synthesised ownership
  (`drwxrwxrwx nobody:nogroup`), which the check can never accept
  ([DeusData/codebase-memory-mcp#1717](https://github.com/DeusData/codebase-memory-mcp/issues/1717),
  no documented workaround). Reverted the same day (`docs/status/agent-context.md` § 2026-09-16
  supersession entry); the cbm store stays under `HOME=/root` in the ephemeral container layer, so
  a restart still discards every connected repo's indexed graph and the next onboard pays a full
  clone + index again. Revisit only if upstream ships an override or an SMB exception. **The
  per-connection clone cache joins the DB on `/home` (unit R22,
  [ADR 0193](../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md),
  2026-09-26):** a bare, shallow git object store per repo connection under
  `/home/data/clone-cache/<org_id>/<connection_id>/` (override: `AGENT_PLATFORM_CLONE_CACHE_DIR`) —
  objects only, never a working tree, never a credential; 24 h TTL, fetch-refreshed on use, evicted
  on use (LRU, ≤2 GiB / ≤20 entries) and deleted at disconnect. No new storage resource: it rides
  the B1's existing 10 GB `/home` quota alongside the DB and logs. **git-on-SMB is the named risk**
  — the same Azure Files mount whose synthesised ownership the cbm check refused, but git has no
  such ownership check; only the object store rests there, while work trees, askpass helpers and
  anything needing `chmod` stay in `/tmp`. A slow or degraded mount degrades to the fresh-clone
  fallback, never to job failure.
- **Startup**: `docker-entrypoint.sh` starts `sshd`, then runs `codebase-memory-mcp daemon start` to
  keep **one warm cbm daemon** before exec'ing uvicorn (2026-09-16). Without it every `cli` call
  starts a throwaway daemon, which on the B1 takes ~25 s of the 30 s a client gets to be accepted and
  claims the whole `budget_mb` — the mechanism behind onboards failing at `codebase-map.json`
  (`docs/status/agent-context.md` § 2026-09-16). The daemon start is bounded by `timeout 120` and
  best-effort: a daemon that will not start logs a warning and the container still boots. **This
  trades memory for latency and the B1 has little to trade** — `available` was 364 MB against a
  463 MB budget, so the plan resize is the prerequisite that makes it safe, and it is not yet done.
- **Identity provider**: Auth0 tenant `vyomgrid` (EU region, issuer `https://vyomgrid.eu.auth0.com/`),
  application `vyomgrid-prod` (Regular Web Application, callback `https://app.vyomgrid.com/auth/callback`,
  logout `https://app.vyomgrid.com/`), generic OIDC per `agent_monitoring/auth.py` (issuer + client
  id/secret, scope `openid email profile`, PKCE S256) — [ADR 0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md).
  A second application `vyomgrid-local` (callback `http://localhost:8000/auth/callback`) covers local
  development. No code names Auth0; it is the configured OIDC value only. *(Before the phase-b/12
  task 03 cutover on 2026-08-29 this was the Entra ID app `VyomGrid Dashboard` (appId `2c093197-…`,
  created 2026-08-25); that app was deleted 2026-08-29 once the Auth0 cutover was verified.)*
- **Health probe**: `GET /healthz` (`agent_monitoring/api/`) — plain `{"status": "ok"}`, no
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
  | `oidc-client-secret` | Auth0 `vyomgrid-prod` application's client secret for the OIDC authorization-code flow (populated at the phase-b/12 task 03 cutover, 2026-08-29) | App Service setting `AGENT_MONITORING_OIDC_CLIENT_SECRET`, via `@Microsoft.KeyVault(...)` reference |
  | `session-secret` | Signs the long-lived session cookie (`agent_monitoring/auth.py`); generated once via `openssl rand -base64 32`, ≥32 bytes per `auth.py`'s boot check | App Service setting `AGENT_MONITORING_SESSION_SECRET` |
  | `smtp-password` | Google App Password for `mikhil.shetty@vyomgrid.com` (Gmail SMTP, `smtp.gmail.com:587`) — the pilot email sender for notifications, digests and invites. Added 2026-09-14; replace with a dedicated sender before real customers. | App Service setting `SMTP_PASSWORD`, via `@Microsoft.KeyVault(...)` reference (set by the deploy workflow with `SMTP_HOST/PORT/USER/FROM`) |
  | `oidc-client-secret-local` | Auth0 `vyomgrid-local` application's client secret — for running the dashboard locally against `config/local.json` (callback `http://localhost:8000/auth/callback`). Not consumed by any deployed resource; stored here so developers pull it rather than each holding a copy. Added 2026-08-29 for phase-b/13 task 03's local end-to-end. | Developer `export AGENT_MONITORING_OIDC_CLIENT_SECRET=$(az keyvault secret show …)` |
  | `session-secret-local` | A pre-generated ≥32-byte session secret for local runs, so a developer's local cookie survives restarts without minting a throwaway each time. Added 2026-08-29. | Developer `export AGENT_MONITORING_SESSION_SECRET=$(az keyvault secret show …)` |
  | `github-app-id` | The VyomGrid GitHub App's numeric id (`4939544`, slug `vyomgrid-sdlc`). Not itself secret — stored beside the key so both resolve the same way. **A platform value, not per-tenant** ([ADR 0127](../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md) §1). Added 2026-09-14 (unit X1); the original App (id `4932891`, slug `vyomgrid`) was flagged by GitHub before install and was deleted 2026-09-14 — this secret now holds its replacement's id. | App Service setting `GITHUB_APP_ID` → `agent_core/git_credentials.py::_github_adapter` via `SecretResolver` (env var first) |
  | `github-app-private-key` | The VyomGrid GitHub App's private key, PEM as GitHub issued it (PKCS#1 `BEGIN RSA PRIVATE KEY`; PyJWT signs RS256 with it as-is). Mints a short-lived, repository-scoped installation token for **every customer that installs the App** — **the highest-value secret in this vault** (ADR 0127 §3). Replaced 2026-09-14 for the `vyomgrid-sdlc` App (the flagged `vyomgrid` App's key is no longer valid — that App was deleted). | App Service setting `GITHUB_APP_PRIVATE_KEY` → same path as above |
  | `github-app-client-secret` | The GitHub App's OAuth client secret. Used only by the install callback to swap GitHub's one-time `code` for a user token and confirm the installation belongs to the person installing ([ADR 0128](../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md) §1) — without it anyone could type another customer's installation id into the callback. The user token is never stored. Supersedes session A's "client secret deliberately not stored" (2026-09-14, unit X1 `tasks/03`). | App Service setting `GITHUB_APP_CLIENT_SECRET` → `agent_monitoring/api/_app.py::github_install_callback` via `SecretResolver` |
  | `internal-credential-encryption-key` | Server-side Fernet key that encrypts the hosted worker's platform-minted, per-org internal admission credential at rest ([ADR 0191](../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md) §2). Added 2026-09-22 (unit R21). | App Service setting `INTERNAL_CREDENTIAL_ENCRYPTION_KEY` → `agent_monitoring/auth.py::_internal_credential_fernet` via `SecretResolver` |

  The App Service's system-assigned managed identity holds `get`/`list` access; no other
  principal has standing access by default — a deploy session that needs to rotate a secret
  grants itself `set` temporarily rather than leaving broad access configured.
  **Approved exception (2026-09-14, by the owner):** the CI identity `vyomgrid-dashboard-deploy`
  (appId `792a5823-72b6-42e5-a88a-38cf9df556e2`) holds **standing** `get`/`list`/`set` on this vault,
  because `deploy-dashboard.yml` writes `fireworks-api-key` from a GitHub secret on every deploy. It
  is scoped to that one workflow on `main` through its federated credential; remove the grant if that
  step is ever dropped.

  **Rotating `github-app-private-key`** — GitHub lets an App hold more than one private key at
  once, so there is no outage window: (1) in the App's settings (`github.com/settings/apps/vyomgrid-sdlc`
  → *Private keys*) generate a new key; (2) `az keyvault secret set --vault-name vyomgriddashboardkv
  --name github-app-private-key --file <new>.pem` — use `--file`, never `--value`, so the key
  never enters shell history; (3) restart `vyomgrid-dashboard` so the `@Microsoft.KeyVault(...)`
  reference re-resolves, and confirm under *Configuration → Key vault references* that it shows
  *Resolved*; (4) only then delete the old key in GitHub. Tokens already minted with the old key
  expire within an hour on their own. Keep the local `.pem` outside the repository (`*.pem` is
  git-ignored) and remove it once the vault holds it.

  **Rotating `github-app-client-secret`** — same shape: GitHub allows two client secrets at once.
  Generate a new one (*General → Client secrets*), `az keyvault secret set … --name
  github-app-client-secret --file <file>`, restart and confirm *Resolved*, then delete the old one
  in GitHub. Only an install in progress during the swap is affected; it refuses with
  `github_check_failed` and the admin clicks *Finish installing* again.
- **Application Insights** (`vyomgrid-dashboard-ai`, linked to Log Analytics workspace
  `vyomgrid-dashboard-logs`) — the connection string was an app setting from the first deploy, but
  nothing in the process read it until [ADR 0027](../decisions/0027-azure-monitor-opentelemetry-for-hosted-request-telemetry.md):
  `agent_monitoring/telemetry.py::configure_azure_monitor` wires `azure-monitor-opentelemetry` into
  `create_app` whenever `APPLICATIONINSIGHTS_CONNECTION_STRING` is set, giving real server-side
  request/exception telemetry. No-op (and the dependency unused) on local/CLI runs, where the env
  var is never set. Since [ADR 0260](../decisions/0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md)
  §7 it also lowers the model client's and the job worker's loggers to INFO (the process starts
  through `uvicorn.run(create_app())`, so the root logger stays at WARNING — `AppTraces` was empty
  until then), and the job worker re-logs each job's `llm_call` lines; `agent-cli logdigest --all`
  shows them. The same module also carries `configure_debug_capture`, gated on
  `AGENT_MONITORING_DEBUG_CAPTURE` — a temporary, redacted request-header logger for a live-repro
  window, meant to be turned off again once used (default off).
- **DNS**: `vyomgrid.com` is *not* on Azure DNS — it's managed at the registrar (Hostinger).
  `app.vyomgrid.com` is a CNAME to `vyomgrid-dashboard.azurewebsites.net`, verified by a TXT
  record at `asuid.app.vyomgrid.com`, with the App Service's free managed certificate for TLS.
- **Cost**: ~$14–17/month (B1 plan ~$13, Key Vault ~$1, App Insights ~$0–3; the Auth0 free tier,
  the CI/CD Entra ID app and the public GHCR image are all $0).
- **Non-secret identifiers** (not secrets, but not discoverable by reading code — recorded here so
  a future session doesn't have to re-run `az` to find them):

  | Identifier | Value | Where it's used |
  |---|---|---|
  | Azure tenant ID | `749804a2-0e3b-4948-9a96-f692566fc8cb` | GitHub secret `AZURE_TENANT_ID` (no longer the `oidcIssuer` default — that is now Auth0) |
  | Azure subscription ID | `bad15a45-0303-4974-8c5c-560b6071d1e4` | GitHub secret `AZURE_SUBSCRIPTION_ID`; scope for the deploy identity's role assignment |
  | Auth0 tenant `vyomgrid` (EU) — OIDC login ([ADR 0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)) | issuer `https://vyomgrid.eu.auth0.com/`; prod client id `9Vq7FcTtwJ0ndzu2x4df5MLCJq5ZrGYN` (app `vyomgrid-prod`), local-dev client id `z846Yt2RPuRWh4mem27KLekeL1cgegsP` (app `vyomgrid-local`) | `infra/dashboard/main.bicep`'s `oidcIssuer`/`oidcClientId` defaults (prod); `config/local.json` (local-dev). Client secrets in Key Vault — `oidc-client-secret` (prod), `oidc-client-secret-local` (local dev, added 2026-08-29); a local run exports it into `AGENT_MONITORING_OIDC_CLIENT_SECRET` |
  | ~~Entra ID app — `VyomGrid Dashboard` (former OIDC login, pre-cutover)~~ | ~~appId `2c093197-5041-437e-9a06-444001c6749a`~~ | **Deleted 2026-08-29** after the Auth0 cutover was verified. Was the OIDC login provider from 2026-08-25 until phase-b/12 |
  | User-assigned managed identity — `id-vyomgrid-cloudgrant` (unit R12 Azure grant anchor, created 2026-09-03) | clientId `52e3bb4c-0d6d-493f-ac26-56bae14c36b6`; **Object (Principal) ID `431c0f7b-f9ed-49ff-9000-4cfd306c3c9b`** | App Service setting `AGENT_AZURE_GRANT_UAMI_CLIENT_ID`; attached to `vyomgrid-dashboard` alongside its system-assigned identity (which still holds the Key Vault grant — the two coexist). The **principal id**, not the client id, is the `subject` of the app's federated credential ([ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md) §2) |
  | Entra ID app — `vyomgrid-cloudgrant` (**multi-tenant**, unit R12, created 2026-09-03) | appId `fb568b68-7434-4f94-bf5a-dc85dd00b37b`; objectId `52e32fbe-10ce-4aa9-8d75-d2591166e44f`; `signInAudience = AzureADMultipleOrgs` | App Service setting `AGENT_AZURE_GRANT_APP_CLIENT_ID`; the application a customer's Global Admin consents to. One federated credential `vyomgrid-cloudgrant-uami` (id `bf15ea1d-70fe-4b4d-a4f0-7d7e271f5722`). A service principal exists in our own tenant (objectId `56dbd91c-08d3-4468-921e-879d835a7470`) so the same-tenant exchange can be exercised. **No client secret and no certificate** — deliberately (ADR 0080 §5) |
  | GitHub App — `vyomgrid-sdlc` (unit X1, [ADR 0127](../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md), registered 2026-09-14) | App id **`4939544`**; slug **`vyomgrid-sdlc`** (`https://github.com/apps/vyomgrid-sdlc`); owner account `Mikhil1990` (personal account — intended to be transferred to a VyomGrid-owned org once one exists; GitHub App transfer preserves app id and private key, so no customer reconnect is needed when that happens). **Permissions: [ADR 0153](../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) §1's four — metadata: read, contents: read, Pull requests: write, Actions: read (decided 2026-09-17; accepted on GitHub: yes — accepted on installation `161611809` and verified 2026-09-20 by minting a repo-scoped installation token through `github_app.get_installation_token` and reading `/repos/Mikhil1990/agentWhatsAppInterface/actions/workflows` and `/repos/Mikhil1990/personalAgent/actions/workflows` with it — both `200`, where the 2026-09-20 infrastructure audit had `403`) — plus a fifth, `Checks: write` ([ADR 0207](../decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md) §1, amending ADR 0153 §1 by name, decided 2026-09-24): the "VyomGrid · QA sign-off" check. **Not yet accepted on installation `161611809`** — `tasks/03` of [phase-b/70](../constitution/specs/phase-b/70-the-qa-sign-off-check-on-the-pr/spec-plan.md) is the live-verification step that widens and accepts it, the same one-time GitHub flow ADR 0153 §3 already describes.** No event subscriptions, webhook inactive, installable by **any account**. Setup URL set to `https://app.vyomgrid.com/auth/github/install/callback` with *Redirect on update* on and Callback URL empty. **Changed by [ADR 0128](../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md) (2026-09-14):** *Request user authorization (OAuth) during installation* must be on, the **Callback URL** — labelled **Redirect URI** in GitHub's settings page (under *Identifying and authorizing users*) — becomes `https://app.vyomgrid.com/auth/github/install/callback` (GitHub then ignores the Setup URL, which still shows the old value); *Allow wildcard matching* off; *Redirect on update* on, and a client secret is stored as `github-app-client-secret`. OAuth client id **`Iv23liRsnSfCjGjhf3Ez`** (App Service setting `GITHUB_APP_CLIENT_ID`, not a secret); `GITHUB_APP_SLUG=vyomgrid-sdlc` builds the install link. **Supersedes the original App** (id `4932891`, slug `vyomgrid`, owner `mikhilvyom11`), which GitHub flagged before it could be installed anywhere and which was deleted 2026-09-14. | App Service setting `GITHUB_APP_ID` (Key Vault `github-app-id`). An id identifies the App; it does not authenticate as one — the key does. Every token mint goes through `git_credentials.resolve_git_credential` (per-connection installation id, else the org's) — there is no other token source (unit R19, ADR 0153 §2) |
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

## Model B webhook catcher — customer-cloud deployment (packaged; not yet deployed live)

The inbound webhook adapters now have a repeatable bundle-and-deploy path
([ADR 0058](../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md),
[ADR 0060](../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md);
spec [phase-b/19](../constitution/specs/phase-b/19-webhook-receiver-packaging/spec-plan.md) unit R1).

- **One function per cloud** — `POST /github-webhook` (github-hmac) served by a single function
  on Azure Functions, GCP Cloud Functions Gen2, or AWS Lambda. (The ADO `POST /ado-webhook` route
  was retired by [ADR 0226](../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md).)
- **Build:** `agent-cli package-webhook --cloud azure｜gcp｜aws --out ./out/<cloud>` emits a
  self-contained bundle (`function_app.py`/`main.py`/`build.sh`, `requirements.txt` pinning
  `agent-platform[<extra>] @ git+…@v0.6.1`, `.env.example`, `DEPLOY.md`) from
  `cloud_deployment/webhook-bundle.json`. Verified: all three build at exit 0 against the
  `v0.6.1` locked-pair ref (2026-08-31).
- **The catcher holds no cloud or DB credential** (VD1). Its entire function-app config is the
  inbound-verification group (`GITHUB_WEBHOOK_SECRET`), `TENANT_REGISTRY_PATH`, and `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT`
  (a scoped PAT minted on the hosted platform). It makes exactly one outbound call — `POST /api/jobs`
  to the hosted API — and the hosted queue + worker do the rest. Nothing per-customer to stand up
  beyond the function itself.
- **Not yet exercised against real cloud accounts.** phase-b/19 `tasks/03` (provision on each of
  the three clouds, register a test repo, send signed PR/push webhooks, confirm the `queued`
  `jobs` row and the resulting `runs` record on the hosted platform) is scheduled for when a signed
  org needs a self-hosted receiver ([ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)).
  Until then `phase-1/07` and `phase-b/19` stay `partial`.

## The cloud-grant OIDC issuer — an availability-critical public dependency (unit R12)

Built by spec [phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md)
`tasks/01` ([ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) §1).
The hosted app publishes an OIDC discovery document and a JWKS that a **customer's AWS or GCP
account fetches anonymously, from the public internet, at every token exchange**. Two consequences
that make this different from every other route the app serves:

- **The two routes must stay public.** `GET /.well-known/openid-configuration` and
  `GET /.well-known/jwks.json` carry no auth dependency, deliberately. AWS STS and GCP STS present
  no credential. Putting them behind the session cookie or the PAT check passes every test in the
  repo and fails in production with an opaque `InvalidIdentityToken` at the customer's end.
- **They are availability-critical for every connected customer.** An issuer outage means no cloud
  reads for anyone until it clears, because the JWKS is fetched live at each exchange. This is the
  largest new operational burden in unit R12 and ADR 0078 accepts it deliberately.

**Azure does not use this issuer.** The Azure leg federates through a user-assigned managed identity
in our own tenant ([ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)),
so an issuer outage does not affect Azure grants — and, conversely, the Azure leg carries its own
dependency on us running on Azure compute (recorded with `tasks/04`).

### Configuration

| Setting | What it is |
|---|---|
| `AGENT_CLOUD_ISSUER_URL` | The public base URL a customer's cloud trusts, e.g. `https://app.vyomgrid.com`. It is baked into the trust the customer created in their own console, so it is configured explicitly rather than derived from a request's Host header — a proxy rewriting Host must not silently change our issuer identity. |
| `AGENT_CLOUD_ISSUER_KIDS` | **Ordered** comma-separated key ids, e.g. `k20260903,k20261203`. The **first signs**; **all are published**. This ordering is the whole rotation contract. |
| `AGENT_CLOUD_ISSUER_KEY_<KID>` | One RSA private key in PKCS#8 PEM per kid (kid upper-cased, non-alphanumerics → `_`). Resolvable from Key Vault instead, under the secret name `cloud-issuer-key-<kid>`. |

Keys are **never generated at request time** — an issuer that mints its own key on a cold start
silently invalidates every trust a customer has already created. Generate one with:

```bash
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out k<YYYYMMDD>.pem
```

### Key rotation — it must overlap

Rotating in one step breaks every connected customer at once, and the failure surfaces at *their*
STS rather than in our logs. Three steps, each a separate deploy, with the old key's outstanding
tokens allowed to expire in between (assertions are minutes-lived, so the wait is short):

1. **Publish, don't sign.** Append the new kid: `AGENT_CLOUD_ISSUER_KIDS=old,new`, and add
   `AGENT_CLOUD_ISSUER_KEY_NEW`. Both keys are now in the JWKS; we still sign with `old`.
2. **Switch signing.** Reorder to `new,old`. We sign with `new`; `old` stays published so any
   assertion already in flight still verifies.
3. **Retire.** Once every token signed by `old` has expired, drop it: `AGENT_CLOUD_ISSUER_KIDS=new`,
   and remove its secret.

Verify after each step that `GET /.well-known/jwks.json` returns **200 with no credential** and lists
the kids you expect — that request is exactly what a customer's STS makes.

## The Azure grant anchor — a hard deployment dependency

**Unit R12 `tasks/04`** ([ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)).
The Azure leg does **not** use the OIDC issuer above. It federates through a **user-assigned managed
identity in our own tenant**, presented as a client assertion on our multi-tenant Entra app
registration, in exchange for an app-only token in the *customer's* tenant.

Two consequences that belong in a deployment document rather than an ADR:

- **The Azure leg now depends on us running on Azure compute.** A managed-identity token is
  obtainable only from an Azure resource with the identity attached, so the UAMI attached to the
  `vyomgrid-dashboard` App Service is a **hard dependency of the Azure leg**. Detach it, or move the
  app off Azure, and every Azure grant stops resolving. AWS and GCP carry no such dependency.
- **Off Azure compute the Azure leg is simply unavailable, and that is a supported state**, not an
  outage: `resolve_cloud_credential("azure", …)` returns `None` with a logged reason and the caller
  falls back to the existing `ClientSecretCredential` / `SecretResolver` path. A laptop, CI, or a
  self-hosted runtime therefore behaves exactly as it did before this unit. The connect-time
  validator runs in the hosted API, on Azure, so it is unaffected — but a validate run anywhere else
  reports `invalid` with "must run on Azure compute", which is the honest answer rather than a
  fabricated pass.

### Configuration

| Setting | What it is |
|---|---|
| `AGENT_AZURE_GRANT_UAMI_CLIENT_ID` | Client id of the user-assigned managed identity in `rg-vyomgrid-prod` attached to the App Service. **A reference, not a secret** — a client id identifies an app, it does not authenticate as one. |
| `AGENT_AZURE_GRANT_APP_CLIENT_ID` | Client id (`appId`) of our **multi-tenant** Entra app registration, the application a customer's Global Admin consents to. Also a reference, not a secret. It appears in the `az ad sp create --id` line of the shell block the customer runs — **not** in an admin-consent URL, because there is none: `/adminconsent` consents to API permissions and this app deliberately requests none, so Entra answers `AADSTS1003031` and never renders the page (VD11, corrected 2026-09-03). |

Neither belongs in Key Vault, and neither is resolved through `SecretResolver`: there is nothing
secret to protect, and putting them there would imply a rotation story that does not exist.

**The federated identity credential is created once and never again.** It is org-independent — one
managed identity and one app registration serve every customer — so it does not grow with the
customer count and Entra's 20-FIC-per-app cap is never approached. Its three fields are fixed by
Entra and are not ours to choose (ADR 0080 §2):

| Field | Value |
|---|---|
| `issuer` | `https://login.microsoftonline.com/749804a2-0e3b-4948-9a96-f692566fc8cb/v2.0` |
| `subject` | the **Object (Principal) ID** GUID of the user-assigned managed identity |
| `audiences` | `["api://AzureADTokenExchange"]` |

A mismatched `subject` is **created successfully without error** and fails only at token-exchange
time, so it is worth re-reading the value rather than trusting that creation succeeding meant it was
right. Wildcards are rejected in every field — which is why an Azure grant can carry no per-org claim
and stores `NULL` for the audience; isolation is the customer's tenant boundary, their admin's
consent, and their own role assignments.

**The hosted image must carry the azure extras.** `Dockerfile`'s `uv sync` line includes
`--extra azure-mgmt --extra azure-observability` because the hosted API runs the grant validator.
Omitting them makes every Azure validate return `invalid` with an SDK-import error — the failure
`boto3` already caused once in `tasks/02`.

## Secrets and sandboxing (cross-cutting to every deployment)

- **Secrets** (`agent_core/secrets.py::SecretResolver`) — falls back from env vars to a managed store
  (AWS Secrets Manager / GCP Secret Manager / Azure Key Vault / Vault) per-tenant, additive to existing
  env-var resolution.
- **Sandboxed test execution** (`agent_core/sandbox.py::run_test_command()`) — Docker (opt-in, real
  isolation) or a credential-stripped subprocess fallback (default, no Docker dependency) for every
  `--test-command` invocation Code Correction/Feature Build run before opening a PR.

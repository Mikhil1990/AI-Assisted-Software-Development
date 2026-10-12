# 3. System Scope and Context

*arc42 section 3.*

## Business context

```
                         ┌─────────────────────────────────────────┐
  Developer  ──┐         │                                         │
  Tech Lead  ──┤         │                                         │──── PR comments,
  Platform    ─┤         │                                         │     status checks,
   Admin       │         │        THE SYSTEM (this repo)           │     draft PRs
  Product Mgr ─┼────────▶│  6-agent loop + Dashboard + Approval    │◀──────────────────┐
  Domain      ─┤ decide  │  Inbox (HITL, dashboard-first)          │  sync              │
   Expert      │ via     │                                         │                    │
  QA/Test     ─┤ dashboard│                                        │                    ▼
   Owner       │         │                                         │            ┌──────────────┐
  Business    ─┤         │                                         │◀──────────▶│    GitHub    │
   Stakeholder │         │                                         │  PR diff,  │  (repo, PRs, │
  UX Designer ─┘         └─────────────────────────────────────────┘  webhooks  │   Actions)   │
                                     │              │                            └──────────────┘
                                     ▼              ▼
                          ┌────────────────┐  ┌──────────────┐
                          │ Claude Agent   │  │  Supabase /  │
                          │ SDK / Fireworks│  │  SQLite      │
                          │ (LLM calls)    │  │  (run/approval│
                          └────────────────┘  │   history)   │
                                               └──────────────┘
```

The eight personas ([../product/personas.md](../product/personas.md)) are the human actors. All of
them decide through the **dashboard first**; GitHub PRs stay in sync as the secondary surface — see
[ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md). The system calls out to an LLM
provider (Claude Agent SDK by default, Fireworks/OpenAI/Anthropic-direct as configured alternates)
and persists run/approval history to SQLite (default) or Supabase/Postgres.

## Technical scope — the six-agent closed loop

| # | Agent | Role | Code |
|---|---|---|---|
| 1 | **Product Understanding** | Repo knowledge substrate — dependency graph, business rules, past incidents. Feeds every other agent. | `agent_core/agents/product_understanding.py`, `codebase-memory-mcp` |
| 2 | **Change Impact Analysis** | Blast-radius/risk prediction on a PR diff, citing past incidents. | `agent_core/agents/change_impact.py` |
| 3 | **Incident Learning** | Postmortem ingestion; correlates root cause to the responsible commit/PR. | `agent_core/agents/incident_learning.py` |
| 4 | **Code Correction** | Proposes a safeguard patch (not just a warning) when Change Impact flags a risky change against a past incident. | `agent_core/agents/code_correction.py` |
| 5 | **Feature Planning** | Turns a plain-language feature request into a spec + task breakdown, asking clarifying questions. | `agent_core/agents/feature_planning.py` |
| 6 | **Feature Build** | Implements an approved task file, self-checks its diff via Change Impact Analysis, opens a draft PR. | `agent_core/agents/feature_build.py` |

Plus two system-level building blocks that are **in scope now**, not deferred:

- **Dashboard** (`agent_monitoring/frontend/`) — the primary decision surface (run history,
  approval inbox, pipeline-stage view).
- **Approval / HITL layer** (`agent_monitoring/api/`, `agent_monitoring/db.py`) — persists every
  decision point, gates apply/merge on human approval.

**Explicitly out of scope** for this architecture (deferred to the long-term vision — see
[../vision/objective.md](../vision/objective.md)): PR Review Agent, Backend/Frontend Architecture,
Database, Infrastructure, DevOps agents, multi-tenant orchestration, agent builder UI. These remain a
future-scope catalog — see [../vision/components/](../vision/components/README.md).

## Technical context — external interfaces

Every boundary the system crosses, with the protocol and credential it uses. "Direction" is from the
system's point of view.

| # | External system | Purpose | Protocol / mechanism | Direction | Auth | Code | Status |
|---|---|---|---|---|---|---|---|
| I1 | **GitHub REST API** | Fetch PR diff; upsert a sticky PR comment | HTTPS/JSON | out | GitHub App installation token, or `GH_TOKEN` | `agent_core/integrations/github_api.py` | ✅ |
| I2 | **`gh` CLI** | PR metadata, `pr create` — customer runtime only; hosted approval merges/comments use I1 + I3 (`_helpers._github_pr_write`) | local subprocess | out | `gh auth` on the host | `agent_core/integrations/github_pr.py` | ✅ |
| I3 | **GitHub App auth** | Mint installation tokens for multi-repo/hosted use; during install, confirm the installation belongs to the installer (`POST /login/oauth/access_token` → `GET /user/installations`, unit X1, [ADR 0128](../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md)) | JWT → HTTPS; OAuth code exchange | out (install redirect lands **in** at `GET /auth/github/install/callback`) | App ID + private key; App client id + client secret (env or secret store) — the user token is used once, never stored | `agent_core/integrations/github_app.py` | ✅ (install flow: built 2026-09-14, live install pending) |
| I4 | **GitHub webhooks** | Inbound PR-opened trigger for the hosted path | HTTPS POST, `X-Hub-Signature-256` HMAC | **in** | Shared webhook secret | `cloud_deployment/agent_serverless/adapters/` | ⚠️ built, not deployed |
| I5 | **Local git** | Diff, log, blame, branch, commit resolution | local subprocess | out | filesystem | `agent_core/git_context.py` | ✅ |
| I6 | **LLM — Claude Agent SDK** | Agent reasoning (default engine) | spawns `claude` CLI subprocess | out | Anthropic (or Bedrock/Vertex via CLI config) | `agent_core/models/agent_sdk_client.py` | ✅ |
| I7 | **LLM — direct HTTP** | Agent reasoning (Fireworks / OpenAI / Anthropic-direct) | HTTPS/JSON (Fireworks: an SSE stream, [ADR 0260](../decisions/0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md)) | out | Provider API key | `agent_core/models/client.py` | ✅ |
| I8 | **SQLite** | Default run/approval/job store | local file | bidirectional | filesystem | `agent_monitoring/db_sqlite.py` | ✅ |
| I9 | **Supabase / Postgres** | Shared run/approval/job store | TCP, `psycopg` | bidirectional | `SUPABASE_DB_URL` / `DATABASE_URL` | `agent_monitoring/db_postgres.py` | ✅ |
| I10 | **Azure Monitor / Application Insights** | Hosted-deployment request/exception telemetry | HTTPS/OTLP via `azure-monitor-opentelemetry` | out | `APPLICATIONINSIGHTS_CONNECTION_STRING` | `agent_monitoring/telemetry.py` | ✅ hosted only — no-op when the connection string is unset ([ADR 0027](../decisions/0027-azure-monitor-opentelemetry-for-hosted-request-telemetry.md)) |
| I10 | **Confluence** | One-shot doc sync into `constitution/docs/` | HTTPS/REST | in (pull) | API token | `agent_core/integrations/confluence.py` | ✅ |
| I11 | **Notion** | One-shot doc sync into `constitution/docs/` | HTTPS/REST | in (pull) | API token | `agent_core/integrations/notion.py` | ✅ |
| I12 | **Slack** | Push nudge when an approval is created | HTTPS Incoming Webhook | out | `SLACK_WEBHOOK_URL` | `agent_core/integrations/slack.py` | ✅ (webhook only, no bot/OAuth) |
| I13 | **Managed secret stores** | Fallback credential resolution when env vars are absent | Vendor SDK | out (pull) | Ambient cloud identity / `VAULT_TOKEN` | `agent_core/secrets.py` | ✅ |
| I14 | **Docker daemon** | Real isolation for `--test-command` runs | local socket | out | host Docker access | `agent_core/sandbox.py` | ✅ (opt-in) |
| I15 | **Browser (the personas)** | The dashboard — primary decision surface | HTTP on `127.0.0.1` (local) or HTTPS (hosted); two server-sent-event streams to the browser — `/api/activity/stream` and the org change stream `/api/changes/stream` ([ADR 0265](../decisions/0265-open-pages-learn-of-changes-through-one-org-change-stream-and-re-read-through-their-own-routes.md)) | **in** | OIDC session cookie or bearer PAT, required on every `/api/*` route — `agent_monitoring/auth.py` (no no-login mode since phase-b/12) | `agent_monitoring/api/` | ✅ boundary built; `app.vyomgrid.com` on Auth0 since 2026-08-29 |
| I16 | **OIDC identity provider** | Authorization-code + PKCE sign-in, `hosted` mode only | HTTPS/OIDC (`authlib`) | out | Client id + secret (secret via `agent_core/secrets.py::SecretResolver`) | `agent_monitoring/api/_app.py::create_app` (OAuth client), `agent_monitoring/auth.py` (config/session) | ✅ generic OIDC (D1); verified against a Dex container |

### Interfaces deliberately absent

| Would-be interface | Why not built |
|---|---|
| PagerDuty / Opsgenie / Sentry / Datadog | Incident Learning reads local `incidents/*.md`; live ingestion waits for a customer who needs it |
| Jira / Linear / ADO Boards | No ticket door — work enters only through a web-app request or Claude Code ([ADR 0226](../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)) |
| GitLab / Bitbucket / Azure Repos | Every integration is GitHub-shaped today |
| Google Drive / SharePoint | Confluence + Notion cover the tester's actual doc stack |
| Inbound GitHub → dashboard sync | Sync is one-directional by design ([ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md), narrowed to one-on-decision comment by [ADR 0064](../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)); reverse sync is a tracked gap |

Full connector detail and dates: [../status/current-implementation.md](../status/current-implementation.md) § Connectors.

# 7. Deployment View

*arc42 section 7.*

## Today — local-first

The primary deployment is **local**: `agent-cli` (Python) plus the Claude Code plugin
(`claude_plugin/`, six skills) run on a developer's machine or in customer CI. No cloud deployment is
required to use the wedge. The dashboard (`agent-cli serve`) binds to `127.0.0.1` only and runs in
`AGENT_MONITORING_AUTH_MODE=local` (the default) — no login, every request resolves the pre-existing
default org. A `hosted` mode with a real OIDC session/PAT boundary exists (`agent_monitoring/auth.py`,
see [02-constraints.md](02-constraints.md)) for a non-local deployment; it is not what "today" runs.

```
Developer's machine / CI runner
├── claude_plugin/            # Claude Code skills — six agents
├── agent_core/                # SDK core, invoked by the skills or by agent-cli directly
├── agent_monitoring/
│   ├── db.py → db_sqlite.py   # default: local SQLite file
│   └── api.py + frontend/     # dashboard — agent-cli serve → http://127.0.0.1:PORT
└── constitution/               # local markdown — product rules, synced docs
```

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
  target over local-first.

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

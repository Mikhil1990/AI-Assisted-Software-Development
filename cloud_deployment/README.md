# Cloud Deployment Platform

This directory contains cloud-specific serverless adapters, infrastructure-as-code (IaC) templates, and webhook handlers for vendor-hosted deployment (Model B).

It is structured to be completely decoupled from **local development** and the **core agent SDK** (which resides in the root directory).

## Structure

```
cloud_deployment/
├── agent_serverless/
│   ├── adapters/
│   │   ├── azure_functions.py  # cloud-agnostic GitHubWebhookHandler (Model B pipeline)
│   │   ├── gcp_functions.py    # GCP Cloud Functions Gen2 HTTP entry-point wrapper
│   │   └── aws_lambda.py       # AWS Lambda (Function URL / API Gateway v2) entry-point wrapper
│   ├── deployer/           # IaC generator (Bicep/Terraform stubs)
│   ├── local_runner.py     # Local simulator calling GitHubWebhookHandler directly
│   ├── gcp_local_runner.py # Local simulator for the GCP request-parsing wrapper
│   └── aws_local_runner.py # Local simulator for the AWS Lambda event-parsing wrapper
└── pyproject.toml          # Cloud package definition
```

**No agent logic is forked per cloud** (per `objective.md`'s delivery-layer rule): the
entire Model B pipeline — signature validation, tenant lookup, running Product
Understanding + Change Impact Analysis, posting the sticky PR comment — lives once, in
`GitHubWebhookHandler.handle_request(body_bytes, signature)` (`adapters/azure_functions.py`,
despite the filename it's cloud-agnostic — takes only raw bytes and a signature string).
Each cloud adapter is a thin wrapper that normalizes that cloud's HTTP event into a
`(body_bytes, signature)` call and its result back into that cloud's expected response
shape. `gcp_functions.py::main()` is that wrapper for GCP, `aws_lambda.py::handler()` for
AWS, and — since 2026-08-22 — `azure_functions.py::main()` itself (a real Azure Functions
v2 HTTP trigger, `@app.route`-decorated) for Azure, living in the same file as the shared
handler since it's the one actually named for Azure.

## Setup & Running

This package requires the core `agent-platform` SDK to be installed.

### 1. Install Core SDK

**Deploying (no checkout):** install from the pinned release ref
([ADR 0052](../docs/decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2) —
this is the same ref the plugin's `agent-cli` prerequisite uses, released as a locked pair:
```bash
pip install "agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1"
```

**Developing this repo:** an editable install from the repo root also works
(`cd .. && uv pip install -e .`).

### 2. Install Cloud Deployment (from this directory, for local development)
```bash
cd cloud_deployment
uv pip install -e .
```

### 3. Run Webhook Simulators
To test the cloud webhook logic offline without deploying anywhere:
```bash
uv run python agent_serverless/local_runner.py       # calls GitHubWebhookHandler directly
uv run python agent_serverless/gcp_local_runner.py    # exercises the GCP request-parsing wrapper
uv run python agent_serverless/aws_local_runner.py    # exercises the AWS Lambda event-parsing wrapper
uv run python agent_serverless/azure_local_runner.py  # exercises the Azure Functions HTTP trigger (needs the `azure` extra)
```

## Azure Functions adapter

`adapters/azure_functions.py::main()` is a real Azure Functions v2 (Python programming
model) HTTP trigger — `func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)` with an
`@app.route(route="github-webhook", methods=["POST"])`-decorated `main(req: func.HttpRequest)`
— sitting in the same file as the shared `GitHubWebhookHandler` it wraps. `azure.functions`
is imported lazily (`try/except ImportError`) so this module stays importable without the
SDK installed for the GCP/AWS adapters and `local_runner.py`, which only need
`GitHubWebhookHandler` itself.

Install the SDK with the `azure` extra — for local development, `uv pip install -e ".[azure]"`
from the repo root; for a real deploy, the pinned Git ref
`agent-platform[azure] @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1`
in the function's `requirements.txt`.

Deploy by wiring this file as the function app's entry point (`func init`, then point
`host.json`/the project layout at it) with a `requirements.txt` listing `azure-functions`
plus the pinned `agent-platform` Git ref above, and set `GITHUB_WEBHOOK_SECRET`,
`FIREWORKS_API_KEY`, `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY` as Function App application
settings.

**Packaging (resolved — unit R2 / [ADR 0052](../docs/decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2):**
Azure's Functions build installs from `requirements.txt`; add the pinned Git ref
`agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1`
(resolved over the org-scoped git credential) instead of vendoring or a manual wheel. This
closes the dependency-resolution gap that was unit **R1**'s stated cause.
The adapter code itself and its local simulator (`azure_local_runner.py`, verified against
a real `func.HttpRequest`/`func.HttpResponse` — signature-reject and tenant-not-configured
paths both checked) are complete and tested.

## GCP Cloud Functions adapter

Reprioritized near-term (2026-08-16) for the wedge's first external tester, who deploys
on Google Cloud + Supabase — not a general multi-cloud push (see
`docs/status/current-implementation.md` § "Deployment target: GCP + Supabase").

Deploy with (2nd gen, HTTP trigger):

```bash
gcloud functions deploy github-webhook \
  --gen2 --runtime=python312 --region=us-central1 --trigger-http \
  --entry-point=main \
  --source=cloud_deployment/agent_serverless/adapters \
  --set-env-vars=GITHUB_WEBHOOK_SECRET=...,FIREWORKS_API_KEY=...,GITHUB_APP_ID=...,GITHUB_APP_PRIVATE_KEY=...
```

**Packaging (resolved — unit R2 / [ADR 0052](../docs/decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2):**
GCP Cloud Functions installs dependencies from a `requirements.txt` in `--source`. List
the pinned Git ref
`agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1`
there (build machine configured with the org-scoped git credential); no wheel-building or
vendoring of `agent_core`/`agent_monitoring`/`agent_serverless` is needed. This is the
concrete close of the dependency-resolution gap that was unit **R1**'s stated cause. The
adapter code and its local simulator are complete and tested.

## AWS Lambda adapter

Mirrors the GCP Cloud Functions adapter's approach and packaging gap — built 2026-08-17,
deferred in `docs/roadmap/implementation-plan.md` until now since (like the GCP adapter before
2026-08-16) no real tester deploys on AWS yet; built to close the adapter-parity gap
rather than a specific deployment request.

Deploy as a Lambda Function URL (simplest — no API Gateway needed for a single webhook
endpoint) or behind an API Gateway HTTP API integration; both deliver the same payload
format 2.0 event shape `aws_lambda.py::handler()` expects:

```bash
aws lambda create-function \
  --function-name github-webhook \
  --runtime python3.12 \
  --handler agent_serverless.adapters.aws_lambda.handler \
  --role <execution-role-arn> \
  --zip-file fileb://function.zip \
  --environment "Variables={GITHUB_WEBHOOK_SECRET=...,FIREWORKS_API_KEY=...,GITHUB_APP_ID=...,GITHUB_APP_PRIVATE_KEY=...}"

aws lambda create-function-url-config \
  --function-name github-webhook \
  --auth-type NONE
```

Uses the raw (base64-decoded when `isBase64Encoded` is set) body bytes for the HMAC
signature check, never a re-serialized JSON parse — same reasoning as the GCP adapter's
`request.get_data()` vs `request.get_json()` choice, verified in `aws_local_runner.py`'s
base64-body test case.

**Packaging (resolved — unit R2 / [ADR 0052](../docs/decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2):**
build the Lambda zip/image with `pip install` against a `requirements.txt` that lists the
pinned Git ref
`agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1`
(build environment configured with the org-scoped git credential) — no separate vendoring
or wheel-publish step. Same resolution as the GCP section; closes unit **R1**'s stated
cause. The adapter code and its local simulator are complete and tested.

## Supabase (Postgres) backend for the Agent Monitoring store

Also reprioritized near-term 2026-08-16 for the same external tester — an opt-in
alternative to `agent_monitoring/db.py`'s SQLite default, so her run history/approval
inbox can live in a real hosted Postgres database instead of a local SQLite file. See
`agent_monitoring/db_postgres.py` and `agent_monitoring/db.py`'s backend router (lives in
the core package, not this `cloud_deployment` package — it's used by `agent-cli serve`
locally too, not just cloud deployments).

```bash
# from the repository root
uv sync --extra supabase   # installs psycopg[binary]

export AGENT_MONITORING_DB_BACKEND=postgres
export SUPABASE_DB_URL="postgresql://postgres:<password>@<project-ref>.supabase.co:5432/postgres"
uv run agent-cli serve
```

SQLite remains the default (`AGENT_MONITORING_DB_BACKEND` unset or `sqlite`) — nothing
changes for local/solo use. `SUPABASE_DB_URL` (or `DATABASE_URL`, either works) is the
connection string from the Supabase project's Database settings ("Connection string",
URI format). Schema (`runs`/`context_snapshots`/`approvals`) is created automatically on
first connection, same additive `CREATE TABLE IF NOT EXISTS` philosophy as the SQLite
schema — no migration framework yet on either backend.

# Cloud Deployment Platform

This directory contains cloud-specific serverless adapters, infrastructure-as-code (IaC) templates, and webhook handlers for vendor-hosted deployment (Model B).

It is structured to be completely decoupled from **local development** and the **core agent SDK** (which resides in the root directory).

## Structure

```
cloud_deployment/
├── agent_serverless/
│   ├── adapters/
│   │   ├── _webhook_queue.py       # single enqueue seam — POST /api/jobs (hosted) or local (ADR 0059/0060)
│   │   ├── azure_functions.py      # cloud-agnostic GitHubWebhookHandler + Azure v2 routes (github + ado)
│   │   ├── ado_boards_webhook.py   # cloud-agnostic AdoBoardsWebhookHandler
│   │   ├── gcp_functions.py        # GCP Cloud Functions Gen2 entry point — path dispatch to both routes
│   │   └── aws_lambda.py           # AWS Lambda entry point — rawPath dispatch to both routes
│   ├── deployer/           # IaC generator (Bicep/Terraform stubs)
│   ├── local_runner.py     # Local simulator calling GitHubWebhookHandler directly
│   ├── gcp_local_runner.py # Local simulator for the GCP request-parsing wrapper
│   └── aws_local_runner.py # Local simulator for the AWS Lambda event-parsing wrapper
└── pyproject.toml          # Cloud package definition
```

**No agent logic is forked per cloud** (per `objective.md`'s delivery-layer rule). The
handler's synchronous job is exactly authenticate → parse → filter → resolve tenant from
payload fields → **one** `enqueue_webhook_job(...)` call
([ADR 0059](../docs/decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md));
the analysis pipeline (diff fetch, Product Understanding → Change Impact, sticky comment)
runs later in the dispatched worker
([ADR 0026](../docs/decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)).
That handler logic lives once — `GitHubWebhookHandler` in `adapters/azure_functions.py` and
`AdoBoardsWebhookHandler` in `adapters/ado_boards_webhook.py`, both cloud-agnostic (raw bytes
+ an auth string, no cloud types). Each cloud entry point is a thin wrapper normalizing that
cloud's HTTP event into a `(body_bytes, auth_string)` call and the result back into a
response, exposing **both** `POST /github-webhook` and `POST /ado-webhook`
([ADR 0058](../docs/decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md)):
`azure_functions.py` as two `@app.route`s on one `FunctionApp`, `gcp_functions.py::main()`
and `aws_lambda.py::handler()` by path dispatch inside the single entry point.

## Packaging manifest (`webhook-bundle.json`)

`cloud_deployment/webhook-bundle.json` is the **cloud-agnostic** input to the bundler. Its only
consumer is `agent-cli package-webhook --cloud azure|gcp|aws --out <dir>` (unit R1, spec
[phase-b/19](../docs/constitution/specs/phase-b/19-webhook-receiver-packaging/spec-plan.md)
`tasks/02` — **built 2026-08-30**; `tasks/03` is the live deploy). Deploy shape is fixed by
[ADR 0058](../docs/decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md):
**one function per cloud, multiple routes on it.**

| Key | Shape | Meaning |
|---|---|---|
| `agent_platform_ref` | string | The pinned Git-ref requirement line every cloud build's `requirements.txt` gets ([ADR 0052](../docs/decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2, resolved over the org-scoped credential — [ADR 0054](../docs/decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md)). `<TAG>` is a literal placeholder until the `tasks/02` locked-pair release fills it. |
| `python_runtime` | string | Runtime version pinned into each provider's build config. |
| `routes[]` | list of `{path, handler, auth}` | The HTTP routes the one function exposes. **Additive** — a later Track C (units R6–R9) read-only cloud-query route is one more entry here plus its shim, on the same bundle; no schema change. There is deliberately **no** `type`/`kind` key naming a bundle "kind". |
| `env[]` | list of `{name, group, required}` | The env-var **schema** (names only, never values). Groups: `inbound-verification` (`GITHUB_WEBHOOK_SECRET`, the ADO Basic header, `ADO_TRIGGER_STATE`), `tenant-resolution` (`TENANT_REGISTRY_PATH`, in-memory), `hosted-enqueue` (`AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` — the catcher POSTs one queued job to the hosted API, [ADR 0060](../docs/decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)). **Never** the GitHub App private key, `ADO_PAT`, a database credential, an LLM-provider credential, or any Azure/GCP/AWS credential — those are the worker's ([ADR 0057](../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) item 3, [ADR 0059](../docs/decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)). |
| `clouds{azure,gcp,aws}` | `{entrypoint, provider_sdk, package_extra, artifact}` | Per-cloud: the module:callable the provider invokes, the provider SDK to add to `requirements.txt`, the `agent-platform` extra (`[azure]` for Azure), and the artifact shape the bundler emits (`function-app-dir` / `source-dir` / `zip`). |

The per-trigger runtime contract (auth, filter predicate, tenant resolution, enqueued job argv) is
[`map/05` §6.1](../docs/constitution/product/map/05-surface-map.md#61-adapter--trigger-contract).

## Building a deploy bundle

```bash
agent-cli package-webhook --cloud azure --out ./out/azure    # or gcp / aws
agent-cli package-webhook --cloud aws   --out ./out/aws --ref v0.6.1
```

Deterministic, no LLM, no network. It reads `webhook-bundle.json` and writes provider-native
config into `--out`:

| Cloud | Emits | Then deploy with |
|---|---|---|
| `azure` | `host.json`, `function_app.py` (re-exports the `FunctionApp` carrying `/github-webhook` + `/ado-webhook`), `requirements.txt` (`azure-functions` + `agent-platform[azure] @ git+…@<tag>`), `.funcignore`, `.env.example`, `DEPLOY.md` | `func azure functionapp publish <APP_NAME> --python` |
| `gcp` | `main.py` (re-exports the one entry point; route dispatch is inside it), `requirements.txt` (`functions-framework` + pinned ref), `.env.example`, `DEPLOY.md` | `gcloud functions deploy … --gen2 --entry-point=main --source=.` |
| `aws` | `build.sh` (pip-installs the pinned ref into `bundle/` and zips), `bundle/`, `requirements.txt`, `.env.example`, `DEPLOY.md` | `./build.sh` then `aws lambda create-function … --handler agent_serverless.adapters.aws_lambda.handler` |

`--ref` overrides the manifest's `<TAG>` placeholder with a release tag; `--manifest` points at a
non-default manifest path. An unknown `--cloud` or a malformed manifest exits non-zero with a
one-line error. Each bundle's `.env.example` lists the manifest `env[]` names only — never a cloud
credential (ADR 0060).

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
uv run python agent_serverless/local_runner.py         # calls GitHubWebhookHandler directly (add `ado` for AdoBoardsWebhookHandler)
uv run python agent_serverless/gcp_local_runner.py      # GCP wrapper, GitHub route (add `ado` for the ADO route)
uv run python agent_serverless/aws_local_runner.py      # AWS Lambda wrapper, GitHub route (add `ado` for the ADO route)
uv run python agent_serverless/azure_local_runner.py    # Azure Functions trigger, needs the `azure` extra (add `ado` for the ADO route)
```

## Azure Functions adapter

`adapters/azure_functions.py::main()` is a real Azure Functions v2 (Python programming
model) HTTP trigger — `func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)` with an
`@app.route(route="github-webhook", methods=["POST"])`-decorated `main(req: func.HttpRequest)`
— sitting in the same file as the shared `GitHubWebhookHandler` it wraps. `azure.functions`
is imported lazily (`try/except ImportError`) so this module stays importable without the
SDK installed for the GCP/AWS adapters and `local_runner.py`, which only need
`GitHubWebhookHandler` itself.

For local development, `uv pip install -e ".[azure]"` from the repo root. For a real deploy,
**use `agent-cli package-webhook --cloud azure --out ./out/azure`** (see *Building a deploy
bundle* above) — it emits `host.json`, a `function_app.py` that re-exports the `FunctionApp`
carrying both `/github-webhook` and `/ado-webhook`, and a `requirements.txt` pinning
`azure-functions` + `agent-platform[azure] @ git+…@<tag>`. Then `func azure functionapp publish
<APP_NAME> --python`. Set the values from the emitted `.env.example` (`GITHUB_WEBHOOK_SECRET`,
`ADO_WEBHOOK_AUTH_HEADER`, `TENANT_REGISTRY_PATH`, `AGENT_PLATFORM_API_URL`, `AGENT_PLATFORM_PAT`)
as Function App application settings — **no cloud credential** (ADR 0060).

The `azure_local_runner.py` simulator exercises both routes offline (`… ` for GitHub, `… ado`
for the ADO route) against a real `func.HttpRequest`/`func.HttpResponse`.

## GCP Cloud Functions adapter

Reprioritized near-term (2026-08-16) for the wedge's first external tester, who deploys
on Google Cloud + Supabase — not a general multi-cloud push (see
`docs/status/current-implementation.md` § "Deployment target: GCP + Supabase").

**Build the bundle with `agent-cli package-webhook --cloud gcp --out ./out/gcp`** (see
*Building a deploy bundle*). It emits `main.py` (re-exporting the single entry point — route
dispatch to `/github-webhook` / `/ado-webhook` happens inside it) and a `requirements.txt` with
`functions-framework` + the pinned `agent-platform` git ref. Then:

```bash
gcloud functions deploy webhook-catcher \
  --gen2 --runtime=python312 --region=us-central1 --trigger-http \
  --entry-point=main --source=./out/gcp \
  --set-env-vars-from-file=./out/gcp/.env.example   # after filling in the values
```

The build machine needs the org-scoped git credential to resolve the pinned ref
([ADR 0054](../docs/decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md));
no wheel-building or vendoring. `gcp_local_runner.py` (`… ` / `… ado`) exercises both routes.

## AWS Lambda adapter

Mirrors the GCP Cloud Functions adapter's approach and packaging gap — built 2026-08-17,
deferred in `docs/roadmap/implementation-plan.md` until now since (like the GCP adapter before
2026-08-16) no real tester deploys on AWS yet; built to close the adapter-parity gap
rather than a specific deployment request.

**Build the bundle with `agent-cli package-webhook --cloud aws --out ./out/aws`** (see *Building
a deploy bundle*). It emits `build.sh` — run it to `pip install` the pinned ref into `bundle/`
and produce `function.zip` — plus `requirements.txt`, `.env.example`, `DEPLOY.md`. Then deploy
as a Lambda Function URL (simplest — no API Gateway for a single endpoint) or behind an API
Gateway HTTP API integration; both deliver payload format 2.0, which `handler` dispatches on
`rawPath` (`/ado-webhook` → ADO handler, else GitHub):

```bash
./out/aws/build.sh
aws lambda create-function --function-name webhook-catcher \
  --runtime python3.12 --handler agent_serverless.adapters.aws_lambda.handler \
  --role <execution-role-arn> --zip-file fileb://out/aws/function.zip \
  --environment "Variables={GITHUB_WEBHOOK_SECRET=...,ADO_WEBHOOK_AUTH_HEADER=...,TENANT_REGISTRY_PATH=...,AGENT_PLATFORM_API_URL=...,AGENT_PLATFORM_PAT=...}"
aws lambda create-function-url-config --function-name webhook-catcher --auth-type NONE
```

`handler` uses the raw (base64-decoded when `isBase64Encoded` is set) body bytes for the HMAC
check, never a re-serialized JSON parse — verified in `aws_local_runner.py`'s base64-body test
case; `aws_local_runner.py ado` exercises the ADO route.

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

## Track C — read-only cloud query credentials (units R6–R10)

The Infrastructure / DevOps / SRE agents ([ADR 0061](../docs/decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md))
read a customer's live cloud and CI systems and **propose** changes; they never issue a
mutating cloud, pipeline, or deploy call ([ADR 0057](../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).
The read credential the customer grants must therefore be pre-scoped to a **read-only
role** — the platform documents the requirement, it does not enforce it, and the adapter
raises a named error rather than falling back to a broader credential (spec phase-b/21 VD3).

**Prefer a federated cloud grant to anything in this table** (unit R12,
[ADR 0078](../docs/decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)).
`resolve_cloud_credential` is tried first by every adapter here; the paste-a-key path below runs
only when the org holds no grant for that cloud and scope, which is the `execution_mode=local` and
self-hosted case (ADR 0078 §6 keeps it deliberately).

The role column is the **closed least-privilege list**, not a convenience.
`ReadOnlyAccess`, `ViewOnlyAccess` and `roles/viewer` are **rejected** (ADR 0078 §5): they grant
data-plane reads across every service in the account, which is far more than any adapter here
calls. Grant only the scopes you actually want read.

| Cloud | Required read-only role, by scope | Credential env vars (or the tenant secret store) | SDK extra |
|---|---|---|---|
| Azure | infra: **Reader** on the resource group · observability: **Log Analytics Reader** on the workspace | `AGENT_AZURE_TENANT_ID`, `AGENT_AZURE_CLIENT_ID`, `AGENT_AZURE_CLIENT_SECRET` (or a Key Vault named by `tenant_env.azure.key_vault_uri`) | `uv sync --extra azure-mgmt` |
| AWS | infra: `tag:GetResources` · observability: `logs:FilterLogEvents`, `logs:DescribeLogGroups` · pipeline: `codepipeline:ListPipelines`, `codepipeline:ListPipelineExecutions` | `AGENT_AWS_REGION`, `AGENT_AWS_ACCESS_KEY_ID`, `AGENT_AWS_SECRET_ACCESS_KEY`, `AGENT_AWS_SESSION_TOKEN` (optional) (or a Secrets Manager secret named by `tenant_env.aws.secrets_manager_arn`) | `uv sync --extra aws-mgmt` |
| GCP | infra: **`roles/cloudasset.viewer`** · observability: **`roles/errorreporting.viewer`** + **`roles/logging.viewer`** · **no pipeline scope** (ADR 0078 §5) | ambient Application Default Credentials; project id from `AGENT_GCP_PROJECT_ID` or `tenant_env.gcp.secret_manager_project` | `uv sync --extra gcp-mgmt` / `--extra gcp-observability` |

CI-system read scope (units R8–R9): GitHub App **Actions: read** — the existing App token
(`GITHUB_APP_ID` / `GITHUB_APP_PRIVATE_KEY` / `GITHUB_APP_INSTALLATION_ID`), or `GITHUB_TOKEN`
with `actions:read`; no new credential. Azure DevOps PAT **Build: read** (`ADO_PAT`,
`ADO_ORG_URL`, `ADO_PROJECT`) — the ticketing PAT may carry only Work Items scope, so a
separate Build:read PAT is often needed; the adapter raises a named error rather than
broadening a token. AWS CI read is covered by `ReadOnlyAccess`; AWS "pipeline" defaults to
**CodePipeline** (CodeBuild is an additive adapter if a customer needs it).

```bash
# read-only inventory + narration for one cloud (no write, ever)
uv run agent-cli infra-audit --cloud aws --question "what compute is running in prod"
# read-only CI pipeline state + narration (no trigger, ever)
uv run agent-cli pipeline-audit --system github --question "which deploy pipelines failed this week"
```

### How a cloud change is applied (unit R7)

The platform **never issues the mutating call** ([ADR 0057](../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md),
[ADR 0061](../docs/decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §2).
A config change runs through a propose → apply-by-human → verify loop:

1. **Propose.** `agent-cli infra-propose --cloud <c> --change "<intent>" [--repo-path .] [--open-pr]`
   reads the live inventory (read-only), asks the Infrastructure agent for a `ChangeProposal`
   — a summary, a rollback, the **literal `az`/`gcloud`/`aws` commands as an argv list**, and
   at least one read-only `expected_check` — and posts it to the hosted API. If the target
   resource is IaC-declared, `--open-pr` opens a **draft** PR with the template edit (the one
   sanctioned write path, human-merged).
2. **Gate.** The hosted app opens one `cloud_change` approval assigned to the org's **SRE/Ops
   slot** (`POST /api/orgs/{id}/personas` assigns it; the earliest org admin is the substitute
   — [ADR 0063](../docs/decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)).
   Approving records that the plan is **sanctioned to run**. It applies nothing — there is no
   on-approve hook.
3. **Apply.** A human runs the `commands[]` in the coding tool's own terminal.
4. **Verify.** `agent-cli infra-verify --proposal <id>` runs the proposal's read-only
   `expected_check` entries and posts the `pass` / `fail` / `unverified` result onto the gate.
   A check with no comparable observation is `unverified` — success is never inferred from the
   absence of an error.

Nothing under `agent_core/cloud_ops/` or `InfrastructureAgent.propose_change` shells out to a
cloud CLI or calls a mutating SDK method — `tests/agent_core/test_cloud_query_readonly.py`
greps the package to enforce it.

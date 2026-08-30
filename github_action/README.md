# GitHub Action Adapters (Model A)

Deployment adapters for **customer-hosted GitHub Actions**. All runners invoke the same trigger-agnostic `agent_core` Python SDK — the same package used by Azure Functions, AWS Lambda, and GCP Cloud Functions via `cloud_deployment/agent_serverless/`.

## Phase 0 entry points

```bash
# 1. Onboard a repo (once)
uv run agent-cli onboard-repo --repo-url https://github.com/<org>/<repo>

# 2. Offline PR review from PR link (Phase 0 primary SKU)
uv run agent-cli review --pr-url https://github.com/you/eshop-fork/pull/42 --repo-path ~/eshop-fork

# 3. CI / local checkout mode
uv run agent-cli impact --repo-path . --base main
```

Lightweight. Runs directly on the `ubuntu-latest` runner — no container pull or boot overhead.

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0

- uses: your-org/AI-Assisted-Software-Development/github_action@v1
  with:
    fireworks_api_key: ${{ secrets.FIREWORKS_API_KEY }}
    base_branch: ${{ github.base_ref }}

- uses: marocchino/sticky-pull-request-comment@v2
  with:
    header: change-impact
    path: impact-report.md
```

**Why default:** Uses the runner's native Python and git. Typical setup is ~2–10 seconds vs 15–20+ seconds for Docker actions.

## Optional fallback: Docker action

Use when you need an isolated environment or cannot rely on the runner's Python toolchain.

```yaml
- uses: your-org/AI-Assisted-Software-Development/github_action/docker@v1
  with:
    fireworks_api_key: ${{ secrets.FIREWORKS_API_KEY }}
    platform_ref: v1
```

The Docker image is minimal (`python:3.12-slim` + git). `agent_core` is installed at container start from the pinned git ref.

## Cloud portability (Azure / AWS / GCP)

| Runtime | Adapter | Package invoked |
|---------|---------|-----------------|
| GitHub Actions (Model A) | `github_action/` (composite) or `github_action/docker/` | `agent-cli` |
| Azure Functions (Model B) | `cloud_deployment/agent_serverless/adapters/azure_functions.py` | `agent_core` |
| AWS Lambda | `cloud_deployment/agent_serverless/adapters/aws_lambda.py` (future) | `agent_core` |
| GCP Cloud Functions | future adapter | `agent_core` |
| Local dev | `uv run agent-cli` | `agent_core` |

Agent logic lives once in `agent_core/`. Triggers only differ by adapter.

## Target repository artifacts

Customer repos should contain **configuration only**:

- `codebase-map.json`
- `constitution/product/product-rules.md`
- `.github/workflows/change-impact.yml` (thin workflow referencing this action)

No `run_check.py`, `pu_context.py`, or `requirements-run-check.txt` in customer repos.

# Spec Plan: CI Trigger & Agent Deployment Topology

**Status:** `built` · Model A + Model B; live end-to-end run still open

**Phase:** 0 (guinea pig) → Phase 1 (production SKUs)  
**itemList:** #13 (GitHub Actions secrets), #14 (webhook signature), #15 (runner model)  
**Depends on:** Spec 05 (`run_check.py`)  
**Blocks:** End-to-end Case 1 demo on PR; Phase 1 hosted SKU

---

## Implementation Status (reviewed 2026-08-23)

**✅ Both models delivered.** This spec's most consequential decision was D-19 — keeping Model A
and Model B as co-equal rather than choosing one. Model B grew from one Azure sketch into three
cloud adapters over a single shared handler, and no agent logic forked per cloud.

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Model A: composite GitHub Action (D-16, D-22) | ✅ Built | `github_action/action.yml` + Docker fallback |
| 2 | Model A: LLM key as a repository secret (D-17) | ✅ Built | Provider is no longer Fireworks-specific |
| 3 | Sticky PR comment (D-18) | ✅ Built | Same `<!-- change-impact -->` marker in both models — the contract that keeps them interchangeable |
| 4 | Model B: webhook signature validation (D-20) | ✅ Built | HMAC SHA-256 |
| 5 | Model B: Azure Function webhook (D-21) | ✅ Built | Real v2 entry point added 2026-08-22 |
| 6 | Model B: GCP and AWS | ✅ Built | 2026-08-16 / 2026-08-17 — beyond this spec's scope, same shared handler |
| 7 | Both models coexist (D-19) | ✅ Built | Vindicated — see [phase-1/07-serverless-webhook-adapters](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) |
| 8 | GitHub App token exchange | ✅ Built | `agent_core/integrations/github_app.py` |
| 9 | Live end-to-end run on a real repo | ❌ Not done | Neither model has run live; deploy packaging is the Model B blocker |
| 10 | Model B pauses for a dashboard HITL gate | ❌ Not built | Decided 2026-08-22, [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md); blocked on dashboard auth |

---

## Problem

Automate change-impact analysis on every Pull Request: detect diff → run PU + CIA agents → deliver Markdown report to the PR thread.

Customers will adopt the workflow under **two different trust and access models**. Both must be first-class in this spec — not an afterthought bolted on in Phase 1.

1. **Customer-hosted** — workflow runs in *their* environment (GitHub Actions, Azure Functions in their subscription, etc.); they control secrets and compute.
2. **Vendor-hosted** — workflow runs in *our* company environment; we act on their repo via granted read/write API access (GitHub App, OAuth, PAT).

Phase 0 guinea pig validates **Model A** only. Model B is specified here so Phase 1 implementation does not fork the architecture.

---

## Deployment Topology — Two Supported Models

### Model A: Customer-hosted (tenant environment)

**Who runs the agent:** Customer  
**Where compute lives:** Customer's GitHub Actions runners, Azure Function App (customer subscription), or equivalent  
**Repo access:** Native — workflow checks out the repo inside the same environment  
**Secrets:** Customer-owned (`FIREWORKS_API_KEY` or their LLM key in GitHub Secrets / Azure Key Vault)  
**Agent IP / prompts:** May ship as open workflow + script in repo, or pull closed prompts from a private package — customer chooses visibility  

```mermaid
flowchart LR
  PR[PR opened] --> GHA[Customer GitHub Actions]
  GHA --> Checkout[Checkout repo]
  Checkout --> Run[agent-cli via composite action]
  Run --> LLM[Customer or shared LLM key]
  Run --> Comment[Post sticky PR comment]
  Comment --> PR
```

**Typical customer:** Skeptical eng lead (Case 1) — *"Don't send our code to your cloud; run in our Actions."*

**Phase 0 default:** eShop fork with `.github/workflows/change-impact.yml` (this spec's reference implementation).

---

### Model B: Vendor-hosted (company environment)

**Who runs the agent:** Our platform  
**Where compute lives:** Our Azure Functions (or AWS/GCP equivalent), Agent Monitoring Platform  
**Repo access:** Customer grants read/write via **GitHub App installation** or scoped OAuth/PAT — we never clone into their CI  
**Secrets:** Our LLM keys, webhook secrets, and platform credentials stay in **our** Key Vault / App Settings  
**Agent IP / prompts:** Closed-source — only our environment executes CIA/PU logic  

```mermaid
flowchart LR
  PR[PR opened] --> WH[GitHub webhook]
  WH --> AF[Our Azure Function / webhook receiver]
  AF --> API[GitHub API: fetch diff + files]
  API --> Agents[PU + CIA agents in our env]
  Agents --> LLM[Our Fireworks / LLM key]
  Agents --> Post[GitHub API: post PR comment]
  Post --> PR
```

**Typical customer:** Wants zero CI YAML maintenance, or cannot add Actions to org policy — accepts repo access grant to our GitHub App.

**Phase 1 target:** Spec 09 (Azure Functions / serverless framework) implements Model B webhook path.

---

### Comparison

| Dimension | Model A — Customer-hosted | Model B — Vendor-hosted |
|-----------|---------------------------|-------------------------|
| Compute | Customer GitHub Actions / Azure | Our Azure Functions / platform |
| LLM API key | Customer secret (or BYOK) | Our secret |
| Workflow file | `.github/workflows/` in customer repo | Optional thin trigger OR webhook only |
| Code leaves customer boundary | Diff + context sent to LLM from their runner | Diff fetched via API into our env |
| Agent prompts / IP | Can be in repo or private package | Stays in our environment |
| PR comment auth | `GITHUB_TOKEN` in Actions | GitHub App installation token |
| Setup burden | Customer installs workflow + secret | Customer installs GitHub App + approves permissions |
| itemList #15 alignment | Option A or B (Actions runs logic) | Option A Phase 1 (Function as webhook) or C (coexist) |

**Both models may coexist** (itemList #15 Option C): some repos use customer Actions; others use our webhook endpoint.

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D-16 | Phase 0 guinea pig implements **Model A** (GitHub Actions runs `agent-cli` via composite action) | Spec | 2026-06-13 |
| D-22 | Model A default runner: **composite action** (`github_action/`); Docker optional (`github_action/docker/`) | Spec | 2026-06-14 |
| D-17 | Model A LLM key: GitHub Repository Secret `FIREWORKS_API_KEY` (itemList #13 Option A) | Spec | 2026-06-13 |
| D-18 | Model A PR comment: `marocchino/sticky-pull-request-comment@v2` | roadmap/phase-0-bootstrapping-flows.md | 2026-06-13 |
| D-19 | **Both Model A and Model B remain in product spec** — not mutually exclusive | User | 2026-06-13 |
| D-20 | Model B webhook: validate `X-Hub-Signature-256` (itemList #14 Option A) | Spec | 2026-06-13 |
| D-21 | Model B Phase 1 trigger: Azure Function HTTP webhook (defer to Spec 09) | Spec | 2026-06-13 |

---

## Functional Behavior

### Model A — Reference workflow (Phase 0)

Path in **guinea pig fork**: `.github/workflows/change-impact.yml`

```yaml
name: Change Impact Analysis

on:
  pull_request:
    types: [opened, synchronize, reopened]

permissions:
  contents: read
  pull-requests: write

jobs:
  impact:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      # Default: lightweight composite action (no Docker overhead)
      - uses: your-org/AI-Assisted-Software-Development/github_action@v1
        with:
          fireworks_api_key: ${{ secrets.FIREWORKS_API_KEY }}
          base_branch: ${{ github.base_ref }}
          output_path: impact-report.md

      - name: Post PR comment
        uses: marocchino/sticky-pull-request-comment@v2
        with:
          header: change-impact
          path: impact-report.md
```

**Optional Docker fallback** (isolated environment, higher startup cost):

```yaml
      - uses: your-org/AI-Assisted-Software-Development/github_action/docker@v1
        with:
          fireworks_api_key: ${{ secrets.FIREWORKS_API_KEY }}
          base_branch: ${{ github.base_ref }}
          platform_ref: v1
          output_path: impact-report.md
```

**Model A requirements:**

- `codebase-map.json` and `constitution/product/` committed on base branch
- Customer adds `FIREWORKS_API_KEY` (or BYOK) in fork Settings → Secrets → Actions
- Triggers: `pull_request` opened / synchronize / reopened only

**Model A variant — Actions as trigger only (itemList #15 Option B):**

Customer workflow stays minimal; heavy LLM work calls our HTTP endpoint:

```yaml
      - name: Run change impact via vendor API
        env:
          VENDOR_IMPACT_URL: ${{ secrets.VENDOR_IMPACT_URL }}
          VENDOR_API_KEY: ${{ secrets.VENDOR_API_KEY }}
        run: |
          curl -sf -X POST "$VENDOR_IMPACT_URL" \
            -H "Authorization: Bearer $VENDOR_API_KEY" \
            -H "Content-Type: application/json" \
            -d "{\"repo\":\"${{ github.repository }}\",\"pr\":${{ github.event.pull_request.number }}}" \
            > impact-report.md
```

This hybrid keeps secrets in our env while customer retains an Actions entry point. Document as **Model A′** (customer trigger, vendor compute).

---

### Model B — Vendor-hosted webhook (Phase 1 — specify now, implement in Spec 09)

**Ingress:** GitHub `pull_request` webhook → our Azure Function `POST /api/change-impact`

**Handler steps:**

1. Validate `X-Hub-Signature-256` with shared webhook secret (D-20)
2. Parse event; ignore non-`opened` / `synchronize` / `reopened` if configured
3. Exchange GitHub App credentials for installation token (repo read + PR write)
4. Fetch PR diff via GitHub API (`/repos/{owner}/{repo}/pulls/{n}/files`)
5. Load tenant-scoped `codebase-map.json` + product constitution (blob or cached from last sync)
6. Run PU + CIA agents (same logic as `run_check.py`, shared library)
7. Upsert sticky PR comment via GitHub API (same `change-impact` header convention)

**Model B requirements:**

- GitHub App with permissions: `contents: read`, `pull_requests: write`, `metadata: read`
- Webhook secret in our Key Vault; LLM keys never in customer repo
- Tenant registry: `{ installation_id, repo, map_artifact_uri, constitution_uri }`
- Human Platform audit trail (Agent History Engine) for every report posted

**Model B does not require** `.github/workflows/change-impact.yml` in customer repo if webhook is registered at org/repo level via App installation.

---

## Access & Trust Boundaries

| Asset | Model A | Model B |
|-------|---------|---------|
| Source code at rest | Stays in customer repo | Fetched transiently for diff/context |
| LLM prompts | Customer may inspect if shipped in repo | Opaque in our environment |
| LLM API spend | Customer account or BYOK | Our account (bill tenant) |
| PR write | Customer `GITHUB_TOKEN` | Our GitHub App token |
| Compliance narrative | "Runs in your CI" | "GitHub App with scoped permissions; compute in vendor cloud" |

Align with README **tenant operations** vs **platform operations** boundary: Model A is tenant-operated delivery; Model B is platform-operated with tenant approval of App install.

---

## Infra/Operational Requirements

### Model A (Phase 0)

- GitHub fork with Actions enabled
- Repository secret on fork
- `fetch-depth: 0` for accurate merge-base diff

### Model B (Phase 1)

- Azure Function App (or Spec 09 serverless target)
- GitHub App registration + customer installation flow
- Azure Key Vault: `FIREWORKS_API_KEY`, `GITHUB_APP_PRIVATE_KEY`, webhook secret
- Optional: customer repo sync job for `codebase-map.json` (webhook on push to main)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Customer refuses vendor-hosted (Model B) | Offer Model A workflow template |
| Customer refuses Actions YAML (Model A) | Offer Model B GitHub App-only |
| Duplicate reports if both models enabled on same repo | Tenant config flag: `deployment_model: A \| B \| A-prime`; reject dual post |
| Model B token over-permissioned | GitHub App minimum scopes; per-repo installation |
| Fireworks rate limits | Retry once on 429 (Spec 05); queue in Model B |

---

## Implementation Plan

### Phase 0 (Model A)

1. [`tasks/01-add-workflow-model-a.md`](tasks/01-add-workflow-model-a.md)
2. [`tasks/02-configure-secrets-model-a.md`](tasks/02-configure-secrets-model-a.md)
3. [`tasks/03-e2e-pr-test-model-a.md`](tasks/03-e2e-pr-test-model-a.md)

### Phase 1 prep (Model B — tasks tracked here, executed in Spec 09)

4. [`tasks/04-document-model-b-contract.md`](tasks/04-document-model-b-contract.md)

---

## Constitutional Alignment

| Constitution | Alignment |
|--------------|-----------|
| **Simplicity** | Phase 0 implements one path (Model A); Model B specified, not built yet |
| **Human Platform** | Both models deliver to PR/inbox; human merges — no auto-merge |
| **Platform vs tenant ops** | Model A = tenant CI; Model B = platform compute, tenant App approval |

---

## Success Criteria

### Model A (Phase 0)

- [ ] Workflow runs green on `test/breaking-change` PR
- [ ] Sticky comment appears with header `change-impact`
- [ ] Comment updates on new push (same header, replaced body)
- [ ] No API key in logs (GitHub masks secrets)

### Model B (Phase 1 — acceptance criteria for Spec 09)

- [ ] Webhook signature validation rejects unsigned payloads
- [ ] Report posted to PR without any workflow file in customer repo
- [ ] LLM key absent from customer GitHub Secrets
- [ ] Agent History entry created per run

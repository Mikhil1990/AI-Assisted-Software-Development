# Phase 0 — Implementation Status

Last reviewed: 2026-06-15

---

> **⚠️ Stale below this line.** Everything after this banner is the 2026-06-15 snapshot, kept as
> the historical record. Several claims in it are no longer true — graphify, Fireworks-only
> config, and the "not started" cloud adapters in particular. See
> **[2026-08-23 correction](#2026-08-23-correction)** at the end of this file, and
> [`../README.md`](../README.md) for per-capability status across every phase.

---

## Summary

Phase 0 is a **fully functional local workflow** with a **Model B cloud scaffold that is code-complete but not yet deployed live**.

Use the **Runnability** section below: **Path 1** if you have a fork + PR; **Path 2** if you need one-time setup first.

```
✅ Fully runnable locally
   → agent-cli review --pr-url    (with gh CLI + local clone)
   → agent-cli deploy --repo-url  (with gh CLI + graphify)
   → agent-cli impact             (in CI with checked-out repo)

⚠️  Correctly wired, requires a real GitHub repo / cloud deploy to validate end-to-end
   → Composite GitHub Action (Model A)
   → Model B webhook handler (all 7 steps implemented; needs Azure Function App + GitHub App)

❌  Not started or Phase 1 scope
   → AWS Lambda / GCP adapters
   → Agent Monitoring orchestrator / evaluation
   → Multi-tenant production registry (Spec 10)
```

---

## Component-by-Component Status

### ✅ Fully functional

| Component | Evidence | Hard requirements to run |
|-----------|----------|--------------------------|
| `agent-cli review --pr-url` | Fetches diff via `gh pr diff`, runs PU → CIA → PR Review Agent, writes report | `gh auth login`, local clone with `codebase-map.json` + `product-rules.md`, `FIREWORKS_API_KEY` |
| `agent-cli deploy --repo-url` | Calls `bootstrap_repo.py`: fork, clone, graphify map, product constitution, composite CI workflow, victim branch | `gh auth login`, `uv` installed, graphify in `tools/graphify/`, `FIREWORKS_API_KEY` |
| `agent-cli impact` | Local checkout diff → PU → CIA pipeline. Dry-run verified | Repo checked out, `FIREWORKS_API_KEY` |
| PR URL parser + `gh` diff fetch | `parse_pr_url`, `fetch_pr_diff` in `agent_core/integrations/github_pr.py` | `gh` CLI |
| LLM client with retry / backoff | Fireworks, OpenAI, Anthropic adapters with exponential backoff on 429 / 5xx | API key for chosen provider |
| Webhook signature validation | HMAC SHA-256 in `azure_functions.py`; tested with `local_runner.py` | — |
| Product Understanding Agent | Loads `codebase-map.json`, traces 1-hop and 2-hop dependencies, filters endpoints, entities, edges, extracts relevant rules | `codebase-map.json` + `product-rules.md` in repo root |
| Change Impact Analysis Agent | Loads versioned prompts, formats diff + PU context, calls LLM, writes report to context bus | LLM API key |
| PR Review Agent (thin) | Orchestrates PU + CIA, formats merge recommendation (approve / request changes / escalate) | LLM API key |
| Deployment Agent | Wraps `bootstrap_repo.py` subprocess call, passes repo URL and flags | `bootstrap_repo.py` + all its dependencies |
| Centralized Python package (`agent-platform`) | `pyproject.toml`, `uv pip install -e .` verified, `agent-cli` entry point registered | `uv` or `pip` |
| Composite GitHub Action (Model A) | `action.yml` YAML valid, routes to `review` or `impact` subcommand | Real GitHub repo + Actions enabled + `FIREWORKS_API_KEY` secret |
| Docker fallback Action | `github_action/docker/` Dockerfile + entrypoint correct | Docker + real GitHub repo |
| **Cloud environment config schema** | `TenantEnvironment` + `TenantConfig` in `agent_core/models/tenant.py` — Azure/AWS/GCP fields | — |
| **GitHub App token exchange** | `agent_core/integrations/github_app.py` — JWT → installation access token | `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, `PyJWT[crypto]` |
| **GitHub API (Model B)** | `agent_core/integrations/github_api.py` — PR diff fetch + sticky comment upsert via REST | Installation access token |
| **Shared impact pipeline** | `agent_core/pipeline.py` — artifact fetch, PU → CIA, used by Model B handler | LLM API key + tenant artifact URIs |
| **Tenant registry (JSON)** | `agent_core/tenant_registry.py` — lookup by repo or installation ID; example at `config/tenants.example.json` | `TENANT_REGISTRY_PATH` or `config/tenants.json` |
| **Agent History Engine** | `agent_monitoring/history.py` — append-only JSONL audit trail per run | `AGENT_HISTORY_PATH` (default: `data/agent_history.jsonl`) |
| **Model B webhook handler (7 steps)** | `cloud_deployment/agent_serverless/adapters/azure_functions.py` — signature → tenant lookup → token exchange → diff fetch → PU+CIA → PR comment → history | GitHub App, tenant config, artifact URIs, `FIREWORKS_API_KEY` |

---

### ⚠️ Correctly wired — untested in live environment

| Component | What exists | What is needed to make it live |
|-----------|-------------|-------------------------------|
| Composite GitHub Action end-to-end (Model A) | YAML is correct; CI step calls `agent-cli` with right args | Push to a real GitHub fork, Actions enabled, secret configured, PR opened (Spec 06 Task 03) |
| `deploy` bootstrap pipeline full run | Each sub-step implemented in `bootstrap_repo.py` | Live `gh auth login`, graphify installed in `tools/graphify/`, a real target repo URL |
| Graphify → `codebase-map.json` conversion | `scripts/graphify_to_codebase_map.py` exists | Needs graphify to have run first and produced `graph.json` |
| **Azure Functions (Model B) deployment** | Full `GitHubWebhookHandler` implemented; `local_runner.py` validates signature + tenant routing | Deploy Function App, register GitHub App, configure `config/tenants.json`, point webhook at endpoint |
| **Model B PR comment posting** | `upsert_sticky_pr_comment` uses same `<!-- change-impact -->` header as Model A | Live GitHub App with `pull_requests: write` on a real PR |
| **Tenant registry** | JSON file store with env override | Production persistence / install-time config (Spec 10) |

---

### ❌ Not started — Phase 1 or later

| Component | What exists | What is missing |
|-----------|-------------|-----------------|
| **AWS Lambda adapter** | `cloud_deployment/agent_serverless/adapters/` directory + shared handler logic in `azure_functions.py` | No `aws_lambda.py` — Lambda event wrapper |
| **GCP Cloud Functions adapter** | Same directory | No `gcp_cloud_functions.py` |
| **Agent Monitoring Platform** | `agent_monitoring/history.py` (audit trail only) | `orchestrator.py`, `evaluation.py` — referenced in architecture, not implemented |
| **Multi-tenant production registry** | JSON file stub | Database / install-time config flow (Spec 10) |

---

## What Needs to Be Built Next (Priority Order)

| Priority | Item | Spec ref |
|----------|------|----------|
| 1 | **Path 1 test** — `review --pr-url` on existing fork PR (dry-run + full report) | Runnability Path 1 |
| 2 | **Path 2 test** — `deploy` if map missing, then review PR | Runnability Path 2 |
| 3 | **Optional CI test** — sticky comment on PR via GitHub Action | Runnability → Optional CI |
| 4 | **AWS Lambda adapter** — same 7-step handler logic, Lambda event wrapper | Phase 1 |
| 5 | **GCP Cloud Functions adapter** — same logic, Cloud Functions HTTP wrapper | Phase 1 |
| 6 | **Agent Monitoring orchestrator / evaluation** — beyond history audit trail | Phase 1 |
| 7 | **Multi-tenant production registry** — replace JSON file with install-time config store | Spec 10 |

---

## Runnability — How to Test

### What the agents do (read this first)

**Review and impact are read-only.** The agents fetch a PR diff, analyze blast radius, and write a report. They **do not** modify your PR, push commits, or fix code.

| Command | What it does | Changes your repo? |
|---------|----------------|-------------------|
| `agent-cli review --pr-url ...` | Full PR review + merge recommendation | No |
| `agent-cli impact --pr ...` | Change-impact report (same analysis CI uses) | No |
| `agent-cli deploy --repo-url ...` | **One-time setup** — map, constitution, CI workflow | Yes (bootstrap only) |

You only need **`deploy` once** per repo (or when map/constitution are missing). After that, every test is **`review`** or **`impact`** on a PR.

---

### Pick your path

Answer one question:

> **Do you already have a fork with an open PR you want to review?**

| Answer | Path | What you'll do |
|--------|------|----------------|
| **Yes** | **Path 1** | Ensure map exists → run `review` on that PR |
| **No** (fresh fork, nothing to analyze) | **Path 2** | Run `deploy` once → open or use a PR → run `review` |

You do **not** need a special `test/breaking-change` branch if you already have a PR. That branch is only created by `deploy` as a **demo fixture** when you have nothing to review yet.

---

### One-time prerequisites (both paths)

Run from the **meta-repo** (`AI-Assisted-Software-Development`):

```bash
cd <path-to-AI-Assisted-Software-Development>
uv pip install -e .
gh auth login
# FIREWORKS_API_KEY in env OR config/local.json
```

- [ ] `agent-cli --help` works
- [ ] `gh auth status` shows logged in
- [ ] `FIREWORKS_API_KEY` is set (or `config/local.json` has `llm.api_key`)

---

## Path 1 — You have a fork + open PR (most common)

Use this when your clone is a fork (e.g. `you/repo`) and a PR already exists. **No new branches required.**

### Step 1 — Check onboarding artifacts

In your **fork clone**, verify:

```bash
cd <path-to-fork-clone>
ls codebase-map.json constitution/product/product-rules.md
```

| Result | Action |
|--------|--------|
| Both files exist | Go to Step 2 |
| Missing | Run **Path 2 Step 1** (`deploy`) first, then return here |

### Step 2 — Dry run (no LLM cost)

```bash
cd <path-to-fork-clone>

uv run agent-cli review \
  --pr-url https://github.com/<you>/<repo>/pull/<number> \
  --repo-path . \
  --dry-run
```

- [ ] Command succeeds
- [ ] Output lists **modified files** from the PR
- [ ] No error about missing map/constitution

**Alternative** (same diff, CI-style command):

```bash
uv run agent-cli impact --repo-path . --pr <number> --dry-run
```

### Step 3 — Full review report

```bash
uv run agent-cli review \
  --pr-url https://github.com/<you>/<repo>/pull/<number> \
  --repo-path . \
  --output pr-review-report.md
```

- [ ] Report printed to terminal
- [ ] `pr-review-report.md` saved
- [ ] Report has **Merge Recommendation** and **Severity** sections

### Path 1 — done

Phase 0 local review is validated. Optional next step: **CI test** (below) to confirm GitHub Action posts the same kind of report as a PR comment.

---

## Path 2 — Fresh fork / no PR yet

Use this when the fork has no `codebase-map.json`, no constitution, or no PR to analyze.

### Step 1 — One-time bootstrap (`deploy`)

```bash
cd <path-to-AI-Assisted-Software-Development>

uv run agent-cli deploy \
  --repo-url https://github.com/<upstream-owner>/<repo> \
  --clone-dir <path-to-fork-clone> \
  --scan-root src
```

This **writes** into your fork clone (does not review a PR):

- `codebase-map.json`
- `constitution/product/product-rules.md`
- `.github/workflows/change-impact.yml`
- Branch `test/breaking-change` with a known breaking change (demo data)

- [ ] Deploy completes without error
- [ ] `codebase-map.json` exists in clone
- [ ] `constitution/product/product-rules.md` exists

### Step 2 — Push and open a PR (if you don't have one)

`deploy` creates commits on `test/breaking-change` locally. Push and open a PR on **your fork**:

```bash
cd <path-to-fork-clone>
git push -u origin test/breaking-change
# On GitHub: open PR test/breaking-change → main on YOUR fork
```

- [ ] PR exists on your fork (note the PR number)

**Skip this step** if you already have a different PR you want to review — use Path 1 instead.

### Step 3 — Review the PR

Same as Path 1 Step 2–3:

```bash
uv run agent-cli review \
  --pr-url https://github.com/<you>/<repo>/pull/<number> \
  --repo-path <path-to-fork-clone> \
  --dry-run

uv run agent-cli review \
  --pr-url https://github.com/<you>/<repo>/pull/<number> \
  --repo-path <path-to-fork-clone> \
  --output pr-review-report.md
```

- [ ] Dry run lists modified files
- [ ] Full report with Merge Recommendation

### Path 2 — done

---

## Optional — CI test (GitHub Action on PR)

**When:** After Path 1 or Path 2 review works locally. Confirms the workflow posts a sticky comment on the PR.

**Requires:** `.github/workflows/change-impact.yml` on your fork (from `deploy`) + GitHub secret.

### Steps

1. Fork → Settings → Secrets → Actions → add `FIREWORKS_API_KEY`
2. Ensure a PR is open on your fork
3. Wait for **Change Impact Analysis** workflow to finish
4. Check PR for sticky comment (header `change-impact`)

- [ ] Workflow green
- [ ] Sticky comment on PR
- [ ] Comment content similar to local `review` / `impact` report

---

## Optional — Model B webhook smoke test

**Not required for Phase 0.** Only if testing vendor-hosted path.

```bash
cd <path-to-AI-Assisted-Software-Development>
uv run python cloud_deployment/agent_serverless/local_runner.py
```

- [ ] Valid signature accepted
- [ ] Invalid signature rejected

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `No modified files found` while on fork `main` | `impact` diffs current branch vs `main`; on `main` there is no diff | Use `--pr <number>` or `--head <pr-branch>` — **or** use `review --pr-url` |
| Empty diff, fork detected message | Same as above | Point at the PR or feature branch, not fork `main` |
| Missing `codebase-map.json` | Repo not onboarded | Run `deploy` (Path 2 Step 1) |
| `gh` / PR fetch errors | Not authenticated or wrong repo | `gh auth login`; run commands from fork clone |
| `FIREWORKS_API_KEY` error | Key not set | Export key or use `config/local.json` in meta-repo |
| Confusion about `test/breaking-change` | Demo branch from `deploy`, not required for review | If you have **any** open PR, use Path 1 — ignore victim branch |
| Upstream (`dotnet/...`) branches in `git branch -a` | `upstream` remote from fork | Ignore for testing; analyze **your fork's PR** only |

---

## Phase 0 test checklist (summary)

Minimum to call local testing **done**:

- [ ] Prerequisites installed
- [ ] `codebase-map.json` + `product-rules.md` in fork clone
- [ ] `review --pr-url ... --dry-run` lists PR files
- [ ] `review --pr-url ...` produces full report with Merge Recommendation

Optional for full Phase 0:

- [ ] CI workflow posts sticky comment on same PR
- [ ] Model B signature smoke test

```
Path 1 (have PR):  prerequisites → check map → review --dry-run → review full
Path 2 (no PR):    prerequisites → deploy → push PR → review --dry-run → review full
Optional:          CI sticky comment on PR
```

---

## Cloud Deployment Readiness

Quick reference — see **Runnability → Optional CI** for step-by-step pass criteria.

| Cloud | Entry point | Config needed | Status |
|-------|-------------|---------------|--------|
| **GitHub Actions (Model A)** | `github_action/action.yml` | `FIREWORKS_API_KEY` secret in repo | ⚠️ Wired, untested live |
| **Azure Functions (Model B)** | `cloud_deployment/agent_serverless/adapters/azure_functions.py` | Function App, `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, webhook secret, `config/tenants.json`, `FIREWORKS_API_KEY` | ⚠️ Code complete, not deployed |
| **AWS Lambda** | Not yet | Lambda ARN, API Gateway, Secrets Manager, GitHub App | ❌ Does not exist |
| **GCP Cloud Functions** | Not yet | Cloud Function URL, Secret Manager, GitHub App | ❌ Does not exist |

---

## Phase 0 vs Phase 1 Boundary

| Capability | Phase 0 | Phase 1 (Spec 09+) |
|-----------|---------|---------------------|
| Offline PR review (local) | ✅ Done | — |
| Repository bootstrap / deploy | ✅ Done | — |
| CI via GitHub Actions (Model A) | ⚠️ Wired | Live test |
| Azure Functions webhook (Model B) | ⚠️ Code complete | Azure deploy + live e2e |
| AWS Lambda / GCP | Not started | Adapters |
| Tenant registry | ✅ JSON file store | Production store (Spec 10) |
| GitHub App token exchange | ✅ Done | — |
| Agent History / audit trail | ✅ JSONL engine | Orchestrator + evaluation |
| Multi-tenant scope | Not started | Spec 10 |


---

## 2026-08-23 correction

Appended, not rewritten — the snapshot above stands as what was true on 2026-06-15. These are
the claims that have since changed. Per-capability status now lives in the spec plans indexed
at [`../README.md`](../README.md).

### Corrections to the ❌ / ⚠️ tables above

| Claim above (2026-06-15) | True as of 2026-08-23 |
|---|---|
| "graphify in `tools/graphify/`" is a hard requirement of `deploy` | **Wrong.** graphify is deleted. The generator is `codebase-memory-mcp` + `scripts/codebase_memory_to_codebase_map.py` ([ADR 0010](../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)). The adapter needs no LLM key at all |
| `FIREWORKS_API_KEY` required everywhere | **Wrong.** Provider is config-only behind the `LLMClient` protocol ([ADR 0005](../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)). The **default engine is the Claude Agent SDK**; Fireworks/OpenAI/Anthropic via `AGENT_LLM_PROVIDER`. Per-agent overrides since 2026-08-16 |
| AWS Lambda adapter "❌ Does not exist" | **Built** 2026-08-17 — `adapters/aws_lambda.py` |
| GCP Cloud Functions adapter "❌ Does not exist" | **Built** 2026-08-16 — `adapters/gcp_functions.py` |
| Azure Functions "code complete, no real entry point" | **Built** 2026-08-22 — real v2 (`func.FunctionApp` + `@app.route`) entry point |
| Agent Monitoring "orchestrator / evaluation not implemented" | **Built** — orchestrator + job queue 2026-08-17 (`agent_core/orchestrator.py`); minimal eval harness 2026-08-10 (`agent_core/eval_harness.py`). A full evaluation *engine* remains deferred |
| "Multi-tenant production registry — Spec 10" | Still a JSON file store. Now specced as [phase-1/08](../phase-1/08-multi-tenant-registry/spec-plan.md) |
| Phase 1 = "not started" | Phase 1, 2, B and C are built; Phase 3 is built for Incident Learning and Code Correction only. See [`../README.md`](../README.md) |

### What did **not** change

The runnability guidance above (Path 1 / Path 2, the `review --pr-url` and `deploy` flows, the
troubleshooting table) is still accurate — allowing for graphify and Fireworks no longer being
prerequisites. The Phase 0 gap it names is also still open: **no live end-to-end run** against a
real repo with Actions enabled has ever happened, in either deployment model.

### Where status is maintained now

| Question | Go to |
|---|---|
| Per-capability status, any phase | [`../README.md`](../README.md) and the spec plans it indexes |
| What changed when | [`docs/status/`](../../../status/current-implementation.md) |
| Why a design is the way it is | [`docs/decisions/`](../../../decisions/) |

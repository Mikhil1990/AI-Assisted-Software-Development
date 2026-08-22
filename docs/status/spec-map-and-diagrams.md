> Part of [status/current-implementation.md](current-implementation.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Spec → implementation map

| Spec | What it specifies | Implementation | Status |
|------|-------------------|----------------|--------|
| 01 Guinea Pig Repo | Fork eShop, verify clone | `scripts/bootstrap_repo.py` fork step | ✅ |
| 02 Codebase Graph | `codebase-map.json` from graphify | `scripts/graphify_to_codebase_map.py`, `agent_core/context/codebase_map.py` | ✅ |
| 03 Product Constitution | `product-rules.md` in repo | `bootstrap_repo.py` + eShop template | ✅ |
| 04 Victim Branch | `test/breaking-change` demo PR | `bootstrap_repo.py` victim branch step | ✅ |
| 05 Local Script Runner | `agent-cli review`, `impact`, `deploy` | `agent_core/cli.py`, agents, `ClaudeAgentSDKClient`/`UnifiedLLMClient` (`cli_config.build_llm_client`) | ✅ |
| 06 CI Trigger | Model A (Actions) + Model B (webhook) | `github_action/`, `cloud_deployment/agent_serverless/adapters/azure_functions.py` | ✅ Model A ✅, Model B ✅ (code-complete + locally verified; no live deployed Function App/GitHub App yet) |
| — Agent History | Audit trail per run | `agent_monitoring/history.py` (JSONL) | ✅ |
| — Tenant registry | Multi-repo routing (JSON stub) | `agent_core/tenant_registry.py`, `config/tenants.example.json` | ⚠️ |
| Phase 1 (07–10) | IDE check, Lambda/GCP, multi-tenant prod | — | ⬜ |

---

## 2026-08-22 — Model A (GitHub Action) closed out

`github_action/action.yml` already installed `agent-platform` from the action's own checkout
(`pip install "${PLATFORM_ROOT}"`) with a `git+<platform_repo>@<ref>` fallback when no local
`pyproject.toml` is present — not from an unpublished PyPI package as diagram 00 previously
implied. Added `.github/workflows/change-impact.yml` in this repo so the composite action is
actually exercised on a real `pull_request` trigger (referencing `./github_action` locally),
with a `marocchino/sticky-pull-request-comment@v2` step for the PR write-back, matching
`github_action/README.md`'s documented usage. Smoke-tested the exact command shape the
action's second step runs (`agent-cli impact --base <branch> --repo-path . --output ...`)
locally against both an empty diff and a real one-commit diff — both produced the expected
output. Not yet run inside actual GitHub Actions (would need a push + open PR); that's the one
remaining gap for spec 06 Model A.

## 2026-08-22 — Model B (Azure webhook) entry point closed

Everything the diagram's `E4`/`AZ`/`D3` nodes point at — signature validation, tenant
registry lookup, GitHub App installation-token exchange, `fetch_pr_diff_via_api()`,
running PU + CIA, `upsert_sticky_pr_comment()`, audit logging — was already fully
implemented in `GitHubWebhookHandler.handle_request()`
(`cloud_deployment/agent_serverless/adapters/azure_functions.py`). What was actually
missing, per the GCP/AWS adapter docstrings' own "not yet written in this repo" note, was
a real Azure Functions entry point to invoke that handler — the GCP/AWS adapters each got
one, Azure never did despite being the file's namesake. Added it: `func.FunctionApp` +
`@app.route`-decorated `main(req: func.HttpRequest)`, same thin-wrapper pattern as the
other two, `azure.functions` imported lazily so the module stays importable without the
SDK for GCP/AWS/`local_runner.py`'s sake. New `azure_local_runner.py` smoke-tested it with
a real `func.HttpRequest`/`func.HttpResponse` (the `azure` extra installed for the test) —
signature-reject (401) and tenant-not-configured (404) paths both verified end-to-end,
same bar as the GCP/AWS local runners. See `cloud_deployment/README.md` §
"Azure Functions adapter" and `docs/status/not-built.md`. Real deployment (a live Function
App + real GitHub App credentials + a populated tenant registry) is the one remaining
manual step, same "known packaging gap" already documented for GCP/AWS — not attempted
here. The hosted-webhook dashboard HITL gate (ADR 0012) and PR write-back on rejection
(ADR 0013) remain separately blocked/undone, out of scope for this entry point fix.

## Diagrams

| # | Title | Source |
|---|-------|--------|
| **0** | **Implemented execution (detailed)** | [**diagrams/00-implemented-execution-detailed.mmd**](../diagrams/00-implemented-execution-detailed.mmd) |
| 1 | Three-platform stack | [diagrams/01-three-platform-stack.mmd](../diagrams/01-three-platform-stack.mmd) |
| 2 | Product Understanding hub | [diagrams/02-product-understanding-hub.mmd](../diagrams/02-product-understanding-hub.mmd) |
| 4 | Pre-merge analysis | [diagrams/04-pre-merge-analysis.mmd](../diagrams/04-pre-merge-analysis.mmd) |
| 5 | Repo onboarding (`deploy`) | [diagrams/05-repo-onboarding.mmd](../diagrams/05-repo-onboarding.mmd) |
| 8 | Trigger & tenancy | [diagrams/08-trigger-tenancy.mmd](../diagrams/08-trigger-tenancy.mmd) |
| — | Package layout | [diagrams/package-layout.mmd](../diagrams/package-layout.mmd) |

### Implemented execution (detailed)

**All entry points, modules, agent internals, and outputs** mapped to actual code. Green = runnable locally; yellow = wired, needs live env.

→ [**00-implemented-execution-detailed.mmd**](../diagrams/00-implemented-execution-detailed.mmd)

### Diagram 1 — Three-platform stack

**Phase:** 0 · **Cases:** 1 · Shows platform shape; Monitoring/Human are partial stubs.

→ [01-three-platform-stack.mmd](../diagrams/01-three-platform-stack.mmd)

### Diagram 2 — Product Understanding hub

**Phase:** 0 · **Cases:** 1, 2 · PU feeds CIA; PR Review orchestrates both.

→ [02-product-understanding-hub.mmd](../diagrams/02-product-understanding-hub.mmd)

### Diagram 4 — Pre-merge analysis

**Phase:** 0–1 · **Cases:** 1, 2 · Read-only; human merges.

→ [04-pre-merge-analysis.mmd](../diagrams/04-pre-merge-analysis.mmd)

### Diagram 5 — Repo onboarding (`deploy`)

**Phase:** 0 · **Cases:** 1 (setup) · Writes artifacts once per repo.

→ [05-repo-onboarding.mmd](../diagrams/05-repo-onboarding.mmd)

### Diagram 8 — Trigger & tenancy

**Phase:** 0–1 · **Cases:** 1 · Model A primary; Model B scaffold; multi-tenant prod deferred.

→ [08-trigger-tenancy.mmd](../diagrams/08-trigger-tenancy.mmd)

### Package layout (implemented modules)

→ [package-layout.mmd](../diagrams/package-layout.mmd)


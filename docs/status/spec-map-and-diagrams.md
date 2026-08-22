> Part of [status/current-implementation.md](current-implementation.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Spec → implementation map

| Spec | What it specifies | Implementation | Status |
|------|-------------------|----------------|--------|
| 01 Guinea Pig Repo | Fork eShop, verify clone | `scripts/bootstrap_repo.py` fork step | ✅ |
| 02 Codebase Graph | `codebase-map.json` from graphify | `scripts/graphify_to_codebase_map.py`, `agent_core/context/codebase_map.py` | ✅ |
| 03 Product Constitution | `product-rules.md` in repo | `bootstrap_repo.py` + eShop template | ✅ |
| 04 Victim Branch | `test/breaking-change` demo PR | `bootstrap_repo.py` victim branch step | ✅ |
| 05 Local Script Runner | `agent-cli review`, `impact`, `deploy` | `agent_core/cli.py`, agents, `ClaudeAgentSDKClient`/`UnifiedLLMClient` (`cli_config.build_llm_client`) | ✅ |
| 06 CI Trigger | Model A (Actions) + Model B (webhook) | `github_action/`, `cloud_deployment/agent_serverless/adapters/azure_functions.py` | ⚠️ |
| — Agent History | Audit trail per run | `agent_monitoring/history.py` (JSONL) | ✅ |
| — Tenant registry | Multi-repo routing (JSON stub) | `agent_core/tenant_registry.py`, `config/tenants.example.json` | ⚠️ |
| Phase 1 (07–10) | IDE check, Lambda/GCP, multi-tenant prod | — | ⬜ |

---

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


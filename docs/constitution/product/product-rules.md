# Product Constitution — AI-Assisted-Software-Development

**Scope:** this repository (the agent platform itself), not a guinea-pig target repo.
Authored via Constitutional Discovery Mode (`../coding-tool-prompt.md` §1) from repository
evidence on **2026-08-22**.

Read whole by agents as prompt context (no structural parsing); the machine-read surface is the
repo profile that onboarding materializes
([ADR 0097 §3](../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md)).
Keep headings stable, keep rules as single self-contained lines, and keep file paths literal.

Companion files: [README.md](README.md) · [knowledge-architecture.md](knowledge-architecture.md) ·
[guardrails.md](guardrails.md) · [skills-handbook.md](skills-handbook.md) · [map/](map/README.md)

---

## 1. Product Overview

A six-agent SDLC loop — Product Understanding → Change Impact → Incident Learning → Code
Correction → Feature Planning → Feature Build — shipped two ways: as a **Claude Code plugin**
(`claude_plugin/`, `sdlc-agent-loop` 0.4.0) that runs natively in the calling session, and as a
**CLI + monitoring backend** (`agent-cli`, FastAPI at `agent_monitoring/api/`) with a run
history, an approval inbox and a React SPA at `/app`. Deterministic scoring comes from a
structural graph (`codebase-map.json`); narrative comes from an LLM behind a protocol seam.
Every code-changing action is gated by a human before it lands.

**Stack:** Python ≥3.10 (`uv`), pydantic v2, FastAPI + Jinja2 + uvicorn, SQLite-or-Postgres,
React/Vite SPA, TypeScript VS Code extension.

---

## 2. Repository Layout

| Path | Purpose |
|---|---|
| `agent_core/agents/` | The six loop agents + `pr_review.py`, `deployment.py`; all extend `BaseAgent` |
| `agent_core/models/` | `client.py` (**`LLMClient` protocol** + `UnifiedLLMClient`), `agent_sdk_client.py`, `providers.py`, `tenant.py` |
| `agent_core/context/` | `context_bus.py` (the shared pydantic payload), `codebase_map.py`, `docs_bridge.py` |
| `agent_core/integrations/` | `github_api.py`, `github_app.py`, `github_pr.py`, `confluence.py`, `notion.py`, `slack.py`, `email.py`, `html_markdown.py` |
| `agent_core/cli/` | The `agent-cli` command surface — a package (ADR 0088; `main` re-exported from `__init__.py`, `agent-cli = "agent_core.cli:main"` unchanged). One `cmd_*` per subcommand in a topical module (`impact.py`, `infra.py`, `onboard.py`, …); `_main.py` holds the argparse wiring; `_common.py` the shared helpers |
| `agent_core/cli_config.py` | `load_config` / `build_llm_client` / `resolve_sandbox_config` — the only place provider choice is decided |
| `agent_core/orchestrator.py` | `JobWorkerPool`, `DigestScheduler`, `RepoLock`, `enqueue_job`, retry/backoff |
| `agent_core/pipeline.py`, `sandbox.py`, `secrets.py`, `tenant_registry.py`, `eval_harness.py`, `git_context.py` | Pipeline glue, sandboxed test runs, secret resolution, multi-tenant registry, evals, git helpers |
| `agent_monitoring/` | `api.py` (FastAPI routes + UI), `db.py` (**backend router**), `db_sqlite.py`, `db_postgres.py`, `history.py` (JSONL), `instrumentation.py`, `notifications.py`, `templates/`, `frontend/` (React/Vite) |
| `cloud_deployment/agent_serverless/` | `adapters/{azure_functions,gcp_functions,aws_lambda}.py` over one `GitHubWebhookHandler`; `*_local_runner.py`; separate `pyproject.toml` |
| `claude_plugin/` | `.claude-plugin/plugin.json` + one `skills/<name>/SKILL.md` per agent |
| `scripts/` | `bootstrap_repo.py` (internal dev sandbox only — not an onboarding path, not packaged; ADR 0056 §2), `codebase_memory_to_codebase_map.py` (thin CLI shim — the projector logic now lives in `agent_core/context/codebase_map_project.py`), `hooks/docs_sync_nudge.py`, `hooks/docs_bridge_refresh.py` |
| `vscode_extension/`, `agent_human/`, `config/`, `tests/` | Editor surface, human-side helpers, config samples, pytest suite |
| `docs/` | The narrative system of record — see [knowledge-architecture.md](knowledge-architecture.md) |
| `codebase-map.json` | Structural graph at repo root; the input every deterministic score reads |

**Verify:** `uv run pytest <test files related to the change>` (whole suite only when the owner asks) ·
`claude plugin validate --strict claude_plugin`

---

## 3. Knowledge Map

- **Structural graph:** the repo is indexed in `codebase-memory-mcp` (~12k nodes / 32k edges);
  `scripts/codebase_memory_to_codebase_map.py` projects it into `codebase-map.json`. One engine,
  not two — graphify is deleted ([ADR 0010](../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)).
- **Docs graph:** 129 `.md` files / ~1,055 `Section` nodes are in the same graph — route with
  `search_graph(label="Section", …)`, then read only the slab.
- **Docs↔code bridge:** `.agent-docs-bridge.db` (built by `agent_core/context/docs_bridge.py`)
  maps every source file to the doc sections that govern it.
- **Full routing table:** [knowledge-architecture.md](knowledge-architecture.md).
- **The wiring itself:** [map/](map/README.md) — feature→file map, module edge table with fan-in,
  numbered runtime flows, data contracts, and the full public surface. Consult it before any edit.

**High-value chains to prioritize when scoping a diff:**

1. `agent_core/cli.py::cmd_*` → agent class → `ContextBus` → `agent_monitoring/history.py` → `db.py`
2. `agent_core/cli_config.py::load_config` → `build_llm_client` → `LLMClient` protocol → every agent
3. `codebase-map.json` → `agent_core/context/codebase_map.py` → deterministic `BlastRadiusScore`
4. webhook adapter (`azure_functions.py::GitHubWebhookHandler`) → `pipeline.py` → orchestrator queue
5. `agent_monitoring/api/` approval routes → `db.create_patch_approval` / `resolve_approval` → PR sync

---

## 4. Data & Schema Rules

- `agent_monitoring/db.py` is a **router, not a store** — it re-exports one flat function set from
  `db_sqlite.py` or `db_postgres.py` chosen by `AGENT_MONITORING_DB_BACKEND`. Adding a store
  function means adding it to **all three** files with an identical signature.
- Callers must never `import agent_monitoring.db_sqlite` (or `db_postgres`) directly; import
  `agent_monitoring.db` ([ADR 0007](../../decisions/0007-storage-backend-router.md)).
- The **JSONL log** (`data/agent_history.jsonl`, `agent_monitoring/history.py`) is the source of
  truth for run history; the SQL write is a secondary index and a SQL failure is logged and
  swallowed, never allowed to break the JSONL write ([ADR 0009](../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)).
- All cross-agent state travels as pydantic models in `agent_core/context/context_bus.py`
  (`ContextBus`, `BlastRadiusScore`, `ProductUnderstandingContext`, `IncidentRecord`,
  `CodeCorrectionResult`, `FeaturePlanResult`, `FeatureBuildResult`). Serialization is
  `to_json` / `from_json` — adding a required field without a default breaks replay of old runs.
- SQLite is single-writer: never re-index the codebase graph through the CLI while a session is
  open, and keep `auto_index` **false**. Re-index only via the MCP `index_repository` tool.
- No new datastore. SQLite (local, default) and Postgres/Supabase (hosted) already cover both
  deployment shapes.

---

## 5. API Rules

- One FastAPI app, built by `create_app` in `agent_monitoring/api/_app.py` (a package since
  [ADR 0088](../../decisions/0088-a-large-surface-may-be-a-package-the-import-path-is-the-seam.md);
  helpers in `_helpers.py`); routes are declared inline in the factory.
  `/api/*` is JSON, `/ui/*` is form-post HTML actions, `/app*` serves the React SPA.
- Current surface: `/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/context`, `/api/stats`,
  `/api/jobs` (+ `pause`/`resume`/`cancel`), `/api/approvals` (+ `approve`/`reject`).
  Extend these families rather than opening a parallel namespace.
- Route handlers stay thin: parse → call `agent_monitoring/db.py` or the orchestrator → return.
  No LLM calls and no git operations inside a handler.
- The CLI is the other public surface: one `cmd_<name>` in the matching `agent_core/cli/<topic>.py`
  module per subcommand, its `add_parser` wired in `agent_core/cli/_main.py::main()` (ADR 0088).
  `context`, `plan-context` and `apply-patch` are
  **deterministic, no-LLM, no-network** helpers the plugin skills depend on — they must stay that way.
- Cloud webhooks: three thin adapters (`azure_functions`, `gcp_functions`, `aws_lambda`) delegate
  to one cloud-agnostic `GitHubWebhookHandler`. Provider-specific logic lives only in the adapter.

---

## 6. Guardrails

Full tables with rationale: [guardrails.md](guardrails.md). The binding summary:

**Always Do**

| Rule | Rationale |
|---|---|
| Query the codebase graph (`search_graph`/`get_code_snippet`) before reading whole files | `agent_core/cli/_main.py` alone is ~800 lines of argparse wiring |
| Read the doc slab that governs a file before editing it, then close the loop with a dated `docs/status/` entry | The `/tech-change` loop is docs → code → docs |
| Treat the `docs_sync` hook's section list as the reconcile set, not a suggestion | It is sourced from the bridge index |
| Depend on the `LLMClient` protocol, never a concrete client | Provider choice must stay config-only |
| Import `agent_monitoring.db`, never `db_sqlite`/`db_postgres` | Keeps the backend swap config-only |
| Run the tests related to a code change (`uv run pytest <those files>`); the whole suite only when the owner asks | External signal beats self-report |
| Keep a human approval between any agent-authored patch and the repo | Core product promise |

**Ask First**

| Rule | Rationale |
|---|---|
| Any change to a seam (see §7) | An ADR is required — [decisions/](../../decisions/) |
| Adding a dependency to `pyproject.toml` or a new optional-extra group | Install surface is a product decision |
| Adding a new `agent-cli` subcommand or `/api/*` route family | Public contract |
| Bumping `claude_plugin/.claude-plugin/plugin.json` version, or changing a `SKILL.md` frontmatter `description` | Changes when the skill auto-triggers |
| Adding tests | Convention: tests only on request |
| Any commit, push, or plugin publish | Convention: never unasked |

**Never Do**

| Rule | Rationale |
|---|---|
| Assume the `claude` CLI is present in agent logic | Must run headless in CI/serverless |
| Re-index the graph via the CLI, or set `auto_index: true` | One SQLite DB, single writer |
| Hardcode a provider, model, API key, or secret; bypass `agent_core/secrets.py` | Config-only + security |
| Run untrusted target-repo test commands outside `agent_core/sandbox.py` | Sandbox is the only execution boundary |
| Auto-merge, auto-push, or self-approve an agent-authored patch | HITL gate is non-negotiable |
| Introduce a new service, datastore, queue, or framework without an ADR | [01-simplicity-guardrails](../01-simplicity-guardrails.md) |
| Rewrite history in `docs/status/*` or re-argue a decision there | Status docs are dated append-only ledgers |
| Edit the core constitution files (`../0*.md`, `../9*.md`) unless explicitly asked | They are the framework, not the product |
| Create a git branch, or work anywhere but `main` | One session at a time; every commit lands on `main` (N18) |

---

## 7. Change Impact Hints

Known high-risk patterns in this repo — each names the seam and the blast radius. The full
fan-in ranking is [map/02-module-graph.md](map/02-module-graph.md); the shared-fate file index is
[map/01-feature-map.md](map/01-feature-map.md).

1. **`agent_core/models/client.py::LLMClient`** — every agent is typed against it. Adding a method
   breaks `UnifiedLLMClient`, `ClaudeAgentSDKClient` and every test double at once. **ADR required**
   ([0005](../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)).
2. **`agent_monitoring/db.py`** — a function added to one backend but not the other fails only at
   runtime, only on that backend, because the router re-exports names. **ADR required** ([0007](../../decisions/0007-storage-backend-router.md)).
3. **`agent_monitoring/history.py` JSONL writer** — the audit log. Changing the record shape
   invalidates replay and `list_runs`. **ADR required** ([0009](../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)).
4. **`agent_core/context/context_bus.py`** — a new required field breaks deserialization of every
   stored run context and every `/api/runs/{id}/context` response.
5. **`agent_core/context/codebase_map.py` scoring** — every deterministic severity number flows from
   here; a scoring change silently re-rates historical comparisons ([ADR 0006](../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)).
6. **`agent_core/cli/native.py::cmd_context` / `cmd_plan_context` / `cmd_apply_patch`** — the plugin skills
   parse their JSON. Changing output shape breaks `change-impact`, `code-correction`,
   `feature-build` in every installed plugin (an older plugin may still carry `feature-planning`).
7. **The webhook adapters** — logic added to one adapter instead of `GitHubWebhookHandler` forks
   behavior across clouds. **ADR required.**
8. **`claude_plugin/skills/*/SKILL.md` frontmatter** — the `description` is the trigger contract;
   editing it changes when the skill fires ([ADR 0008](../../decisions/0008-local-first-distribution-via-claude-code-plugin.md), [0011](../../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)).
9. **`agent_core/orchestrator.py`** — `RepoLock` serializes work per repo; weakening it lets two
   jobs mutate one checkout. **ADR required.**
10. **`agent_core/sandbox.py`** — the only boundary around target-repo test commands; loosening
    `network`/rlimits changes the security posture of every run.

---

## Open Decisions — verify before relying on them

| ID | Question | Current assumption |
|---|---|---|
| P-01 | Does this Product Constitution also govern onboarded target repos, or only this repo? | **Only this repo.** Today, onboarding may inject a starter `product-rules.md` into a throwaway clone (or keep it on the connection). Wanted: a short repo file in their git plus a hosted how-to they subscribe to — [future-activities.md](../../../vision/future-activities.md) D and F. Not built. |
| P-02 | Is Fireworks or the Claude Agent SDK the default engine for new agent work? | Config decides; `config/config.example.json` still ships Fireworks defaults. |
| P-03 | Should `guardrails.md` be merged into this file so `ProductRules` can slice it? | Kept separate for humans; the §6 binding summary here is what agents read whole as prompt context, and `guardrails.md` stays the full human-facing source. |

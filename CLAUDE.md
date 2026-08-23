# CLAUDE.md

Agent-platform monorepo: a six-agent SDLC loop shipped as a Claude Code plugin, plus a
monitoring/HITL backend. Python (`uv`), FastAPI, SQLite-or-Postgres, React/Vite SPA.

## State of the world (2026-08-22 — don't re-derive this by reading the ledger)

- **Six-agent closed loop, all code-complete:** Product Understanding → Change Impact →
  Incident Learning → Code Correction → Feature Planning → Feature Build
  (`agent_core/agents/`). Six matching skills in `claude_plugin/skills/` (plugin 0.4.0,
  `claude plugin validate --strict` passes). `change-impact`/`code-correction`/
  `feature-planning`/`feature-build` run natively in the calling session using deterministic
  no-LLM CLI helpers (`agent-cli context`, `plan-context`, `apply-patch`).
- **Also built:** Phase B v1 (run history + approval inbox + pre-apply HITL gate) and the
  React SPA at `/app`; Postgres/Supabase backend router; Azure/GCP/AWS webhook adapters over
  one cloud-agnostic `GitHubWebhookHandler`; job queue/orchestrator; sandboxed test runner;
  secret resolver; VS Code extension; Confluence/Notion/Slack connectors.
- **Product surfaces (Phase D, specced 2026-08-23, not built):** the web UI + VS Code extension
  are now specified as **one platform, three surfaces** (hosted web, IDE, notifications) —
  [ADR 0014](docs/decisions/0014-product-surfaces-as-one-platform-three-surfaces.md), nine specs
  under `docs/constitution/specs/phase-d/`, sequenced **ahead of Phases 2–4**. Phase D owns the
  dashboard-auth blocker. All nine root decisions are answered (ADRs 0015–0018).
  **Spec 01 (accounts/orgs/repo connections) is decision-complete and buildable** — D1–D11 resolved,
  three `tasks/` files written against the resolved text, plus ADR 0019 (Alembic owns the schema;
  `init_db` stops authoring DDL) and ADR 0020 (HttpOnly cookie for web, revocable bearer PAT for the
  IDE). **Specs 02–09 are not buildable** — 3–6 spec-local decisions each, no `tasks/`. ADRs are now
  0001–0020.
- **Not built:** plugin never published; nothing auto-submits to the job queue; ticketing
  (Jira/ADO/Linear); live incident ingestion (PagerDuty/Sentry); RBAC/multi-tenant;
  Fireworks-vs-Claude side-by-side evals; GCP/AWS deploy packaging of the local package.
- **Codebase graph (2026-08-22):** one engine, not two. `codebase-memory-mcp` indexes the repo;
  `scripts/codebase_memory_to_codebase_map.py` projects that graph into `codebase-map.json`
  (the input every deterministic score uses). graphify is deleted — ADR 0010.
- **Seams to respect:** every agent depends on the `LLMClient` protocol
  (`agent_core/models/client.py`), never a concrete client — provider choice is config-only
  (`agent_core/cli_config.py::load_config`, per-agent overrides supported). Storage swaps the
  same way via `agent_monitoring/db.py`. No agent logic may assume the `claude` CLI is present.

## Where the answer lives (route here before searching)

| Question | File |
|---|---|
| Why this scope / what's being built now | [docs/status/direction-wedge.md](docs/status/direction-wedge.md) |
| Which integrations exist or are missing | [docs/status/connectors.md](docs/status/connectors.md) |
| What the backend/UI ships | [docs/status/backend-ui.md](docs/status/backend-ui.md) |
| Plugin layout / test / publish flow | [docs/status/plugin-packaging.md](docs/status/plugin-packaging.md) |
| What's still open | [docs/status/not-built.md](docs/status/not-built.md) |
| Roadmap for one phase | `docs/roadmap/phase-*.md` (index: [implementation-plan.md](docs/roadmap/implementation-plan.md)) |
| How the system works (arc42) | [docs/architecture/](docs/architecture/01-introduction-and-goals.md) |
| What one agent does | [docs/architecture/blocks/](docs/architecture/blocks/README.md) |
| Why a design is the way it is | [docs/decisions/](docs/decisions/) (ADRs 0001–0020) |
| Who approves what | [docs/product/hitl-decision-model.md](docs/product/hitl-decision-model.md) |

`docs/README.md` is the full map. Prefer one sub-page over a whole ledger.

## Code discovery — use the graph, then read narrowly

The repo is indexed in `codebase-memory-mcp` (project
`home-mikhil-shetty-Desktop-Files-sldcBuildingSoftware-AI-Assisted-Software-Development`,
~2.8k nodes / 7.7k edges). Graph first, file reads second. `auto_index` is **false** and must
stay false: several MCP servers run against one SQLite DB that tolerates a single writer, so
re-index only through the MCP `index_repository` tool, never the CLI, while a session is open.

- `search_graph(query=..., limit=15)` — **always pass `limit`**; the default is 200 and costs
  ~1.6k tokens per call.
- `get_code_snippet(qualified_name)` — exact symbol source. Cheaper and more precise than
  reading the file; `agent_core/cli.py` is ~7.5k tokens whole.
- `trace_path(function_name, mode=calls|data_flow)` — call chains instead of repeated greps.
- `search_code(pattern, mode="compact", limit=10)` — graph-ranked grep when you need text.
- `get_architecture(aspects=["overview"])` — structure; skip `file_tree`.
- `manage_adr(mode="sections")` — the ADR digest (0001–0010). It is a **convenience copy**:
  a graph rebuild wipes it. If it returns `[]`, re-register a condensed index of
  `docs/decisions/` through the **MCP tool** — never the CLI, which is not the DB's writer.

**Docs live in the graph too** (129 `.md` files, ~1,055 `Section` nodes = every heading).
Use them as a router, then read only the slab you need:

```
search_graph(label="Section", name_pattern=".*[Aa]pproval.*", limit=10)
query_graph("MATCH (s:Section) WHERE s.file_path = 'docs/status/backend-ui.md'
             RETURN s.name, s.start_line ORDER BY s.start_line")
sed -n '<start>,<next-start>p' docs/status/backend-ui.md
```

`Section` nodes carry the heading and its line number, not the body — that is exactly what
makes them cheap. Whole-file `Read` on a doc is the last resort, not the first move.

## Two ways work arrives here — follow the matching skill

| The request is… | Skill | Loop |
|---|---|---|
| A change of intent — scope, priority, who approves, what's true today | `/product-change` | place it in the right layer → write → refresh the bridge index |
| A change to the code | `/tech-change` | **docs → code → docs**, never code first |

`tech-change` is not advisory: read the doc slab that governs the file before editing it,
check the seam list (an ADR is required for `LLMClient`, the `db` router, the JSONL writer,
`codebase_map` scoring, the webhook adapters, the plugin contract, the orchestrator), then
close the loop with a dated `docs/status/` entry.

The `docs_sync` PostToolUse hook (`scripts/hooks/docs_sync_nudge.py`) names the doc sections
bound to each file you edit, sourced from the Phase C bridge index
(`.agent-docs-bridge.db`, rebuilt by `scripts/hooks/docs_bridge_refresh.py` on Stop). Treat
that list as the reconcile set, not as a suggestion.

## Conventions

- Don't add tests unless asked; do run the existing suite:
  `uv sync --extra dev --extra monitoring && uv run pytest`.
- Don't commit or push without being asked.
- Status docs are dated ledgers — append a dated entry, don't rewrite history; never re-argue
  a decision there, link to `docs/decisions/`.

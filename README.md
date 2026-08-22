# AI-Assisted Software Development

An agent platform for the software development lifecycle: agents that understand a codebase, predict the impact of changes, learn from incidents, and propose fixes — with humans kept in a governed approval loop.

## Current direction: Claude Code ecosystem wedge

The long-term vision is a multi-agent SDLC platform (full scope: [docs/vision/objective.md](docs/vision/objective.md), ~20 agents: [docs/README.md](docs/README.md)). That full platform is not the near-term build. The near-term priority is a **four-agent closed loop**, built on the **Claude Agent SDK** and distributed as a real, installable **Claude Code plugin** (`.claude-plugin/plugin.json` + `skills/`, per Anthropic's plugin spec) — no hosted dashboard, multi-tenant billing, or orchestration platform required to prove it. Plugin structure, local test/publish flow: [docs/status/current-implementation.md § Claude Code plugin structure](docs/status/current-implementation.md#claude-code-plugin-structure).

**Why this scope:** the broad platform vision competes directly with well-funded incumbents (Devin, Cursor, Sourcegraph, CodeRabbit) on their strongest ground. The differentiated, less-crowded angle is a governance/audit loop that connects past incidents to future changes — none of those tools close that loop. It's also the cheapest version to prove: no autonomous multi-step code generation, no hosted infra, and it reuses code that already exists in this repo.

**The loop:**

1. **Product Understanding** — repo knowledge substrate (business rules, architecture, history). Code: `agent_core/agents/product_understanding.py`. Graph engine: `tools/graphify/`, `scripts/graphify_to_codebase_map.py`.
2. **Change Impact Analysis** — blast-radius prediction on a PR diff. Code: `agent_core/agents/change_impact.py`.
3. **Incident Learning** — ingests postmortems, correlates root cause back to the responsible commit/PR via git history, and feeds Change Impact Analysis so it can cite past incidents on future PRs touching the same code. Code: `agent_core/agents/incident_learning.py`.
4. **Code Correction** — when Change Impact Analysis flags a risky change against a past incident, proposes the safeguard/fix as a PR rather than only warning. Code: `agent_core/agents/code_correction.py`.

**Target behavior:** a PR touching code involved in a past incident gets a comment like *"This touches the payment retry logic. Last time this changed, it caused a 3-hour outage (Nov 2024, [postmortem link]). Recommended: add an idempotency test before merge,"* followed by Code Correction opening a PR with that test.

**Deliberately out of scope for this wedge:** PR Review Agent (redundant with Change Impact's own PR comments for now), Feature Planning/Build (most crowded ground, highest reliability risk to build solo), all architecture/quality agents (Backend/Frontend/DB/DevOps/Infra — commoditized, linter-adjacent), and the full dashboard/orchestration/governance platform (`agent_monitoring/`, `agent_human/`) — that grows out of this wedge once it has real users, not before.

Full detail, status, and the connector list (what's built vs. what's needed): [docs/status/current-implementation.md](docs/status/current-implementation.md).

## Quick start (`agent-cli`)

Phase 0 shipped a local CLI (`agent-cli`) for Product Understanding + Change Impact Analysis. Its LLM step now runs on the Claude Agent SDK by default (no separate API key needed if the `claude` CLI is already logged in); set `AGENT_LLM_PROVIDER=fireworks` (or `openai`/`anthropic`) plus the matching API key to use the legacy direct-HTTP client instead:

```bash
uv pip install -e .
gh auth login
# Optional: only needed if using a legacy provider (AGENT_LLM_PROVIDER=fireworks/openai/anthropic)
export FIREWORKS_API_KEY=...

# One-time repo onboarding
uv run agent-cli deploy --repo-url https://github.com/dotnet/eShop --scan-root src

# Offline PR review
uv run agent-cli review \
  --pr-url https://github.com/you/eshop-fork/pull/1 \
  --repo-path ~/eshop-fork \
  --output pr-review-report.md
```

Runnability checklist: [specs/phase-0/implementation-status.md](specs/phase-0/implementation-status.md)

## Documentation

| Area | Location |
|------|----------|
| **Current priority, connectors needed** | [docs/status/current-implementation.md](docs/status/current-implementation.md) |
| **Full platform vision (long-term)** | [docs/vision/objective.md](docs/vision/objective.md) |
| **Near-term roadmap** | [docs/roadmap/implementation-plan.md](docs/roadmap/implementation-plan.md) |
| **All ~20 agent specs** | [docs/README.md](docs/README.md) → [docs/vision/components/](docs/vision/components/) |
| **Phase 0 specs & tasks** | [specs/](specs/) |
| **Product constitution templates** | [constitution/](constitution/) |
| **Composite GitHub Action** (legacy distribution model) | [github_action/](github_action/) |

## Repository layout

```
agent_core/            # CLI, agents (PU, CIA, PR Review, Deployment), pipeline — agent logic the plugin's skills call into
claude_plugin/         # Claude Code plugin (.claude-plugin/plugin.json + skills/) — all four skills implemented (product-understanding, change-impact, incident-learning, code-correction); not yet migrated to the Claude Agent SDK, see docs/status/current-implementation.md
agent_monitoring/      # Agent History Engine (JSONL audit) — deferred until the wedge has users
agent_human/           # Human in the loop layer — deferred until the wedge has users
github_action/         # Legacy Model A composite action (GitHub Actions distribution)
cloud_deployment/      # Legacy Model B cloud/serverless adapters (Azure Functions)
codeBaseKnowledgeGraph/ # VS Code extension prototype: cross-repo knowledge graph, git/build/IDE ingestion, REST context server. Exploratory — not currently wired into the wedge (tools/graphify covers Product Understanding's graph needs today).
scripts/               # bootstrap_repo.py, graphify conversion
specs/                 # Phase 0–1 spec plans and tasks
docs/                  # Vision, plans, flow charts, component requirements
tools/graphify/        # Vendored codebase-graph engine + a loose skill.md (graphify/skill.md). NOT a valid Claude Code plugin structure (no plugin.json/.claude-plugin/) — useful only as SKILL.md content reference, not a packaging pattern.
```

## Status

`agent-cli` path (Product Understanding, Change Impact Analysis, PR Review, Deployment): local workflows **fully runnable**; GitHub Actions / Azure Functions distribution **code-complete**, needs a live deploy to validate. Its LLM engine is now the Claude Agent SDK by default, with the legacy direct-HTTP `UnifiedLLMClient` (Fireworks/OpenAI/Anthropic) available as an opt-in fallback via `AGENT_LLM_PROVIDER`.

Claude Code ecosystem wedge: `claude_plugin/` has all four skills (`product-understanding`, `change-impact`, `incident-learning`, `code-correction`), code-complete and smoke-tested, wrapping the existing agents. `change-impact` and `code-correction` still shell out to `agent-cli` rather than running natively on the Agent SDK, but that CLI's own execution engine is now the Claude Agent SDK (see above). Nothing from this wedge has been committed to git yet. See [docs/status/current-implementation.md](docs/status/current-implementation.md) for the full connector list, plugin directory structure, and local test/publish flow.

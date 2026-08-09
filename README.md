# AI-Assisted Software Development

An agent platform for the software development lifecycle: agents that understand a codebase, predict the impact of changes, learn from incidents, and propose fixes — with humans kept in a governed approval loop.

## Current direction: Claude Code ecosystem wedge

The long-term vision is a multi-agent SDLC platform (full scope: [docs/objective.md](docs/objective.md), ~20 agents: [docs/README.md](docs/README.md)). That full platform is not the near-term build. The near-term priority is a **four-agent closed loop**, built on the **Claude Agent SDK** and distributed as a real, installable **Claude Code plugin** (`.claude-plugin/plugin.json` + `skills/`, per Anthropic's plugin spec) — no hosted dashboard, multi-tenant billing, or orchestration platform required to prove it. Plugin structure, local test/publish flow: [docs/current-implementation.md § Claude Code plugin structure](docs/current-implementation.md#claude-code-plugin-structure).

**Why this scope:** the broad platform vision competes directly with well-funded incumbents (Devin, Cursor, Sourcegraph, CodeRabbit) on their strongest ground. The differentiated, less-crowded angle is a governance/audit loop that connects past incidents to future changes — none of those tools close that loop. It's also the cheapest version to prove: no autonomous multi-step code generation, no hosted infra, and it reuses code that already exists in this repo.

**The loop:**

1. **Product Understanding** — repo knowledge substrate (business rules, architecture, history). Code: `agent_core/agents/product_understanding.py`. Graph engine: `tools/graphify/`, `scripts/graphify_to_codebase_map.py`.
2. **Change Impact Analysis** — blast-radius prediction on a PR diff. Code: `agent_core/agents/change_impact.py`.
3. **Incident Learning** — ingests postmortems, correlates root cause back to the responsible commit/PR via git history, and feeds Change Impact Analysis so it can cite past incidents on future PRs touching the same code. Not yet built.
4. **Code Correction** — when Change Impact Analysis flags a risky change against a past incident, proposes the safeguard/fix as a PR rather than only warning. Not yet built.

**Target behavior:** a PR touching code involved in a past incident gets a comment like *"This touches the payment retry logic. Last time this changed, it caused a 3-hour outage (Nov 2024, [postmortem link]). Recommended: add an idempotency test before merge,"* followed by Code Correction opening a PR with that test.

**Deliberately out of scope for this wedge:** PR Review Agent (redundant with Change Impact's own PR comments for now), Feature Planning/Build (most crowded ground, highest reliability risk to build solo), all architecture/quality agents (Backend/Frontend/DB/DevOps/Infra — commoditized, linter-adjacent), and the full dashboard/orchestration/governance platform (`agent_monitoring/`, `agent_human/`) — that grows out of this wedge once it has real users, not before.

Full detail, status, and the connector list (what's built vs. what's needed): [docs/current-implementation.md](docs/current-implementation.md).

## Quick start (legacy CLI path — still runnable)

Phase 0 shipped a local CLI (`agent-cli`) using a provider-agnostic LLM client, predating the Claude Agent SDK direction above. It remains runnable and is the current implementation of Product Understanding + Change Impact Analysis:

```bash
uv pip install -e .
gh auth login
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
| **Current priority, connectors needed** | [docs/current-implementation.md](docs/current-implementation.md) |
| **Full platform vision (long-term)** | [docs/objective.md](docs/objective.md) |
| **Near-term roadmap** | [docs/implementation-plan.md](docs/implementation-plan.md) |
| **All ~20 agent specs** | [docs/README.md](docs/README.md) → [docs/components/](docs/components/) |
| **Phase 0 specs & tasks** | [specs/](specs/) |
| **Product constitution templates** | [constitution/](constitution/) |
| **Composite GitHub Action** (legacy distribution model) | [github_action/](github_action/) |

## Repository layout

```
agent_core/            # CLI, agents (PU, CIA, PR Review, Deployment), pipeline — agent logic the plugin's skills call into
claude_plugin/         # NOT YET CREATED — the actual Claude Code plugin (.claude-plugin/plugin.json + skills/), see docs/current-implementation.md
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

Legacy CLI path (Product Understanding, Change Impact Analysis, PR Review, Deployment via `agent-cli`): local workflows **fully runnable**; GitHub Actions / Azure Functions distribution **code-complete**, needs a live deploy to validate.

Claude Code ecosystem wedge (Incident Learning, Code Correction, Claude Agent SDK integration, `claude_plugin/` packaging): **not yet started** — this is the current build priority. See [docs/current-implementation.md](docs/current-implementation.md) for the full connector list, plugin directory structure, and local test/publish flow.

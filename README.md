# AI-Assisted Software Development

A six-agent closed loop for the software development lifecycle, shipped as an installable
**Claude Code plugin** (`sdlc-agent-loop`), plus an optional monitoring/HITL backend and SPA.

The agents: **Product Understanding** → **Change Impact Analysis** → **Incident Learning** →
**Code Correction** → **Feature Planning** → **Feature Build**. Given a repo onboarded into the
platform, they read a diff, cite past incidents that touched the same code, propose a
test-validated safeguard PR, and can take a plain-language feature request all the way to a
self-checked draft PR — always as a proposal for a human to approve, never an auto-merge.

For scope, rationale, and the long-term vision, see [docs/](docs/README.md) — this README covers
only what's in the repo and how to run it.

## Install the plugin

```bash
# fastest iteration, local dir
claude --plugin-dir /path/to/AI-Assisted-Software-Development/claude_plugin

# or install it like a real plugin
/plugin marketplace add /path/to/AI-Assisted-Software-Development/claude_plugin
/plugin install sdlc-agent-loop
```

Then invoke a skill from any Claude Code session in a repo you've onboarded (see below):

```
/sdlc-agent-loop:product-understanding
/sdlc-agent-loop:incident-learning
/sdlc-agent-loop:change-impact
/sdlc-agent-loop:code-correction
/sdlc-agent-loop:feature-planning
/sdlc-agent-loop:feature-build
```

Each skill's `SKILL.md` describes exactly when Claude Code should reach for it (e.g.
"pre-merge blast-radius report for a diff", "user has an approved Feature Planning task file
and wants it implemented"), so in most cases you can just describe what you want in plain
language and the matching skill will trigger.

Full plugin layout, `plugin.json` rules, and the validate/publish flow:
[docs/status/plugin-packaging.md](docs/status/plugin-packaging.md).

## Prerequisites

- Python env with the repo installed: `uv pip install -e .`
- The target repo onboarded once via `agent-cli deploy` (produces `codebase-map.json` and
  `constitution/product/product-rules.md` — every skill needs these):

  ```bash
  uv run agent-cli deploy --repo-url https://github.com/you/your-repo --scan-root src
  ```
- No LLM API key needed — `product-understanding`/`incident-learning` never call an LLM, and
  `change-impact`/`code-correction`/`feature-planning`/`feature-build` reason natively in the
  calling Claude Code session (no nested subprocess call).
- `code-correction`/`feature-build` additionally need `gh` authenticated against the target
  repo (they open a draft PR) and a working test command for that repo.
- `incident-learning` needs an `incidents/<repo>/*.md` folder of postmortems to correlate
  against.

## `agent-cli` (headless / CI use)

The same agent logic is also callable directly, without a Claude Code session — used by CI,
the GitHub Actions / Azure Functions adapters, and the monitoring backend's run queue:

```bash
uv run agent-cli deploy --repo-url <url> --scan-root src   # onboard a repo once
uv run agent-cli context   --pr-url <pr>                    # Product Understanding + Incident Learning, deterministic
uv run agent-cli impact    --pr-url <pr>                    # Change Impact Analysis (LLM subprocess)
uv run agent-cli correct   --pr-url <pr>                    # Code Correction (LLM subprocess)
uv run agent-cli plan      "<feature request>"               # Feature Planning (LLM subprocess)
uv run agent-cli build     <task-file>                       # Feature Build (LLM subprocess)
```

## Monitoring backend + SPA (optional)

`agent_monitoring/` runs a FastAPI backend (run history, approval inbox, pre-apply HITL gate)
backed by SQLite or Postgres; `agent_monitoring/frontend/` is the React/Vite SPA that reads it.
See [docs/status/backend-ui.md](docs/status/backend-ui.md) for what's implemented and how to run
it — it's not required to use the plugin skills above.

## Repository layout

```
agent_core/        # agent logic (agent_core/agents/) + agent-cli — what the plugin's skills call into
claude_plugin/      # the Claude Code plugin: .claude-plugin/plugin.json + skills/ (six SKILL.md files)
agent_monitoring/   # run history, approval inbox, pre-apply HITL gate (FastAPI + SPA)
agent_human/        # human-in-the-loop layer used by agent_monitoring
cloud_deployment/   # Azure/GCP/AWS webhook adapters (GitHubWebhookHandler), serverless packaging
github_action/      # GitHub Actions composite action distribution
vscode_extension/   # VS Code extension
scripts/            # repo bootstrap, codebase_memory_to_codebase_map.py (graph -> codebase-map.json)
constitution/        # product-rules.md and other onboarded-repo output, plus templates
docs/               # architecture, decisions, status, roadmap, vision — see docs/README.md
specs/              # early phase spec plans and tasks
```

## Tests

```bash
uv sync --extra dev --extra monitoring
uv run pytest
```

## Documentation

Start at [docs/README.md](docs/README.md). Highlights:

| Question | File |
|---|---|
| What's true today / what's not built | [docs/status/not-built.md](docs/status/not-built.md) |
| Why this scope, what's next | [docs/status/direction-wedge.md](docs/status/direction-wedge.md) |
| How the system works | [docs/architecture/](docs/architecture/01-introduction-and-goals.md) |
| Who approves what | [docs/product/hitl-decision-model.md](docs/product/hitl-decision-model.md) |
| Why a design is the way it is | [docs/decisions/](docs/decisions/) |
| Long-term ~20-agent vision | [docs/vision/objective.md](docs/vision/objective.md) |

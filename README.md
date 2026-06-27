# AI-Assisted Software Development

Agent platform for constitution-aware PR review, change impact analysis, and repository onboarding. Phase 0 delivers local `agent-cli` workflows plus GitHub Action and Azure webhook scaffolds.

## Quick start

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
| **Architecture & components** | [docs/](docs/) — start at [docs/README.md](docs/README.md) |
| **Current implementation (diagrams)** | [docs/diagrams/](docs/diagrams/) · [docs/current-implementation.md](docs/current-implementation.md) |
| **Phase 0 specs & tasks** | [specs/](specs/) |
| **Product constitution templates** | [constitution/](constitution/) |
| **Composite GitHub Action** | [github_action/](github_action/) |

## Repository layout

```
agent_core/          # CLI, agents (PU, CIA, PR Review, Deployment), pipeline
agent_monitoring/    # Agent History Engine (JSONL audit)
agent_human/         # Human in the loop layer
github_action/       # Model A composite action
cloud_deployment/    # Cloud deployment adapters and serverless webhook handlers (Model B)
scripts/             # bootstrap_repo.py, graphify conversion
specs/               # Phase 0–1 spec plans and tasks
docs/                # Vision, plans, flow charts, component requirements
```

## Phase status

Phase 0 local workflows are **fully runnable**. Model A (GitHub Actions) and Model B (Azure Functions) are **code-complete** but need a live fork / cloud deploy to validate end-to-end. See [docs/current-implementation.md](docs/current-implementation.md) for spec-to-code mapping and mermaid diagrams.

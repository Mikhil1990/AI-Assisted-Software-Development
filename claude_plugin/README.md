# sdlc-agent-loop (Claude Code plugin)

Claude Code plugin distribution for the AI-Assisted-Software-Development closed loop.
See [../docs/current-implementation.md § Direction: Claude Code ecosystem wedge](../docs/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority)
for the full plan.

## Status

Two of the four planned skills are implemented, wrapping existing `agent_core` code:

| Skill | Wraps | Status |
|-------|-------|--------|
| `product-understanding` | `agent_core/agents/product_understanding.py` | ✅ implemented |
| `change-impact` | `agent_core/agents/product_understanding.py` + `agent_core/agents/change_impact.py` via `agent-cli impact` | ✅ implemented |
| `incident-learning` | new agent — postmortem ingestion + git correlation | ⬜ not yet built |
| `code-correction` | new agent — patch proposal PRs | ⬜ not yet built |

## Prerequisites

- Python env with the repo installed: from the repo root, `uv pip install -e .`
- Target repo onboarded via `uv run agent-cli deploy --repo-url <url>` (produces
  `codebase-map.json` and `constitution/product/product-rules.md`) — required by both
  skills.
- `FIREWORKS_API_KEY` (or another provider per `agent_core/cli_config.py`) set for the
  `change-impact` skill's LLM call. `product-understanding` alone needs no API key.

## Local dev/test loop

1. Fastest iteration — point Claude Code at this directory directly:
   ```bash
   claude --plugin-dir /path/to/AI-Assisted-Software-Development/claude_plugin
   ```
   Invoke skills as `/sdlc-agent-loop:product-understanding` or
   `/sdlc-agent-loop:change-impact`.
2. Test real install behavior:
   ```
   /plugin marketplace add /path/to/AI-Assisted-Software-Development/claude_plugin
   /plugin install sdlc-agent-loop
   ```
   Use `/reload-plugins` after live edits to `SKILL.md` files.
3. Before publishing, validate the manifest and file layout:
   ```bash
   claude plugin validate /path/to/AI-Assisted-Software-Development/claude_plugin
   ```

## Structure

```
claude_plugin/
├── .claude-plugin/
│   └── plugin.json              # marketplace metadata only
├── skills/
│   ├── product-understanding/
│   │   ├── SKILL.md
│   │   └── scripts/run_pu.py    # standalone runner, no LLM call
│   └── change-impact/
│       └── SKILL.md             # wraps `agent-cli impact`
└── README.md
```

`incident-learning/` and `code-correction/` will be added as their underlying agents
(`agent_core/agents/incident_learning.py`, `agent_core/agents/code_correction.py`) are
built.

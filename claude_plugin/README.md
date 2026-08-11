# sdlc-agent-loop (Claude Code plugin)

Claude Code plugin distribution for the AI-Assisted-Software-Development closed loop.
See [../docs/current-implementation.md § Direction: Claude Code ecosystem wedge](../docs/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority)
for the full plan.

## Status

All four skills are implemented:

| Skill | Wraps | Invocation | Status |
|-------|-------|-----------|--------|
| `product-understanding` | `agent_core/agents/product_understanding.py` | native (standalone script, no LLM) | ✅ implemented |
| `incident-learning` | `agent_core/agents/incident_learning.py` | native (standalone script, no LLM) | ✅ implemented |
| `change-impact` | `agent_core/agents/product_understanding.py` + `incident_learning.py` + `change_impact.py` | **native** — `agent-cli context` gathers data, this session writes the report | ✅ implemented |
| `code-correction` | the above + `agent_core/agents/code_correction.py` | **native** — `agent-cli context`/`apply-patch` do the deterministic parts, this session writes the patch | ✅ implemented |

`change-impact` and `code-correction` were rewritten (2026-08-12) from an earlier version
that shelled out to `agent-cli impact`/`agent-cli correct` as a subprocess — that spawned
a *second*, separate `claude` CLI process for the LLM reasoning step, with no access to
this conversation's context. They now use `agent-cli context` (diff + Product
Understanding + Incident Learning, deterministic, no LLM call) and `agent-cli apply-patch`
(apply/test/push/PR, deterministic, no LLM call) as thin git/filesystem helpers, while the
actual reasoning (the impact report, the patch) is done by the calling Claude Code session
itself — see each skill's `SKILL.md` for the exact instructions it follows.

`agent-cli impact`/`agent-cli correct` (the original subprocess-based commands) still
exist in `agent_core/cli.py` and remain the path used by CI/Model A/Model B (non-interactive
contexts with no Claude Code session to reason natively) and by the Agent Monitoring run
history/approval inbox, which the native skill path does not yet report into — see the
"Known gap" note in each skill's `SKILL.md`.

## Prerequisites

- Python env with the repo installed: from the repo root, `uv pip install -e .`
- Target repo onboarded via `uv run agent-cli deploy --repo-url <url>` (produces
  `codebase-map.json` and `constitution/product/product-rules.md`) — required by all
  four skills.
- No API key is needed for any skill: `product-understanding`/`incident-learning` never
  call an LLM, and `change-impact`/`code-correction` now reason natively in this session
  rather than calling one out-of-band.
- `code-correction` additionally needs `gh` authenticated for the target repo (to open
  the safeguard PR) and a working test command for that repo.

## Local dev/test loop

1. Fastest iteration — point Claude Code at this directory directly:
   ```bash
   claude --plugin-dir /path/to/AI-Assisted-Software-Development/claude_plugin
   ```
   Invoke skills as `/sdlc-agent-loop:product-understanding`,
   `/sdlc-agent-loop:incident-learning`, `/sdlc-agent-loop:change-impact`, or
   `/sdlc-agent-loop:code-correction`.
2. Test real install behavior:
   ```
   /plugin marketplace add /path/to/AI-Assisted-Software-Development/claude_plugin
   /plugin install sdlc-agent-loop
   ```
   Use `/reload-plugins` after live edits to `SKILL.md` files.
3. Before publishing, validate the manifest and file layout:
   ```bash
   claude plugin validate --strict /path/to/AI-Assisted-Software-Development/claude_plugin
   ```

## Structure

```
claude_plugin/
├── .claude-plugin/
│   └── plugin.json                    # marketplace metadata only
├── skills/
│   ├── product-understanding/
│   │   ├── SKILL.md
│   │   └── scripts/run_pu.py          # standalone runner, no LLM call
│   ├── incident-learning/
│   │   ├── SKILL.md
│   │   └── scripts/run_incident_learning.py  # standalone runner, no LLM call
│   ├── change-impact/
│   │   └── SKILL.md                   # uses `agent-cli context`; reasons natively
│   └── code-correction/
│       └── SKILL.md                   # uses `agent-cli context`/`apply-patch`; reasons natively
└── README.md
```

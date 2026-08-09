---
name: change-impact
description: "Use when the user wants a pre-merge blast-radius / impact report for a diff — uncommitted local changes, a branch vs a base branch, or an open PR on a fork. Runs Product Understanding then Change Impact Analysis and returns a Markdown report with severity, downstream API impact, and recommended actions. Requires the repo to be onboarded (codebase-map.json + product-rules.md); the LLM step runs on the Claude Agent SDK by default, so no separate API key is required if the `claude` CLI is already logged in."
disable-model-invocation: false
---

# Change Impact Analysis

Runs the Product Understanding → Change Impact Analysis pipeline
(`agent_core/agents/product_understanding.py` → `agent_core/agents/change_impact.py`)
against a git diff and produces a Markdown blast-radius report.

## Prerequisites

- The target repo must be onboarded: `codebase-map.json` and
  `constitution/product/product-rules.md` must exist (run `uv run agent-cli deploy
  --repo-url <url>` first if not).
- `agent-cli` must be installed in the environment running this skill: `uv pip install -e .`
  from the `AI-Assisted-Software-Development` repo root.
- By default the LLM step runs on the Claude Agent SDK (spawns the `claude` CLI) — no API
  key needed if that CLI is already authenticated (`claude login`), or set
  `ANTHROPIC_API_KEY`/`CLAUDE_AGENT_SDK_MODEL` to override. To use a legacy direct-HTTP
  provider instead (Fireworks/OpenAI/Anthropic), set `AGENT_LLM_PROVIDER=fireworks` (etc.)
  and the matching API key, e.g. `export FIREWORKS_API_KEY=...` (see
  `agent_core/cli_config.py` for the full resolution order — env vars take priority over
  `config/local.json`).

## Usage

Pick the mode that matches what the user wants analyzed, from inside the target repo
checkout (or pass `--repo-path`):

```bash
# Uncommitted local changes (diff vs HEAD)
uv run agent-cli impact --local --repo-path /path/to/repo --output impact-report.md

# A local branch vs a base branch (e.g. still on main, comparing a feature branch)
uv run agent-cli impact --base main --head test/breaking-change --repo-path /path/to/repo

# An open PR on the fork, via gh
uv run agent-cli impact --pr 3 --repo-path /path/to/repo

# Dry run first to sanity-check the diff/file resolution before spending an LLM call
uv run agent-cli impact --local --repo-path /path/to/repo --dry-run
```

If the user hasn't said which diff they mean, ask (uncommitted changes? a specific
branch/PR?) rather than guessing — `--local` and `--base main` produce very different
diffs.

## What happens

1. Resolves the diff (`agent_core/git_context.resolve_impact_diff`) and the list of
   modified files.
2. If no diff is found, prints resolution help (`format_no_diff_help`) and stops —
   don't retry blindly, tell the user what it tried.
3. Runs `ProductUnderstandingAgent` to scope the dependency graph + product rules to the
   modified files (same logic as the `product-understanding` skill).
4. Runs `IncidentLearningAgent` to correlate any postmortems in `<repo-path>/incidents/*.md`
   against the modified/related files (same logic as the `incident-learning` skill; a
   no-op if that folder doesn't exist).
5. Runs `ChangeImpactAnalysisAgent`, which calls the configured LLM once with the diff +
   PU context + matched past incidents, and returns a Markdown report with these required
   sections: Summary, Severity (🔴/🟡/🟢), Downstream API Impact, Database/Schema Impact,
   Affected Files, Recommended Actions. When a past incident's root-cause files overlap the
   diff, the report cites it by title/date and can raise severity.
6. Writes the report to `--output` (default `impact-report.md`, relative to `--repo-path`
   unless absolute) and prints it.

## Output

Surface the report to the user directly (it's already formatted Markdown) rather than
re-summarizing it — the severity markers and section headings are meant to be read as-is.
Mention the saved file path so the user can find it afterward. If the report cites a past
incident, offer the `code-correction` skill as the follow-up ("want me to propose a
safeguard PR for that?") rather than opening one unprompted.

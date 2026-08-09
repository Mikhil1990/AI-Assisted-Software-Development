---
name: code-correction
description: "Use when a change-impact review has flagged a diff against a past incident and the user wants a safeguard proposed as a PR, not just a warning — e.g. 'can you fix this' / 'open a PR for that idempotency test' after a change-impact report cites an incident. Runs the full Product Understanding -> Incident Learning -> Change Impact -> Code Correction pipeline and only opens a PR if a caller-supplied test command passes on the generated patch. Requires the repo to be onboarded and a working test command for the target repo; the LLM step runs on the Claude Agent SDK by default, so no separate API key is required if the `claude` CLI is already logged in."
disable-model-invocation: false
---

# Code Correction

Runs the closed loop (`agent_core/agents/product_understanding.py` ->
`agent_core/agents/incident_learning.py` -> `agent_core/agents/change_impact.py` ->
`agent_core/agents/code_correction.py`) against a diff and, when a past incident is
implicated, proposes a minimal safeguard patch (usually a regression test) as a PR —
gated on a sandbox test run passing first. This agent never merges; it only proposes.

## Prerequisites

- The target repo must be onboarded: `codebase-map.json` and
  `constitution/product/product-rules.md` must exist (`uv run agent-cli deploy
  --repo-url <url>` if not), and it needs an `incidents/*.md` postmortem folder for
  there to be anything to correlate against (see the `incident-learning` skill for
  the postmortem format).
- `agent-cli` must be installed (`uv pip install -e .` from the
  `AI-Assisted-Software-Development` repo root) and `gh` authenticated for the target repo.
- By default the LLM step runs on the Claude Agent SDK (spawns the `claude` CLI) — no API
  key needed if that CLI is already authenticated. To use a legacy direct-HTTP provider
  instead, set `AGENT_LLM_PROVIDER=fireworks` (etc.) and the matching API key (see
  `agent_core/cli_config.py` for provider/config resolution).
- A test command that actually validates the target repo (e.g. `dotnet test`, `pytest -q`,
  `npm test`). Without `--test-command`, the agent generates the patch but refuses to
  apply/commit/PR it — ask the user for the right test command if they haven't given one.

## Usage

```bash
# Preview only: generate the patch, don't touch the repo or open a PR
uv run agent-cli correct --local --repo-path /path/to/repo --dry-run

# Full run: apply on a new branch, run tests, open a PR only if they pass
uv run agent-cli correct --local --repo-path /path/to/repo --test-command dotnet test

# Against a specific branch/PR instead of local uncommitted changes
uv run agent-cli correct --base main --head test/breaking-change --repo-path /path/to/repo --test-command pytest -q
uv run agent-cli correct --pr 3 --repo-path /path/to/repo --test-command pytest -q
```

If the user hasn't said which diff they mean or what the test command is, ask rather
than guessing — a wrong test command can either falsely block a good patch or (worse)
let a broken one through as a "passing" PR.

## What happens

1. Resolves the diff and modified files, same as `change-impact`.
2. Runs `ProductUnderstandingAgent` then `IncidentLearningAgent`. If no postmortems in
   `incidents/*.md` match the diff, it stops here (`No past incidents implicated by
   this diff; nothing to correct.`) — this agent only acts when there's a concrete past
   incident to address, not on generic risk.
3. Runs `ChangeImpactAnalysisAgent` for the blast-radius report (also printed).
4. Runs `CodeCorrectionAgent`:
   - Calls the LLM once with the diff + impact report + matched incidents, asking for a
     minimal unified diff (usually a regression test) plus an explanation.
   - `--dry-run`: prints the proposed patch and explanation, stops there.
   - Otherwise (requires `--test-command`): creates a `code-correction/<timestamp>`
     branch, applies the patch (`git apply --check` first), runs the test command in the
     repo root, and only if it exits 0 does it commit, push, and `gh pr create` — with a
     PR body citing the incident(s), the impact report, and confirming tests passed.
     Always returns to the original branch afterward, whether or not a PR was opened.
   - If the patch doesn't apply, tests fail, or push/PR creation fails, no PR is opened —
     the failure reason is in `status`/`detail`, and locally the repo is left on the
     original branch (the failed attempt branch/commit may remain locally for inspection).

## Output

Report the outcome plainly: whether a PR was opened (give the URL), or why not (patch
didn't apply, tests failed — show the tail of test output, or no incident was matched).
Never claim a fix was "applied" or "merged" — this agent only proposes; a human approves
and merges.

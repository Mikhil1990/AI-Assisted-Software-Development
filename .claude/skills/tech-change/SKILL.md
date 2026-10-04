---
name: tech-change
description: Implement a change to this repo's code with docs kept in sync — the docs -> code -> docs loop. Use for any request that edits source under agent_core/, agent_monitoring/, cloud_deployment/, claude_plugin/, vscode_extension/, or scripts/. Triggers on "implement", "add support for", "fix", "refactor", "wire up", "make X do Y", "build the", or any bug report against this repo's behaviour.
---

# Tech change — docs, then code, then docs

Three phases, in order. Phase 1 is not optional: the doc says what the code is *supposed*
to do, and changing code first means discovering the contradiction after the work.

## Phase 1 — Docs first (before any edit)

1. **Find the contract.** For each file you expect to touch:
   ```
   search_graph(query="<symbol or behaviour>", limit=15)
   get_code_snippet("<qualified_name>")      # exact source, not the whole file
   ```
   and the doc side:
   ```
   search_graph(label="Section", name_pattern=".*<topic>.*", limit=10)
   sed -n '<start>,<next>p' <doc>
   ```
   `docs/architecture/blocks/<agent>.md` is the per-agent contract; `docs/status/` says
   what is actually true today. After you edit a file, the `docs_sync` hook names the doc
   sections bound to it — treat that list as the set you must reconcile.

2. **Check the seam list.** These are contracts, not implementation details. Touching one
   means an ADR in `docs/decisions/` plus a dated `docs/status/` entry:

   | File / area | Contract |
   |---|---|
   | `agent_core/models/client.py`, `cli_config.py` | ADR 0005 — agents depend on the `LLMClient` protocol, never a concrete client; provider choice stays config-only |
   | `agent_monitoring/db.py`, `db_sqlite.py`, `db_postgres.py` | ADR 0007 — router + mirrored signatures across both backends |
   | `agent_monitoring/history.py` | ADR 0009 — JSONL write must succeed; a DB failure is logged and swallowed |
   | `agent_core/context/codebase_map.py` | ADR 0006 — every number is deterministic; the LLM writes prose only |
   | `cloud_deployment/agent_serverless/adapters/*` | one cloud-agnostic `GitHubWebhookHandler`; never fork agent logic per cloud |
   | `claude_plugin/skills/*/SKILL.md` | ADR 0008 — plugin contract; bump `plugin.json` and re-run `claude plugin validate --strict` |
   | `agent_core/orchestrator.py` | `RepoLock` serializes git-mutating work per repo |
   | `agent_core/context/context_bus.py` | shared pydantic payload — a new required field breaks deserialization of every stored run context |
   | `agent_core/cli/native.py::cmd_context` / `cmd_plan_context` / `cmd_apply_patch` | output shape is parsed by `change-impact`, `code-correction`, `feature-planning`, `feature-build` in every installed plugin |
   | `agent_core/sandbox.py` | the only boundary around target-repo test commands; loosening network/rlimits changes every run's security posture |

   No agent logic may assume the `claude` CLI is present — that rule outranks convenience.

3. **State the delta, then fix the doc if it is now wrong.** One or two sentences: what the
   doc currently promises, what this change makes true instead. If they differ, edit the doc
   **now**, not after the code. If they agree, say so and move on.

## Phase 2 — Code

- Match the surrounding code: same naming, same comment density, same idiom. New concepts
  earn a comment; restating the line does not.
- Reuse the existing seam rather than adding a parallel path (`apply_and_propose_patch()`,
  the `db` router, `GitHubWebhookHandler`, `SecretResolver`, `run_test_command()`).
- **Do not add tests unless asked.** Run only the related tests, once, at the end: find the
  test files that import or exercise what you changed (`grep -rl <changed module> tests`) and run
  `uv run pytest <those files>`. Run the whole suite only when the owner asks.
- If tests fail, report the failure with its output. Never describe unverified work as done.

## Phase 3 — Docs again (close the loop)

1. **The per-agent block doc** (`docs/architecture/blocks/`) if observable behaviour, inputs,
   or `ContextBus` outputs changed.
2. **Exactly one dated entry in `docs/status/`** ([ADR 0066](../../../docs/decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md))
   — the sub-page that owns the topic (`connectors.md`, `plugin-packaging.md`) or this session's
   stream ledger, not both, and not the index. Append; never rewrite an older entry.
   **`direction-wedge.md` only if direction changed** — a build event is not a direction change.
3. **An ADR** if step 2 of Phase 1 said so. Link the status entry to it instead of repeating
   the reasoning.
4. **Runtime flows:** `map/03-runtime-flows.md` if the wiring changed;
   `architecture/06-runtime-view.md` **only** if a scenario's story changed (a new participant,
   a reordered gate, a different outcome). Rewiring that leaves the story intact touches `map/03`
   alone.
5. **Never hand-edit build status.** `not-built.md`, `specs/README.md`, `unit-catalog.md`,
   `CLAUDE.md` §8 and `architecture/09`'s ADR table are generated between
   `<!-- BEGIN/END GENERATED -->` markers. To move something out of "not built", edit the
   spec-plan's `**Status:**` line and run `uv run python scripts/spec_status_rollup.py`
   (the Stop hook also runs it in `--check` mode).

## Ask only what changes the work

At most two questions, before starting:

- **When the request is a symptom, not a spec** ("Feature Build is flaky"): ask for the
  failing invocation or the observed vs. expected output. Do not guess at a repro.
- **When two seams could carry the change** (e.g. new storage vs. new field on an existing
  table): name the two options in one line each, recommend one, and proceed on the
  recommendation unless told otherwise.

Everything else — file placement, naming, which test command — is answered by this repo's
conventions. Decide and move.

## Never

- Commit or push unless asked.
- Run `codebase-memory-mcp cli index_repository` while a Claude session is live — two
  writers corrupt the graph DB. `auto_index` is false and stays false — re-index only
  through the MCP `index_repository` tool, never the CLI.
- Leave code changed and its doc section untouched without saying which doc you judged
  unaffected, and why.

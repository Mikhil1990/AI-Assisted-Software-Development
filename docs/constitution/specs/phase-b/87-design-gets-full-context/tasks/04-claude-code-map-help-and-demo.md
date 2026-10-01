# Task 04 — Claude Code gets the same repo docs; map, help, and the demo (closes the spec)

**Spec:** [phase-b/87](../spec-plan.md) · VD9 · contract rows A12, N4, N8, A13 · session B · no migration

## ⚠️ Before you start

- `tasks/03`'s criteria are verified and logged.
- Read VD9.
- `plan-context` / `context` **call `tasks/02`'s `render_run_inputs`**. They never get a second slicer,
  and their existing output keys do not change.
- The demo runs on app.vyomgrid.com **after a deploy the owner asks for** (K8). Do not push to deploy
  on your own.
- CLAUDE.md's generated tables are not hand-edited.
- No new test (K7). No commit (K8).

## Steps

1. `agent_core/cli/native.py`:
   - When `_fetch_runtime_context` returns a bundle, `cmd_plan_context` and `cmd_context` call
     `render_run_inputs(bundle, phase="plan-context", source="api")`.
   - Their output gains VD9's keys: `repo_docs`, `repo_docs_pages`, `feature_brief`, `intake_answers`,
     `dossier_learnings`, `session_digests`, `context_version`, `context_manifest`.
   - With no bundle, these keys are absent, and the output is byte-for-byte as today.
2. `claude_plugin/skills/feature-planning/SKILL.md` (`:74-77`) and
   `claude_plugin/skills/feature-build/SKILL.md` (`:107`):
   - Add `--repo-connection-id <id> --dossier-id <id>` to the documented call when the developer has
     them, and say where to find them (VD9).
   - Tell the session to read `repo_docs` and cite page keys as the hosted Design prompt does (VD11).
   - Bump the plugin version once in `claude_plugin/.claude-plugin/plugin.json`.
   - Run `claude plugin validate --strict claude_plugin`.
3. `map/`:
   - `03-runtime-flows.md`: the Design / level-2 flows gain the "load run inputs" step before Product
     Understanding.
   - `04-data-contracts.md`: the bundle's four new keys, `feature_spec.payload.context_manifest`,
     `PlanSubmissionRequest.context_manifest`, and dossier meta `run_inputs_error`.
   - `05-surface-map.md`: `plan-context` / `context`'s new output keys.
   - `02-module-graph.md`: `agent_core/cli/run_inputs.py`.
4. Help: in `docs/help/local-setup-and-integration-qa.md`, add a short "Your repo docs in Claude Code"
   paragraph: pass the two ids to `plan-context`. Then run
   `uv run python scripts/render_help_docs.py --write`.
5. Flip the spec's Status line to `built` only if every criterion of `tasks/01`–`04` is recorded as
   verified in the implementation log. Otherwise name the unverified ones in the Status line.

## Evaluation Criteria

1. **(A12)** Run `AGENT_PLATFORM_PAT=<PAT> uv run agent-cli plan-context --repo-path <checkout>
   --repo-connection-id <id> --dossier-id <id>` against the stack the demo uses. It prints JSON whose
   `repo_docs_pages` equals the page keys the Design panel's repo-docs row counted on the same request
   (A6), and whose `context_version` is non-empty. Paste both into the log.
2. **(N4)** `git diff --stat` for this spec shows no change to `agent_core/cli/qe_draft.py` or
   `agent_core/cli/pr_goal_review.py`. On the demo request, one test-plan draft (`qe-draft`) runs and its
   draft appears on the request page as before.
3. **(N8)** The owner's full run of `uv run pytest` reports passed ≥ 691. Record the real output.
4. `claude plugin validate --strict claude_plugin` exits `0`.
   `uv run python scripts/render_help_docs.py --check` exits `0`.
   `uv run python scripts/render_agent_rules.py --check` exits `0`.
5. Each `grep` returns at least one line:
   - `grep -n "run_inputs" docs/constitution/product/map/0[2345]-*.md` in each of the four files;
   - `grep -n "context_manifest" docs/constitution/product/map/04-data-contracts.md`.
6. **(A13) Demo, watched by the owner.** Shown on: app.vyomgrid.com → the request page → Design step,
   plus `plan-context` in a developer's Claude Code. Walk:
   1. open a request with a brief, an answered intake question and one learning;
   2. sign section 12;
   3. the Design run finishes;
   4. the Design step shows all seven inputs with a source and size, none blank;
   5. the spec cites at least one repo-docs page and one learning;
   6. on a repo with no repo-docs set, the panel shows `repo docs — none: not generated yet` and the run
      still finishes;
   7. `plan-context` with the request's ids shows `repo_docs`.

   Record the result as a demo row in request 06's *Checks and corrections* table, in the owner's words.

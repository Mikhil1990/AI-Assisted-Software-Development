# R8 · tasks/01 — pipeline_query interface + GitHub Actions adapter + DevOpsAgent

## ⚠️ Before you start

- Unit **R7** (`phase-b/22`) merged — `agent_core/cloud_ops/proposal.py::ChangeProposal`, the
  SRE/Ops gate, `post_cloud_proposal`, `tests/agent_core/test_cloud_query_readonly.py`.
- Read: `agent_core/integrations/github_api.py` + `github_app.py` (how the App token is obtained
  and used for reads); R7's `ChangeProposal` + `agent-cli infra-propose` structure;
  `agent_core/agents/registry.py`.
- **Freeze the `pipeline_query` interface in this task.** `tasks/02` must fit Azure + AWS to it
  without changing signatures. Design `list_pipelines` / `recent_runs` return types to be
  system-neutral now.
- Record `uv run pytest` baseline. K7: the acceptance tests below are criteria, not net-new
  coverage — no others without asking.

## Steps

1. **`agent_core/integrations/pipeline_query.py`** — system-neutral dataclasses `Pipeline(id, name,
   system, source_ref)` and `PipelineRun(id, pipeline_id, status, conclusion, started_at,
   head_sha, url)`. `list_pipelines(system, ctx) -> list[Pipeline]` and `recent_runs(system,
   pipeline_id, ctx, limit=20) -> list[PipelineRun]`, dispatch on `system`; `raise ValueError` for
   an unimplemented system (`azure`, `aws` land in `tasks/02`).
2. **GitHub Actions adapter** (in the same file or `pipeline_query_github.py`) — workflows via
   `GET /repos/{owner}/{repo}/actions/workflows`, runs via `GET
   /repos/{owner}/{repo}/actions/workflows/{id}/runs`. Reuse the App-token path from `github_app.py`.
   Read-only.
3. **`agent_core/agents/devops.py::DevOpsAgent(BaseAgent)`** — `execute(context)` narrates
   `context.pipelines` + `context.pipeline_runs`, answering `context.pipeline_question` if present;
   cloud/system-agnostic prompt vocabulary. `propose_rerun(run, system) -> ChangeProposal` — builds
   the re-run proposal per VD3 (literal `commands`, a read-only `expected_check`, a `rollback`
   note).
4. **`agent-cli pipeline-audit --system {github,azure,aws} [--question <t>] [--dry-run]`** — resolve
   ctx → `list_pipelines` + `recent_runs` → `DevOpsAgent.execute` → `create_audit_report(kind=
   "pipeline")` (skip on `--dry-run`).
5. **`agent-cli pipeline-rerun-proposal --system <s> --run <id> [--dry-run]`** — read the run →
   `DevOpsAgent.propose_rerun` → print the Markdown → `post_cloud_proposal` → SRE/Ops gate (skip
   hosted call on `--dry-run`).
6. **Registry files** — `claude_plugin/skills/devops/SKILL.md`,
   `docs/architecture/blocks/devops.md`; `_HITL_ROWS["devops"]` (the re-run gate row — add the HITL
   doc line if absent).
7. **Extend `tests/agent_core/test_cloud_query_readonly.py`** to scan `pipeline_query*.py` for the
   mutation/trigger regex (`dispatch|start_pipeline_execution|run rerun|az pipelines run|POST`).
8. **map/** — `map/02` (`pipeline_query`, `agents/devops.py`), `map/01` (DevOps feature row),
   `map/05` §1 (`pipeline-audit`, `pipeline-rerun-proposal`), `map/03` (the pipeline read + re-run
   flow).

## Evaluation Criteria

1. `agent-cli pipeline-audit --system github --question "which pipelines failed" --dry-run`
   (`pipeline_query` monkeypatched to a fixture of 2 pipelines, one with a failed run) → exit 0;
   narration names both pipelines and identifies the failed run; no `audit_reports` row.
2. Without `--dry-run` → one `audit_reports` row `kind="pipeline"`.
3. `agent-cli pipeline-rerun-proposal --system github --run 12345 --dry-run` → a `ChangeProposal`
   whose `commands == [["gh","run","rerun","12345"]]` and whose `expected_check` is a read-only
   `gh run view` — printed, no hosted call.
4. Non-`--dry-run` → `post_cloud_proposal` called once, one `pending` approval `assigned_to` the
   SRE/Ops slot.
5. `agent-cli pipeline-audit --system azure` → a clean "not implemented until R8 tasks/02" error
   (exit non-zero), **not** a traceback.
6. `grep -rnE "dispatch|start_pipeline_execution|run rerun|az pipelines run|codepipeline|POST"
   agent_core/integrations/pipeline_query*.py agent_core/agents/devops.py` → the only hits are
   inside `ChangeProposal.commands` list literals / prompt text, never a call the code makes.
7. `test_cloud_query_readonly.py` now also fails if a trigger verb is added to `pipeline_query.py`
   (verify + revert).
8. Registry: `get_agent_registry()` includes `devops` with non-null `skill_path` + `blocks_path`.
9. `uv run pytest` → baseline + acceptance tests, no regression · `claude plugin validate --strict`
   exit 0.

## Where tasks/02 picks up

The Azure Pipelines and AWS CodePipeline adapters, to the frozen `pipeline_query` interface; the
grep test already covers them; auth-scope docs.

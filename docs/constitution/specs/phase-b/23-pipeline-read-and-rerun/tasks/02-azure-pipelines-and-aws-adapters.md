# R8 · tasks/02 — Azure Pipelines + AWS CodePipeline adapters (same frozen interface)

## ⚠️ Before you start

- `tasks/01` merged: the `pipeline_query` interface is frozen, the GitHub Actions adapter +
  `DevOpsAgent` + both CLI verbs work, the grep test covers `pipeline_query*.py`.
- Read: `agent_core/integrations/ado_boards.py` (the ADO REST pattern + auth); R6's AWS credential
  resolution (`aws_resource_query.py`); `tasks/01`'s `Pipeline` / `PipelineRun` dataclasses.
- **If Azure or AWS cannot be expressed in the frozen interface, stop and raise it** — do not fork
  `list_pipelines` / `recent_runs` per system.
- Record `uv run pytest` baseline.

## Steps

1. **Azure Pipelines adapter** — `GET {org}/{project}/_apis/build/definitions?api-version=7.1` →
   `Pipeline`; `GET .../_apis/build/builds?definitions={id}` → `PipelineRun`. Auth via the tenant's
   ADO credential (same resolution as the ticketing path); if that credential lacks Build read
   scope, raise a named error naming the scope. Read-only.
2. **AWS adapter** — `codepipeline list_pipelines` → `Pipeline`; `codepipeline
   list_pipeline_executions` → `PipelineRun`. Credential = R6's `AGENT_AWS_*` / tenant store
   (`ReadOnlyAccess` covers it). Lazy `boto3` import → `uv sync --extra aws-mgmt`. Read-only.
3. **`DevOpsAgent.propose_rerun`** — add the per-system re-run command text: Azure
   `["az","pipelines","run","--id","<id>"]`, AWS
   `["aws","codepipeline","start-pipeline-execution","--name","<pipeline>"]`. Still a proposal only.
4. **Docs** — `cloud_deployment/README.md`: the required read scope per CI system (GitHub App
   Actions:read, ADO Build:read, AWS `ReadOnlyAccess`); note AWS defaults to CodePipeline (CodeBuild
   is an additive adapter if a customer needs it).
5. **map/** — `map/05` §5 (the ADO Build scope, `AGENT_AWS_*` reused), `map/02` (the two adapters).
6. Append the phase-b implementation-log + `docs/status/deployment.md` entries.

## Evaluation Criteria

1. `agent-cli pipeline-audit --system azure --dry-run` (ADO REST stubbed, 1 definition + 2 builds)
   → exit 0; narration names the definition and the latest build's status. Same for `--system aws`
   (`boto3` client stubbed).
2. `agent-cli pipeline-rerun-proposal --system azure --run <id> --dry-run` → `ChangeProposal.commands
   == [["az","pipelines","run","--id","<id>"]]`; `--system aws` →
   `[["aws","codepipeline","start-pipeline-execution","--name","<p>"]]`.
3. Both adapters implement the frozen interface — `list_pipelines` / `recent_runs` signatures
   unchanged from `tasks/01` (`git diff` on the interface definition is empty).
4. `grep -rnE "start_pipeline_execution|start-pipeline-execution|az pipelines run|create_|update_|delete_"
   agent_core/integrations/pipeline_query*.py` → hits only inside `ChangeProposal.commands` literals
   / prompt strings, never a `boto3` / REST call the adapter makes.
5. `test_cloud_query_readonly.py` covers the two new adapters and fails on an injected trigger verb.
6. `uv run python -c "import agent_core.integrations.pipeline_query"` → exits 0 without `boto3`
   installed (lazy import).
7. `uv run pytest` → baseline + acceptance tests, no regression · `claude plugin validate --strict`
   exit 0.

## Not verified (state plainly)

- A read against a real Azure DevOps org or AWS account — no customer credential. Adapters are
  structurally checked and stub-tested only.

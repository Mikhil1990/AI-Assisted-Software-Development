# R9 · tasks/01 — `DevOpsAgent.author_pipeline` + `agent-cli pipeline-author`

## ⚠️ Before you start

- Unit **R8** (`phase-b/23`) merged — `DevOpsAgent`, `pipeline_query`,
  `agent_core/cloud_ops/proposal.py::ChangeProposal`, the SRE/Ops gate, `post_cloud_proposal`.
- Read: R8's `DevOpsAgent` + `propose_rerun` (the pattern to mirror); `agent_core/integrations/
  github_pr.py`; the D1 `Section` entity / `baseline_deriver.py` (how a §07 section is fetched, if
  present).
- Record `uv run pytest` baseline. K7: acceptance tests only, no net-new coverage without asking.

## Steps

1. **`DevOpsAgent.author_pipeline(repo_root, system, section_07=None) -> ChangeProposal`** —
   inspect the repo for its build signal: test command (`pytest` / `pyproject`/`tox`; `package.json`
   `scripts.test`), language/runtime, lint/build scripts, a `Dockerfile`. If `section_07` text is
   given, pass it to the LLM as deploy-intent context. Prompt: produce a **valid** pipeline
   definition for `system` that checks out, sets up the runtime, runs the repo's **real** test
   command, and builds — no step for a tool the repo does not use (VD2). Return a `ChangeProposal`
   with `iac_patch` = the new file, `commands` = the human enable step, `rationale` naming what was
   inferred and any gap.
2. **Per-system output file** — GitHub: `.github/workflows/<name>.yml`. Azure:
   `azure-pipelines.yml`. AWS: `buildspec.yml` + a short CloudFormation/CDK snippet + console
   steps in `rationale`/`commands`.
3. **`agent-cli pipeline-author --system {github,azure,aws} [--repo-path .] [--section-07 <path>]
   [--open-pr] [--dry-run]`** — resolve ctx → `pipeline_query.list_pipelines` (warn if one already
   exists) → `DevOpsAgent.author_pipeline` → print the Markdown + the `iac_patch` → `--open-pr`
   opens a **draft** PR via `github_pr.py` → `post_cloud_proposal` → SRE/Ops gate. `--dry-run`:
   print only.
4. **YAML validity check** — before emitting, parse the generated definition with `yaml.safe_load`;
   on failure, re-prompt once, then emit with a clear "INVALID — needs hand-fixing" banner rather
   than silently shipping broken YAML.
5. **map/** — `map/05` §1 (`pipeline-author`), `map/01` (DevOps feature row extended), `map/03`
   (the authoring flow), `map/02` if a new helper module is added.
6. **D4 / D5 seam notes** — one paragraph each in `docs/architecture/blocks/devops.md`: R9 produces
   §07 content that D4's sign-off ratifies; R9's `section_07=None` path is the greenfield entry D5
   composes with.
7. Append the phase-b implementation-log + `docs/status/deployment.md` entries.

## Evaluation Criteria

1. `agent-cli pipeline-author --system github --repo-path <this repo> --dry-run` (agent LLM stubbed
   to a canned proposal, or run live if creds available) → exit 0; the emitted
   `.github/workflows/*.yml` is valid YAML (`yaml.safe_load` succeeds) and its test step invokes
   `uv run pytest` (this repo's real test command), **not** `npm test`.
2. `--system azure` → a valid `azure-pipelines.yml`; `--system aws` → a `buildspec.yml` + a note on
   the CodePipeline console/IaC steps.
3. `--open-pr` (stubbed git) → `github_pr.py` called with `draft=True` on a fresh branch; no push to
   an existing branch, no merge.
4. Non-`--dry-run` → `post_cloud_proposal` called once; one `pending` approval `assigned_to` the
   SRE/Ops slot.
5. `grep -rnE "\b(deploy|create)\b|az pipelines create|start-pipeline|--deploy|--apply"
   agent_core/agents/devops.py <the pipeline-author CLI path>` → hits only inside `ChangeProposal`
   list literals / prompt text, never a call the code makes; there is no `--deploy`/`--apply` flag.
6. A repo fixture with an unclear build → the proposal's `rationale` says so and the pipeline is a
   minimal checkout+test skeleton, not an invented toolchain.
7. `uv run pytest` → baseline + acceptance tests, no regression · `claude plugin validate --strict`
   exit 0.

## Not verified (state plainly)

- The authored pipeline actually running in a CI system — out of scope by design (authoring only).
  Validity is checked structurally (`yaml.safe_load` + the test command matches the repo).

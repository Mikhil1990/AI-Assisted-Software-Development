# Spec Plan: New-Pipeline Authoring (unit R9)

**Status:** `built` · 2026-08-30 · unit R9 · tests 233 → 239 · Mode B complete (`tasks/01`), decisions [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD3, no new seam. `DevOpsAgent.author_pipeline(repo_root, system, section_07)` — `_detect_build` reads the repo's real build (pyproject/pytest/uv, `package.json` `scripts.test`, ruff, Dockerfile — VD2), `_render_pipeline` emits the definition deterministically as a dict → `yaml.safe_dump` (always valid YAML; undetermined build ⇒ checkout+test skeleton + rationale note, not a guess); LLM only refines `rationale`. `ChangeProposal.iac_patch` = the new file (`.github/workflows/ci.yml` / `azure-pipelines.yml` / `buildspec.yml`), `commands[]` = the human enable step (empty for GitHub; `az pipelines create` / `aws codebuild create-project` text for Azure/AWS). `agent-cli pipeline-author` (`--system` + `--repo-path`/`--section-07`/`--open-pr`/`--dry-run`) → `--open-pr` = **draft** PR via `github_pr.open_draft_pr` → `post_cloud_proposal` → R7's `cloud_change` SRE/Ops gate. **No `--deploy`/`--apply` flag** (VD3). `map/0{1,2,3,5}` reconciled; D4/D5 seams in `blocks/devops.md`. **Unverified:** the authored pipeline actually running in a CI system (out of scope — authoring only); no real CI account.
**Phase:** B — platform hardening (unit R9, Track C, `deployment` stream)
**Inherits:** unit **R8** (`phase-b/23`) — `agent_core/agents/devops.py::DevOpsAgent`, `pipeline_query` (to check what already exists), `ChangeProposal` + the SRE/Ops gate (**org-scoped, [ADR 0063](../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)**, built in R7) + `post_cloud_proposal`. Also `agent_core/integrations/github_pr.py` (draft-PR emission), the R6 read-only boundary.
**Boundary:** [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §1 — **authoring only.** The agent drafts a pipeline definition; a human reviews and a human deploys it. The platform never runs a deploy.
**Pairs with:** unit **D4** (the §07 Deployment View sign-off the authored pipeline is content for) and unit **D5** (greenfield — a project with no pipeline yet). Both are documented seams here, not dependencies.

---

## Problem

R8 reads and re-runs existing pipelines. The "deploy something new" case — a repo with no pipeline,
or a new deploy target — has no entry point that respects ADR 0057. R9 lets the DevOps agent
**author** a pipeline definition (a workflow / pipeline YAML) from the repo and the Deployment View
section, emit it as a draft PR, and stop.

## Existing System Fit

**Reused:**

- **R8** — `DevOpsAgent`, `pipeline_query.list_pipelines` (to detect that none exists / avoid
  duplicating one), `ChangeProposal` (the authored file + the "how to enable it" commands), the
  SRE/Ops gate.
- `agent_core/integrations/github_pr.py` — draft PR for the authored file.
- `agent_core/baseline_deriver.py` / the `Section` entity (unit D1, `phase-d/10`) — if a §07
  Deployment View section exists for the repo, it is an input to the draft. Absent ⇒ the agent uses
  the repo alone (and notes the missing section).
- The repo's own build signal — `pytest` / `package.json` scripts / a Dockerfile — as ground truth
  for what the pipeline must run.

**Added:**

- `DevOpsAgent.author_pipeline(repo_root, system, section_07=None) -> ChangeProposal`.
- `agent-cli pipeline-author --system {github,azure,aws} [--repo-path .] [--section-07 <path>] [--open-pr]`.

## Decisions

Product-shape: **[ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)**
§1 (authoring, never deploying), §4 (three systems).

### Verified Decisions

**VD1 — the output is a draft PR of the pipeline file + a "how to enable" note, nothing more.** The
`ChangeProposal.iac_patch` carries the new file (`.github/workflows/<name>.yml` /
`azure-pipelines.yml` / `buildspec.yml` + a CodePipeline note). `commands[]` is the
one-time enable step a human runs (e.g. "merge this PR"; for Azure/AWS, the `az pipelines create`
/ CodePipeline console step). `--open-pr` opens a **draft** PR. No `expected_check` that runs the
pipeline — the check is "the file is valid YAML and references the repo's real build."

**VD2 — the agent grounds the pipeline in the repo's actual build, not a template.** It inspects the
repo (test command, language, build/lint scripts, Dockerfile) and, if present, §07. It must not
emit a pipeline step for a tool the repo does not use. If it cannot determine the build, it says so
in `rationale` and emits a minimal checkout+test skeleton, not a guess.

**VD3 — never deploy, and no `--deploy` flag.** The proposal never includes a step the platform
runs. `pipeline-author` has no flag that creates the pipeline in the CI system. For Azure/AWS where
"author" could tempt an `az pipelines create` call, that command is **text in `commands[]`** for a
human. Adding a deploy path needs a new ADR (crosses ADR 0057).

---

## Functional Behavior

```
agent-cli pipeline-author --system github --repo-path . --section-07 docs/…/07-deployment-view.md --open-pr
  → pipeline_query.list_pipelines("github", ctx)   → confirm none / not a duplicate   [read-only]
  → inspect repo build signal (+ §07 if given)
  → DevOpsAgent.author_pipeline → ChangeProposal:
       iac_patch = new .github/workflows/deploy.yml (checkout, setup, the repo's real test cmd, build)
       commands  = ["merge the draft PR"]  (+ enable notes for Azure/AWS)
  → --open-pr → draft PR via github_pr.py
  → post_cloud_proposal → SRE/Ops gate.  STOP.
```

## Contracts

Read-only on the CI system. One write: a **draft** PR against repo code. No deploy, ever.

## Risks & Open Questions

- **Azure Pipelines / AWS CodePipeline "author" is less file-shaped than GitHub Actions** —
  `azure-pipelines.yml` is a file (draft-PR-able); a CodePipeline is more console/IaC-shaped. For
  AWS the proposal is the `buildspec.yml` + a CloudFormation/CDK snippet + the console steps, all as
  a draft PR + `commands[]` text. Documented, not asked.
- **Overlap with D5 (greenfield)** — D5 is "a project with no derivable baseline gets a vision
  section." R9 is "author a pipeline." They meet when a greenfield project wants its first pipeline;
  R9's `section_07=None` path handles it, and D5 wiring is a seam.
- **Overlap with D4** — the authored Deployment View content is what SRE/Ops ratifies in D4. R9
  produces the content; D4 owns the sign-off object.

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Execution Enforcement** | Authoring only; draft PR is the one write; no deploy, no `--deploy` (VD3) |
| **Repo Fit** | Reuses `DevOpsAgent`, `ChangeProposal`, `github_pr.py`; grounds in the repo's real build (VD2) |
| **Simplicity** | One method + one CLI verb; no pipeline-template library |

## Start here

| You are on | Read | It ends with |
|---|---|---|
| **`tasks/01`** | this plan's *Decisions*; R8's `DevOpsAgent` + `ChangeProposal`; `github_pr.py`; the D1 `Section` entity | `DevOpsAgent.author_pipeline`; `agent-cli pipeline-author`; a draft PR of a repo-grounded pipeline file for all three systems; map rows; the D4/D5 seam notes |

## Review Notes

- **No deploy path.** A reviewer greps `devops.py` + the CLI path for `create|deploy|az pipelines
  create|start-pipeline` as *calls* — they may appear only as `commands[]` text. No `--deploy`,
  `--now`, `--apply` flag.
- **Grounded, not templated** (VD2) — if the emitted workflow runs `npm test` on a Python repo,
  that is the regression. The pipeline's test step must match the repo's real test command.
- **Draft PR only** — `github_pr.py` `draft=True`, fresh branch, never auto-merge.
- **Reuse `ChangeProposal`** — no `PipelineDraft` class.
- **D4 / D5 are seams, not dependencies** — R9 ships without either. If `tasks/01` tries to build the
  §07 sign-off object, stop — that is D4.

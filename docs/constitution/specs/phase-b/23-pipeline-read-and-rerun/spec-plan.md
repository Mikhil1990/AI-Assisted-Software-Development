# Spec Plan: Pipeline Read + Re-run Proposal (unit R8)

**Status:** `built` · 2026-08-30 · unit R8 · tests 212 → 233 · Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD4, no new seam. `integrations/pipeline_query.py` frozen interface (`Pipeline`/`PipelineRun` dataclasses, `list_pipelines`/`recent_runs` route on `system`) + per-system adapters `pipeline_query_{github,azure,aws}.py` (`GET`/`list_*` only — grep-enforced); `agents/devops.py::DevOpsAgent` (`execute` narration + `propose_rerun` deterministic `ChangeProposal`); `agent-cli pipeline-audit` (→ `create_audit_report(kind="pipeline")`, no gate) + `agent-cli pipeline-rerun-proposal` (→ `ChangeProposal` with literal `gh run rerun` / `az pipelines run` / `aws codepipeline start-pipeline-execution` command text for a human → `post_cloud_proposal` → R7's `cloud_change` SRE/Ops gate, reused; no new gate). `gh` added to `cloud_ops/proposal.py::_CLOUD_CLIS`. `_HITL_ROWS["devops"]=[11]`, skill `claude_plugin/skills/devops/SKILL.md` + `docs/architecture/blocks/devops.md`, `map/0{1,2,3,5}` + `cloud_deployment/README.md` reconciled. **Unverified:** no real GitHub/ADO/AWS CI account (no customer read credential, phase-4/02 VD3) — every criterion stub-verified; no `--trigger`/`--now` flag exists (VD3).
**Phase:** B — platform hardening (unit R8, Track C, `deployment` stream)
**Inherits:** unit **R7** (`phase-b/22`) — `agent_core/cloud_ops/proposal.py` (`ChangeProposal` reused as the re-run proposal shape), the SRE/Ops gate (**org-scoped, [ADR 0063](../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)** — `org_personas` + `_require_cloud_change_approver`, built in R7), `post_cloud_proposal`, the read-only grep boundary. Also `agent_core/integrations/github_api.py` / `github_app.py` (GitHub Actions read), `ado_boards.py` (ADO REST).
**Boundary:** [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §4 — GitHub Actions, Azure Pipelines and AWS (CodePipeline / CodeBuild) all first-class; **read + propose a re-run, never trigger one.**

---

## Problem

The **DevOps agent** ([ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md))
is named in the vision but has no code. Its read half: an org's deployment pipeline definitions and
recent runs are invisible inside the platform, and when a run fails there is no "here is the command
to re-run it" for a human. R8 builds the pipeline read adapters (all three CI systems) and the
re-run proposal.

## Existing System Fit

**Reused:**

- **R7** — `ChangeProposal` (the re-run proposal is the same artifact: `commands[]` = the re-run
  invocation, `expected_check[]` = "the new run started / is green"), the SRE/Ops gate,
  `post_cloud_proposal`, the read-only grep test.
- `agent_core/integrations/github_api.py` + `github_app.py` — GitHub Actions workflows + runs are a
  read on the same App token already used for PR comments.
- `agent_core/integrations/ado_boards.py` — the ADO REST client pattern (Azure Pipelines is the
  Build/Pipelines API on the same auth).
- `SecretResolver` + `TenantEnvironment` — AWS CodePipeline read uses the R6 AWS credential.
- `agent_core/agents/base.py`, `LLMClient`, `registry.py` (auto-discovers `agent_core/agents/devops.py`).

**Added:**

- `agent_core/integrations/pipeline_query.py` — `list_pipelines(system, ctx)` +
  `recent_runs(system, pipeline_id, ctx)`, dispatch on `system ∈ {github, azure, aws}`, adapter per
  system. Read-only.
- `agent_core/agents/devops.py::DevOpsAgent` — narrates pipeline state + recent runs; answers
  `--question`; for a failed/stale run produces a re-run `ChangeProposal`.
- `agent-cli pipeline-audit --system <s> [--question <t>]`,
  `agent-cli pipeline-rerun-proposal --system <s> --run <id>`.
- `claude_plugin/skills/devops/SKILL.md` + `docs/architecture/blocks/devops.md`.

## Decisions

Product-shape: **[ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)**
§1 (DevOps agent owns R8/R9), §4 (three CI systems, GitHub Actions built first as the reference
adapter).

### Verified Decisions

**VD1 — adapter per CI system, GitHub Actions first.** `pipeline_query.py` dispatches on `system`.
`tasks/01` builds and fully tests the **GitHub Actions** adapter (workflows via
`GET /repos/{o}/{r}/actions/workflows`, runs via `.../actions/runs`). `tasks/02` adds **Azure
Pipelines** (`GET {org}/{project}/_apis/build/definitions` + `/builds`) and **AWS**
(`codepipeline list_pipelines` + `list_pipeline_executions`, and/or `codebuild`) to the same
interface. Interface is frozen in `tasks/01`.

**VD2 — read-only by construction (ADR 0061 §5).** Each adapter calls only `GET` / `list_*`. The R6
grep test is extended to `pipeline_query.py`. No `POST /dispatches`, no `codepipeline
start_pipeline_execution`, no `az pipelines run` — those strings appear **only** as text inside a
`ChangeProposal.commands[]` for a human.

**VD3 — a re-run is a proposal, never an action.** `pipeline-rerun-proposal` emits a
`ChangeProposal` whose `commands[]` is the literal re-run invocation for that system
(`gh run rerun <id>` / `az pipelines run --id <id>` / `aws codepipeline start-pipeline-execution
--name <p>`), opens the SRE/Ops gate, and stops. The platform never calls the re-run API. There is
**no `--trigger` / `--now` flag** — adding one needs a new ADR (it crosses ADR 0057).

**VD4 — pipeline state lands in Activity.** `pipeline-audit` persists via
`create_audit_report(kind="pipeline")` — a run type, not an approval. The re-run *proposal* opens a
gate (R7's mechanism). No SPA change required in R8.

---

## Functional Behavior

```
agent-cli pipeline-audit --system github --question "which deploy pipelines failed this week"
  → pipeline_query.list_pipelines("github", ctx)      [read-only: GET workflows]
  → pipeline_query.recent_runs(...) per pipeline       [read-only: GET runs]
  → DevOpsAgent.execute → narration (answers the question)
  → create_audit_report(kind="pipeline")  → Activity

agent-cli pipeline-rerun-proposal --system github --run 12345
  → read run 12345 (status, conclusion, head sha)      [read-only]
  → DevOpsAgent → ChangeProposal: commands=[["gh","run","rerun","12345"]],
                  expected_check=[{argv:["gh","run","view","12345"], expect:"status in {queued,in_progress}"}]
  → post_cloud_proposal → SRE/Ops gate.  STOP.
```

## Contracts

Read-only. The platform never triggers a pipeline. The re-run command is text for a human;
`expected_check` confirms the human's re-run started.

## Risks & Open Questions

- **Azure Pipelines auth** — the ADO PAT the ticketing path uses may not carry Build read scope;
  `tasks/02` documents the required scope, does not broaden a token.
- **AWS: CodePipeline vs CodeBuild vs both** — `tasks/02` picks based on what "pipeline" means for
  AWS customers; CodePipeline is the default. Recorded, not asked (reversible — additive adapter).
- **`gh` CLI vs REST for the re-run command text** — the *command* is whatever a human most likely
  has; `gh run rerun` is the default, with the REST equivalent as an alternate in `rollback`/notes.

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Execution Enforcement** | Read + propose only; no trigger; grep-enforced (VD2); no `--trigger` flag (VD3) |
| **Repo Fit** | Adapter-per-system mirrors `cloud_deployment/agent_serverless/adapters/`; reuses R7's `ChangeProposal` + gate |
| **ADR 0036 → CI systems** | All three first-class; GitHub first as reference, same interface for the others |

## Start here

| You are on | Read | It ends with |
|---|---|---|
| **`tasks/01`** | this plan's *Decisions*; `github_api.py` / `github_app.py`; R7's `ChangeProposal` + gate | `pipeline_query.py` interface + the GitHub Actions adapter; `DevOpsAgent`; `pipeline-audit` + `pipeline-rerun-proposal`; skill + block + registry |
| `tasks/02` | `tasks/01`'s frozen interface; `ado_boards.py`; R6's AWS credential path | the Azure Pipelines + AWS adapters to the same interface; the grep test extended; docs |

## Review Notes

- **No trigger, ever.** A reviewer greps `pipeline_query.py` and `devops.py` for
  `dispatch|start_pipeline_execution|az pipelines run|run rerun|POST` — the re-run strings may
  appear only as list items inside a `ChangeProposal.commands`, never as a call the code makes.
- **The interface is frozen in `tasks/01`.** If `tasks/02` has to change `list_pipelines` /
  `recent_runs` signatures to fit Azure or AWS, that means `tasks/01` under-designed it — stop and
  raise it rather than forking the interface per system.
- **GitHub Actions read rides the existing App token** — do not add a new GitHub credential or a
  broader scope.
- **Reuse `ChangeProposal`** — a re-run proposal is not a new artifact type. If `tasks/01` defines a
  `RerunProposal` class, stop.

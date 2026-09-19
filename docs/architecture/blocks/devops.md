# Block: DevOps Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/devops.py`, `agent_core/integrations/pipeline_query.py` (+
`pipeline_query_github.py`, `pipeline_query_azure.py`, `pipeline_query_aws.py`),
`agent_core/cloud_ops/proposal.py`.*

## Purpose

Answer "what CI/CD pipelines does this org have, how are their recent runs going, and — for
a failed one — what is the exact command to re-run it" and "author a pipeline for a repo
that has none". One of Track C's two solution-proposers
([ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §1,
specs phase-b/23 unit R8 + phase-b/24 unit R9). Links §07 Deployment View.

## Trigger

`agent-cli pipeline-audit --system {github,azure,aws} [--question <t>]` (R8, read),
`agent-cli pipeline-rerun-proposal --system <s> --run <id>` (R8, re-run proposal),
`agent-cli pipeline-author --system <s>` (R9, authoring), and the `devops` Claude Code
skill. No webhook path, no scheduler.
Unit R20: the pipeline read also proposes each pipeline's `trigger` (`merge_to_main｜tag｜manual｜schedule`, LLM-free, `agent_core/pipeline_triggers.py`) and each run's `branch`; it runs inside the hosted §07 read (see `infrastructure.md`), and `agent-cli pipeline-status` (no LLM) answers the Activity page's view-only **Check deployment** button from those findings.

## Inputs

`ContextBus.pipelines` (list of `{id, name, system, source_ref, trigger}` from
`pipeline_query.list_pipelines`), `ContextBus.pipeline_runs` (list of
`{id, pipeline_id, status, conclusion, started_at, head_sha, url}` from
`pipeline_query.recent_runs`), `ContextBus.pipeline_question`. The agent never sees raw CI
API JSON — only these structured lists.

## Output

- **Narration** — `ContextBus.audit_narrative`, a Markdown digest with fixed headings
  `## Summary`, `## Pipelines`, `## Recent runs`, `## Answer`. Persisted via
  `create_audit_report(kind="pipeline")` — an Activity run type, not an approval (VD4).
- **Re-run proposal** — a `ChangeProposal` (`agent_core/cloud_ops/proposal.py`, reused from
  unit R7) whose `commands[]` is the literal re-run invocation *for a human*
  (`gh run rerun <id>` / `az pipelines run --id <id>` /
  `aws codepipeline start-pipeline-execution --name <p>`) and whose `expected_check[]` is a
  read-only confirmation the human's re-run started. Posted via `post_cloud_proposal` →
  one `cloud_change` approval assigned to the org's SRE/Ops slot
  ([ADR 0063](../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)).
- **Authored pipeline** (R9) — a `ChangeProposal` whose `iac_patch` is the new pipeline
  file, emitted as a **draft** PR. No deploy.

## Boundary

Read + propose only. `pipeline_query` issues only `GET` / `list_*`; the re-run and deploy
invocations exist only as `commands[]` text. No `--trigger` / `--now` / `--deploy` flag —
adding one crosses [ADR 0057](../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
and needs a new ADR. Grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`.

## Algorithm

1. `pipeline_query.list_pipelines(system, ctx)` — one `GET` per the per-system adapter
   (`pipeline_query_github|azure|aws.py`), normalized to `Pipeline`.
2. `pipeline_query.recent_runs(system, pipeline_id, ctx)` per pipeline — `GET`, normalized
   to `PipelineRun`.
3. `DevOpsAgent.execute` narrates the two lists, answering `pipeline_question` from them
   only.
4. `DevOpsAgent.propose_rerun(run, system)` (R8) / `author_pipeline(repo_root, system,
   section_07)` (R9) builds a `ChangeProposal`; the CLI prints its Markdown and posts it to
   the SRE/Ops gate. The platform never runs a `commands[]` entry.

## Seams — units D4 and D5

- **D4 (§07 Deployment View sign-off)** — R9 produces the pipeline file that is §07
  content; D4 builds the sign-off object the SRE/Ops persona uses to ratify it. R9 ships
  without D4.
- **D5 (greenfield)** — R9's `section_07=None` path is the entry a greenfield project (no
  derivable baseline, D5's vision-section case) composes with to get its first pipeline.
  D5 wiring is a seam, not a dependency.

"""Read-only pipeline (CI) query — the shared entry point for Track C's DevOps agent
([ADR 0061](../../docs/decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md),
specs phase-b/23 unit R8 + phase-b/24 unit R9).

`list_pipelines(system, ctx)` and `recent_runs(system, pipeline_id, ctx)` route on
`system ∈ {github, azure, aws}` to a per-system adapter, each returning the identical
system-neutral `Pipeline` / `PipelineRun` shape so `DevOpsAgent` narrates any CI system
without a per-system branch.

**The interface below is frozen in phase-b/23 tasks/01** — `tasks/02` fits Azure Pipelines
and AWS CodePipeline to it without changing a signature (spec VD1 / Review Notes).

Read + propose only ([ADR 0057](../../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md),
ADR 0061 §5): every adapter issues only `GET` / `list_*` reads. A re-run is never triggered
here — the re-run invocation exists only as text inside a `ChangeProposal.commands[]` a
human runs (`agent_core/agents/devops.py::DevOpsAgent.propose_rerun`). Grep-enforced by
`tests/agent_core/test_cloud_query_readonly.py`.

Each CI SDK / REST client is a lazy import inside its adapter — importing this module pulls
in nothing (no `boto3`, no `requests` at module load).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional

_SYSTEMS = ("github", "azure", "aws")


@dataclass(frozen=True)
class PipelineQueryContext:
    """The binding a pipeline read needs, system-neutral. The CLI fills the fields that
    apply to `system`; a test passes a bare instance and monkeypatches the adapter."""

    repo_root: Optional[str] = None
    # GitHub Actions
    repo_slug: Optional[str] = None  # "owner/repo"
    github_token: Optional[str] = None  # an installation / PAT token with Actions:read
    org_id: Optional[str] = None  # unit R19, ADR 0153 §2 (VD9): resolves the App token when no github_token is given
    # Azure Pipelines (phase-b/23 tasks/02)
    ado_org_url: Optional[str] = None  # "https://dev.azure.com/<org>"
    ado_project: Optional[str] = None
    ado_pat: Optional[str] = None
    # AWS CodePipeline (phase-b/23 tasks/02)
    tenant_env: Optional[object] = None  # a TenantEnvironment carrying the R6 AWS credential
    region: Optional[str] = None


@dataclass(frozen=True)
class Pipeline:
    """One CI pipeline / workflow definition, normalized across systems.

    `region` is the AWS source region a federated multi-region read fanned out to (unit
    R16, ADR 0087 §4) — unused (`None`) for GitHub Actions and Azure Pipelines, neither of
    which is on a cloud IAM plane at all (ADR 0078 §5)."""

    id: str
    name: str
    system: str  # "github" | "azure" | "aws"
    source_ref: str = ""  # the workflow file path / definition path / pipeline ARN
    region: Optional[str] = None


@dataclass(frozen=True)
class PipelineRun:
    """One execution of a `Pipeline`, normalized across systems. `status` is the lifecycle
    state (queued / in_progress / completed); `conclusion` is the outcome when finished
    (success / failure / cancelled / ""). `region` mirrors `Pipeline.region` (unit R16).
    `branch` is the branch the run built, where the system reports one (unit R20, ADR 0173
    §4): GitHub `head_branch`, Azure `sourceBranch` without `refs/heads/`, AWS `None`."""

    id: str
    pipeline_id: str
    status: str
    conclusion: str = ""
    started_at: str = ""
    head_sha: str = ""
    url: str = ""
    region: Optional[str] = None
    branch: Optional[str] = None

    @property
    def failed(self) -> bool:
        return self.conclusion.lower() in ("failure", "failed", "cancelled", "timed_out")


def _require_system(system: str) -> str:
    if system not in _SYSTEMS:
        raise ValueError(f"system must be one of {_SYSTEMS}, got {system!r}")
    return system


def list_pipelines(system: str, ctx: PipelineQueryContext) -> List[Pipeline]:
    """Read-only listing of the pipelines/workflows for `system`, routed to the per-system
    adapter. Raises `ValueError` for an unknown or not-yet-implemented system (Azure/AWS
    land in phase-b/23 tasks/02) and for a missing binding, each with a named remediation."""
    _require_system(system)
    if system == "github":
        from agent_core.integrations.pipeline_query_github import list_workflows

        return list_workflows(ctx)
    if system == "azure":
        from agent_core.integrations.pipeline_query_azure import list_definitions

        return list_definitions(ctx)
    from agent_core.integrations.pipeline_query_aws import list_codepipelines

    return list_codepipelines(ctx)


def recent_runs(
    system: str, pipeline_id: str, ctx: PipelineQueryContext, limit: int = 20
) -> List[PipelineRun]:
    """Read-only listing of the most recent runs of `pipeline_id`, newest first, routed to
    the per-system adapter. Same error contract as `list_pipelines`."""
    _require_system(system)
    if system == "github":
        from agent_core.integrations.pipeline_query_github import workflow_runs

        return workflow_runs(pipeline_id, ctx, limit=limit)
    if system == "azure":
        from agent_core.integrations.pipeline_query_azure import definition_builds

        return definition_builds(pipeline_id, ctx, limit=limit)
    from agent_core.integrations.pipeline_query_aws import pipeline_executions

    return pipeline_executions(pipeline_id, ctx, limit=limit)


def pipeline_definition(system: str, pipeline: Pipeline, ctx: PipelineQueryContext) -> Any:
    """Read-only fetch of `pipeline`'s raw definition — what its trigger settings live in
    (unit R20, ADR 0173 §2): GitHub the workflow file's YAML text, Azure the build definition
    JSON, AWS the `get_pipeline` structure. Interpreting it is
    `agent_core/pipeline_triggers.py`'s job (LLM-free), not an adapter's."""
    _require_system(system)
    if system == "github":
        from agent_core.integrations.pipeline_query_github import workflow_file

        return workflow_file(pipeline, ctx)
    if system == "azure":
        from agent_core.integrations.pipeline_query_azure import definition_detail

        return definition_detail(pipeline, ctx)
    from agent_core.integrations.pipeline_query_aws import codepipeline_definition

    return codepipeline_definition(pipeline, ctx)

"""AWS CodePipeline read adapter for `pipeline_query` (spec phase-b/23 unit R8 tasks/02).

`codepipeline list_pipelines` → `Pipeline`; `codepipeline list_pipeline_executions` →
`PipelineRun`. Credentials resolve **federated-first** (unit R12, ADR 0079): an active AWS
grant carrying the `pipeline_read` scope yields short-lived assumed-role credentials;
otherwise `resolve_cloud_credential` returns `None` and R6's existing AWS resolution path
(`AGENT_AWS_*` env or the tenant secret store) runs unchanged. `boto3` is a lazy import
behind `--extra aws-mgmt`.

`pipeline_read` is an **AWS-only** grant scope and that asymmetry is deliberate (ADR 0078
§5): Azure Pipelines authenticates with an ADO PAT and GitHub Actions with a GitHub App
token, so neither is on a cloud IAM plane at all.

CodePipeline is the default meaning of "pipeline" for AWS; a CodeBuild adapter is additive
(a separate module) if a customer needs it (spec Risks & Open Questions).

Read-only by construction: this module calls only the two CodePipeline list operations and
`get_pipeline` (unit R20's trigger read). No
run-trigger method is referenced here — the re-run invocation is text in a
`ChangeProposal.commands[]` (`agent_core/agents/devops.py`).
`tests/agent_core/test_cloud_query_readonly.py` greps this file.
"""

from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from agent_core.integrations.pipeline_query import Pipeline, PipelineQueryContext, PipelineRun

logger = logging.getLogger(__name__)


def _client(ctx: PipelineQueryContext):
    """The non-federated / `SecretResolver` single client — unchanged by unit R16. Also
    what `_federated_clients` delegates to when the org has no active AWS grant, so this
    exact code path is the only one local/self-hosted deployments ever exercise."""
    from agent_core.models.tenant import TenantEnvironment
    from agent_core.secrets import default_resolver

    tenant_env = ctx.tenant_env
    if not isinstance(tenant_env, TenantEnvironment) or tenant_env.aws is None:
        raise ValueError(
            "AWS CodePipeline read needs ctx.tenant_env with an .aws binding (the R6 AWS "
            "credential path)."
        )
    resolver = default_resolver()
    region = (
        resolver.resolve("aws-region", env_var="AGENT_AWS_REGION", tenant_env=tenant_env)
        or tenant_env.aws.region
        or ctx.region
    )
    keys = {
        "aws_access_key_id": resolver.resolve(
            "aws-access-key-id", env_var="AGENT_AWS_ACCESS_KEY_ID", tenant_env=tenant_env
        ),
        "aws_secret_access_key": resolver.resolve(
            "aws-secret-access-key",
            env_var="AGENT_AWS_SECRET_ACCESS_KEY",
            tenant_env=tenant_env,
        ),
        "aws_session_token": resolver.resolve(
            "aws-session-token", env_var="AGENT_AWS_SESSION_TOKEN", tenant_env=tenant_env
        ),
    }
    if not region or not keys.get("aws_access_key_id") or not keys.get("aws_secret_access_key"):
        from agent_core.cloud_credentials import missing_cloud_credential_message

        raise ValueError(
            missing_cloud_credential_message(
                "aws",
                "set AGENT_AWS_REGION/AGENT_AWS_ACCESS_KEY_ID/AGENT_AWS_SECRET_ACCESS_KEY, "
                "or a secret store named by tenant_env.aws.secrets_manager_arn "
                "(aws-region/aws-access-key-id/aws-secret-access-key). The credential must "
                "carry a read-only role."
            )
        )
    try:
        import boto3
    except ImportError as exc:
        raise ImportError("boto3 isn't installed — run `uv sync --extra aws-mgmt`") from exc
    return boto3.client("codepipeline", region_name=region, **keys)


def _federated_clients(
    ctx: PipelineQueryContext,
) -> Optional[List[Tuple[Optional[str], object]]]:
    """One `codepipeline` client per region configured on an active federated AWS grant
    (unit R16, ADR 0087 §4) — `[(region, client), ...]`. `None` means no active grant (or
    no valid `.aws` binding to check one against) — the caller falls back to `_client`
    unchanged, which owns every binding-validation error message on that path."""
    from agent_core.models.tenant import TenantEnvironment

    tenant_env = ctx.tenant_env
    if not isinstance(tenant_env, TenantEnvironment) or tenant_env.aws is None:
        return None

    from agent_core.cloud_credentials import resolve_cloud_credential

    federated = resolve_cloud_credential("aws", tenant_env.tenant_id, "pipeline_read")
    if federated is None:
        return None

    # Region axis (ADR 0087 §2/§4): `AGENT_AWS_REGION` is never consulted for a federated
    # grant. `tasks/01` already blocks an unconfigured grant before a federated credential
    # resolves for it, so an empty list here is a bug upstream, not a silent default.
    regions = [r for r in (federated.regions or ()) if r]
    if not regions:
        raise ValueError(
            "No AWS region is configured for this grant. Configure at least one region "
            "in Settings -> Connect cloud before it can validate or be read from."
        )
    try:
        import boto3
    except ImportError as exc:
        raise ImportError("boto3 isn't installed — run `uv sync --extra aws-mgmt`") from exc
    keys = dict(federated.credential)
    return [(region, boto3.client("codepipeline", region_name=region, **keys)) for region in regions]


def _paginate_codepipelines(client, region: Optional[str]) -> List[Pipeline]:
    pipelines: List[Pipeline] = []
    next_token = ""
    while True:
        kwargs = {"nextToken": next_token} if next_token else {}
        page = client.list_pipelines(**kwargs)
        for p in page.get("pipelines", []):
            name = p.get("name", "")
            pipelines.append(
                Pipeline(id=name, name=name, system="aws", source_ref="codepipeline", region=region)
            )
        next_token = page.get("nextToken", "")
        if not next_token:
            break
    return pipelines


def _paginate_pipeline_executions(
    client, pipeline_id: str, limit: int, region: Optional[str]
) -> List[PipelineRun]:
    page = client.list_pipeline_executions(pipelineName=pipeline_id, maxResults=int(limit))
    runs: List[PipelineRun] = []
    for e in page.get("pipelineExecutionSummaries", []):
        raw = (e.get("status") or "").lower()  # Succeeded|Failed|InProgress|Stopped|Cancelled
        status = "completed" if raw in ("succeeded", "failed", "stopped", "cancelled") else raw
        conclusion = {"succeeded": "success", "failed": "failure", "stopped": "cancelled",
                      "cancelled": "cancelled"}.get(raw, "")
        rev = (e.get("sourceRevisions") or [{}])[0]
        runs.append(
            PipelineRun(
                id=str(e.get("pipelineExecutionId", "")),
                pipeline_id=str(pipeline_id),
                status=status,
                conclusion=conclusion,
                started_at=str(e.get("startTime", "")),
                head_sha=rev.get("revisionId", ""),
                url="",
                region=region,
            )
        )
    return runs


def list_codepipelines(ctx: PipelineQueryContext) -> List[Pipeline]:
    federated_clients = _federated_clients(ctx)
    if federated_clients is None:
        return _paginate_codepipelines(_client(ctx), region=None)

    pipelines: List[Pipeline] = []
    any_region_succeeded = False
    errors: List[str] = []
    for region, client in federated_clients:
        try:
            pipelines.extend(_paginate_codepipelines(client, region))
            any_region_succeeded = True
        except Exception as exc:  # one region's failure must not blank the others
            logger.warning("AWS CodePipeline list failed in region %s: %s", region, exc)
            errors.append(f"{region}: {exc}")
    if not any_region_succeeded and errors:
        raise ValueError(
            f"AWS CodePipeline list failed in every configured region: {'; '.join(errors)}"
        )
    return pipelines


def pipeline_executions(
    pipeline_id: str, ctx: PipelineQueryContext, limit: int = 20
) -> List[PipelineRun]:
    federated_clients = _federated_clients(ctx)
    if federated_clients is None:
        return _paginate_pipeline_executions(_client(ctx), pipeline_id, limit, region=None)

    runs: List[PipelineRun] = []
    any_region_succeeded = False
    errors: List[str] = []
    for region, client in federated_clients:
        try:
            runs.extend(_paginate_pipeline_executions(client, pipeline_id, limit, region))
            any_region_succeeded = True
        except Exception as exc:  # one region's failure must not blank the others
            logger.warning("AWS CodePipeline executions read failed in region %s: %s", region, exc)
            errors.append(f"{region}: {exc}")
    if not any_region_succeeded and errors:
        raise ValueError(
            f"AWS CodePipeline executions read failed in every configured region: {'; '.join(errors)}"
        )
    return runs


def codepipeline_definition(pipeline: Pipeline, ctx: PipelineQueryContext) -> dict:
    """The pipeline's structure (`codepipeline get_pipeline`, read-only) — its `triggers` and
    source-action configuration are what unit R20's trigger proposal reads. Uses the client
    for the region the pipeline was listed in."""
    federated_clients = _federated_clients(ctx)
    if federated_clients is None:
        client = _client(ctx)
    else:
        client = next(
            (c for region, c in federated_clients if region == pipeline.region),
            federated_clients[0][1],
        )
    return client.get_pipeline(name=pipeline.id).get("pipeline") or {}

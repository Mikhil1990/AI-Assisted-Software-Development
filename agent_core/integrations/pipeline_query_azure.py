"""Azure Pipelines read adapter for `pipeline_query` (spec phase-b/23 unit R8 tasks/02).

Definitions via `GET {org}/{project}/_apis/build/definitions?api-version=7.1`, builds via
`GET {org}/{project}/_apis/build/builds?definitions={id}`. Auth is the tenant's Azure
DevOps PAT (`ado-pat` secret / `ADO_PAT`), which must carry **Build (read)** scope; this
adapter raises a named error if the call is unauthorized rather than broadening the token.

Read-only by construction: only `GET`. The re-run of a pipeline is text in a
`ChangeProposal.commands[]` (`agent_core/agents/devops.py`), never a call here.
`tests/agent_core/test_cloud_query_readonly.py` greps this file.
"""

from __future__ import annotations

import base64
from typing import List

from agent_core.integrations.pipeline_query import Pipeline, PipelineQueryContext, PipelineRun

_API_VERSION = "7.1"

# Azure DevOps build status/result → the normalized (status, conclusion) shape.
_RESULT_MAP = {
    "succeeded": ("completed", "success"),
    "partiallySucceeded": ("completed", "success"),
    "failed": ("completed", "failure"),
    "canceled": ("completed", "cancelled"),
}


def _resolve_pat(ctx: PipelineQueryContext) -> str:
    if ctx.ado_pat:
        return ctx.ado_pat
    from agent_core.secrets import default_resolver

    pat = default_resolver().resolve("ado-pat", env_var="ADO_PAT")
    if not pat:
        raise RuntimeError(
            "ADO_PAT is required to read Azure Pipelines (set as an env var, or "
            "configure a secret store for this tenant)"
        )
    return pat


def _headers(pat: str) -> dict:
    token = base64.b64encode(f":{pat}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}", "Accept": "application/json"}


def _get(url: str, ctx: PipelineQueryContext) -> dict:
    import requests

    resp = requests.get(url, headers=_headers(_resolve_pat(ctx)), timeout=30)
    if resp.status_code in (401, 403):
        raise ValueError(
            "Azure DevOps rejected the pipeline read — the ADO PAT needs **Build (read)** "
            "scope (the ticketing PAT may only carry Work Items scope). Re-issue the PAT "
            "with Build:read; this adapter never broadens a token."
        )
    if resp.status_code != 200:
        raise ValueError(f"Azure Pipelines read failed (HTTP {resp.status_code}): {resp.text[:200]}")
    return resp.json()


def _base(ctx: PipelineQueryContext) -> str:
    if not ctx.ado_org_url or not ctx.ado_project:
        raise ValueError(
            "Azure Pipelines read needs ctx.ado_org_url ('https://dev.azure.com/<org>') and "
            "ctx.ado_project (set ADO_ORG_URL / ADO_PROJECT)."
        )
    return f"{ctx.ado_org_url.rstrip('/')}/{ctx.ado_project}/_apis/build"


def list_definitions(ctx: PipelineQueryContext) -> List[Pipeline]:
    payload = _get(f"{_base(ctx)}/definitions?api-version={_API_VERSION}", ctx)
    return [
        Pipeline(
            id=str(d["id"]),
            name=d.get("name", ""),
            system="azure",
            source_ref=d.get("path", "") or (d.get("process") or {}).get("yamlFilename", ""),
        )
        for d in payload.get("value", [])
    ]


def definition_builds(
    pipeline_id: str, ctx: PipelineQueryContext, limit: int = 20
) -> List[PipelineRun]:
    payload = _get(
        f"{_base(ctx)}/builds?definitions={pipeline_id}&$top={int(limit)}"
        f"&queryOrder=finishTimeDescending&api-version={_API_VERSION}",
        ctx,
    )
    runs: List[PipelineRun] = []
    for b in payload.get("value", []):
        status, conclusion = _RESULT_MAP.get(
            b.get("result") or "", (b.get("status", ""), b.get("result") or "")
        )
        runs.append(
            PipelineRun(
                id=str(b["id"]),
                pipeline_id=str(pipeline_id),
                status=status,
                conclusion=conclusion,
                started_at=b.get("startTime", "") or b.get("queueTime", ""),
                head_sha=b.get("sourceVersion", ""),
                url=(b.get("_links") or {}).get("web", {}).get("href", ""),
                branch=(b.get("sourceBranch") or "").removeprefix("refs/heads/") or None,
            )
        )
    return runs


def definition_detail(pipeline: Pipeline, ctx: PipelineQueryContext) -> dict:
    """One build definition (`GET .../definitions/{id}`, read-only) — its `triggers` list is
    what unit R20's trigger proposal reads. YAML-defined triggers are not in it."""
    return _get(f"{_base(ctx)}/definitions/{pipeline.id}?api-version={_API_VERSION}", ctx)

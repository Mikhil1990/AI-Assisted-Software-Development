"""GitHub Actions read adapter for `pipeline_query` (spec phase-b/23 unit R8 tasks/01).

Workflows via `GET /repos/{owner}/{repo}/actions/workflows`, runs via
`GET /repos/{owner}/{repo}/actions/workflows/{id}/runs`. Rides the same GitHub App
installation token already used for PR comments (`github_app.get_installation_token`) — no
new credential, no broader scope than `actions:read` (spec Review Notes).

Read-only by construction: this module issues only `GET`. The re-run of a workflow is never
called here — it is text in a `ChangeProposal.commands[]` for a human
(`agent_core/agents/devops.py`). `tests/agent_core/test_cloud_query_readonly.py` greps this
file for a trigger verb.
"""

from __future__ import annotations

import os
from typing import List

from agent_core.integrations.pipeline_query import Pipeline, PipelineQueryContext, PipelineRun

_API = "https://api.github.com"


def _resolve_token(ctx: PipelineQueryContext) -> str:
    """A token with `actions:read`. Prefer an explicit `ctx.github_token`; else mint an
    installation token from the App credentials the PR path already uses; else raise a
    named error (never fall back to a broader credential)."""
    if ctx.github_token:
        return ctx.github_token
    app_id = os.environ.get("GITHUB_APP_ID")
    private_key = os.environ.get("GITHUB_APP_PRIVATE_KEY")
    installation_id = os.environ.get("GITHUB_APP_INSTALLATION_ID")
    if app_id and private_key and installation_id:
        from agent_core.integrations.github_app import get_installation_token

        repos = [ctx.repo_slug.split("/")[-1]] if ctx.repo_slug else None
        return get_installation_token(app_id, private_key, int(installation_id), repos)
    raise ValueError(
        "GitHub Actions read needs a token: set ctx.github_token, or "
        "GITHUB_APP_ID / GITHUB_APP_PRIVATE_KEY / GITHUB_APP_INSTALLATION_ID for the "
        "installation the PR path already uses (scope: actions:read)."
    )


def _get(path: str, ctx: PipelineQueryContext) -> dict:
    import requests

    token = _resolve_token(ctx)
    resp = requests.get(
        _API + path,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=30,
    )
    if resp.status_code != 200:
        raise ValueError(
            f"GitHub Actions read failed (HTTP {resp.status_code}) for {path}: {resp.text[:200]}"
        )
    return resp.json()


def list_workflows(ctx: PipelineQueryContext) -> List[Pipeline]:
    if not ctx.repo_slug:
        raise ValueError("ctx.repo_slug ('owner/repo') is required for a GitHub Actions read")
    payload = _get(f"/repos/{ctx.repo_slug}/actions/workflows?per_page=100", ctx)
    return [
        Pipeline(
            id=str(w["id"]),
            name=w.get("name") or w.get("path", ""),
            system="github",
            source_ref=w.get("path", ""),
        )
        for w in payload.get("workflows", [])
    ]


def workflow_runs(pipeline_id: str, ctx: PipelineQueryContext, limit: int = 20) -> List[PipelineRun]:
    if not ctx.repo_slug:
        raise ValueError("ctx.repo_slug ('owner/repo') is required for a GitHub Actions read")
    payload = _get(
        f"/repos/{ctx.repo_slug}/actions/workflows/{pipeline_id}/runs?per_page={int(limit)}", ctx
    )
    return [
        PipelineRun(
            id=str(r["id"]),
            pipeline_id=str(pipeline_id),
            status=r.get("status", ""),
            conclusion=r.get("conclusion") or "",
            started_at=r.get("run_started_at") or r.get("created_at", ""),
            head_sha=r.get("head_sha", ""),
            url=r.get("html_url", ""),
        )
        for r in payload.get("workflow_runs", [])
    ]

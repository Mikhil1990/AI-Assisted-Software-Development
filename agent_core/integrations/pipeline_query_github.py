"""GitHub Actions read adapter for `pipeline_query` (spec phase-b/23 unit R8 tasks/01).

Workflows via `GET /repos/{owner}/{repo}/actions/workflows`, runs via
`GET /repos/{owner}/{repo}/actions/workflows/{id}/runs`. Rides the same GitHub App
installation the PR-comment path uses (ADR 0153 §2, VD9 — one token path, resolved
through `git_credentials.resolve_git_credential`; the old fixed-installation
environment-variable fallback is gone) — no new credential, no broader scope than
`actions:read` (spec Review Notes; ADR 0153 §1's `Actions: read` permission).

Read-only by construction: this module issues only `GET`. The re-run of a workflow is never
called here — it is text in a `ChangeProposal.commands[]` for a human
(`agent_core/agents/devops.py`). `tests/agent_core/test_cloud_query_readonly.py` greps this
file for a trigger verb.
"""

from __future__ import annotations

from typing import List

from agent_core.integrations.pipeline_query import Pipeline, PipelineQueryContext, PipelineRun

_API = "https://api.github.com"


def _resolve_token(ctx: PipelineQueryContext) -> str:
    """A token with `actions:read`. Prefer an explicit `ctx.github_token`; else, when the
    caller supplied `ctx.org_id` and `ctx.repo_slug`, mint one the same way
    `_model_b_installation_token` does — the repo connection matching `repo_slug` in that
    org, through `resolve_git_credential("github", ...)`; else raise a named error (never
    fall back to a broader credential). None of today's `pipeline-audit` /
    `pipeline-rerun-proposal` / `pipeline-author` / `sre-digest` CLI callers pass `org_id`
    yet — they run against a developer's own `ctx.github_token` (`GITHUB_TOKEN`/`GH_TOKEN`)
    until VD11 wires Track C's hosted jobs to a repo connection."""
    if ctx.github_token:
        return ctx.github_token
    if ctx.org_id and ctx.repo_slug:
        from agent_core import git_credentials
        from agent_monitoring import db as monitoring_db

        conn = monitoring_db.get_connection()
        try:
            connection = next(
                (
                    c for c in monitoring_db.list_repo_connections(conn, ctx.org_id)
                    if (git_credentials.repo_full_name_from_url(c.get("remote_url")) or "").lower()
                    == ctx.repo_slug.lower()
                ),
                None,
            ) or {"remote_url": f"https://github.com/{ctx.repo_slug}"}
            credential = git_credentials.resolve_git_credential("github", ctx.org_id, connection, conn)
        finally:
            conn.close()
        if credential is not None:
            return credential[1]
    raise ValueError(
        "GitHub Actions read needs a token: set ctx.github_token (GITHUB_TOKEN/GH_TOKEN), "
        "or ctx.org_id + ctx.repo_slug for the org's GitHub App installation "
        "(scope: actions:read, ADR 0153 §1)."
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
            branch=r.get("head_branch") or None,
        )
        for r in payload.get("workflow_runs", [])
    ]


def workflow_file(pipeline: Pipeline, ctx: PipelineQueryContext) -> str:
    """The workflow file's YAML text (`GET /repos/{slug}/contents/{path}`, read-only) — the
    `on:` block unit R20's trigger proposal reads. `""` when the workflow has no file path."""
    import base64

    if not ctx.repo_slug:
        raise ValueError("ctx.repo_slug ('owner/repo') is required for a GitHub Actions read")
    if not pipeline.source_ref:
        return ""
    payload = _get(f"/repos/{ctx.repo_slug}/contents/{pipeline.source_ref}", ctx)
    return base64.b64decode(payload.get("content") or "").decode("utf-8", errors="replace")

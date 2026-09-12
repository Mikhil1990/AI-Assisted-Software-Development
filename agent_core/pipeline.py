import logging
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import requests

from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.cli_config import load_config, truncate_diff
from agent_core.context.context_bus import ContextBus
from agent_core.integrations.github_api import fetch_pr_diff_via_api, upsert_sticky_pr_comment
from agent_core.integrations.github_app import get_installation_token
from agent_core.models.client import LLMClient, UnifiedLLMClient
from agent_core.models.tenant import TenantConfig

logger = logging.getLogger(__name__)


def fetch_artifact(uri: str, dest: Path) -> Path:
    """Download or copy a tenant artifact (codebase map, constitution) to a local path."""
    parsed = urlparse(uri)
    if parsed.scheme in ("http", "https"):
        resp = requests.get(uri, timeout=60)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return dest
    if parsed.scheme == "file":
        source = Path(parsed.path or parsed.netloc)
    else:
        source = Path(uri)
    if not source.is_absolute():
        source = Path.cwd() / source
    if not source.is_file():
        raise FileNotFoundError(f"Artifact not found: {uri} (resolved: {source})")
    dest.write_bytes(source.read_bytes())
    return dest


def prepare_tenant_artifacts(
    codebase_map_uri: str,
    constitution_uri: str,
) -> Tuple[Path, Path, tempfile.TemporaryDirectory]:
    """Fetch tenant artifacts into a temporary directory; caller must keep temp_dir alive."""
    temp_dir = tempfile.TemporaryDirectory(prefix="agent-tenant-")
    base = Path(temp_dir.name)
    map_path = fetch_artifact(codebase_map_uri, base / "codebase-map.json")
    rules_path = fetch_artifact(constitution_uri, base / "product-rules.md")
    return map_path, rules_path, temp_dir


def _agent_client(repo_root: Path, agent: str, api_key: str) -> LLMClient:
    """One agent's client, resolved from its own workload class (ADR 0121). Falls back to
    the caller's key, which in the hosted worker comes from the environment rather than a
    config file."""
    cfg = load_config(repo_root, agent=agent)
    cfg.api_key = getattr(cfg, "api_key", None) or api_key
    return UnifiedLLMClient(cfg)


def run_change_impact_pipeline(
    context: ContextBus,
    llm_client: LLMClient,
    map_path: Optional[Path] = None,
    rules_path: Optional[Path] = None,
    pu_client: Optional[LLMClient] = None,
    cia_client: Optional[LLMClient] = None,
) -> str:
    """Run PU → CIA pipeline and return the impact report.

    `pu_client` / `cia_client` carry each agent's own workload class (ADR 0121); without
    them both agents run on whatever the caller resolved, which on the hosted job was the
    process-wide default rather than either class row."""
    pu_agent = ProductUnderstandingAgent(pu_client or llm_client, map_path=map_path, rules_path=rules_path)
    pu_agent.execute(context)

    cia_agent = ChangeImpactAnalysisAgent(cia_client or llm_client)
    cia_agent.execute(context)

    return context.change_impact_report or "No change impact report generated."


def build_context_from_pr(
    diff: str,
    modified_files: list,
    metadata: dict,
    repo_root: Optional[str] = None,
) -> ContextBus:
    return ContextBus(
        git_diff=truncate_diff(diff),
        modified_files=modified_files,
        metadata={"repo_root": repo_root or ".", "pr": metadata},
    )


def _model_b_installation_token(
    tenant_config: TenantConfig,
    repo_full_name: str,
    github_app_id: str,
    github_app_private_key: str,
) -> str:
    """Exchange GitHub App credentials for a scoped installation token — falls back to
    the tenant's configured secret store (Vault/AWS/GCP/Azure) when the
    GITHUB_APP_ID/GITHUB_APP_PRIVATE_KEY env vars aren't set (see agent_core/secrets.py).
    Shared by the `impact-pr` analysis job and the `impact-pr-publish` comment job."""
    if not github_app_id or not github_app_private_key:
        from agent_core.secrets import default_resolver

        resolver = default_resolver()
        github_app_id = github_app_id or resolver.resolve(
            "github-app-id", env_var="GITHUB_APP_ID", tenant_env=tenant_config.environment
        )
        github_app_private_key = github_app_private_key or resolver.resolve(
            "github-app-private-key", env_var="GITHUB_APP_PRIVATE_KEY", tenant_env=tenant_config.environment
        )
    if not github_app_id or not github_app_private_key:
        raise RuntimeError(
            "GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY are required for Model B "
            "(set as env vars, or configure a secret store on this tenant's "
            "`environment` in the tenant registry)"
        )
    return get_installation_token(
        github_app_id,
        github_app_private_key,
        tenant_config.github_installation_id,
        repositories=[repo_full_name],
    )


_PR_REVIEW_APPROVED_HEADER = "## ✅ Change Impact — reviewed and approved"


def _pr_review_comment_body(decision: str, report: str, reason: Optional[str]) -> str:
    """The one sticky-comment body the `impact-pr-publish` job posts. Approve = the
    assessment under an approved header; reject = the ADR 0013 blocking comment (wording
    mirrors `agent_monitoring/api.py::reject_approval`) with the assessment below."""
    if decision == "approve":
        return f"{_PR_REVIEW_APPROVED_HEADER}\n\n{report}"
    lines = [
        "🚫 **Rejected — blocking**",
        "",
        "This change was rejected during human review in the Agent Platform and should "
        "not be merged as-is.",
        "",
        f"**Reason:** {reason or 'no reason given'}",
        "",
        "---",
        "",
        report,
    ]
    return "\n".join(lines)


def run_model_b_pr_publish(
    tenant_config: TenantConfig,
    *,
    repo_full_name: str,
    pr_number: int,
    decision: str,
    report: str,
    reason: Optional[str] = None,
    github_app_id: str = "",
    github_app_private_key: str = "",
) -> Dict[str, Any]:
    """Unit R11 / ADR 0064: post the single sticky PR comment once a human has resolved
    the `pr_review` gate. Enqueued as `agent-cli impact-pr-publish` by
    `agent_monitoring/api.py`'s approve/reject handlers — the GitHub App token exchange
    stays in the worker, never the API request path (ADR 0059). Raises on any GitHub
    error so the job is recorded `failed` with captured stderr."""
    if decision not in ("approve", "reject"):
        raise ValueError(f"decision must be 'approve' or 'reject', got {decision!r}")
    owner, repo_name = repo_full_name.split("/", 1)
    token = _model_b_installation_token(
        tenant_config, repo_full_name, github_app_id, github_app_private_key
    )
    body = _pr_review_comment_body(decision, report, reason)
    result = upsert_sticky_pr_comment(token, owner, repo_name, pr_number, body)
    return {
        "status": "success",
        "decision": decision,
        "comment_action": result.get("_action", "posted"),
        "repo": repo_full_name,
        "pr": pr_number,
    }


def run_model_b_pr_pipeline(
    tenant_config: TenantConfig,
    repo_full_name: str,
    pr_number: int,
    action: str,
    fireworks_api_key: str,
    github_app_id: str,
    github_app_private_key: str,
    history_engine: Any,
) -> Dict[str, Any]:
    """Steps 4-7 of the Model B (hosted webhook) pipeline: exchange GitHub App
    credentials, fetch the PR diff via the GitHub API, run PU + CIA, and upsert the
    sticky PR comment.

    Runs inside the `agent-cli impact-pr` subprocess the job queue dispatches, not
    synchronously inside the webhook request — `GitHubWebhookHandler.handle_request`
    (`cloud_deployment/agent_serverless/adapters/azure_functions.py`) only validates the
    signature, filters the action, resolves the tenant, and enqueues (mirrors the ADO
    Boards webhook's enqueue-only pattern, ADR 0024, extended to this path by ADR 0026).
    """
    owner, repo_name = repo_full_name.split("/", 1)

    run_record = history_engine.start_run(
        tenant_id=tenant_config.tenant_id,
        repo=repo_full_name,
        pr_number=pr_number,
        action=action,
        deployment_model=tenant_config.deployment_model,
    )

    try:
        token = _model_b_installation_token(
            tenant_config, repo_full_name, github_app_id, github_app_private_key
        )

        diff, modified_files, pr_metadata = fetch_pr_diff_via_api(token, owner, repo_name, pr_number)
        if not modified_files:
            history_engine.complete_run(run_record.run_id, status="skipped", error="No modified files")
            return {"status": "ignored", "message": "No modified files in PR"}

        map_path, rules_path, temp_dir = prepare_tenant_artifacts(
            tenant_config.codebase_map_uri,
            tenant_config.constitution_uri,
        )
        with temp_dir:
            context = build_context_from_pr(diff, modified_files, pr_metadata)
            llm_config = load_config(Path(__file__).resolve().parent.parent)
            llm_config.api_key = llm_config.api_key or fireworks_api_key
            if not llm_config.api_key:
                raise RuntimeError("LLM API key not configured")

            llm_client = UnifiedLLMClient(llm_config)
            # ADR 0121: resolve each agent's own class rather than letting both inherit the
            # process-wide default, which is neither agent's row in ADR 0116's table.
            repo_root = Path(__file__).resolve().parent.parent
            report = run_change_impact_pipeline(
                context,
                llm_client,
                map_path=map_path,
                rules_path=rules_path,
                pu_client=_agent_client(repo_root, "product_understanding", llm_config.api_key),
                cia_client=_agent_client(repo_root, "change_impact", llm_config.api_key),
            )

        # Unit R11 / ADR 0064: the hosted PR path is analysis-and-gate, not
        # analysis-and-report. Do not post the sticky comment now — hand the assessment
        # back so `cli.cmd_impact_pr` can open a pending `pr_review` approval. A human
        # approves or rejects it in the dashboard inbox and the follow-on
        # `impact-pr-publish` job posts the one sticky comment. Nothing reaches the PR
        # before the human decision. (The approval row is created in `cli.py`, which
        # already owns the monitoring-DB dependency for this flow — `pipeline.py` stays
        # out of `agent_monitoring`.)
        history_engine.complete_run(run_record.run_id, status="success", report=report)

        return {
            "status": "queued_for_review",
            "message": f"Change Impact Analysis queued for review — {repo_full_name} PR #{pr_number}",
            "report": report,
            "details": {
                "repo": repo_full_name,
                "repo_full_name": repo_full_name,
                "pr": pr_number,
                "action": action,
                "tenant_id": tenant_config.tenant_id,
                "run_id": run_record.run_id,
            },
        }
    except Exception as exc:
        logger.exception("Model B pipeline failed for %s PR #%s", repo_full_name, pr_number)
        history_engine.complete_run(run_record.run_id, status="error", error=str(exc))
        return {"status": "error", "message": str(exc)}

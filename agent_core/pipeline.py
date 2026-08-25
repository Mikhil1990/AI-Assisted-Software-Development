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


def run_change_impact_pipeline(
    context: ContextBus,
    llm_client: LLMClient,
    map_path: Optional[Path] = None,
    rules_path: Optional[Path] = None,
) -> str:
    """Run PU → CIA pipeline and return the impact report."""
    pu_agent = ProductUnderstandingAgent(llm_client, map_path=map_path, rules_path=rules_path)
    pu_agent.execute(context)

    cia_agent = ChangeImpactAnalysisAgent(llm_client)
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
        # Exchange GitHub App credentials for an installation token — falls back to the
        # tenant's configured secret store (Vault/AWS/GCP/Azure) when the
        # GITHUB_APP_ID/GITHUB_APP_PRIVATE_KEY env vars aren't set, instead of failing
        # outright (see agent_core/secrets.py).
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

        token = get_installation_token(
            github_app_id,
            github_app_private_key,
            tenant_config.github_installation_id,
            repositories=[repo_full_name],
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
            report = run_change_impact_pipeline(context, llm_client, map_path=map_path, rules_path=rules_path)

        comment_result = upsert_sticky_pr_comment(token, owner, repo_name, pr_number, report)
        comment_action = comment_result.get("_action", "posted")

        history_engine.complete_run(
            run_record.run_id, status="success", report=report, comment_action=comment_action
        )

        return {
            "status": "success",
            "message": f"Change Impact Analysis posted for {repo_full_name} PR #{pr_number}",
            "details": {
                "repo": repo_full_name,
                "pr": pr_number,
                "tenant_id": tenant_config.tenant_id,
                "run_id": run_record.run_id,
                "comment_action": comment_action,
            },
        }
    except Exception as exc:
        logger.exception("Model B pipeline failed for %s PR #%s", repo_full_name, pr_number)
        history_engine.complete_run(run_record.run_id, status="error", error=str(exc))
        return {"status": "error", "message": str(exc)}

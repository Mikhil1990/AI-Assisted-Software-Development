import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

from agent_core.cli_config import load_config
from agent_core.integrations.github_api import fetch_pr_diff_via_api, upsert_sticky_pr_comment
from agent_core.integrations.github_app import get_installation_token
from agent_core.models.client import UnifiedLLMClient
from agent_core.pipeline import build_context_from_pr, prepare_tenant_artifacts, run_change_impact_pipeline
from agent_core.tenant_registry import TenantRegistry
from agent_monitoring.history import AgentHistoryEngine

logger = logging.getLogger("agent_serverless.azure_functions")


def validate_github_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Validate GitHub webhook signature using HMAC SHA-256."""
    if not signature or not signature.startswith("sha256="):
        return False

    mac = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256)
    expected_signature = "sha256=" + mac.hexdigest()
    return hmac.compare_digest(expected_signature, signature)


class GitHubWebhookHandler:
    """Handler for Model B GitHub Webhooks (Azure Functions Webhook Receiver)."""

    def __init__(
        self,
        webhook_secret: str,
        fireworks_api_key: str,
        github_app_id: Optional[str] = None,
        github_app_private_key: Optional[str] = None,
        tenant_registry: Optional[TenantRegistry] = None,
        history_engine: Optional[AgentHistoryEngine] = None,
    ):
        self.webhook_secret = webhook_secret
        self.fireworks_api_key = fireworks_api_key
        self.github_app_id = github_app_id or os.environ.get("GITHUB_APP_ID", "")
        self.github_app_private_key = github_app_private_key or os.environ.get("GITHUB_APP_PRIVATE_KEY", "")
        self.tenant_registry = tenant_registry or TenantRegistry()
        self.history_engine = history_engine or AgentHistoryEngine()

    def handle_request(self, body_bytes: bytes, signature: str) -> Dict[str, Any]:
        """Process incoming GitHub webhook request (7-step Model B pipeline)."""
        # 1. Validate signature
        if not validate_github_signature(body_bytes, signature, self.webhook_secret):
            logger.warning("Invalid webhook signature rejected.")
            return {"status": "error", "message": "Invalid signature"}

        # 2. Parse body and filter actions
        try:
            event_data = json.loads(body_bytes.decode("utf-8"))
        except Exception as exc:
            logger.error("Failed to parse webhook JSON: %s", exc)
            return {"status": "error", "message": "Invalid JSON"}

        action = event_data.get("action")
        if action not in ("opened", "synchronize", "reopened"):
            logger.info("Ignoring non-PR trigger action: %s", action)
            return {"status": "ignored", "message": f"Action '{action}' ignored"}

        pull_request = event_data.get("pull_request", {})
        repo = event_data.get("repository", {})
        repo_full_name = repo.get("full_name", "")
        pr_number = pull_request.get("number")
        installation_id = (event_data.get("installation") or {}).get("id")

        if not repo_full_name or not pr_number:
            return {"status": "error", "message": "Missing repository or PR number in payload"}

        owner, repo_name = repo_full_name.split("/", 1)
        logger.info("Processing PR #%s for repo %s (action: %s)", pr_number, repo_full_name, action)

        # 3. Tenant registry lookup
        tenant_config = self._lookup_tenant(repo_full_name, installation_id)
        if not tenant_config:
            logger.warning("No tenant configuration found for repository: %s", repo_full_name)
            return {"status": "error", "message": "Tenant not configured"}

        if tenant_config.deployment_model == "A":
            logger.info("Repo %s uses Model A — skipping vendor-hosted webhook", repo_full_name)
            return {"status": "ignored", "message": "Repository configured for Model A (customer-hosted)"}

        if not tenant_config.codebase_map_uri or not tenant_config.constitution_uri:
            return {"status": "error", "message": "Tenant missing codebase_map_uri or constitution_uri"}

        run_record = self.history_engine.start_run(
            tenant_id=tenant_config.tenant_id,
            repo=repo_full_name,
            pr_number=pr_number,
            action=action,
            deployment_model=tenant_config.deployment_model,
        )

        try:
            # 4. Exchange GitHub App credentials for installation token — falls back to
            # the tenant's configured secret store (Vault/AWS/GCP/Azure) when the
            # GITHUB_APP_ID/GITHUB_APP_PRIVATE_KEY env vars aren't set, instead of
            # failing outright (see agent_core/secrets.py).
            github_app_id = self.github_app_id
            github_app_private_key = self.github_app_private_key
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

            # 5. Fetch PR diff via GitHub API
            diff, modified_files, pr_metadata = fetch_pr_diff_via_api(
                token, owner, repo_name, pr_number
            )
            if not modified_files:
                self.history_engine.complete_run(run_record.run_id, status="skipped", error="No modified files")
                return {"status": "ignored", "message": "No modified files in PR"}

            # 6. Load tenant artifacts and run PU + CIA agents
            map_path, rules_path, temp_dir = prepare_tenant_artifacts(
                tenant_config.codebase_map_uri,
                tenant_config.constitution_uri,
            )
            with temp_dir:
                context = build_context_from_pr(diff, modified_files, pr_metadata)
                llm_config = load_config(Path(__file__).resolve().parent.parent.parent.parent)
                llm_config.api_key = llm_config.api_key or self.fireworks_api_key
                if not llm_config.api_key:
                    raise RuntimeError("LLM API key not configured")

                llm_client = UnifiedLLMClient(llm_config)
                report = run_change_impact_pipeline(
                    context,
                    llm_client,
                    map_path=map_path,
                    rules_path=rules_path,
                )

            # 7. Upsert sticky PR comment via GitHub API
            comment_result = upsert_sticky_pr_comment(token, owner, repo_name, pr_number, report)
            comment_action = comment_result.get("_action", "posted")

            self.history_engine.complete_run(
                run_record.run_id,
                status="success",
                report=report,
                comment_action=comment_action,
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
            self.history_engine.complete_run(run_record.run_id, status="error", error=str(exc))
            return {"status": "error", "message": str(exc)}

    def _lookup_tenant(self, repo_full_name: str, installation_id: Optional[int]):
        tenant = self.tenant_registry.lookup_by_repo(repo_full_name)
        if tenant:
            return tenant
        if installation_id is not None:
            return self.tenant_registry.lookup_by_installation(installation_id)
        return None


# --- Azure Functions v2 (Python programming model) HTTP entry point ---
#
# Everything above this point is the cloud-agnostic Model B pipeline, imported directly
# by the GCP/AWS adapters and local_runner.py with no Azure SDK involved. `azure.functions`
# is imported lazily so this module stays importable without the `azure-functions` package
# installed — the same "thin per-cloud wrapper, no forked agent logic" pattern as
# gcp_functions.py::main() / aws_lambda.py::handler(), just written into this file since
# it's the one actually named for Azure.
try:
    import azure.functions as func
except ImportError:  # azure-functions not installed — GitHubWebhookHandler is still usable
    func = None

_azure_handler: Optional[GitHubWebhookHandler] = None


def _get_azure_handler() -> GitHubWebhookHandler:
    global _azure_handler
    if _azure_handler is None:
        webhook_secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
        if not webhook_secret:
            raise RuntimeError("GITHUB_WEBHOOK_SECRET is required for the Azure Functions adapter")
        _azure_handler = GitHubWebhookHandler(
            webhook_secret=webhook_secret,
            fireworks_api_key=os.environ.get("FIREWORKS_API_KEY", ""),
        )
    return _azure_handler


def _status_code_for(result: Dict[str, Any]) -> int:
    status = result.get("status")
    if status in ("success", "ignored"):
        return 200
    message = str(result.get("message", "")).lower()
    if "signature" in message:
        return 401
    if "not configured" in message or "not found" in message:
        return 404
    return 400


if func is not None:
    app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

    @app.route(route="github-webhook", methods=["POST"])
    def main(req: func.HttpRequest) -> func.HttpResponse:
        """Azure Functions v2 HTTP trigger entry point. Deploy by wiring this file as the
        function app's entry point (`func init` / host.json `scriptFile`) with a
        `requirements.txt` listing `azure-functions` plus the agent-platform packages —
        same manual vendoring/packaging step documented for the GCP/AWS adapters in this
        package's README, since Azure's build has no `uv pip install -e ..` equivalent for
        an unpublished local package either. Set `GITHUB_WEBHOOK_SECRET`, `FIREWORKS_API_KEY`,
        `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY` as Function App application settings.
        """
        signature = req.headers.get("X-Hub-Signature-256", "")
        body_bytes = req.get_body()

        try:
            handler = _get_azure_handler()
        except RuntimeError as exc:
            logger.error("Azure Functions adapter misconfigured: %s", exc)
            return func.HttpResponse(
                json.dumps({"status": "error", "message": str(exc)}),
                status_code=500,
                mimetype="application/json",
            )

        result = handler.handle_request(body_bytes, signature)
        return func.HttpResponse(
            json.dumps(result),
            status_code=_status_code_for(result),
            mimetype="application/json",
        )

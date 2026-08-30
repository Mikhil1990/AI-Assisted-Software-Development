import hashlib
import hmac
import json
import logging
import os
from typing import Any, Dict, Optional

from agent_core.tenant_registry import TenantRegistry
from agent_serverless.adapters._webhook_queue import WEBHOOK_FANOUT_ORG, enqueue_webhook_job
from agent_serverless.adapters.ado_boards_webhook import AdoBoardsWebhookHandler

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
    ):
        self.webhook_secret = webhook_secret
        self.fireworks_api_key = fireworks_api_key
        self.github_app_id = github_app_id or os.environ.get("GITHUB_APP_ID", "")
        self.github_app_private_key = github_app_private_key or os.environ.get("GITHUB_APP_PRIVATE_KEY", "")
        self.tenant_registry = tenant_registry or TenantRegistry()

    def handle_request(self, body_bytes: bytes, signature: str) -> Dict[str, Any]:
        """Process an incoming GitHub webhook request: validate, filter, resolve tenant,
        enqueue. The Model B pipeline itself (token exchange, diff fetch, PU+CIA, sticky
        comment) runs later, out of request, as the `agent-cli impact-pr` job the queue
        dispatches — see `agent_core.pipeline.run_model_b_pr_pipeline` (ADR 0026)."""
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

        # A GitHub push payload carries no `action` field (that's a PR-event thing) but
        # always has `ref`/`commits` — phase-d/06 task 02 Step 8: this handler is the one
        # place both the Model B PR pipeline below *and* Phase D's onboarded-repo re-index
        # are triggered from a webhook delivery, per Before-you-start #8 ("extend the
        # handler, don't fork per-adapter logic"). Independent of Model A/B tenant
        # registry lookups — a repo can be a Phase D `repo_connections` row, a Model B
        # tenant, both, or neither.
        if action is None and "commits" in event_data and str(event_data.get("ref", "")).startswith("refs/heads/"):
            return self._handle_push(event_data)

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

        # 4. Enqueue — never run the pipeline inline (mirrors the ADO Boards webhook's
        # enqueue-only pattern, ADR 0024, extended to this path by ADR 0026). The
        # `agent-cli impact-pr` subprocess `JobWorkerPool` dispatches re-derives the
        # tenant from `--tenant-id` and runs `agent_core.pipeline.run_model_b_pr_pipeline`
        # (steps 4-7 of the old inline pipeline: token exchange, diff fetch, PU+CIA,
        # sticky comment) — this handler's job is signature validation, action filtering,
        # tenant resolution (in-memory), and one `enqueue_webhook_job()` call (ADR 0059).
        argv = [
            "--repo-full-name", repo_full_name,
            "--pr", str(pr_number),
            "--action", action,
            "--tenant-id", tenant_config.tenant_id,
        ]
        job_id = enqueue_webhook_job("impact-pr", argv, org_id=tenant_config.tenant_id)

        return {
            "status": "success",
            "message": f"Change Impact Analysis queued for {repo_full_name} PR #{pr_number}",
            "details": {
                "repo": repo_full_name,
                "pr": pr_number,
                "tenant_id": tenant_config.tenant_id,
                "job_id": job_id,
            },
        }

    def _lookup_tenant(self, repo_full_name: str, installation_id: Optional[int]):
        tenant = self.tenant_registry.lookup_by_repo(repo_full_name)
        if tenant:
            return tenant
        if installation_id is not None:
            return self.tenant_registry.lookup_by_installation(installation_id)
        return None

    def _handle_push(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Phase D spec 06's D6 staleness policy: "re-index on webhook push, plus
        manual — no scheduled cron." A push carries no org_id, and resolving which
        connected org(s) own the pushed repo is a `repo_connections` DB lookup — so
        per ADR 0059 the request path does not do it. The handler enqueues exactly one
        `reindex-push` fan-out job under `WEBHOOK_FANOUT_ORG`; `agent-cli reindex-push`
        (the worker) does the `remote_url` match, stamps `last_push_seen_at`, and
        enqueues the per-connection `onboard-repo` reindex jobs — the same job shape
        `agent_monitoring/api.py::_enqueue_reindex_job` creates, so
        `agent_core/cli.py::cmd_onboard_repo`'s persistence path never learns its
        trigger was a webhook."""
        repo = event_data.get("repository", {})
        repo_full_name = repo.get("full_name", "")
        if not repo_full_name:
            return {"status": "error", "message": "Missing repository in push payload"}

        job_id = enqueue_webhook_job(
            "reindex-push",
            ["--repo-full-name", repo_full_name],
            org_id=WEBHOOK_FANOUT_ORG,
        )
        return {
            "status": "success",
            "message": f"Reindex fan-out queued for {repo_full_name}",
            "details": {"job_id": job_id},
        }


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


_azure_ado_handler: Optional[AdoBoardsWebhookHandler] = None


def _get_azure_ado_handler() -> AdoBoardsWebhookHandler:
    global _azure_ado_handler
    if _azure_ado_handler is None:
        auth_header = os.environ.get("ADO_WEBHOOK_AUTH_HEADER", "")
        if not auth_header:
            raise RuntimeError("ADO_WEBHOOK_AUTH_HEADER is required for the Azure Functions ADO Boards route")
        _azure_ado_handler = AdoBoardsWebhookHandler(webhook_secret=auth_header)
    return _azure_ado_handler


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
        `requirements.txt` listing `azure-functions` plus the pinned `agent-platform` Git
        ref (`agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@<release-tag>`),
        resolved over the org-scoped git credential — see this package's README (unit R2 /
        ADR 0052). Set `GITHUB_WEBHOOK_SECRET`, `FIREWORKS_API_KEY`,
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

    @app.route(route="ado-webhook", methods=["POST"])
    def ado_main(req: func.HttpRequest) -> func.HttpResponse:
        """ADO Boards service-hook route — a second route on the same Function App
        (ADR 0058), the same thin shim as `main` above: unwrap `(body_bytes,
        authorization_header)`, call `AdoBoardsWebhookHandler.handle_request`, map the
        result dict to an HTTP response. Set `ADO_WEBHOOK_AUTH_HEADER` (the full Basic
        `Authorization` value configured on the ADO subscription) and, optionally,
        `ADO_TRIGGER_STATE` as Function App application settings.
        """
        authorization = req.headers.get("Authorization", "")
        body_bytes = req.get_body()

        try:
            handler = _get_azure_ado_handler()
        except RuntimeError as exc:
            logger.error("Azure Functions ADO route misconfigured: %s", exc)
            return func.HttpResponse(
                json.dumps({"status": "error", "message": str(exc)}),
                status_code=500,
                mimetype="application/json",
            )

        result = handler.handle_request(body_bytes, authorization)
        return func.HttpResponse(
            json.dumps(result),
            status_code=_status_code_for(result),
            mimetype="application/json",
        )

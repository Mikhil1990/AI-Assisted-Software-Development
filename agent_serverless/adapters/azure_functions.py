import hashlib
import hmac
import json
import logging
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("agent_serverless.azure_functions")


class TenantConfig(BaseModel):
    tenant_id: str
    deployment_model: str = "B"
    github_installation_id: int
    repos: list[str] = Field(default_factory=list)
    codebase_map_uri: Optional[str] = None
    constitution_uri: Optional[str] = None


def validate_github_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Validate GitHub webhook signature using HMAC SHA-256."""
    if not signature or not signature.startswith("sha256="):
        return False
    
    # Calculate expected signature
    mac = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256)
    expected_signature = "sha256=" + mac.hexdigest()
    
    return hmac.compare_digest(expected_signature, signature)


class GitHubWebhookHandler:
    """Handler for Model B GitHub Webhooks (Azure Functions Webhook Receiver)."""

    def __init__(self, webhook_secret: str, fireworks_api_key: str):
        self.webhook_secret = webhook_secret
        self.fireworks_api_key = fireworks_api_key

    def handle_request(self, body_bytes: bytes, signature: str) -> Dict[str, Any]:
        """Process incoming GitHub webhook request."""
        # 1. Validate signature
        if not validate_github_signature(body_bytes, signature, self.webhook_secret):
            logger.warning("Invalid webhook signature rejected.")
            return {"status": "error", "message": "Invalid signature"}

        # 2. Parse body
        try:
            event_data = json.loads(body_bytes.decode("utf-8"))
        except Exception as e:
            logger.error(f"Failed to parse webhook JSON: {e}")
            return {"status": "error", "message": "Invalid JSON"}

        # 3. Filter actions
        action = event_data.get("action")
        if action not in ["opened", "synchronize", "reopened"]:
            logger.info(f"Ignoring non-PR trigger action: {action}")
            return {"status": "ignored", "message": f"Action '{action}' ignored"}

        pull_request = event_data.get("pull_request", {})
        repo = event_data.get("repository", {})
        repo_full_name = repo.get("full_name")
        pr_number = pull_request.get("number")

        logger.info(f"Processing PR #{pr_number} for repo {repo_full_name} (Action: {action})")

        # 4. Mock Tenant Registry Lookup
        tenant_config = self._lookup_tenant(repo_full_name)
        if not tenant_config:
            logger.warning(f"No tenant configuration found for repository: {repo_full_name}")
            return {"status": "error", "message": "Tenant not configured"}

        # 5. Execute Multi-Agent Pipeline (Stubbed)
        # In Spec 09, we will implement the full GitHub API integration to:
        #   - Fetch the PR diff using the installation token
        #   - Load codebase-map.json and product-rules.md from blob or cache
        #   - Run ProductUnderstandingAgent and ChangeImpactAnalysisAgent
        #   - Post the Markdown report back as a sticky comment
        
        return {
            "status": "success",
            "message": f"Successfully queued Change Impact Analysis for {repo_full_name} PR #{pr_number}",
            "details": {
                "repo": repo_full_name,
                "pr": pr_number,
                "tenant_id": tenant_config.tenant_id,
            }
        }

    def _lookup_tenant(self, repo_full_name: str) -> Optional[TenantConfig]:
        """Mock tenant lookup from database or registry."""
        # For demonstration, we return a mock tenant config if the repo matches
        if repo_full_name:
            return TenantConfig(
                tenant_id="tenant-123",
                github_installation_id=12345,
                repos=[repo_full_name],
                codebase_map_uri="https://storage.vendor.com/maps/tenant-123/codebase-map.json",
                constitution_uri="https://storage.vendor.com/constitutions/tenant-123/product-rules.md"
            )
        return None

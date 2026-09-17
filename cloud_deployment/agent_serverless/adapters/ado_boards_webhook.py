import hmac
import json
import logging
import os
from typing import Any, Dict, Optional

from agent_core.tenant_registry import TenantRegistry
from agent_serverless.adapters._webhook_queue import enqueue_webhook_job

logger = logging.getLogger("agent_serverless.ado_boards_webhook")

DEFAULT_TRIGGER_STATE = "Ready for Spec"


def validate_ado_signature(authorization_header: str, expected_secret: str) -> bool:
    """ADO Boards service hooks authenticate via an HTTP Basic Auth header configured on
    the subscription — there is no HMAC body signature like GitHub's. `expected_secret`
    is the full `Authorization` header value configured on the ADO service hook
    subscription (e.g. "Basic base64(user:pass)"), compared in constant time."""
    if not authorization_header or not expected_secret:
        return False
    return hmac.compare_digest(authorization_header, expected_secret)


class AdoBoardsWebhookHandler:
    """Receiver for ADO Boards work-item-updated service hooks (phase-2/03 task 02).

    Modelled on `GitHubWebhookHandler.handle_request` (azure_functions.py:49): validate
    the shared secret before parsing the body, filter to the configured trigger-state
    transition, resolve the tenant, then enqueue — never run Feature Planning inline
    (Verified Decision D4, ADR 0024).
    """

    def __init__(
        self,
        webhook_secret: str,
        tenant_registry: Optional[TenantRegistry] = None,
        trigger_state: Optional[str] = None,
    ):
        self.webhook_secret = webhook_secret
        self.tenant_registry = tenant_registry or TenantRegistry()
        self.trigger_state = trigger_state or os.environ.get("ADO_TRIGGER_STATE", DEFAULT_TRIGGER_STATE)

    def handle_request(self, body_bytes: bytes, authorization_header: str) -> Dict[str, Any]:
        # 1. Validate the shared secret before parsing the body.
        if not validate_ado_signature(authorization_header, self.webhook_secret):
            logger.warning("Invalid ADO webhook authorization rejected.")
            return {"status": "error", "message": "Invalid signature"}

        # 2. Parse body.
        try:
            event = json.loads(body_bytes.decode("utf-8"))
        except Exception as exc:
            logger.error("Failed to parse ADO webhook JSON: %s", exc)
            return {"status": "error", "message": "Invalid JSON"}

        # 3. Filter to the configured trigger-state transition. Everything else is a 200,
        # no-op — an ADO service hook that errors on uninteresting events gets disabled.
        event_type = event.get("eventType")
        resource = event.get("resource", {})
        state_change = (resource.get("fields") or {}).get("System.State") or {}
        new_state = state_change.get("newValue")

        if event_type != "workitem.updated" or new_state != self.trigger_state:
            logger.info("Ignoring ADO event (eventType=%s, newState=%s)", event_type, new_state)
            return {"status": "ignored", "message": f"Event '{event_type}' ignored"}

        work_item_id = resource.get("workItemId")
        revision_fields = ((resource.get("revision") or {}).get("fields")) or {}
        project = revision_fields.get("System.TeamProject")

        if not work_item_id or not project:
            return {"status": "error", "message": "Missing work item id or project in payload"}

        # 4. Resolve the tenant.
        tenant_config = self.tenant_registry.lookup_by_ado_project(project)
        if not tenant_config:
            logger.warning("No tenant configuration found for ADO project: %s", project)
            return {"status": "error", "message": "Tenant not configured"}

        # unit R19 tasks/05 (VD11, audit finding F5): `plan` now runs against a
        # per-run clone, never `/app` — it needs a repo connection to clone. Resolved
        # the same way the tenant itself is (`repo_connection_ids`, cached alongside
        # `repos` on the same tenant-config fetch) — no DB query in the request path
        # (ADR 0059/0060). Zero or more than one connected repo is unresolvable here
        # without guessing, so it is `ignored`, not enqueued.
        repo_connection_ids = getattr(tenant_config, "repo_connection_ids", None) or []
        if len(repo_connection_ids) != 1:
            logger.info(
                "ADO project %s (org %s) has %d connected repo(s) — cannot resolve one "
                "to clone, ignoring", project, tenant_config.tenant_id, len(repo_connection_ids),
            )
            return {
                "status": "ignored",
                "message": f"ADO project '{project}' maps to no single connected repo",
            }
        repo_connection_id = repo_connection_ids[0]

        # 5. Enqueue the work-item *reference* only — never fetch the ticket here
        # (ADR 0059). `agent-cli plan --from-ticket` (the worker) calls `get_ticket`,
        # builds the request text, and carries the D5 thin signal, all out of the
        # request path. Enqueue-only, never run Feature Planning inline (D4 / ADR 0024).
        try:
            argv = [
                "--from-ticket",
                "--ticket-key", str(work_item_id),
                "--ticket-provider", "ado",
                "--ado-organization", tenant_config.ado_organization or "",
                "--ado-project", project,
                "--repo-connection-id", repo_connection_id,
                "--org-id", tenant_config.tenant_id,
                "--initiated-by", "ado-boards-webhook",
            ]
            job_id = enqueue_webhook_job("plan", argv, org_id=tenant_config.tenant_id)

            return {
                "status": "success",
                "message": f"Enqueued plan job for work item {work_item_id}",
                "details": {
                    "tenant_id": tenant_config.tenant_id,
                    "work_item_id": work_item_id,
                    "job_id": job_id,
                },
            }
        except Exception as exc:
            logger.exception("ADO webhook enqueue failed for work item %s", work_item_id)
            return {"status": "error", "message": str(exc)}

import hmac
import json
import logging
import os
from typing import Any, Dict, Optional

from agent_core.integrations.ado_boards import get_ticket
from agent_core.tenant_registry import TenantRegistry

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

        try:
            # 5. Fetch and normalize the ticket; carry the D5 thinness signal, do not reject.
            ticket = get_ticket(
                str(work_item_id),
                organization=tenant_config.ado_organization,
                project=project,
            )

            request_text = f"{ticket.title}\n\n{ticket.body}".strip()
            if ticket.acceptance_criteria:
                request_text += "\n\nAcceptance Criteria:\n" + "\n".join(
                    f"- {item}" for item in ticket.acceptance_criteria
                )
            if ticket.is_thin:
                request_text = (
                    "[low-confidence: ticket has little description and no acceptance "
                    "criteria — plan from what is available]\n\n" + request_text
                )

            # 6. Submit — enqueue only, never run Feature Planning inline (D4/ADR 0024).
            from agent_core.orchestrator import enqueue_job

            argv = [
                "--request", request_text,
                "--initiated-by", "ado-boards-webhook",
                "--ticket-key", ticket.key,
                "--ticket-url", ticket.url,
                "--ticket-provider", "ado",
            ]
            if ticket.is_thin:
                argv.append("--ticket-thin")
            job_id = enqueue_job("plan", argv, org_id=tenant_config.tenant_id)

            return {
                "status": "success",
                "message": f"Enqueued plan job for {ticket.key}",
                "details": {
                    "tenant_id": tenant_config.tenant_id,
                    "ticket_key": ticket.key,
                    "is_thin": ticket.is_thin,
                    "job_id": job_id,
                },
            }
        except Exception as exc:
            logger.exception("ADO webhook processing failed for work item %s", work_item_id)
            return {"status": "error", "message": str(exc)}

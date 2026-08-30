"""AWS Lambda (Function URL / API Gateway HTTP API, payload format 2.0) adapter for
Model B (vendor-hosted webhook) — mirrors gcp_functions.py's approach: `objective.md`'s
delivery-layer rule ("no agent logic forked per cloud") means this file's only job is to
adapt one cloud's event/response shape into the cloud-agnostic `GitHubWebhookHandler`
(agent_serverless/adapters/azure_functions.py — despite the filename, `handle_request()`
itself takes only raw bytes + a signature string, no Azure-specific types) and back.

Deploy target: a Lambda Function URL (no API Gateway needed for a single webhook
endpoint) or an API Gateway HTTP API integration — both use the same payload format 2.0
event shape this module expects (`event["headers"]`, `event["body"]`,
`event["isBase64Encoded"]`).
"""

import base64
import json
import logging
import os
from typing import Any, Dict, Optional

from agent_serverless.adapters.ado_boards_webhook import AdoBoardsWebhookHandler
from agent_serverless.adapters.azure_functions import GitHubWebhookHandler

logger = logging.getLogger("agent_serverless.aws_lambda")

# Reused across warm invocations of the same execution environment (cold-start-only
# construction, same pattern as gcp_functions.py's module-level _handler) — the handlers
# are stateless per request beyond this.
_handler: Optional[GitHubWebhookHandler] = None
_ado_handler: Optional[AdoBoardsWebhookHandler] = None


def _get_handler() -> GitHubWebhookHandler:
    global _handler
    if _handler is None:
        webhook_secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
        if not webhook_secret:
            raise RuntimeError("GITHUB_WEBHOOK_SECRET is required for the AWS Lambda adapter")
        _handler = GitHubWebhookHandler(
            webhook_secret=webhook_secret,
            fireworks_api_key=os.environ.get("FIREWORKS_API_KEY", ""),
        )
    return _handler


def _get_ado_handler() -> AdoBoardsWebhookHandler:
    global _ado_handler
    if _ado_handler is None:
        auth_header = os.environ.get("ADO_WEBHOOK_AUTH_HEADER", "")
        if not auth_header:
            raise RuntimeError("ADO_WEBHOOK_AUTH_HEADER is required for the AWS Lambda ADO Boards route")
        _ado_handler = AdoBoardsWebhookHandler(webhook_secret=auth_header)
    return _ado_handler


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


def _get_header(headers: Dict[str, str], name: str) -> str:
    """Lambda Function URLs / API Gateway HTTP API lowercase header names, but this
    stays case-insensitive defensively rather than assuming that's always true."""
    name_lower = name.lower()
    for key, value in (headers or {}).items():
        if key.lower() == name_lower:
            return value
    return ""


def _extract_body_bytes(event: Dict[str, Any]) -> bytes:
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        return base64.b64decode(body)
    return body.encode("utf-8")


def _event_path(event: Dict[str, Any]) -> str:
    return str(
        event.get("rawPath")
        or ((event.get("requestContext") or {}).get("http") or {}).get("path", "")
        or ""
    )


def _json_response(status_code: int, result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(result),
    }


def _handle_ado(event: Dict[str, Any]) -> Dict[str, Any]:
    """Thin shim, same shape as the GitHub path in `handler` — no forked logic."""
    authorization = _get_header(event.get("headers", {}), "Authorization")
    body_bytes = _extract_body_bytes(event)
    try:
        ado_handler = _get_ado_handler()
    except RuntimeError as exc:
        logger.error("AWS Lambda ADO route misconfigured: %s", exc)
        return _json_response(500, {"status": "error", "message": str(exc)})
    result = ado_handler.handle_request(body_bytes, authorization)
    return _json_response(_status_code_for(result), result)


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """AWS Lambda entry point (Function URL / API Gateway HTTP API payload format 2.0).

    One Lambda, two routes (ADR 0058): a request whose `rawPath` ends `ado-webhook` is
    dispatched to `AdoBoardsWebhookHandler` (HTTP Basic auth); everything else is the
    GitHub route below.
    Deploy with, e.g.:

        aws lambda create-function \\
          --function-name github-webhook \\
          --runtime python3.12 \\
          --handler agent_serverless.adapters.aws_lambda.handler \\
          --environment "Variables={GITHUB_WEBHOOK_SECRET=...,FIREWORKS_API_KEY=...,GITHUB_APP_ID=...,GITHUB_APP_PRIVATE_KEY=...}" \\
          ...

    then attach a Function URL (`aws lambda create-function-url-config
    --auth-type NONE`) or an API Gateway HTTP API integration — either produces this
    same payload format 2.0 event shape.

    Uses the raw (possibly base64-decoded) body bytes, not a re-serialized JSON parse —
    re-serializing would change the bytes and invalidate the HMAC signature check in
    `GitHubWebhookHandler.handle_request()`, same reasoning as the GCP adapter's
    `request.get_data()` vs `request.get_json()` choice.
    """
    if _event_path(event).rstrip("/").endswith("ado-webhook"):
        return _handle_ado(event)

    signature = _get_header(event.get("headers", {}), "X-Hub-Signature-256")
    body_bytes = _extract_body_bytes(event)

    try:
        webhook_handler = _get_handler()
    except RuntimeError as exc:
        logger.error("AWS Lambda adapter misconfigured: %s", exc)
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"status": "error", "message": str(exc)}),
        }

    result = webhook_handler.handle_request(body_bytes, signature)
    return {
        "statusCode": _status_code_for(result),
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(result),
    }

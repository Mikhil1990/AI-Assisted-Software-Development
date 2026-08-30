"""GCP Cloud Functions (2nd gen, HTTP trigger) adapter for Model B (vendor-hosted
webhook) — reprioritized near-term 2026-08-16 for the wedge's first external tester, who
deploys on Google Cloud + Supabase (see docs/status/current-implementation.md § "Deployment
target: GCP + Supabase").

Thin event-normalization + HTTP wrapper only, per objective.md's delivery-layer rule: no
agent logic is forked per cloud. The entire Model B pipeline (signature validation,
tenant lookup, PU + CIA run, sticky PR comment) already lives in the cloud-agnostic
`GitHubWebhookHandler` (agent_serverless/adapters/azure_functions.py — despite the
filename, `handle_request()` itself takes only raw bytes + a signature string, no
Azure-specific types). This module's only job is to adapt a GCP Cloud Functions Gen2 /
Functions Framework `Request` into that call and its result back into an HTTP response —
the same role a real Azure entry point (`def main(req: func.HttpRequest)`, not yet
written in this repo) would play on that side.
"""

import json
import logging
import os
from typing import Any, Dict, Optional, Tuple

from agent_serverless.adapters.ado_boards_webhook import AdoBoardsWebhookHandler
from agent_serverless.adapters.azure_functions import GitHubWebhookHandler

logger = logging.getLogger("agent_serverless.gcp_functions")

# Reused across warm invocations of the same Cloud Functions instance (cold-start-only
# construction) — the handlers are stateless per request beyond this.
_handler: Optional[GitHubWebhookHandler] = None
_ado_handler: Optional[AdoBoardsWebhookHandler] = None


def _get_handler() -> GitHubWebhookHandler:
    global _handler
    if _handler is None:
        webhook_secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
        if not webhook_secret:
            raise RuntimeError("GITHUB_WEBHOOK_SECRET is required for the GCP Cloud Functions adapter")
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
            raise RuntimeError("ADO_WEBHOOK_AUTH_HEADER is required for the GCP Cloud Functions ADO Boards route")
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


def main(request) -> Tuple[str, int, Dict[str, str]]:
    """GCP Cloud Functions Gen2 HTTP entry point (Functions Framework signature:
    `(flask.Request) -> (body, status_code, headers)`). Deploy with, e.g.:

        gcloud functions deploy github-webhook \\
          --gen2 --runtime=python312 --region=us-central1 --trigger-http \\
          --entry-point=main \\
          --source=cloud_deployment/agent_serverless/adapters \\
          --set-env-vars=GITHUB_WEBHOOK_SECRET=...,FIREWORKS_API_KEY=...,GITHUB_APP_ID=...,GITHUB_APP_PRIVATE_KEY=...

    `request` is a Flask `Request` (functions_framework wraps the underlying GCP event
    into one). Use `.get_data()`, not `.get_json()`, for the raw body — re-serializing
    the parsed JSON would change its bytes and invalidate the HMAC signature check in
    `GitHubWebhookHandler.handle_request()`.

    One function, two routes (ADR 0058): a request whose path ends `ado-webhook` is
    dispatched to `AdoBoardsWebhookHandler` (HTTP Basic auth); everything else is the
    GitHub route. Deploy this one `main` entry point behind a URL that carries both
    paths (e.g. a Cloud Functions Gen2 function fronted by a load balancer / API
    Gateway path map, or two `gcloud functions deploy` targets sharing this source).
    """
    if _is_ado_route(request):
        return _handle_ado(request)
    return _handle_github(request)


def _is_ado_route(request) -> bool:
    path = str(getattr(request, "path", "") or "")
    return path.rstrip("/").endswith("ado-webhook")


def _handle_github(request) -> Tuple[str, int, Dict[str, str]]:
    signature = request.headers.get("X-Hub-Signature-256", "")
    body_bytes = request.get_data()

    try:
        handler = _get_handler()
    except RuntimeError as exc:
        logger.error("GCP adapter misconfigured: %s", exc)
        return json.dumps({"status": "error", "message": str(exc)}), 500, {"Content-Type": "application/json"}

    result = handler.handle_request(body_bytes, signature)
    return json.dumps(result), _status_code_for(result), {"Content-Type": "application/json"}


def _handle_ado(request) -> Tuple[str, int, Dict[str, str]]:
    """Thin shim, same shape as `_handle_github` — no forked logic."""
    authorization = request.headers.get("Authorization", "")
    body_bytes = request.get_data()

    try:
        handler = _get_ado_handler()
    except RuntimeError as exc:
        logger.error("GCP ADO route misconfigured: %s", exc)
        return json.dumps({"status": "error", "message": str(exc)}), 500, {"Content-Type": "application/json"}

    result = handler.handle_request(body_bytes, authorization)
    return json.dumps(result), _status_code_for(result), {"Content-Type": "application/json"}

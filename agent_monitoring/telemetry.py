"""Request-level observability for the hosted dashboard/API process.

Two independent, env-gated pieces wired into create_app() (agent_monitoring/api.py):

1. Azure Monitor OpenTelemetry — real request/dependency/exception telemetry shipped to
   Application Insights, active only when APPLICATIONINSIGHTS_CONNECTION_STRING is set
   (infra/dashboard/main.bicep already sets it as an App Service setting; before this
   module existed nothing in the process read it, so the resource was provisioned but
   inert — see docs/status/backend-ui.md's 2026-08-26 entries).
2. Debug-capture mode — a short-lived diagnostic middleware, off by default, that logs
   every incoming request's headers to help reproduce a live bug (originally: a 403 on
   POST /api/tokens where the browser's outgoing X-CSRF-Token header couldn't be
   confirmed from the client side alone). Turn AGENT_MONITORING_DEBUG_CAPTURE on for the
   live-repro window only, then off again — this is not a permanent verbose-logging mode.
"""

import logging
import os
from typing import Awaitable, Callable

from fastapi import FastAPI, Request, Response

logger = logging.getLogger(__name__)

# Header values that are themselves ambient browser credentials — logging them verbatim
# would put a session hijack vector or bearer token into the log/App Insights stream.
# Everything else (including X-CSRF-Token, which is only useful read alongside the
# cookie it's compared against and is not itself a bearer credential) is logged as-is.
_REDACTED_HEADERS = {"cookie", "authorization"}


def _truthy(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "on")


def configure_azure_monitor(app: FastAPI) -> bool:
    """Wire Azure Monitor OpenTelemetry into `app` if a connection string is configured.

    No-op (returns False) when APPLICATIONINSIGHTS_CONNECTION_STRING is unset — every
    other deployment shape (local, CLI, non-Azure hosts) never imports these packages.
    """
    if not os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
        return False

    from azure.monitor.opentelemetry import configure_azure_monitor as _configure
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    _configure()
    # The hosted process starts through `uvicorn.run(create_app())`, so the root logger stays at
    # WARNING and every INFO line of ours was dropped before the exporter (zero AppTraces rows,
    # measured 2026-10-10). Lower only the two loggers that carry `llm_call` lines — the model
    # client (calls made in this process) and the job worker (re-logged job lines) — never the
    # root, which also carries the Azure SDK's per-request INFO lines (ADR 0260 §7).
    for name in ("agent_core.models.client", "agent_core.orchestrator"):
        if logging.getLogger(name).getEffectiveLevel() > logging.INFO:
            logging.getLogger(name).setLevel(logging.INFO)
    FastAPIInstrumentor().instrument_app(app)
    logger.info("Azure Monitor OpenTelemetry configured for this process")
    return True


def configure_debug_capture(app: FastAPI) -> bool:
    """Register the debug-capture request-header logger if AGENT_MONITORING_DEBUG_CAPTURE
    is truthy. No-op (returns False) otherwise — this is the default, and is meant to be.
    """
    if not _truthy(os.environ.get("AGENT_MONITORING_DEBUG_CAPTURE", "")):
        return False

    @app.middleware("http")
    async def _log_request_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        header_summary = {
            name: ("<redacted>" if name.lower() in _REDACTED_HEADERS else value)
            for name, value in request.headers.items()
        }
        logger.warning(
            "DEBUG_CAPTURE %s %s headers=%s", request.method, request.url.path, header_summary
        )
        return await call_next(request)

    logger.warning(
        "AGENT_MONITORING_DEBUG_CAPTURE is ON — logging request headers for every request. "
        "This is a temporary diagnostic aid: turn it off once the live repro is captured."
    )
    return True

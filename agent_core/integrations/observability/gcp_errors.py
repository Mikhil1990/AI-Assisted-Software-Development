"""GCP Error Reporting observability adapter (spec phase-3/06 unit A6) — the only module in
this repo allowed to import `google.cloud.errorreporting_v1beta1` / `google.cloud.logging`
for observability. One bounded Error Reporting `list_events` call per error group, mapped to
the family's normalized `ObservabilitySignal`.

Read-only by construction: the one call this module makes is `ErrorStatsServiceClient.list_events`,
a list — so a write is impossible rather than merely absent, the same design line
`agent_core/integrations/gcp_resource_query.py` drew for Track C (Cloud Asset `list_assets`).
`google.cloud.error_reporting.Client` — the *reporting* (write) client — is deliberately not
imported here; the read path is `errorreporting_v1beta1`.

`alert_ref` is the Error Reporting **group id** the alert fired for — named by the alert
payload, not stored per-tenant (VD2, no new `TenantEnvironment` field). The project is
resolved exactly as `gcp_resource_query.py` resolves it (`gcp-project-id` via `SecretResolver`,
falling back to `tenant_env.gcp.secret_manager_project`).

Credentials resolve **federated-first** (unit R12, [ADR 0079](../../../docs/decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)):
`resolve_cloud_credential("gcp", …)` returns a short-lived Workload-Identity-Federation
credential when the org holds an active GCP `observability_read` grant, and **`None`**
when it does not. This client took **no credentials argument at all** until R12, so on `None`
it is constructed exactly as before — ambient Application Default Credentials — which is what
keeps every existing GCP deployment working (spec phase-b/30 Review Note 4).

On the ambient-ADC path the credential must be pre-scoped to `roles/errorreporting.viewer`;
`roles/viewer` is **no longer the recommended grant** and is rejected on the federated path
outright (ADR 0078 §5).
"""

import logging
from datetime import timezone
from typing import Any, Dict, List, Optional

from agent_core.integrations.observability.base import ErrorEvent, ObservabilitySignal
from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)

__all__ = ["query_gcp_errors", "query_gcp_logging_window"]


def _report_location(event: Dict[str, Any]) -> Dict[str, Any]:
    return (event.get("context") or {}).get("reportLocation") or {}


def _location_ref(loc: Dict[str, Any]) -> str:
    path = str(loc.get("filePath") or "")
    line = loc.get("lineNumber")
    if path and line is not None:
        return f"{path}:{line}"
    return path or str(loc.get("functionName") or "")


def _first_line(message: str) -> str:
    return message.splitlines()[0] if message else ""


def _map_response(raw: Dict[str, Any]) -> ObservabilitySignal:
    """Pure mapping from an Error Reporting `list_events` response (`{"errorEvents": [...]}` —
    each event a `{eventTime, serviceContext, message, context}` dict) to `ObservabilitySignal`.
    No I/O, fixture-testable. `groupId` (the queried `alert_ref`) is carried on `raw` by the
    thin caller so the signal can name the incident it describes."""
    raw_events: List[Dict[str, Any]] = list(raw.get("errorEvents") or [])
    group_id = str(raw.get("groupId") or "")

    events = [
        ErrorEvent(
            signature=_location_ref(_report_location(ev)) or _first_line(str(ev.get("message") or "")),
            message=_first_line(str(ev.get("message") or "")),
            service=str((ev.get("serviceContext") or {}).get("service") or ""),
            severity="error",
            occurred_at=str(ev.get("eventTime") or ""),
            count=1,
            external_id=_location_ref(_report_location(ev)),
            source_provider="gcp",
            stack_trace=str(ev.get("message") or "") or None,
        )
        for ev in raw_events
    ]

    files = sorted(
        {
            str(_report_location(ev).get("filePath"))
            for ev in raw_events
            if _report_location(ev).get("filePath")
        }
    )

    if events:
        top = events[0]
        title = f"{top.service}: {top.message}" if top.service else top.message
        severity = top.severity
        occurred_at = top.occurred_at
        summary = top.message
    else:
        title = "GCP Error Reporting query returned no events"
        severity = "information"
        occurred_at = ""
        summary = ""

    return ObservabilitySignal(
        title=title,
        severity=severity,
        occurred_at=occurred_at,
        summary=summary,
        source_provider="gcp",
        external_id=group_id,
        events=events,
        files=files,
    )


def query_gcp_errors(
    alert_ref: str,
    resolver: Optional[SecretResolver] = None,
    tenant_env: Optional[TenantEnvironment] = None,
) -> ObservabilitySignal:
    """Issue one bounded Error Reporting `list_events` query for the `alert_ref` error group
    and map the response to `ObservabilitySignal`. Credentials come from an active GCP cloud
    grant, when the org holds one, and otherwise from ambient Application Default
    Credentials; the project id comes only from `SecretResolver` / `tenant_env` — no adapter reads an
    env var directly."""
    if not alert_ref:
        raise ValueError("alert_ref (the GCP Error Reporting group id) is required for a query")

    resolver = resolver or default_resolver()
    project = resolver.resolve(
        "gcp-project-id", env_var="AGENT_GCP_PROJECT_ID", tenant_env=tenant_env
    ) or (
        tenant_env.gcp.secret_manager_project
        if tenant_env is not None and tenant_env.gcp is not None
        else None
    )
    # Federated first (R12). `None` -> the ambient-ADC path below, unchanged.
    from agent_core.cloud_credentials import (
        missing_cloud_credential_message,
        resolve_cloud_credential,
    )

    org_id = tenant_env.tenant_id if tenant_env is not None else None
    federated = resolve_cloud_credential("gcp", org_id, "observability_read")
    if not project:
        raise ValueError(
            missing_cloud_credential_message(
                "gcp",
                "set AGENT_GCP_PROJECT_ID (or a gcp-project-id secret), or "
                "tenant_env.gcp.secret_manager_project, and configure Application Default "
                "Credentials pre-scoped to roles/errorreporting.viewer — roles/viewer is no "
                "longer the recommended grant."
            )
        )

    try:
        from google.cloud import errorreporting_v1beta1
    except ImportError as exc:
        raise ImportError(
            "google-cloud-error-reporting isn't installed — run `uv sync --extra gcp-observability`"
        ) from exc

    # The kwarg is present ONLY when a federated credential resolved — omitting it keeps every
    # current ambient-ADC deployment working byte-identically (Review Note 4).
    client_kwargs = {"credentials": federated.credential} if federated is not None else {}
    client = errorreporting_v1beta1.ErrorStatsServiceClient(**client_kwargs)
    # Read-only: list_events is the Error Stats service's list call; no write method is referenced.
    response = client.list_events(
        request={
            "project_name": f"projects/{project}",
            "group_id": alert_ref,
        }
    )
    error_events = [
        {
            "eventTime": getattr(ev, "event_time", None) and ev.event_time.rfc3339(),
            "message": getattr(ev, "message", ""),
            "serviceContext": {
                "service": getattr(getattr(ev, "service_context", None), "service", ""),
                "version": getattr(getattr(ev, "service_context", None), "version", ""),
            },
            "context": {
                "reportLocation": {
                    "filePath": getattr(
                        getattr(getattr(ev, "context", None), "report_location", None),
                        "file_path",
                        "",
                    ),
                    "lineNumber": getattr(
                        getattr(getattr(ev, "context", None), "report_location", None),
                        "line_number",
                        None,
                    ),
                    "functionName": getattr(
                        getattr(getattr(ev, "context", None), "report_location", None),
                        "function_name",
                        "",
                    ),
                }
            },
        }
        for ev in response
    ]
    raw = {"errorEvents": error_events, "groupId": alert_ref}
    return _map_response(raw)


_GCP_SEVERITY = {
    "DEFAULT": "unknown", "DEBUG": "verbose", "INFO": "information", "NOTICE": "information",
    "WARNING": "warning", "ERROR": "error", "CRITICAL": "critical", "ALERT": "critical", "EMERGENCY": "critical",
}


def query_gcp_logging_window(
    project: Optional[str],
    since,
    until,
    max_rows: int = 200,
    problems_only: bool = True,
) -> List[Dict[str, Any]]:
    """One bounded Cloud Logging `list_entries` read between `since` and `until` for
    `agent-cli logdigest` (spec phase-b/48 VD7, ADR 0174 §7). Runs on the developer's own
    `gcloud` sign-in — Application Default Credentials, nothing stored. `project=None` uses the
    ADC default project. Returns flat digest records, oldest first."""
    try:
        from google.cloud import logging as gcp_logging
    except ImportError as exc:
        raise ImportError("google-cloud-logging isn't installed — run `uv sync --extra gcp-observability`") from exc
    from agent_core.integrations.observability.base import window_record

    def _stamp(value) -> str:
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    log_filter = f'timestamp >= "{_stamp(since)}" AND timestamp <= "{_stamp(until)}"'
    if problems_only:
        log_filter += " AND severity >= WARNING"
    client = gcp_logging.Client(project=project) if project else gcp_logging.Client()
    records: List[Dict[str, Any]] = []
    # Read-only: list_entries is the Logging SDK's read call; no write method is referenced.
    for entry in client.list_entries(
        filter_=log_filter, order_by=gcp_logging.ASCENDING, max_results=max(1, min(int(max_rows), 1000))
    ):
        payload = entry.payload
        message = payload if isinstance(payload, str) else (payload or {}).get("message") or str(payload)
        labels = (entry.resource.labels if entry.resource else None) or {}
        records.append(window_record(
            entry.timestamp.astimezone(timezone.utc).isoformat(timespec="milliseconds") if entry.timestamp else None,
            "gcp-logging", _GCP_SEVERITY.get(str(entry.severity or "DEFAULT").upper(), "unknown"),
            str(message).rstrip(), service=labels.get("service_name") or labels.get("function_name"),
            correlation_id=(entry.trace or None), attrs={"log_name": entry.log_name},
        ))
    return records

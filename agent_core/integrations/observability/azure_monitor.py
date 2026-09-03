"""Azure Monitor / Application Insights observability adapter (spec phase-3/06 unit A6) —
the only module in this repo allowed to import `azure.monitor.query`. One bounded KQL query
against Log Analytics per alert, mapped to the family's normalized `ObservabilitySignal`.

Read-only by construction: the one call this module makes is `query_workspace`, a read, so a
write is impossible rather than merely absent — same design line
`agent_core/integrations/azure_resource_query.py` drew for Track C.
"""

import logging
from typing import Any, Dict, List, Optional

from agent_core.integrations.observability.base import (
    ErrorEvent,
    ObservabilitySignal,
)
from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)

__all__ = ["query_azure_monitor"]

# Application Insights SeverityLevel: 0=Verbose, 1=Information, 2=Warning, 3=Error, 4=Critical.
_SEVERITY_BY_LEVEL = {0: "verbose", 1: "information", 2: "warning", 3: "error", 4: "critical"}

# One bounded query for a single alert's detail window — never a sweep. `datatable` binds the
# alert's own correlation id (`{alert_ref}` is parameterized by the caller, not string-formatted
# into the query text) so the result is scoped to one incident.
_KQL_TEMPLATE = (
    "AppExceptions | where OperationId == '{alert_ref}' "
    "| project TimeGenerated, OperationName, AppRoleName, SeverityLevel, Message, "
    "ProblemId, OuterMessage, Count, OperationId"
)


def _map_response(raw: Dict[str, Any]) -> ObservabilitySignal:
    """Pure mapping from a Log Analytics query result (the `{"tables": [...]}` shape the
    KQL REST/SDK response carries) to `ObservabilitySignal`. No I/O, fixture-testable."""
    table = raw["tables"][0]
    columns = [c["name"] for c in table["columns"]]
    rows: List[Dict[str, Any]] = [dict(zip(columns, row)) for row in table["rows"]]

    events = [
        ErrorEvent(
            signature=str(row.get("ProblemId") or ""),
            message=str(row.get("Message") or ""),
            service=str(row.get("AppRoleName") or ""),
            severity=_SEVERITY_BY_LEVEL.get(row.get("SeverityLevel"), "error"),
            occurred_at=str(row.get("TimeGenerated") or ""),
            count=int(row.get("Count") or 0),
            external_id=str(row.get("OperationId") or ""),
            source_provider="azure",
            stack_trace=row.get("OuterMessage") or None,
        )
        for row in rows
    ]

    if events:
        top = events[0]
        title = f"{top.service}: {top.message}" if top.service else top.message
        severity = top.severity
        occurred_at = top.occurred_at
        summary = top.message
        external_id = top.external_id
    else:
        title = "Azure Monitor query returned no events"
        severity = "information"
        occurred_at = ""
        summary = ""
        external_id = ""

    return ObservabilitySignal(
        title=title,
        severity=severity,
        occurred_at=occurred_at,
        summary=summary,
        source_provider="azure",
        external_id=external_id,
        events=events,
    )


def query_azure_monitor(
    alert_ref: str,
    resolver: Optional[SecretResolver] = None,
    tenant_env: Optional[TenantEnvironment] = None,
) -> ObservabilitySignal:
    """Issue one bounded KQL query against `tenant_env.azure.log_analytics_workspace_id` for
    `alert_ref`'s detail, and map the response to `ObservabilitySignal`. Credentials come
    only from `SecretResolver` — no adapter reads an env var directly."""
    if tenant_env is None or tenant_env.azure is None or not tenant_env.azure.log_analytics_workspace_id:
        raise ValueError(
            "tenant_env.azure.log_analytics_workspace_id is required for an observability query"
        )

    resolver = resolver or default_resolver()

    try:
        from azure.monitor.query import LogsQueryClient
    except ImportError as exc:
        raise ImportError(
            "azure-monitor-query isn't installed — run `uv sync --extra azure-observability`"
        ) from exc

    # Federated first (R12). `None` -> the SecretResolver path below, completely unchanged.
    # On Azure `None` also covers "no managed identity is reachable here" (ADR 0080 §4),
    # which is every non-Azure runtime — supported, never an error.
    from agent_core.cloud_credentials import (
        missing_cloud_credential_message,
        resolve_cloud_credential,
    )

    federated = resolve_cloud_credential(
        "azure", tenant_env.tenant_id, "observability_read"
    )
    if federated is not None:
        # `ClientAssertionCredential` is an `azure.core.credentials.TokenCredential`, the
        # same protocol `ClientSecretCredential` satisfies, so `LogsQueryClient` takes it
        # unchanged.
        credential = federated.credential
    else:
        azure_tenant_id = resolver.resolve(
            "azure-tenant-id", env_var="AGENT_AZURE_TENANT_ID", tenant_env=tenant_env
        )
        client_id = resolver.resolve(
            "azure-client-id", env_var="AGENT_AZURE_CLIENT_ID", tenant_env=tenant_env
        )
        client_secret = resolver.resolve(
            "azure-client-secret", env_var="AGENT_AZURE_CLIENT_SECRET", tenant_env=tenant_env
        )
        if not (azure_tenant_id and client_id and client_secret):
            raise ValueError(
                missing_cloud_credential_message(
                    "azure",
                    "set AGENT_AZURE_TENANT_ID/AGENT_AZURE_CLIENT_ID/"
                    "AGENT_AZURE_CLIENT_SECRET, or a secret store named by "
                    "tenant_env.azure.key_vault_uri (azure-tenant-id/azure-client-id/"
                    "azure-client-secret)"
                )
            )

        try:
            from azure.identity import ClientSecretCredential
        except ImportError as exc:
            raise ImportError(
                "azure-identity isn't installed — run `uv sync --extra azure-observability`"
            ) from exc

        credential = ClientSecretCredential(azure_tenant_id, client_id, client_secret)

    client = LogsQueryClient(credential)

    query = _KQL_TEMPLATE.format(alert_ref=alert_ref)
    # Read-only: .query_workspace is the Logs SDK's read call, no write/delete/update method
    # is ever referenced in this module.
    response = client.query_workspace(
        workspace_id=tenant_env.azure.log_analytics_workspace_id, query=query, timespan=None
    )
    raw = {
        "tables": [
            {
                "name": table.name,
                "columns": [{"name": c} for c in table.columns],
                "rows": [list(row) for row in table.rows],
            }
            for table in response.tables
        ]
    }
    return _map_response(raw)

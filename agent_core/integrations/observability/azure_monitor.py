"""Azure Monitor / Application Insights observability adapter (spec phase-3/06 unit A6) —
the only module in this repo allowed to import `azure.monitor.query`. One bounded KQL query
against Log Analytics per alert, mapped to the family's normalized `ObservabilitySignal`.

Read-only by construction: the one call this module makes is `query_workspace`, a read, so a
write is impossible rather than merely absent — same design line
`agent_core/integrations/azure_resource_query.py` drew for Track C.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from agent_core.integrations.observability.base import (
    ErrorEvent,
    ObservabilitySignal,
)
from agent_core.models.tenant import AzureEnvironment, TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)

__all__ = ["query_azure_monitor", "query_azure_monitor_window", "query_log_analytics_window"]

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

# spec phase-3/10 (unit A12): the one fixed window query behind `agent-cli logdigest`. It has
# no placeholders — the window is bound through `query_workspace(timespan=...)`, and the
# correlation-id filter and row cap are applied to the result, so no caller value is ever
# written into query text (Review Note 3). `_WINDOW_ROW_CAP` is the server-side bound.
_WINDOW_ROW_CAP = 1000
_WINDOW_KQL_HEAD = (
    "union withsource=SourceTable AppExceptions, AppRequests, AppTraces "
    "| project TimeGenerated, SourceTable, AppRoleName, OperationId, OperationName, "
    "SeverityLevel, Message, OuterMessage, ProblemId, Name, ResultCode, Success, DurationMs "
)
_WINDOW_KQL_TAIL = "| order by TimeGenerated asc | take 1000"
_WINDOW_KQL = _WINDOW_KQL_HEAD + _WINDOW_KQL_TAIL
# The default for `logdigest`: exceptions, failed requests and warning-or-worse traces only, so
# the row cap is spent on problems rather than on successful health-check requests.
_WINDOW_KQL_PROBLEMS = (
    _WINDOW_KQL_HEAD
    + "| where SourceTable == 'AppExceptions' or (SourceTable == 'AppRequests' and Success == false) "
    "or (SourceTable == 'AppTraces' and SeverityLevel >= 2) "
    + _WINDOW_KQL_TAIL
)
# Columns already carried by a record's top-level keys; repeating them in `attrs` only costs tokens.
_PROMOTED_COLUMNS = {"TimeGenerated", "OperationId", "AppRoleName", "Message", "ProblemId"}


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

    client = _logs_client(resolver or default_resolver(), tenant_env)

    query = _KQL_TEMPLATE.format(alert_ref=alert_ref)
    # Read-only: .query_workspace is the Logs SDK's read call, no write/delete/update method
    # is ever referenced in this module.
    response = client.query_workspace(
        workspace_id=tenant_env.azure.log_analytics_workspace_id, query=query, timespan=None
    )
    return _map_response(_raw_tables(response))


def _raw_tables(response: Any) -> Dict[str, Any]:
    """The SDK response as the `{"tables": [...]}` shape the pure mappers read. A partial
    result (`LogsQueryPartialResult`) carries its rows on `partial_data` instead of `tables`."""
    tables = getattr(response, "tables", None) or getattr(response, "partial_data", None) or []
    return {
        "tables": [
            {
                "name": table.name,
                "columns": [{"name": c} for c in table.columns],
                "rows": [list(row) for row in table.rows],
            }
            for table in tables
        ]
    }


def _logs_client(
    resolver: SecretResolver, tenant_env: TenantEnvironment, allow_cli_login: bool = False
) -> Any:
    """A `LogsQueryClient` on the federated credential if the org has one, else on the
    `SecretResolver` service-principal credential. Shared by both queries in this module.
    `allow_cli_login` (ADR 0126, the window query only) adds a third tier: the local
    `az login` when both of those are absent."""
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
        if not (azure_tenant_id and client_id and client_secret) and allow_cli_login:
            try:
                from azure.identity import AzureCliCredential
            except ImportError as exc:
                raise ImportError(
                    "azure-identity isn't installed — run `uv sync --extra azure-observability`"
                ) from exc
            return LogsQueryClient(AzureCliCredential())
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

    return LogsQueryClient(credential)


def _iso(value: Any) -> Optional[str]:
    """A Log Analytics `TimeGenerated` (a datetime from the SDK, a string in a fixture) as
    the UTC ISO string `agent_core.cli.logdigest` sorts on."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _map_window_rows(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Pure mapping from a `_WINDOW_KQL` result to the flat digest record shape (spec
    phase-3/10 VD3) — the same keys `agent_core.cli.logdigest.parse_log_lines` emits. Levels
    use this module's `_SEVERITY_BY_LEVEL` vocabulary; every KQL column rides in `attrs`."""
    records: List[Dict[str, Any]] = []
    for table in raw.get("tables", []):
        columns = [c["name"] for c in table["columns"]]
        for values in table["rows"]:
            row = dict(zip(columns, values))
            if row.get("SeverityLevel") is not None:
                level = _SEVERITY_BY_LEVEL.get(row["SeverityLevel"], "unknown")
            elif row.get("SourceTable") == "AppRequests":
                level = "information" if row.get("Success") in (True, "True", "true", 1) else "error"
            else:
                level = "error" if row.get("SourceTable") == "AppExceptions" else "unknown"
            message = row.get("Message") or row.get("OuterMessage") or row.get("Name") or ""
            records.append(
                {
                    "ts": _iso(row.get("TimeGenerated")),
                    "source": "appinsights",
                    "level": level,
                    "message": str(message),
                    "correlation_id": row.get("OperationId") or None,
                    "service": row.get("AppRoleName") or None,
                    "exception_signature": row.get("ProblemId") or None,
                    "attrs": {
                        k: v for k, v in row.items() if k not in _PROMOTED_COLUMNS and v not in (None, "")
                    },
                }
            )
    return records


def query_azure_monitor_window(
    workspace_id: str,
    since: datetime,
    until: datetime,
    correlation_id: Optional[str] = None,
    max_rows: int = 200,
    resolver: Optional[SecretResolver] = None,
    tenant_env: Optional[TenantEnvironment] = None,
    problems_only: bool = False,
) -> List[Dict[str, Any]]:
    """One bounded read of App Insights exceptions, requests and traces between `since` and
    `until` (spec phase-3/10 VD2), for `agent-cli logdigest`. One-shot — never a sweep or a
    poll (ADR 0068). Nothing caller-supplied enters the query text: the window is bound
    through the SDK's `timespan` argument, and `correlation_id` (a substring of
    `OperationId`) and `max_rows` are applied to the server-capped result. `problems_only`
    picks the fixed `_WINDOW_KQL_PROBLEMS` template instead. With no federated or
    service-principal credential it falls back to the local `az login` (ADR 0126). Returns
    flat digest records, oldest first."""
    if not workspace_id:
        raise ValueError("a Log Analytics workspace id is required for an App Insights window query")
    if tenant_env is None:
        tenant_env = TenantEnvironment(
            tenant_id="local",
            cloud_provider="azure",
            azure=AzureEnvironment(log_analytics_workspace_id=workspace_id),
        )
    max_rows = max(1, min(int(max_rows), _WINDOW_ROW_CAP))

    client = _logs_client(resolver or default_resolver(), tenant_env, allow_cli_login=True)
    # Read-only: the same single `query_workspace` read call as `query_azure_monitor`.
    response = client.query_workspace(
        workspace_id=workspace_id,
        query=_WINDOW_KQL_PROBLEMS if problems_only else _WINDOW_KQL,
        timespan=(since, until),
    )
    records = _map_window_rows(_raw_tables(response))
    if correlation_id:
        records = [r for r in records if correlation_id in (r["correlation_id"] or "")]
    return records[:max_rows]


# spec phase-b/48 (ADR 0174 §7): the platform's own log tables, for a product with no App Insights.
# `isfuzzy=true` skips tables the workspace does not have; `column_ifexists` copes with the
# columns each table lacks. Fixed text — the window is bound through `timespan`.
_PLATFORM_KQL = (
    "union isfuzzy=true ContainerLogV2, ContainerLog, AppServiceConsoleLogs, AzureDiagnostics, Syslog "
    "| extend Msg = coalesce(column_ifexists('LogMessage', ''), column_ifexists('ResultDescription', ''), "
    "column_ifexists('ResultDescription_s', ''), column_ifexists('SyslogMessage', ''), "
    "column_ifexists('ConsoleLog', ''), column_ifexists('Message', '')), "
    "Svc = coalesce(column_ifexists('ContainerName', ''), column_ifexists('Resource', ''), "
    "column_ifexists('ProcessName', ''), column_ifexists('_ResourceId', '')) "
    "| where isnotempty(Msg) | project TimeGenerated, Msg, Svc "
)
_PLATFORM_PROBLEMS = "| where Msg matches regex '(?i)error|warn|exception|fatal|critical' "


def query_log_analytics_window(
    workspace_id: str,
    since: datetime,
    until: datetime,
    max_rows: int = 200,
    problems_only: bool = True,
) -> List[Dict[str, Any]]:
    """One bounded read of the platform log tables in a Log Analytics workspace between
    `since` and `until` for `agent-cli logdigest` (spec phase-b/48 VD7). Own sign-in only:
    the local `az login`, nothing stored. Returns flat digest records, oldest first."""
    if not workspace_id:
        raise ValueError("--workspace-id is required for the Log Analytics platform-log read")
    try:
        from azure.identity import AzureCliCredential
        from azure.monitor.query import LogsQueryClient
    except ImportError as exc:
        raise ImportError("azure-monitor-query isn't installed — run `uv sync --extra azure-observability`") from exc
    from agent_core.integrations.observability.base import level_from_text, window_record

    cap = max(1, min(int(max_rows), _WINDOW_ROW_CAP))
    query = _PLATFORM_KQL + (_PLATFORM_PROBLEMS if problems_only else "") + f"| order by TimeGenerated asc | take {cap}"
    # Read-only: the same single `query_workspace` read call as the App Insights window.
    response = LogsQueryClient(AzureCliCredential()).query_workspace(
        workspace_id=workspace_id, query=query, timespan=(since, until)
    )
    records: List[Dict[str, Any]] = []
    for table in _raw_tables(response)["tables"]:
        columns = [c["name"] for c in table["columns"]]
        for values in table["rows"]:
            row = dict(zip(columns, values))
            message = str(row.get("Msg") or "").rstrip()
            records.append(window_record(
                _iso(row.get("TimeGenerated")), "log-analytics", level_from_text(message),
                message, service=row.get("Svc") or None,
            ))
    return records

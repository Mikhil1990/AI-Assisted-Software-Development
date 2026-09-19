"""Normalized types for the observability connector family (ADR 0068, spec phase-3/06 unit
A6) — the shape every per-provider adapter's `_map_response()` produces, and the frozen
dispatch entry point over them.

`ObservabilitySignal.to_postmortem_dict()` produces exactly the dict shape
`agent_core.agents.incident_learning._parse_postmortem` returns (`title`, `date`, `severity`,
`summary`, `body`, `files`) so a future consumer (A2, out of scope here) can feed a live
signal wherever a hand-written postmortem dict is consumed today. No `commit` key — a live
signal has none; inventing one would give `IncidentLearningAgent` a value that reads as "no
commit resolved" rather than "not applicable" (see the spec's Review Notes).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from agent_core.secrets import SecretResolver


@dataclass(frozen=True)
class ErrorEvent:
    signature: str
    message: str
    service: str
    severity: str
    occurred_at: str
    count: int
    external_id: str
    source_provider: str
    stack_trace: Optional[str] = None


@dataclass(frozen=True)
class LogWindow:
    lines: List[str]
    since: str
    until: str
    source_provider: str


@dataclass(frozen=True)
class ObservabilitySignal:
    title: str
    severity: str
    occurred_at: str
    summary: str
    source_provider: str
    external_id: str
    events: List[ErrorEvent] = field(default_factory=list)
    log_window: Optional[LogWindow] = None
    files: List[str] = field(default_factory=list)

    def to_postmortem_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "date": self.occurred_at,
            "severity": self.severity,
            "summary": self.summary,
            "body": self.summary,
            "files": list(self.files),
        }


_PROVIDERS = ("azure", "aws", "gcp", "supabase")


def query_observability(
    provider: str,
    alert_ref: str,
    resolver: Optional[SecretResolver] = None,
    tenant_env: Optional[Any] = None,
) -> ObservabilitySignal:
    """Read-only, one-call-per-alert query for a single incident's detail, dispatched on
    `provider`. Never a sweep — a future caller (unit A2, out of scope here) invokes this
    once per received alert. Raises `ValueError` for an unknown provider, naming all four
    accepted providers.

    `tenant_env` is an addition beyond the spec's literal 3-arg contract (an optional
    trailing keyword, so the documented `query_observability("azure", alert_ref)` call
    shape still works): the Azure adapter needs `tenant_env.azure.log_analytics_workspace_id`
    to target its KQL query, and the frozen dispatch has to carry it through to reach the
    adapter (see phase-3/06 tasks/01, Step 3)."""
    if provider == "azure":
        from agent_core.integrations.observability.azure_monitor import query_azure_monitor

        return query_azure_monitor(alert_ref, resolver=resolver, tenant_env=tenant_env)
    if provider == "aws":
        from agent_core.integrations.observability.cloudwatch import query_cloudwatch

        return query_cloudwatch(alert_ref, resolver=resolver, tenant_env=tenant_env)
    if provider == "gcp":
        from agent_core.integrations.observability.gcp_errors import query_gcp_errors

        return query_gcp_errors(alert_ref, resolver=resolver, tenant_env=tenant_env)
    if provider == "supabase":
        from agent_core.integrations.observability.supabase_logs import query_supabase_logs

        return query_supabase_logs(alert_ref, resolver=resolver, tenant_env=tenant_env)
    raise ValueError(
        f"provider must be one of {'|'.join(_PROVIDERS)} for an observability query (got {provider!r})"
    )


# spec phase-b/48 (ADR 0174 §7): the three raw-log window reads (CloudWatch Logs, Cloud Logging,
# Log Analytics platform tables) all return the flat digest record `agent-cli logdigest` sorts on.
_LEVEL_WORDS = (
    ("critical", "critical"), ("fatal", "critical"), ("error", "error"), ("exception", "error"),
    ("warn", "warning"), ("debug", "verbose"), ("info", "information"),
)
# One case-insensitive CloudWatch/Log Analytics-friendly problem filter word list.
PROBLEM_WORDS = ("ERROR", "WARN", "EXCEPTION", "FATAL", "CRITICAL")


def level_from_text(text: str, default: str = "unknown") -> str:
    lowered = (text or "").lower()
    for word, level in _LEVEL_WORDS:
        if word in lowered:
            return level
    return default


def window_record(
    ts: Optional[str], source: str, level: str, message: str,
    service: Optional[str] = None, correlation_id: Optional[str] = None,
    attrs: Optional[Dict[str, Any]] = None, stack: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """The flat digest record (same keys as `logdigest.parse_log_lines`)."""
    attrs = dict(attrs or {})
    if stack:
        attrs["stack"] = stack
    return {
        "ts": ts, "source": source, "level": level, "message": message,
        "correlation_id": correlation_id, "service": service, "exception_signature": None, "attrs": attrs,
    }

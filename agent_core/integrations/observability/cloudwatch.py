"""CloudWatch Logs observability adapter (spec phase-3/06 unit A6) — the only module in this
repo allowed to import `boto3` for observability. One bounded CloudWatch Logs query per
alarm, mapped to the family's normalized `ObservabilitySignal`.

Read-only by construction: the one call this module makes is `filter_log_events`, a read, so
a write is impossible rather than merely absent — same design line
`agent_core/integrations/aws_resource_query.py` drew for Track C. `filter_log_events` is used
rather than the Logs Insights query-lifecycle API pair, whose initiating method name is a
mutation verb shape the read-only grep test rejects.

`alert_ref` is the CloudWatch Logs **log group name** the alarm fired against — named by the
alert payload, not stored per-tenant (VD2, no new `TenantEnvironment` field).

Credentials resolve **federated-first** (unit R12, ADR 0079). Where the org has an active,
`observability_read`-scoped AWS cloud grant, `resolve_cloud_credential` hands back
short-lived assumed-role credentials; otherwise it returns `None` and the existing
`SecretResolver` path runs unchanged — the self-hosted case, a supported outcome rather
than an error (spec phase-b/30 Review Note 4).
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from agent_core.integrations.observability.base import ErrorEvent, ObservabilitySignal
from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)

__all__ = ["query_cloudwatch", "query_cloudwatch_window"]

_SEVERITY_KEYWORDS = (
    ("critical", "critical"),
    ("fatal", "critical"),
    ("error", "error"),
    ("exception", "error"),
    ("warn", "warning"),
)


def _severity_from_message(message: str) -> str:
    lowered = message.lower()
    for keyword, severity in _SEVERITY_KEYWORDS:
        if keyword in lowered:
            return severity
    return "error"


def _iso_from_millis(millis: Any) -> str:
    try:
        return datetime.fromtimestamp(int(millis) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return ""


def _map_response(raw: Dict[str, Any]) -> ObservabilitySignal:
    """Pure mapping from a `filter_log_events` response (`{"events": [...]}` — each event a
    `{timestamp, message, logStreamName, eventId}` dict) to `ObservabilitySignal`. No I/O,
    fixture-testable."""
    raw_events: List[Dict[str, Any]] = list(raw.get("events") or [])

    events = [
        ErrorEvent(
            signature=str(ev.get("logStreamName") or "").split("/")[0],
            message=str(ev.get("message") or "").strip(),
            service=str(ev.get("logStreamName") or ""),
            severity=_severity_from_message(str(ev.get("message") or "")),
            occurred_at=_iso_from_millis(ev.get("timestamp")),
            count=1,
            external_id=str(ev.get("eventId") or ""),
            source_provider="aws",
        )
        for ev in raw_events
    ]

    if events:
        top = events[0]
        first_line = top.message.splitlines()[0] if top.message else ""
        title = f"{top.service}: {first_line}" if top.service else first_line
        severity = top.severity
        occurred_at = top.occurred_at
        summary = first_line
        external_id = top.external_id
    else:
        title = "CloudWatch query returned no events"
        severity = "information"
        occurred_at = ""
        summary = ""
        external_id = ""

    return ObservabilitySignal(
        title=title,
        severity=severity,
        occurred_at=occurred_at,
        summary=summary,
        source_provider="aws",
        external_id=external_id,
        events=events,
    )


def query_cloudwatch(
    alert_ref: str,
    resolver: Optional[SecretResolver] = None,
    tenant_env: Optional[TenantEnvironment] = None,
) -> ObservabilitySignal:
    """Issue one bounded `filter_log_events` query against the `alert_ref` log group for the
    alarm's detail window, and map the response to `ObservabilitySignal`. Credentials come
    only from `SecretResolver` — no adapter reads an env var directly."""
    if not alert_ref:
        raise ValueError("alert_ref (the CloudWatch Logs log group name) is required for a query")

    resolver = resolver or default_resolver()
    # Federated first (R12). `None` -> the SecretResolver path below, unchanged.
    from agent_core.cloud_credentials import (
        missing_cloud_credential_message,
        resolve_cloud_credential,
    )

    org_id = tenant_env.tenant_id if tenant_env is not None else None
    federated = resolve_cloud_credential("aws", org_id, "observability_read")
    if federated is not None:
        # Region selection (unit R16, ADR 0087 §4) — this adapter is deliberately
        # different from Track C's inventory/pipeline reads: a CloudWatch alarm fires in
        # exactly one region, and ADR 0068 bounds an incident-enrichment query to one call
        # per alert, so this never fans out across the grant's region list.
        #
        # Upstream shape actually consulted: `query_cloudwatch(alert_ref, ...)` — the
        # frozen `query_observability` dispatch (`observability/base.py`) — carries only
        # `alert_ref` (a bare CloudWatch Logs log-group-name string) and `tenant_env`; no
        # inbound receiver exists yet to hand this a structured alert payload (A2 /
        # phase-3/03 is not built — see spec phase-3/06 VD2 and CLAUDE.md §8). A real AWS
        # CloudWatch alarm SNS notification's `AlarmArn`
        # (e.g. "arn:aws:cloudwatch:eu-west-1:123456789012:alarm:my-alarm") does encode
        # the firing region — thread that through here once A2 wires a payload object in.
        # Until then, `alert_ref` has no region of its own, so fall back to the grant's
        # first configured region rather than guessing further.
        regions = [r for r in (federated.regions or ()) if r]
        if not regions:
            raise ValueError(
                "No AWS region is configured for this grant. Configure at least one region "
                "in Settings -> Connect cloud before it can validate or be read from."
            )
        region = regions[0]
        keys = dict(federated.credential)
    else:
        region = resolver.resolve(
            "aws-region", env_var="AGENT_AWS_REGION", tenant_env=tenant_env
        ) or (tenant_env.aws.region if tenant_env is not None and tenant_env.aws is not None else None)
        keys = {
            "aws_access_key_id": resolver.resolve(
                "aws-access-key-id", env_var="AGENT_AWS_ACCESS_KEY_ID", tenant_env=tenant_env
            ),
            "aws_secret_access_key": resolver.resolve(
                "aws-secret-access-key",
                env_var="AGENT_AWS_SECRET_ACCESS_KEY",
                tenant_env=tenant_env,
            ),
            "aws_session_token": resolver.resolve(
                "aws-session-token", env_var="AGENT_AWS_SESSION_TOKEN", tenant_env=tenant_env
            ),
        }
    if not region or not keys.get("aws_access_key_id") or not keys.get("aws_secret_access_key"):
        raise ValueError(
            missing_cloud_credential_message(
                "aws",
                "set AGENT_AWS_REGION/AGENT_AWS_ACCESS_KEY_ID/AGENT_AWS_SECRET_ACCESS_KEY, "
                "or a secret store named by tenant_env.aws.secrets_manager_arn "
                "(aws-region/aws-access-key-id/aws-secret-access-key). The credential must "
                "carry a read-only role."
            )
        )

    try:
        import boto3
    except ImportError as exc:
        raise ImportError(
            "boto3 isn't installed — run `uv sync --extra aws-observability`"
        ) from exc

    client = boto3.client("logs", region_name=region, **keys)

    # Read-only: filter_log_events is the Logs SDK's read call; no write method is referenced.
    response = client.filter_log_events(logGroupName=alert_ref, limit=100)
    raw = {"events": response.get("events", [])}
    return _map_response(raw)


def query_cloudwatch_window(
    log_group: str,
    since: datetime,
    until: datetime,
    region: Optional[str] = None,
    max_rows: int = 200,
    problems_only: bool = True,
) -> List[Dict[str, Any]]:
    """One bounded `filter_log_events` read of `log_group` between `since` and `until` for
    `agent-cli logdigest` (spec phase-b/48 VD7, ADR 0174 §7). Runs on the developer's own AWS
    sign-in — boto3's default credential chain, no `SecretResolver` and no stored secret. One
    page, never a sweep or a poll (ADR 0068). Returns flat digest records, oldest first."""
    if not log_group:
        raise ValueError("--log-group (the CloudWatch Logs log group name) is required for --provider aws")
    try:
        import boto3
    except ImportError as exc:
        raise ImportError("boto3 isn't installed — run `uv sync --extra aws-observability`") from exc
    from agent_core.integrations.observability.base import PROBLEM_WORDS, level_from_text, window_record

    client = boto3.client("logs", region_name=region) if region else boto3.client("logs")
    kwargs: Dict[str, Any] = {
        "logGroupName": log_group, "startTime": int(since.timestamp() * 1000),
        "endTime": int(until.timestamp() * 1000), "limit": max(1, min(int(max_rows), 1000)),
    }
    if problems_only:
        kwargs["filterPattern"] = " ".join(f"?{w}" for w in PROBLEM_WORDS)
    # Read-only: filter_log_events is the Logs SDK's read call; no write method is referenced.
    events = client.filter_log_events(**kwargs).get("events", [])
    return [
        window_record(
            _iso_from_millis(e.get("timestamp")) or None, f"cloudwatch:{log_group}",
            level_from_text(e.get("message", ""), "unknown"), str(e.get("message", "")).rstrip(),
            attrs={"log_stream": e.get("logStreamName")},
        )
        for e in events
    ]

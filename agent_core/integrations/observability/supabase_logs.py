"""Supabase logs/errors observability adapter (spec phase-3/06 unit A6) — the only module in
this repo allowed to open a `psycopg` connection for observability. One bounded read-only
`SELECT` against a Supabase project's log/error table per incident, mapped to the family's
normalized `ObservabilitySignal`.

Scoped to logs and error queries only ([ADR 0068](../../../../docs/decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s
explicit exclusion — Supabase as a general application-database connector is a separate,
unqueued future unit). This adapter issues exactly one parameterized `SELECT` and never a
write: the connection is put into `read_only` mode before the query runs, so a write is
refused by the server rather than merely absent — the same "read is impossible to turn into a
write" design line the Track C adapters draw.

Reuses the existing `supabase` extra (`psycopg[binary]`) — no new extra (VD2). The connection
string is resolved through `SecretResolver` only (`supabase-db-url`, env `SUPABASE_DB_URL`);
no new `TenantEnvironment` field (VD2, Review Note 5). The error table defaults to
`logs.error_events` and can be overridden per resolve via a `supabase-error-table` secret /
`SUPABASE_ERROR_TABLE` env var; the identifier is validated against a strict allow-pattern
before it is interpolated, since a table name cannot be a bind parameter.
"""

import logging
import re
from typing import Any, Dict, List, Optional

from agent_core.integrations.observability.base import ErrorEvent, ObservabilitySignal
from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)

__all__ = ["query_supabase_logs"]

_DEFAULT_ERROR_TABLE = "logs.error_events"
# A schema-qualified or bare SQL identifier — letters, digits, underscores, at most one dot.
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")

# One bounded query for a single incident's detail window — never a sweep. The error
# signature (`alert_ref`) and the row cap are bound parameters; only the validated table
# identifier is interpolated. `{table}` is filled from `_resolve_table`, never from the
# alert payload.
_SELECT_TEMPLATE = (
    "SELECT signature, message, service, severity, occurred_at, occurrence_count, "
    "external_id, stack_trace, file_path "
    "FROM {table} "
    "WHERE signature = %(signature)s "
    "ORDER BY occurred_at DESC "
    "LIMIT %(row_cap)s"
)


def _resolve_table(resolver: SecretResolver, tenant_env: Optional[TenantEnvironment]) -> str:
    table = (
        resolver.resolve(
            "supabase-error-table", env_var="SUPABASE_ERROR_TABLE", tenant_env=tenant_env
        )
        or _DEFAULT_ERROR_TABLE
    )
    if not _IDENT_RE.match(table):
        raise ValueError(
            f"supabase-error-table {table!r} is not a plain SQL identifier "
            "(letters/digits/underscores, optionally schema-qualified with one dot)"
        )
    return table


def _map_response(raw: Dict[str, Any]) -> ObservabilitySignal:
    """Pure mapping from a Supabase query result (`{"rows": [...], "signature": "..."}` — each
    row a dict from the error table) to `ObservabilitySignal`. No I/O, fixture-testable. The
    queried `signature` is carried on `raw` by the thin caller so the signal can name the
    incident it describes even when the query returned no rows."""
    rows: List[Dict[str, Any]] = list(raw.get("rows") or [])
    signature = str(raw.get("signature") or "")

    events = [
        ErrorEvent(
            signature=str(row.get("signature") or signature),
            message=str(row.get("message") or ""),
            service=str(row.get("service") or ""),
            severity=str(row.get("severity") or "error"),
            occurred_at=str(row.get("occurred_at") or ""),
            count=int(row.get("occurrence_count") or 1),
            external_id=str(row.get("external_id") or ""),
            source_provider="supabase",
            stack_trace=str(row.get("stack_trace") or "") or None,
        )
        for row in rows
    ]

    files = sorted(
        {str(row.get("file_path")) for row in rows if row.get("file_path")}
    )

    if events:
        top = events[0]
        title = f"{top.service}: {top.message}" if top.service else top.message
        severity = top.severity
        occurred_at = top.occurred_at
        summary = top.message
        external_id = top.external_id or signature
    else:
        title = "Supabase log query returned no rows"
        severity = "information"
        occurred_at = ""
        summary = ""
        external_id = signature

    return ObservabilitySignal(
        title=title,
        severity=severity,
        occurred_at=occurred_at,
        summary=summary,
        source_provider="supabase",
        external_id=external_id,
        events=events,
        files=files,
    )


def query_supabase_logs(
    alert_ref: str,
    resolver: Optional[SecretResolver] = None,
    tenant_env: Optional[TenantEnvironment] = None,
    row_cap: int = 100,
) -> ObservabilitySignal:
    """Issue one bounded, read-only `SELECT` against the Supabase error table for the
    `alert_ref` error signature and map the rows to `ObservabilitySignal`. The connection
    string comes only from `SecretResolver` — no adapter reads an env var directly."""
    if not alert_ref:
        raise ValueError("alert_ref (the Supabase error signature) is required for a query")

    resolver = resolver or default_resolver()
    dsn = resolver.resolve("supabase-db-url", env_var="SUPABASE_DB_URL", tenant_env=tenant_env)
    if not dsn:
        raise ValueError(
            "Supabase connection string not resolved — set SUPABASE_DB_URL (or a supabase-db-url "
            "secret). Get it from your Supabase project's Database settings (Connection string, "
            "URI format); the role must be read-only."
        )

    table = _resolve_table(resolver, tenant_env)

    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise ImportError(
            "psycopg isn't installed — run `uv sync --extra supabase`"
        ) from exc

    query = _SELECT_TEMPLATE.format(table=table)
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        # Read-only by construction: the server refuses any write on this connection.
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(query, {"signature": alert_ref, "row_cap": row_cap})
            rows = cur.fetchall()

    raw = {"rows": rows, "signature": alert_ref}
    return _map_response(raw)

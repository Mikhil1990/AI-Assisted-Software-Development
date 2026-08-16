"""Postgres backend for the Agent Monitoring store — an opt-in alternative to the
default SQLite backend (agent_monitoring/db_sqlite.py), for a shared/hosted run history
(e.g. Supabase). Selected via AGENT_MONITORING_DB_BACKEND=postgres (see
agent_monitoring/db.py's router). Mirrors db_sqlite.py's function signatures exactly —
every caller goes through agent_monitoring/db.py and never imports this module directly,
so swapping backends is a config-only change, the same pattern
agent_core/cli_config.py::build_llm_client uses for the LLMClient protocol.

Needs the 'supabase' extra: `uv sync --extra supabase` (installs psycopg[binary]).
"""

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from agent_monitoring.history import AgentRunRecord

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - only exercised without the 'supabase' extra installed
    psycopg = None
    dict_row = None


def _dsn() -> str:
    dsn = os.environ.get("SUPABASE_DB_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError(
            "Postgres backend selected (AGENT_MONITORING_DB_BACKEND=postgres) but neither "
            "SUPABASE_DB_URL nor DATABASE_URL is set. Get the connection string from your "
            "Supabase project's Database settings (Connection string, URI format)."
        )
    return dsn


def init_db(conn) -> None:
    """Create tables if they don't exist. Same additive-only philosophy as the SQLite
    schema — no migration framework, CREATE TABLE IF NOT EXISTS only, columns match
    db_sqlite.py's schema so a context/approval row means the same thing in either
    backend."""
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                tenant_id TEXT,
                repo TEXT,
                pr_number INTEGER,
                action TEXT,
                deployment_model TEXT,
                status TEXT,
                started_at TEXT,
                completed_at TEXT,
                error TEXT,
                report_chars INTEGER,
                comment_action TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS context_snapshots (
                run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
                context_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY,
                run_id TEXT REFERENCES runs(run_id),
                type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                pr_url TEXT,
                reason TEXT,
                patch_data TEXT,
                created_at TEXT NOT NULL,
                resolved_at TEXT
            )
            """
        )
    conn.commit()


def get_connection(path: Optional[Path] = None):
    """`path` is accepted only for call-signature parity with the SQLite backend's
    `get_connection(sqlite_path)` — every caller in this codebase passes it positionally
    without checking which backend is active. It's ignored here: the Postgres connection
    string always comes from SUPABASE_DB_URL/DATABASE_URL, never a local file path."""
    if psycopg is None:
        raise RuntimeError(
            "AGENT_MONITORING_DB_BACKEND=postgres needs the 'supabase' extra: "
            "uv sync --extra supabase"
        )
    conn = psycopg.connect(_dsn(), row_factory=dict_row)
    init_db(conn)
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_run_start(conn, record: AgentRunRecord) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO runs
                (run_id, tenant_id, repo, pr_number, action, deployment_model,
                 status, started_at, completed_at, error, report_chars, comment_action)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (run_id) DO UPDATE SET
                tenant_id = EXCLUDED.tenant_id,
                repo = EXCLUDED.repo,
                pr_number = EXCLUDED.pr_number,
                action = EXCLUDED.action,
                deployment_model = EXCLUDED.deployment_model,
                status = EXCLUDED.status,
                started_at = EXCLUDED.started_at,
                completed_at = EXCLUDED.completed_at,
                error = EXCLUDED.error,
                report_chars = EXCLUDED.report_chars,
                comment_action = EXCLUDED.comment_action
            """,
            (
                record.run_id,
                record.tenant_id,
                record.repo,
                record.pr_number,
                record.action,
                record.deployment_model,
                record.status,
                record.started_at,
                record.completed_at,
                record.error,
                record.report_chars,
                record.comment_action,
            ),
        )
    conn.commit()


def record_run_complete(
    conn,
    run_id: str,
    status: str,
    error: Optional[str] = None,
    report_chars: Optional[int] = None,
    comment_action: Optional[str] = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE runs
            SET status = %s, completed_at = %s, error = %s, report_chars = %s, comment_action = %s
            WHERE run_id = %s
            """,
            (status, _now(), error, report_chars, comment_action, run_id),
        )
    conn.commit()


def save_context_snapshot(conn, run_id: str, context_json: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO context_snapshots (run_id, context_json, created_at)
            VALUES (%s, %s, %s)
            ON CONFLICT (run_id) DO UPDATE SET
                context_json = EXCLUDED.context_json,
                created_at = EXCLUDED.created_at
            """,
            (run_id, context_json, _now()),
        )
    conn.commit()


def get_context_snapshot(conn, run_id: str) -> Optional[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT context_json FROM context_snapshots WHERE run_id = %s", (run_id,))
        row = cur.fetchone()
    return row["context_json"] if row else None


def get_run(conn, run_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM runs WHERE run_id = %s", (run_id,))
        row = cur.fetchone()
    return dict(row) if row else None


def list_runs(
    conn,
    tenant_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[dict]:
    query = "SELECT * FROM runs WHERE 1=1"
    params: List[object] = []
    if tenant_id:
        query += " AND tenant_id = %s"
        params.append(tenant_id)
    if status:
        query += " AND status = %s"
        params.append(status)
    query += " ORDER BY started_at DESC LIMIT %s OFFSET %s"
    params.extend([limit, offset])
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def create_approval(conn, run_id: str, type_: str, pr_url: str) -> str:
    approval_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at)
            VALUES (%s, %s, %s, 'pending', %s, NULL, NULL, %s, NULL)
            """,
            (approval_id, run_id, type_, pr_url, _now()),
        )
    conn.commit()
    return approval_id


def create_patch_approval(conn, run_id: str, patch_data_json: str) -> str:
    """Create a pre-apply approval item (type='code_correction_patch') — see
    db_sqlite.py's version of this function for the full rationale, unchanged here."""
    approval_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at)
            VALUES (%s, %s, 'code_correction_patch', 'pending', NULL, NULL, %s, %s, NULL)
            """,
            (approval_id, run_id, patch_data_json, _now()),
        )
    conn.commit()
    return approval_id


def list_approvals(conn, status: Optional[str] = None) -> List[dict]:
    with conn.cursor() as cur:
        if status:
            cur.execute("SELECT * FROM approvals WHERE status = %s ORDER BY created_at DESC", (status,))
        else:
            cur.execute("SELECT * FROM approvals ORDER BY created_at DESC")
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def get_approval(conn, approval_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM approvals WHERE id = %s", (approval_id,))
        row = cur.fetchone()
    return dict(row) if row else None


def resolve_approval(conn, approval_id: str, status: str, reason: Optional[str] = None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET status = %s, reason = %s, resolved_at = %s WHERE id = %s",
            (status, reason, _now(), approval_id),
        )
    conn.commit()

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
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL DEFAULT 'local',
                action TEXT NOT NULL,
                args_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                priority INTEGER NOT NULL DEFAULT 0,
                timeout_seconds INTEGER NOT NULL DEFAULT 1800,
                run_id TEXT REFERENCES runs(run_id),
                pid INTEGER,
                error TEXT,
                submitted_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_jobs_tenant ON jobs(tenant_id)")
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


def get_stats(conn) -> dict:
    """Aggregate metrics for the dashboard/landing page (Phase B v1.5) — mirrors
    db_sqlite.py::get_stats() exactly; same TEXT/ISO-string schema in both backends."""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM runs")
        total_runs = cur.fetchone()["c"]

        cur.execute("SELECT status, COUNT(*) AS c FROM runs GROUP BY status")
        runs_by_status = {row["status"]: row["c"] for row in cur.fetchall()}

        cur.execute("SELECT action, COUNT(*) AS c FROM runs GROUP BY action")
        runs_by_action = {row["action"]: row["c"] for row in cur.fetchall()}

        cur.execute(
            "SELECT action, status, COUNT(*) AS c FROM runs WHERE status IN ('succeeded', 'failed') GROUP BY action, status"
        )
        pass_fail_by_action: dict = {}
        for row in cur.fetchall():
            pass_fail_by_action.setdefault(row["action"], {"succeeded": 0, "failed": 0})[row["status"]] = row["c"]

        cur.execute("SELECT COUNT(*) AS c FROM approvals WHERE status = 'pending'")
        pending_approvals = cur.fetchone()["c"]

        cur.execute("SELECT created_at, resolved_at FROM approvals WHERE resolved_at IS NOT NULL")
        turnaround_rows = cur.fetchall()

    deltas = []
    for row in turnaround_rows:
        try:
            created = datetime.fromisoformat(row["created_at"])
            resolved = datetime.fromisoformat(row["resolved_at"])
            deltas.append((resolved - created).total_seconds())
        except (TypeError, ValueError):
            continue
    avg_turnaround_seconds = sum(deltas) / len(deltas) if deltas else None

    return {
        "total_runs": total_runs,
        "runs_by_status": runs_by_status,
        "runs_by_action": runs_by_action,
        "pass_fail_by_action": pass_fail_by_action,
        "pending_approvals": pending_approvals,
        "avg_approval_turnaround_seconds": avg_turnaround_seconds,
    }


# --- Job queue (Orchestrator v1) -------------------------------------------
# Mirrors db_sqlite.py's job-queue functions exactly (see there for the fuller
# docstrings) — same schema, same semantics, %s placeholders instead of ?.

def create_job(conn, action: str, args_json: str, tenant_id: str = "local", priority: int = 0, timeout_seconds: int = 1800) -> str:
    job_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO jobs (job_id, tenant_id, action, args_json, status, priority, timeout_seconds, submitted_at)
            VALUES (%s, %s, %s, %s, 'queued', %s, %s, %s)
            """,
            (job_id, tenant_id, action, args_json, priority, timeout_seconds, _now()),
        )
    conn.commit()
    return job_id


def get_job(conn, job_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM jobs WHERE job_id = %s", (job_id,))
        row = cur.fetchone()
    return dict(row) if row else None


def list_jobs(conn, status: Optional[str] = None, tenant_id: Optional[str] = None) -> List[dict]:
    query = "SELECT * FROM jobs WHERE 1=1"
    params: List[object] = []
    if status:
        query += " AND status = %s"
        params.append(status)
    if tenant_id:
        query += " AND tenant_id = %s"
        params.append(tenant_id)
    query += " ORDER BY priority DESC, submitted_at ASC"
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def _running_counts_by_tenant(conn) -> dict:
    with conn.cursor() as cur:
        cur.execute("SELECT tenant_id, COUNT(*) AS c FROM jobs WHERE status = 'running' GROUP BY tenant_id")
        rows = cur.fetchall()
    return {row["tenant_id"]: row["c"] for row in rows}


def claim_next_job(conn, max_workers: int, max_per_tenant: int) -> Optional[dict]:
    running_counts = _running_counts_by_tenant(conn)
    if sum(running_counts.values()) >= max_workers:
        return None

    with conn.cursor() as cur:
        cur.execute("SELECT * FROM jobs WHERE status = 'queued' ORDER BY priority DESC, submitted_at ASC")
        rows = cur.fetchall()
        for row in rows:
            job = dict(row)
            if running_counts.get(job["tenant_id"], 0) >= max_per_tenant:
                continue
            cur.execute(
                "UPDATE jobs SET status = 'running', started_at = %s WHERE job_id = %s AND status = 'queued'",
                (_now(), job["job_id"]),
            )
            if cur.rowcount:
                conn.commit()
                job["status"] = "running"
                return job
    return None


def set_job_pid(conn, job_id: str, pid: int) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE jobs SET pid = %s WHERE job_id = %s", (pid, job_id))
    conn.commit()


def complete_job(conn, job_id: str, status: str, run_id: Optional[str] = None, error: Optional[str] = None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE jobs SET status = %s, run_id = %s, error = %s, completed_at = %s, pid = NULL WHERE job_id = %s",
            (status, run_id, error, _now(), job_id),
        )
    conn.commit()


def pause_job(conn, job_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("UPDATE jobs SET status = 'paused' WHERE job_id = %s AND status = 'queued'", (job_id,))
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def resume_job(conn, job_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("UPDATE jobs SET status = 'queued' WHERE job_id = %s AND status = 'paused'", (job_id,))
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def cancel_job(conn, job_id: str) -> Optional[str]:
    job = get_job(conn, job_id)
    if not job:
        return None
    if job["status"] in ("queued", "paused"):
        with conn.cursor() as cur:
            cur.execute("UPDATE jobs SET status = 'cancelled', completed_at = %s WHERE job_id = %s", (_now(), job_id))
        conn.commit()
        return "cancelled"
    if job["status"] == "running":
        with conn.cursor() as cur:
            cur.execute("UPDATE jobs SET status = 'cancel_requested' WHERE job_id = %s", (job_id,))
        conn.commit()
        return "cancel_requested"
    return job["status"]

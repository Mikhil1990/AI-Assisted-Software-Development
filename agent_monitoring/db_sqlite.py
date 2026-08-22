"""SQLite backend for the Agent Monitoring store — the default backend, used unless
AGENT_MONITORING_DB_BACKEND=postgres selects agent_monitoring/db_postgres.py instead.
Import this module directly only from tests/tooling that specifically need the SQLite
implementation; everything else should go through agent_monitoring/db.py's router so it
respects the configured backend."""

import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from agent_monitoring.history import AgentRunRecord

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "agent_monitoring.db"


def resolve_db_path(path: Optional[Path] = None) -> Path:
    if path:
        return path
    env_path = os.environ.get("AGENT_MONITORING_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables if they don't exist. No migration framework for v1 —
    single SQLite file, single tenant; schema changes are additive columns."""
    conn.execute(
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
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS context_snapshots (
            run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
            context_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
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
    conn.execute(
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
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_tenant ON jobs(tenant_id)")
    conn.commit()


def get_connection(path: Optional[Path] = None) -> sqlite3.Connection:
    db_path = resolve_db_path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_run_start(conn: sqlite3.Connection, record: AgentRunRecord) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO runs
            (run_id, tenant_id, repo, pr_number, action, deployment_model,
             status, started_at, completed_at, error, report_chars, comment_action)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
    conn: sqlite3.Connection,
    run_id: str,
    status: str,
    error: Optional[str] = None,
    report_chars: Optional[int] = None,
    comment_action: Optional[str] = None,
) -> None:
    conn.execute(
        """
        UPDATE runs
        SET status = ?, completed_at = ?, error = ?, report_chars = ?, comment_action = ?
        WHERE run_id = ?
        """,
        (status, _now(), error, report_chars, comment_action, run_id),
    )
    conn.commit()


def save_context_snapshot(conn: sqlite3.Connection, run_id: str, context_json: str) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO context_snapshots (run_id, context_json, created_at)
        VALUES (?, ?, ?)
        """,
        (run_id, context_json, _now()),
    )
    conn.commit()


def get_context_snapshot(conn: sqlite3.Connection, run_id: str) -> Optional[str]:
    row = conn.execute(
        "SELECT context_json FROM context_snapshots WHERE run_id = ?", (run_id,)
    ).fetchone()
    return row["context_json"] if row else None


def get_run(conn: sqlite3.Connection, run_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return dict(row) if row else None


def list_runs(
    conn: sqlite3.Connection,
    tenant_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[dict]:
    query = "SELECT * FROM runs WHERE 1=1"
    params: List[object] = []
    if tenant_id:
        query += " AND tenant_id = ?"
        params.append(tenant_id)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY started_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def create_approval(conn: sqlite3.Connection, run_id: str, type_: str, pr_url: str) -> str:
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at)
        VALUES (?, ?, ?, 'pending', ?, NULL, NULL, ?, NULL)
        """,
        (approval_id, run_id, type_, pr_url, _now()),
    )
    conn.commit()
    return approval_id


def create_patch_approval(conn: sqlite3.Connection, run_id: str, patch_data_json: str) -> str:
    """Create a pre-apply approval item (type='code_correction_patch') gating a proposed
    patch before it's applied to a branch and tested — earlier than the code_correction_pr
    approval, which only gates the final PR merge. `patch_data_json` carries everything
    needed to resume the apply/test/push/PR flow once approved (see
    agent_core.agents.code_correction.apply_and_propose_patch)."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at)
        VALUES (?, ?, 'code_correction_patch', 'pending', NULL, NULL, ?, ?, NULL)
        """,
        (approval_id, run_id, patch_data_json, _now()),
    )
    conn.commit()
    return approval_id


def list_approvals(conn: sqlite3.Connection, status: Optional[str] = None) -> List[dict]:
    if status:
        rows = conn.execute(
            "SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC", (status,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM approvals ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]


def get_approval(conn: sqlite3.Connection, approval_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
    return dict(row) if row else None


def resolve_approval(
    conn: sqlite3.Connection, approval_id: str, status: str, reason: Optional[str] = None
) -> None:
    conn.execute(
        "UPDATE approvals SET status = ?, reason = ?, resolved_at = ? WHERE id = ?",
        (status, reason, _now(), approval_id),
    )
    conn.commit()


def get_stats(conn: sqlite3.Connection) -> dict:
    """Aggregate metrics for the dashboard/landing page (Phase B v1.5) — run volume,
    per-action pass/fail, pending-approval count, and average approval turnaround.
    Small COUNT/AVG queries against the existing runs/approvals tables, no new schema."""
    total_runs = conn.execute("SELECT COUNT(*) AS c FROM runs").fetchone()["c"]

    runs_by_status = {
        row["status"]: row["c"]
        for row in conn.execute("SELECT status, COUNT(*) AS c FROM runs GROUP BY status").fetchall()
    }
    runs_by_action = {
        row["action"]: row["c"]
        for row in conn.execute("SELECT action, COUNT(*) AS c FROM runs GROUP BY action").fetchall()
    }

    pass_fail_by_action: dict = {}
    for row in conn.execute(
        "SELECT action, status, COUNT(*) AS c FROM runs WHERE status IN ('succeeded', 'failed') GROUP BY action, status"
    ).fetchall():
        pass_fail_by_action.setdefault(row["action"], {"succeeded": 0, "failed": 0})[row["status"]] = row["c"]

    pending_approvals = conn.execute(
        "SELECT COUNT(*) AS c FROM approvals WHERE status = 'pending'"
    ).fetchone()["c"]

    # SQLite has no native interval arithmetic; compute the average turnaround in Python
    # over resolved approvals' ISO timestamps rather than a DB-specific julianday() hack
    # that wouldn't port to the Postgres backend's equivalent query.
    turnaround_rows = conn.execute(
        "SELECT created_at, resolved_at FROM approvals WHERE resolved_at IS NOT NULL"
    ).fetchall()
    avg_turnaround_seconds = _avg_turnaround_seconds(
        [(row["created_at"], row["resolved_at"]) for row in turnaround_rows]
    )

    return {
        "total_runs": total_runs,
        "runs_by_status": runs_by_status,
        "runs_by_action": runs_by_action,
        "pass_fail_by_action": pass_fail_by_action,
        "pending_approvals": pending_approvals,
        "avg_approval_turnaround_seconds": avg_turnaround_seconds,
    }


def _avg_turnaround_seconds(pairs: List[tuple]) -> Optional[float]:
    if not pairs:
        return None
    deltas = []
    for created_at, resolved_at in pairs:
        try:
            created = datetime.fromisoformat(created_at)
            resolved = datetime.fromisoformat(resolved_at)
            deltas.append((resolved - created).total_seconds())
        except (TypeError, ValueError):
            continue
    return sum(deltas) / len(deltas) if deltas else None


# --- Job queue (Orchestrator v1) -------------------------------------------

def create_job(
    conn: sqlite3.Connection,
    action: str,
    args_json: str,
    tenant_id: str = "local",
    priority: int = 0,
    timeout_seconds: int = 1800,
) -> str:
    job_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO jobs (job_id, tenant_id, action, args_json, status, priority, timeout_seconds, submitted_at)
        VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)
        """,
        (job_id, tenant_id, action, args_json, priority, timeout_seconds, _now()),
    )
    conn.commit()
    return job_id


def get_job(conn: sqlite3.Connection, job_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def list_jobs(conn: sqlite3.Connection, status: Optional[str] = None, tenant_id: Optional[str] = None) -> List[dict]:
    query = "SELECT * FROM jobs WHERE 1=1"
    params: List[object] = []
    if status:
        query += " AND status = ?"
        params.append(status)
    if tenant_id:
        query += " AND tenant_id = ?"
        params.append(tenant_id)
    query += " ORDER BY priority DESC, submitted_at ASC"
    rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def _running_counts_by_tenant(conn: sqlite3.Connection) -> dict:
    rows = conn.execute("SELECT tenant_id, COUNT(*) AS c FROM jobs WHERE status = 'running' GROUP BY tenant_id").fetchall()
    return {row["tenant_id"]: row["c"] for row in rows}


def claim_next_job(conn: sqlite3.Connection, max_workers: int, max_per_tenant: int) -> Optional[dict]:
    """Atomically pick the next eligible queued job and mark it 'running' — 'atomically'
    within this connection's transaction (single-writer SQLite; the worker pool is the
    only writer touching job status transitions, so a plain SELECT-then-UPDATE is safe
    here without a separate row-level lock).

    Eligible = status='queued' (not 'paused'), global running count under max_workers,
    and that job's tenant running count under max_per_tenant — so one noisy tenant can't
    starve every other tenant's jobs of the shared worker slots. Running counts are read
    fresh from the `jobs` table itself (status='running' rows), not tracked in the
    worker pool's memory — correct even if the pool restarts mid-run, since a job's true
    state always lives in the DB."""
    running_counts = _running_counts_by_tenant(conn)
    if sum(running_counts.values()) >= max_workers:
        return None

    rows = conn.execute(
        "SELECT * FROM jobs WHERE status = 'queued' ORDER BY priority DESC, submitted_at ASC"
    ).fetchall()
    for row in rows:
        job = dict(row)
        if running_counts.get(job["tenant_id"], 0) >= max_per_tenant:
            continue
        conn.execute(
            "UPDATE jobs SET status = 'running', started_at = ? WHERE job_id = ? AND status = 'queued'",
            (_now(), job["job_id"]),
        )
        conn.commit()
        if conn.total_changes:
            job["status"] = "running"
            return job
    return None


def set_job_pid(conn: sqlite3.Connection, job_id: str, pid: int) -> None:
    conn.execute("UPDATE jobs SET pid = ? WHERE job_id = ?", (pid, job_id))
    conn.commit()


def complete_job(conn: sqlite3.Connection, job_id: str, status: str, run_id: Optional[str] = None, error: Optional[str] = None) -> None:
    conn.execute(
        "UPDATE jobs SET status = ?, run_id = ?, error = ?, completed_at = ?, pid = NULL WHERE job_id = ?",
        (status, run_id, error, _now(), job_id),
    )
    conn.commit()


def pause_job(conn: sqlite3.Connection, job_id: str) -> bool:
    """Pause a still-queued job so the worker pool skips it — no effect on a job that's
    already running (pausing mid-execution would need cooperative checkpointing the
    underlying agent-cli subprocess doesn't support; use cancel_job to stop a running one)."""
    cur = conn.execute("UPDATE jobs SET status = 'paused' WHERE job_id = ? AND status = 'queued'", (job_id,))
    conn.commit()
    return cur.rowcount > 0


def resume_job(conn: sqlite3.Connection, job_id: str) -> bool:
    cur = conn.execute("UPDATE jobs SET status = 'queued' WHERE job_id = ? AND status = 'paused'", (job_id,))
    conn.commit()
    return cur.rowcount > 0


def cancel_job(conn: sqlite3.Connection, job_id: str) -> Optional[str]:
    """Cancel a job. Queued/paused -> 'cancelled' immediately (never ran). Running ->
    'cancel_requested' — the worker pool polls for this status and sends the subprocess
    a kill signal, then marks it 'cancelled' itself once the process actually exits
    (cancellation of a running subprocess isn't synchronous from the caller's side).
    Returns the resulting status, or None if the job doesn't exist or already finished."""
    job = get_job(conn, job_id)
    if not job:
        return None
    if job["status"] in ("queued", "paused"):
        conn.execute("UPDATE jobs SET status = 'cancelled', completed_at = ? WHERE job_id = ?", (_now(), job_id))
        conn.commit()
        return "cancelled"
    if job["status"] == "running":
        conn.execute("UPDATE jobs SET status = 'cancel_requested' WHERE job_id = ?", (job_id,))
        conn.commit()
        return "cancel_requested"
    return job["status"]  # already in a terminal state

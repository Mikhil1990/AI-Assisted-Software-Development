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

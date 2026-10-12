"""Postgres backend for the Agent Monitoring store — an opt-in alternative to the
default SQLite backend (agent_monitoring/db_sqlite.py), for a shared/hosted run history
(e.g. Supabase). Selected via AGENT_MONITORING_DB_BACKEND=postgres (see
agent_monitoring/db.py's router). Mirrors db_sqlite.py's function signatures exactly —
every caller goes through agent_monitoring/db.py and never imports this module directly,
so swapping backends is a config-only change, the same pattern
agent_core/cli_config.py::build_llm_client uses for the LLMClient protocol.

Needs the 'supabase' extra: `uv sync --extra supabase` (installs psycopg[binary]).
"""

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Set

from agent_monitoring.history import AgentRunRecord

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - only exercised without the 'supabase' extra installed
    psycopg = None
    dict_row = None

_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
_BASELINE_REVISION = "0001_baseline"
# ADR 0025: mirrors db_sqlite.py's _INIT_DB_LOCK — serializes Alembic against this
# process's own concurrent connections. Does not coordinate across separate processes
# (e.g. multiple agent-cli serve instances against the same Postgres); out of scope,
# see the ADR.
_INIT_DB_LOCK = threading.RLock()
# ADR 0028: DSNs this process has already brought to head — mirrors db_sqlite.py's
# `_MIGRATED_PATHS`. Keyed by DSN rather than path since `get_connection`'s `path` is
# ignored here; the database is always whichever SUPABASE_DB_URL/DATABASE_URL names.
_MIGRATED_DSNS: set = set()


def _dsn() -> str:
    dsn = os.environ.get("SUPABASE_DB_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError(
            "Postgres backend selected (AGENT_MONITORING_DB_BACKEND=postgres) but neither "
            "SUPABASE_DB_URL nor DATABASE_URL is set. Get the connection string from your "
            "Supabase project's Database settings (Connection string, URI format)."
        )
    return dsn


def resolve_db_path(path: Optional[Path] = None) -> Path:
    """Mirrors `db_sqlite.py::resolve_db_path`'s name so the router (ADR 0007) always
    re-exports it, but a *path* has no meaning here — the Postgres backend resolves its
    connection via `SUPABASE_DB_URL`/`DATABASE_URL` (`_dsn()`), never a local file.
    Raises rather than returning a fabricated Path; callers that need a backend-agnostic
    "does the store exist" check should test `AGENT_MONITORING_DB_BACKEND` directly
    instead of probing this function (see `agent_core/cloud_credentials/resolve.py`)."""
    raise NotImplementedError(
        "resolve_db_path is SQLite-only; the Postgres backend has no local file path — "
        "see db_postgres.py::_dsn()"
    )


def _sqlalchemy_url(dsn: str) -> str:
    """SQLAlchemy needs the psycopg3 driver named explicitly; the plain
    postgres(ql):// scheme defaults to psycopg2, which this project doesn't install."""
    for prefix in ("postgresql://", "postgres://"):
        if dsn.startswith(prefix):
            return "postgresql+psycopg://" + dsn[len(prefix):]
    return dsn


def _alembic_config(sqlalchemy_url: str):
    from alembic.config import Config

    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(_MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", sqlalchemy_url)
    return cfg


def init_db(conn) -> None:
    """Bring the schema to the current Alembic head (agent_monitoring/migrations/,
    ADR 0019) — mirrors db_sqlite.py::init_db(). A database that already has the
    pre-Alembic tables but no alembic_version table is stamped at 0001_baseline
    instead of re-running its CREATE TABLE ops.

    Imports alembic lazily, mirroring db_sqlite.py: alembic lives in the
    `monitoring` extra, not the base install (ADR 0016).

    Serialized by `_INIT_DB_LOCK` (ADR 0025), mirroring db_sqlite.py::init_db()."""
    with _INIT_DB_LOCK:
        _run_migrations(conn)


def _run_migrations(conn) -> None:
    from alembic import command

    cfg = _alembic_config(_sqlalchemy_url(_dsn()))
    with conn.cursor() as cur:
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        existing_tables = {row["tablename"] for row in cur.fetchall()}
    if "alembic_version" not in existing_tables and "runs" in existing_tables:
        command.stamp(cfg, _BASELINE_REVISION)
    else:
        command.upgrade(cfg, "head")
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
    dsn = _dsn()
    if dsn not in _MIGRATED_DSNS:
        # Re-checked inside the lock: the first caller through migrates, the rest fall
        # past to a plain connect (ADR 0028). Same shape as db_sqlite.get_connection.
        with _INIT_DB_LOCK:
            if dsn not in _MIGRATED_DSNS:
                conn = psycopg.connect(dsn, row_factory=dict_row)
                _run_migrations(conn)
                _MIGRATED_DSNS.add(dsn)
                return conn
    return psycopg.connect(dsn, row_factory=dict_row)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_run_start(conn, record: AgentRunRecord) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO runs
                (run_id, tenant_id, repo, pr_number, action, deployment_model,
                 status, started_at, completed_at, error, report_chars, comment_action,
                 initiated_by, cost_usd, input_tokens, output_tokens, prompt_hash,
                 dossier_id, packet_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                comment_action = EXCLUDED.comment_action,
                initiated_by = EXCLUDED.initiated_by,
                cost_usd = EXCLUDED.cost_usd,
                input_tokens = EXCLUDED.input_tokens,
                output_tokens = EXCLUDED.output_tokens,
                prompt_hash = EXCLUDED.prompt_hash,
                dossier_id = EXCLUDED.dossier_id,
                packet_id = EXCLUDED.packet_id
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
                record.initiated_by,
                record.cost_usd,
                record.input_tokens,
                record.output_tokens,
                record.prompt_hash,
                record.dossier_id,
                record.packet_id,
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
    cost_usd: Optional[float] = None,
    input_tokens: Optional[int] = None,
    output_tokens: Optional[int] = None,
    prompt_hash: Optional[str] = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE runs
            SET status = %s, completed_at = %s, error = %s, report_chars = %s, comment_action = %s,
                cost_usd = %s, input_tokens = %s, output_tokens = %s, prompt_hash = %s
            WHERE run_id = %s
            """,
            (
                status, _now(), error, report_chars, comment_action,
                cost_usd, input_tokens, output_tokens, prompt_hash, run_id,
            ),
        )
    conn.commit()


def set_run_pr_number(conn, run_id: str, pr_number: int) -> None:
    """ADR 0230: a hosted `build` run learns its PR only after the build — record it on the
    run so the deploy-check reads it the native way (`runs.pr_number`)."""
    with conn.cursor() as cur:
        cur.execute("UPDATE runs SET pr_number = %s WHERE run_id = %s", (pr_number, run_id))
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


def get_run(conn, org_id: str, run_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM runs WHERE run_id = %s AND tenant_id = %s", (run_id, org_id))
        row = cur.fetchone()
    return dict(row) if row else None


def get_runs_by_ids(conn, org_id: str, run_ids: List[str]) -> dict:
    """See `db_sqlite.get_runs_by_ids`."""
    if not run_ids:
        return {}
    placeholders = ",".join(["%s"] * len(run_ids))
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT * FROM runs WHERE tenant_id = %s AND run_id IN ({placeholders})",
            [org_id, *run_ids],
        )
        rows = cur.fetchall()
    return {row["run_id"]: dict(row) for row in rows}


def list_runs(
    conn,
    org_id: str,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    actor: Optional[str] = None,
    *,
    dossier_id: Optional[str] = None,
) -> List[dict]:
    query = "SELECT * FROM runs WHERE tenant_id = %s"
    params: List[object] = [org_id]
    if status:
        query += " AND status = %s"
        params.append(status)
    if actor:
        query += " AND initiated_by = %s"
        params.append(actor)
    if dossier_id:
        query += " AND dossier_id = %s"
        params.append(dossier_id)
    query += " ORDER BY started_at DESC LIMIT %s OFFSET %s"
    params.extend([limit, offset])
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return [dict(row) for row in rows]


_ACTIVITY_CTE = """
    WITH activity AS (
        SELECT
            runs.run_id AS id, 'run' AS kind, runs.repo AS repo, runs.action AS action,
            runs.initiated_by AS actor, runs.started_at AS started_at, runs.run_id AS run_id,
            jobs.job_id AS job_id,
            CASE
                WHEN runs.status = 'running' AND EXISTS (
                    SELECT 1 FROM approvals
                    WHERE approvals.run_id = runs.run_id AND approvals.status = 'pending'
                ) THEN 'waiting_on_human'
                ELSE runs.status
            END AS unified_status
        FROM runs
        LEFT JOIN jobs ON jobs.run_id = runs.run_id
        WHERE runs.tenant_id = %s
        UNION ALL
        SELECT
            jobs.job_id AS id, 'job' AS kind, NULL AS repo, jobs.action AS action,
            jobs.initiated_by AS actor, jobs.submitted_at AS started_at, NULL AS run_id,
            jobs.job_id AS job_id,
            CASE jobs.status
                WHEN 'cancel_requested' THEN 'running'
                WHEN 'timed_out' THEN 'failed'
                ELSE jobs.status
            END AS unified_status
        FROM jobs
        WHERE jobs.tenant_id = %s AND jobs.run_id IS NULL
    )
"""


def list_changes_since(conn, org_id: str, seq: int) -> List[dict]:
    """ADR 0266 — the org's `change_log` rows after `seq`, oldest first, at most 500."""
    with conn.cursor() as cur:
        cur.execute(
            'SELECT seq, kind, "key", changed_at FROM change_log WHERE org_id = %s AND seq > %s ORDER BY seq LIMIT 500',
            (org_id, seq),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def prune_changes(conn, older_than_iso: str) -> int:
    """ADR 0266 §5 — delete `change_log` rows written before `older_than_iso` (all orgs)."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM change_log WHERE changed_at < %s", (older_than_iso,))
        deleted = cur.rowcount
    conn.commit()
    return deleted


def list_activity(
    conn,
    org_id: str,
    repo: Optional[str] = None,
    agent: Optional[str] = None,
    actor: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[dict]:
    """Mirrors db_sqlite.py::list_activity — see its docstring for the full rationale
    behind the merge, the unified_status vocabulary, and the `agent`=`action` filter."""
    filters = []
    params: List[object] = [org_id, org_id]
    if repo:
        filters.append("repo = %s")
        params.append(repo)
    if agent:
        filters.append("action = %s")
        params.append(agent)
    if actor:
        filters.append("actor = %s")
        params.append(actor)
    if status:
        filters.append("unified_status = %s")
        params.append(status)
    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""

    query = _ACTIVITY_CTE + f"SELECT * FROM activity {where_clause} ORDER BY started_at DESC LIMIT %s OFFSET %s"
    params.extend([limit, offset])
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def _run_tenant_id(conn, run_id: str) -> Optional[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT tenant_id FROM runs WHERE run_id = %s", (run_id,))
        row = cur.fetchone()
    return row["tenant_id"] if row else None


def create_approval(
    conn,
    run_id: str,
    type_: str,
    pr_url: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
    extra_patch_data: Optional[dict] = None,
    tenant_id: Optional[str] = None,
) -> str:
    """`tenant_id` overrides the run-derived tenant — see db_sqlite.py. `extra_patch_data` — see db_sqlite.py's version of this function for the full
    rationale (gap G4b / ADR 0136 §2, ADR 0073's attach shape), unchanged here."""
    approval_id = str(uuid.uuid4())
    tenant_id = tenant_id or _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, %s, %s, 'pending', %s, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (
                approval_id, run_id, type_, pr_url,
                json.dumps(extra_patch_data) if extra_patch_data else None,
                _now(), tenant_id, persona, assigned_to,
            ),
        )
    conn.commit()
    return approval_id


def create_patch_approval(conn, run_id: str, patch_data_json: str) -> str:
    """Create a pre-apply approval item (type='code_correction_patch') — see
    db_sqlite.py's version of this function for the full rationale, unchanged here."""
    approval_id = str(uuid.uuid4())
    tenant_id = _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id)
            VALUES (%s, %s, 'code_correction_patch', 'pending', NULL, NULL, %s, %s, NULL, %s)
            """,
            (approval_id, run_id, patch_data_json, _now(), tenant_id),
        )
    conn.commit()
    return approval_id


def create_pr_review_approval(
    conn,
    run_id: str,
    pr_url: str,
    review_data_json: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> str:
    """Create a `type='pr_review'` gate. Two producers share it — unit R11 (ADR 0064,
    unassigned) and unit R15 `tasks/03`'s T3 escalation (ADR 0083 §5, `persona="sre_ops"` +
    a resolved `assigned_to`) — see db_sqlite.py's version of this function for the full
    rationale, unchanged here."""
    approval_id = str(uuid.uuid4())
    tenant_id = _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, %s, 'pr_review', 'pending', %s, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, run_id, pr_url, review_data_json, _now(), tenant_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def create_planning_question_approval(
    conn,
    run_id: Optional[str],
    patch_data_json: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> str:
    """Create a `type='planning_question'` gate — see db_sqlite.py's version of this
    function for the full rationale, unchanged here. `tenant_id`, given explicitly,
    is used as-is instead of derived from `run_id` (unit R19 tasks/07)."""
    approval_id = str(uuid.uuid4())
    tenant_id = tenant_id or _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, %s, 'planning_question', 'pending', NULL, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, run_id, patch_data_json, _now(), tenant_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def create_ui_review_approval(
    conn,
    run_id: str,
    pr_url: str,
    patch_data_json: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> str:
    """Create a `type='ui_review'` gate (unit D17, ADR 0109 §3/§4) — see db_sqlite.py's
    version of this function for the full rationale, unchanged here."""
    approval_id = str(uuid.uuid4())
    tenant_id = _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, %s, 'ui_review', 'pending', %s, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, run_id, pr_url, patch_data_json, _now(), tenant_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def find_planning_question_approvals(conn, org_id: str, *, dossier_id: Optional[str] = None) -> List[dict]:
    """See `db_sqlite.find_planning_question_approvals` (unit D16)."""
    with conn.cursor() as cur:
        if dossier_id is not None:
            cur.execute(
                """
                SELECT * FROM approvals
                 WHERE tenant_id = %s AND type = 'planning_question' AND patch_data LIKE %s
                 ORDER BY created_at DESC
                """,
                (org_id, f'%"dossier_id": "{dossier_id}"%'),
            )
        else:
            cur.execute(
                "SELECT * FROM approvals WHERE tenant_id = %s AND type = 'planning_question' ORDER BY created_at DESC",
                (org_id,),
            )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def create_guardrail_approval(conn, run_id: str, guardrail_json: str) -> str:
    """Create a `type='policy_guardrail'` approval — see db_sqlite.py's version of this
    function for the full rationale, unchanged here."""
    approval_id = str(uuid.uuid4())
    tenant_id = _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id)
            VALUES (%s, %s, 'policy_guardrail', 'pending', NULL, NULL, %s, %s, NULL, %s)
            """,
            (approval_id, run_id, guardrail_json, _now(), tenant_id),
        )
    conn.commit()
    return approval_id


def create_section_ratification_approval(
    conn,
    org_id: str,
    *,
    baseline_section_id: str,
    arc42_section: str,
    target_version: int,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
    supersedes: Optional[str] = None,
    extra_patch_data: Optional[dict] = None,
) -> str:
    """Open a `section_ratification` gate — see `db_sqlite.create_section_ratification_approval`
    for the contract (unit D1, ADR 0047 §5; `assigned_to`/`supersedes` = unit D3 VD4;
    `extra_patch_data` = unit D4 ADR 0073). `run_id` NULL, `tenant_id` = org directly."""
    approval_id = str(uuid.uuid4())
    payload_obj = {
        "baseline_section_id": baseline_section_id,
        "arc42_section": arc42_section,
        "target_version": target_version,
    }
    if supersedes:
        payload_obj["supersedes"] = supersedes
    if extra_patch_data:
        payload_obj.update(extra_patch_data)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, NULL, 'section_ratification', 'pending', NULL, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def create_level_1_decision_approval(
    conn,
    org_id: str,
    *,
    dossier_id: str,
    dispatch: dict,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
    brief_repos: Optional[List[str]] = None,
    brief_repos_unmatched: Optional[List[str]] = None,
) -> str:
    """Open a `level_1_decision` gate — see `db_sqlite.create_level_1_decision_approval`
    for the contract (unit D8, ADR 0094 §2). `run_id` NULL, `tenant_id` = org directly;
    the computed dispatch rides in `patch_data` under `dispatch`. Always opened —
    no auto-approve (ADR 0094 §2, spec Review Note 8). `brief_repos` /
    `brief_repos_unmatched` (spec phase-b/90 VD10): `None` ⇒ neither key is written."""
    approval_id = str(uuid.uuid4())
    payload_obj = {"dossier_id": dossier_id, "dispatch": dispatch}
    if brief_repos is not None:
        payload_obj["brief_repos"] = list(brief_repos)
        payload_obj["brief_repos_unmatched"] = list(brief_repos_unmatched or [])
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, NULL, 'level_1_decision', 'pending', NULL, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def find_level_1_decisions(conn, org_id: str, dossier_id: str) -> List[dict]:
    """Every `level_1_decision` approval for one dossier, newest first — see
    `db_sqlite.find_level_1_decisions`."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM approvals
             WHERE tenant_id = %s AND type = 'level_1_decision' AND patch_data LIKE %s
             ORDER BY created_at DESC
            """,
            (org_id, f'%"dossier_id": "{dossier_id}"%'),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def refresh_level_1_dispatch_personas(
    conn, org_id: str, dossier_id: str, required_personas: dict
) -> bool:
    """Refresh `dispatch.required_personas` on the dossier's **newest** `level_1_decision`
approval, and only while it is still `pending` (spec phase-b/54, ADR 0182 §1). Called by the
`open-dossier` job once it has computed the proposed persona set. A resolved or superseded
approval is never rewritten. Returns True when a row was updated."""
    gates = find_level_1_decisions(conn, org_id, dossier_id)
    if not gates or gates[0]["status"] != "pending":
        return False
    payload = json.loads(gates[0]["patch_data"])
    prior = (payload.get("dispatch") or {}).get("required_personas") or {}
    payload.setdefault("dispatch", {})["required_personas"] = {**prior, **required_personas}
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET patch_data = %s WHERE id = %s AND tenant_id = %s AND status = 'pending'",
            (json.dumps(payload), gates[0]["id"], org_id),
        )
    conn.commit()
    return True


def refresh_level_1_brief_repos(
    conn, org_id: str, dossier_id: str, brief_repos: List[str], brief_repos_unmatched: List[str]
) -> bool:
    """Write the brief's repos onto the dossier's newest pending `level_1_decision` — see
    `db_sqlite.refresh_level_1_brief_repos` (spec phase-b/90 VD3, ADR 0241). A resolved or
    superseded approval is never rewritten. Returns True when a row was updated."""
    gates = find_level_1_decisions(conn, org_id, dossier_id)
    if not gates or gates[0]["status"] != "pending":
        return False
    payload = json.loads(gates[0]["patch_data"])
    payload["brief_repos"] = list(brief_repos)
    payload["brief_repos_unmatched"] = list(brief_repos_unmatched)
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET patch_data = %s WHERE id = %s AND tenant_id = %s AND status = 'pending'",
            (json.dumps(payload), gates[0]["id"], org_id),
        )
    conn.commit()
    return True


def create_seam_change_approval(
    conn,
    org_id: str,
    *,
    seam_key: str,
    product_id: str,
    dossier_id: str,
    repo_connection_id: Optional[str],
    proposed_change: dict,
    consumers: List[dict],
    breaks_existing_callers: bool,
    unknown_consumer_caused: bool,
    consumers_state: str,
    consumers_message: Optional[str],
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> str:
    """Open a `seam_change` gate — see `db_sqlite.create_seam_change_approval` for the
    contract (unit D8, ADR 0094 §4). `breaks_existing_callers` is a human tick carried
    verbatim; the platform never computes breakage (ADR 0093 §1)."""
    approval_id = str(uuid.uuid4())
    payload_obj = {
        "product_id": product_id,
        "seam_key": seam_key,
        "dossier_id": dossier_id,
        "repo_connection_id": repo_connection_id,
        "proposed_change": proposed_change,
        "consumers": consumers,
        "consumers_state": consumers_state,
        "consumers_message": consumers_message,
        "breaks_existing_callers": bool(breaks_existing_callers),
        "unknown_consumer_caused": bool(unknown_consumer_caused),
        "notified_connections": [],
        "notification_incomplete": consumers_state == "unknown",
        "landed": False,
    }
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, NULL, 'seam_change', 'pending', NULL, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def find_seam_change_approvals(conn, org_id: str, *, dossier_id: Optional[str] = None) -> List[dict]:
    """See `db_sqlite.find_seam_change_approvals` (unit D8, `tasks/09`)."""
    with conn.cursor() as cur:
        if dossier_id is not None:
            cur.execute(
                """
                SELECT * FROM approvals
                 WHERE tenant_id = %s AND type = 'seam_change' AND patch_data LIKE %s
                 ORDER BY created_at DESC
                """,
                (org_id, f'%"dossier_id": "{dossier_id}"%'),
            )
        else:
            cur.execute(
                "SELECT * FROM approvals WHERE tenant_id = %s AND type = 'seam_change' ORDER BY created_at DESC",
                (org_id,),
            )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def create_drift_check_approval(
    conn,
    org_id: str,
    *,
    dossier_id: str,
    arc42_section: str,
    predicted: List[dict],
    actual: List[dict],
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> str:
    """See `db_sqlite.create_drift_check_approval` (unit D8, ADR 0094 §6)."""
    approval_id = str(uuid.uuid4())
    payload_obj = {
        "dossier_id": dossier_id,
        "arc42_section": arc42_section,
        "predicted": predicted,
        "actual": actual,
        "classification": None,
    }
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, NULL, 'drift_check', 'pending', NULL, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def find_drift_checks(conn, org_id: str, *, dossier_id: Optional[str] = None) -> List[dict]:
    """See `db_sqlite.find_drift_checks` (unit D8)."""
    with conn.cursor() as cur:
        if dossier_id is not None:
            cur.execute(
                "SELECT * FROM approvals WHERE tenant_id = %s AND type = 'drift_check' AND patch_data LIKE %s ORDER BY created_at DESC",
                (org_id, f'%"dossier_id": "{dossier_id}"%'),
            )
        else:
            cur.execute(
                "SELECT * FROM approvals WHERE tenant_id = %s AND type = 'drift_check' ORDER BY created_at DESC",
                (org_id,),
            )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def set_ratification_snapshot(conn, approval_id: str, *, text: str, version: int) -> None:
    """See `db_sqlite.set_ratification_snapshot` (unit D3, VD3)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET section_text_snapshot = %s, section_snapshot_version = %s WHERE id = %s",
            (text, version, approval_id),
        )
    conn.commit()


def mark_ratification_stale(conn, approval_id: str, *, against_version: int) -> None:
    """See `db_sqlite.mark_ratification_stale` (unit D3, VD4) — monotonic `0 → 1`."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET stale = 1, stale_against_version = %s WHERE id = %s AND stale = 0",
            (against_version, approval_id),
        )
    conn.commit()


def list_resolved_section_ratifications(conn, org_id: str, baseline_section_id: str) -> List[dict]:
    """See `db_sqlite.list_resolved_section_ratifications` (unit D3)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM approvals
             WHERE tenant_id = %s AND type = 'section_ratification' AND status = 'approved'
               AND patch_data LIKE %s
             ORDER BY created_at DESC
            """,
            (org_id, f'%"baseline_section_id": "{baseline_section_id}"%'),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def find_open_section_ratification(
    conn, org_id: str, baseline_section_id: str, persona: Optional[str], target_version: int
) -> Optional[dict]:
    """See `db_sqlite.find_open_section_ratification` (unit D3) — the fresh-gate
    idempotency guard."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM approvals
             WHERE tenant_id = %s AND type = 'section_ratification' AND status = 'pending'
               AND patch_data LIKE %s AND patch_data LIKE %s
            """,
            (
                org_id,
                f'%"baseline_section_id": "{baseline_section_id}"%',
                f'%"target_version": {target_version}%',
            ),
        )
        rows = cur.fetchall()
    for r in rows:
        if (r["persona"] or None) == (persona or None):
            return dict(r)
    return None


def create_feature_spec_build_approval(
    conn, run_id: Optional[str], spec_json: str, persona: str = "tech_lead", assigned_to: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> str:
    """Create a `type='feature_spec_build'` approval — see db_sqlite.py's version of this
    function for the full rationale, unchanged here. `tenant_id`, given explicitly, is
    used as-is instead of derived from `run_id` (unit R19 tasks/07)."""
    approval_id = str(uuid.uuid4())
    tenant_id = tenant_id or _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, %s, 'feature_spec_build', 'pending', NULL, NULL, %s, %s, NULL, %s, %s, %s)
            """,
            (approval_id, run_id, spec_json, _now(), tenant_id, persona, assigned_to),
        )
    conn.commit()
    return approval_id


def list_approvals(
    conn, org_id: str, status: Optional[str] = None, assigned_to: Optional[str] = None,
    stale: Optional[bool] = None,
) -> List[dict]:
    clauses = ["tenant_id = %s"]
    params: list = [org_id]
    if status:
        clauses.append("status = %s")
        params.append(status)
    if assigned_to is not None:
        clauses.append("assigned_to = %s")
        params.append(assigned_to)
    if stale is not None:
        clauses.append("stale = %s")
        params.append(1 if stale else 0)
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT * FROM approvals WHERE {' AND '.join(clauses)} ORDER BY created_at DESC",
            params,
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def set_pending_approvals_assignee(
    conn, org_id: str, run_id: str, persona: str, user_id: str
) -> None:
    """Backfill `assigned_to` on every still-pending approval for one dossier persona
    gate — see db_sqlite.py's version for the rationale (the `status = 'pending'`
    clause protects an already-resolved approval's historical record)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET assigned_to = %s "
            "WHERE tenant_id = %s AND run_id = %s AND persona = %s AND status = 'pending'",
            (user_id, org_id, run_id, persona),
        )
    conn.commit()


def get_approval(conn, org_id: str, approval_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM approvals WHERE id = %s AND tenant_id = %s", (approval_id, org_id)
        )
        row = cur.fetchone()
    return dict(row) if row else None


def resolve_approval(
    conn,
    approval_id: str,
    status: str,
    reason: Optional[str] = None,
    resolved_by: Optional[str] = None,
    job_id: Optional[str] = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET status = %s, reason = %s, resolved_at = %s, resolved_by = %s, job_id = %s WHERE id = %s",
            (status, reason, _now(), resolved_by, job_id, approval_id),
        )
    conn.commit()


def set_approval_urgency(conn, approval_id: str, raised_by: str, reason: str) -> None:
    """Mark one pending approval urgent (unit S5, ADR 0035 amendment) — see
    `db_sqlite.set_approval_urgency` for the contract. The route enforces the self-raise
    `403` and the non-empty `reason` `400`; `age_days` is derived on read, no age column."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET urgency_raised_by = %s, urgency_reason = %s, urgency_raised_at = %s "
            "WHERE id = %s",
            (raised_by, reason, _now(), approval_id),
        )
    conn.commit()


def update_approval_patch_data(conn, approval_id: str, patch_data_json: str) -> None:
    """Overwrite just `approvals.patch_data` for one row (unit S6, ADR 0053 §4). The
    auto-persona-decision job writes the recommendation payload here *before* it resolves
    the approval, so the record survives even if the resolve path errors."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET patch_data = %s WHERE id = %s",
            (patch_data_json, approval_id),
        )
    conn.commit()


def set_approval_reason(conn, approval_id: str, reason: str) -> None:
    """Overwrite just `approvals.reason` (unit R19, ADR 0153 §3, VD9) — see
    `db_sqlite.set_approval_reason` for the contract: column-only, for an approval that
    already resolved before `impact-pr-publish` discovered a missing permission."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET reason = %s WHERE id = %s",
            (reason, approval_id),
        )
    conn.commit()


def set_approval_decision(
    conn,
    approval_id: str,
    decision: str,
    reason: Optional[str] = None,
    conditions_json: Optional[str] = None,
) -> None:
    """Record the verb a reviewer actually invoked (unit D12, ADR 0102 §1) — see
    `db_sqlite.set_approval_decision` for the contract: column-only, never touches
    `status`/`resolved_at`/`resolved_by`."""
    sets = ["decision = %s"]
    params: list = [decision]
    if reason is not None:
        sets.append("reason = %s")
        params.append(reason)
    if conditions_json is not None:
        sets.append("conditions = %s")
        params.append(conditions_json)
    params.append(approval_id)
    with conn.cursor() as cur:
        cur.execute(f"UPDATE approvals SET {', '.join(sets)} WHERE id = %s", params)
    conn.commit()


def attach_conditions_to_packet(conn, org_id: str, packet_id: str, conditions: list) -> dict:
    """`approve_with_conditions` carries its conditions onto the named packet's
    `payload_json` — see `db_sqlite.attach_conditions_to_packet` for the contract."""
    packet = get_packet(conn, org_id, packet_id)
    if not packet:
        raise LookupError(f"No packet {packet_id!r} for org {org_id!r}")
    payload = json.loads(packet["payload_json"] or "{}")
    payload["conditions"] = conditions
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE packets SET payload_json = %s WHERE id = %s AND tenant_id = %s",
            (json.dumps(payload), packet_id, org_id),
        )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def close_packet_decision(
    conn, org_id: str, packet_id: str, *, question: str, answer: str,
    closed_by_persona: Optional[str], origin_id: str,
) -> Optional[dict]:
    """ADR 0243 — see `db_sqlite.close_packet_decision` for the contract."""
    packet = get_packet(conn, org_id, packet_id)
    if not packet or packet["status"] != "draft":
        return None
    payload = dict(packet["payload_json"] or {})
    open_rows = list(payload.get("decisions_required") or [])
    remaining = [r for r in open_rows if r.get("question") != question]
    if len(remaining) == len(open_rows):
        return None
    if remaining:
        payload["decisions_required"] = remaining
    else:
        payload.pop("decisions_required", None)
    payload["decisions_verified"] = list(payload.get("decisions_verified") or []) + [
        {"question": question, "answer": answer, "closed_by_persona": closed_by_persona or "unassigned", "origin_id": origin_id}
    ]
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE packets SET payload_json = %s WHERE id = %s AND tenant_id = %s",
            (json.dumps(payload), packet_id, org_id),
        )
    conn.commit()
    return get_packet(conn, org_id, packet_id)

def get_stats(conn, org_id: str) -> dict:
    """Aggregate metrics for the dashboard/landing page (Phase B v1.5) — mirrors
    db_sqlite.py::get_stats() exactly; same TEXT/ISO-string schema in both backends."""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM runs WHERE tenant_id = %s", (org_id,))
        total_runs = cur.fetchone()["c"]

        cur.execute(
            "SELECT status, COUNT(*) AS c FROM runs WHERE tenant_id = %s GROUP BY status", (org_id,)
        )
        runs_by_status = {row["status"]: row["c"] for row in cur.fetchall()}

        cur.execute(
            "SELECT action, COUNT(*) AS c FROM runs WHERE tenant_id = %s GROUP BY action", (org_id,)
        )
        runs_by_action = {row["action"]: row["c"] for row in cur.fetchall()}

        cur.execute(
            "SELECT action, status, COUNT(*) AS c FROM runs WHERE tenant_id = %s AND status IN ('succeeded', 'failed') GROUP BY action, status",
            (org_id,),
        )
        pass_fail_by_action: dict = {}
        for row in cur.fetchall():
            pass_fail_by_action.setdefault(row["action"], {"succeeded": 0, "failed": 0})[row["status"]] = row["c"]

        cur.execute(
            "SELECT COUNT(*) AS c FROM approvals WHERE status = 'pending' AND tenant_id = %s", (org_id,)
        )
        pending_approvals = cur.fetchone()["c"]

        cur.execute(
            "SELECT created_at, resolved_at FROM approvals WHERE resolved_at IS NOT NULL AND tenant_id = %s",
            (org_id,),
        )
        turnaround_rows = cur.fetchall()

        # phase-b/11 (P6, VD11) — SUM ignores NULL; None when every row is NULL.
        cur.execute("SELECT SUM(cost_usd) AS s FROM runs WHERE tenant_id = %s", (org_id,))
        total_cost_usd = cur.fetchone()["s"]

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
        "total_cost_usd": total_cost_usd,
    }


# --- Job queue (Orchestrator v1) -------------------------------------------
# Mirrors db_sqlite.py's job-queue functions exactly (see there for the fuller
# docstrings) — same schema, same semantics, %s placeholders instead of ?.

def create_job(
    conn,
    org_id: str,
    action: str,
    args_json: str,
    priority: int = 0,
    timeout_seconds: int = 1800,
    initiated_by: Optional[str] = None,
) -> str:
    job_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO jobs (job_id, tenant_id, action, args_json, status, priority, timeout_seconds, submitted_at, initiated_by)
            VALUES (%s, %s, %s, %s, 'queued', %s, %s, %s, %s)
            """,
            (job_id, org_id, action, args_json, priority, timeout_seconds, _now(), initiated_by),
        )
    conn.commit()
    return job_id


def get_job(conn, org_id: str, job_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM jobs WHERE job_id = %s AND tenant_id = %s", (job_id, org_id))
        row = cur.fetchone()
    return dict(row) if row else None


def list_jobs(conn, org_id: str, status: Optional[str] = None) -> List[dict]:
    query = "SELECT * FROM jobs WHERE tenant_id = %s"
    params: List[object] = [org_id]
    if status:
        query += " AND status = %s"
        params.append(status)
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


def fail_orphaned_jobs(conn) -> int:
    """Mirrors db_sqlite.py::fail_orphaned_jobs — see its docstring."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE jobs SET status = 'failed', error = %s, completed_at = %s, pid = NULL "
            "WHERE status IN ('running', 'cancel_requested')",
            ("Worker restarted while this job was running; it was not retried.", _now()),
        )
        count = cur.rowcount
        cur.execute("SELECT job_id FROM jobs WHERE status = 'queued'")
        queued_job_ids = {r["job_id"] for r in cur.fetchall()}
        cur.execute(
            "SELECT id, onboarding_state FROM repo_connections "
            "WHERE onboarding_state LIKE %s OR onboarding_state LIKE %s",
            ("%running%", "%queued%"),
        )
        for row in cur.fetchall():
            state = _orphaned_onboarding_state(row["onboarding_state"], queued_job_ids)
            if state is not None:
                cur.execute("UPDATE repo_connections SET onboarding_state = %s WHERE id = %s", (state, row["id"]))
        cur.execute(_CLOSE_ORPHANED_RUNS_SQL.format(p="%s"), (_now(), ORPHANED_RUN_ERROR))
    conn.commit()
    return count


ORPHANED_RUN_ERROR = "Its job stopped before the run finished (the worker restarted, or the job was cancelled); it was not retried."
# Mirrors db_sqlite.py::_CLOSE_ORPHANED_RUNS_SQL — see its comment.
_CLOSE_ORPHANED_RUNS_SQL = """
    UPDATE runs SET status = 'failed', completed_at = {p},
        error = COALESCE(
            (SELECT jobs.error FROM jobs WHERE jobs.run_id = runs.run_id
             AND jobs.status IN ('failed', 'cancelled', 'timed_out') AND jobs.error IS NOT NULL
             ORDER BY jobs.completed_at DESC LIMIT 1),
            {p})
    WHERE runs.status = 'running' AND runs.completed_at IS NULL
      AND EXISTS (SELECT 1 FROM jobs WHERE jobs.run_id = runs.run_id
                  AND jobs.status IN ('failed', 'cancelled', 'timed_out'))
      AND NOT EXISTS (SELECT 1 FROM jobs WHERE jobs.run_id = runs.run_id
                      AND jobs.status IN ('queued', 'paused', 'running', 'cancel_requested'))
      AND NOT EXISTS (SELECT 1 FROM approvals WHERE approvals.run_id = runs.run_id
                      AND approvals.status = 'pending')
"""


def _orphaned_onboarding_state(raw: Optional[str], queued_job_ids: Set[str] = frozenset()) -> Optional[str]:
    """Mirrors db_sqlite.py::_orphaned_onboarding_state."""
    try:
        state = json.loads(raw or "")
    except ValueError:
        return None
    if not isinstance(state, dict):
        return None
    status = state.get("status")
    if not (status == "running" or (status == "queued" and state.get("job_id") not in queued_job_ids)):
        return None
    state["status"] = "failed"
    state["error"] = "Worker restarted while this onboarding was running; it was not retried. Re-scan to run it again."
    return json.dumps(state)


def set_job_pid(conn, job_id: str, pid: int) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE jobs SET pid = %s WHERE job_id = %s", (pid, job_id))
    conn.commit()


def set_job_run_id(conn, job_id: str, run_id: str) -> None:
    """Mirrors db_sqlite.py::set_job_run_id — see its docstring for why this exists."""
    with conn.cursor() as cur:
        cur.execute("UPDATE jobs SET run_id = %s WHERE job_id = %s", (run_id, job_id))
    conn.commit()


def complete_job(conn, job_id: str, status: str, run_id: Optional[str] = None, error: Optional[str] = None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE jobs SET status = %s, run_id = %s, error = %s, completed_at = %s, pid = NULL WHERE job_id = %s",
            (status, run_id, error, _now(), job_id),
        )
    conn.commit()


def pause_job(conn, org_id: str, job_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE jobs SET status = 'paused' WHERE job_id = %s AND tenant_id = %s AND status = 'queued'",
            (job_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def resume_job(conn, org_id: str, job_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE jobs SET status = 'queued' WHERE job_id = %s AND tenant_id = %s AND status = 'paused'",
            (job_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def cancel_job(conn, org_id: str, job_id: str) -> Optional[str]:
    job = get_job(conn, org_id, job_id)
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


# --- Schedules (Phase 4 spec 03 — Scheduled Audit Runner, task 01) ---------

def create_schedule(
    conn,
    name: str,
    cron: str,
    action: str,
    args_json: str,
    tenant_id: str = "local",
    overlap_policy: str = "skip",
    timeout_seconds: int = 1800,
) -> str:
    schedule_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO schedules (schedule_id, tenant_id, name, cron, action, args_json, overlap_policy, timeout_seconds, enabled, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, true, %s)
            """,
            (schedule_id, tenant_id, name, cron, action, args_json, overlap_policy, timeout_seconds, _now()),
        )
    conn.commit()
    return schedule_id


def get_schedule(conn, schedule_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM schedules WHERE schedule_id = %s", (schedule_id,))
        row = cur.fetchone()
    return dict(row) if row else None


def list_schedules(conn, tenant_id: Optional[str] = None, enabled: Optional[bool] = None) -> List[dict]:
    query = "SELECT * FROM schedules WHERE 1 = 1"
    params: List[object] = []
    if tenant_id is not None:
        query += " AND tenant_id = %s"
        params.append(tenant_id)
    if enabled is not None:
        query += " AND enabled = %s"
        params.append(enabled)
    query += " ORDER BY created_at ASC"
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def update_schedule(conn, schedule_id: str, **fields) -> None:
    if not fields:
        return
    assignments = ", ".join(f"{key} = %s" for key in fields)
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE schedules SET {assignments} WHERE schedule_id = %s",
            (*fields.values(), schedule_id),
        )
    conn.commit()


def delete_schedule(conn, schedule_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM schedules WHERE schedule_id = %s", (schedule_id,))
    conn.commit()


def due_schedules(conn, now: str) -> List[dict]:
    """Enabled schedules whose cron should be evaluated for a tick at `now`. This is not
    itself the cron match — agent_core/scheduler.py's next-fire computation (via croniter)
    decides which of these rows are actually due; this just narrows to candidates worth
    evaluating (enabled=true), same split as claim_next_job narrowing to status='queued'."""
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM schedules WHERE enabled = true")
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def mark_schedule_fired(conn, schedule_id: str, job_id: str, fired_at: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE schedules SET last_fired_at = %s, last_job_id = %s WHERE schedule_id = %s",
            (fired_at, job_id, schedule_id),
        )
    conn.commit()


# --- Audit reports (Phase 4 spec 01 — Compliance & Architecture Audit, task 02) ---------
# Mirrors db_sqlite.py's audit-report functions exactly — same schema, same semantics,
# %s placeholders instead of ?.

def create_audit_report(
    conn,
    kind: str,
    findings_json: str,
    fingerprint: str,
    tenant_id: str = "local",
    run_id: Optional[str] = None,
    narrative: Optional[str] = None,
    repo_connection_id: Optional[str] = None,
) -> str:
    report_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO audit_reports (report_id, tenant_id, run_id, kind, findings_json, narrative, fingerprint, created_at, repo_connection_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (report_id, tenant_id, run_id, kind, findings_json, narrative, fingerprint, _now(), repo_connection_id),
        )
    conn.commit()
    return report_id


def get_latest_audit_report(
    conn,
    kind: str,
    tenant_id: str = "local",
    repo_connection_id: Optional[str] = None,
) -> Optional[dict]:
    """See `db_sqlite.get_latest_audit_report` for the contract (unit D4, ADR 0073)."""
    with conn.cursor() as cur:
        if repo_connection_id is not None:
            cur.execute(
                "SELECT * FROM audit_reports WHERE kind = %s AND tenant_id = %s AND repo_connection_id = %s "
                "ORDER BY created_at DESC LIMIT 1",
                (kind, tenant_id, repo_connection_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None
        cur.execute(
            "SELECT * FROM audit_reports WHERE kind = %s AND tenant_id = %s ORDER BY created_at DESC LIMIT 1",
            (kind, tenant_id),
        )
        row = cur.fetchone()
    return dict(row) if row else None


# --- Identity: users, orgs, memberships (Phase D spec 01, task 02) ---------
# Mirrors db_sqlite.py's identity/repo-connection/api-token functions exactly —
# same schema, same semantics, %s placeholders instead of ?.


def list_audit_reports(conn, kind: str, tenant_id: str = "local", limit: int = 20) -> List[dict]:
    """See `db_sqlite.list_audit_reports`."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM audit_reports WHERE kind = %s AND tenant_id = %s ORDER BY created_at DESC LIMIT %s",
            (kind, tenant_id, limit),
        )
        return [dict(r) for r in cur.fetchall()]


def get_audit_report(conn, tenant_id: str, report_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM audit_reports WHERE report_id = %s AND tenant_id = %s", (report_id, tenant_id)
        )
        row = cur.fetchone()
        return dict(row) if row else None


def get_user_by_oidc_subject(conn, oidc_subject: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE oidc_subject = %s", (oidc_subject,))
        row = cur.fetchone()
    return dict(row) if row else None


def get_user_by_email(conn, email: str) -> Optional[dict]:
    """Case-insensitive on both sides (VD11) — mirrors db_sqlite.py (ADR 0007)."""
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(%s)", (email,))
        row = cur.fetchone()
    return dict(row) if row else None


def update_user_oidc_subject(conn, user_id: str, oidc_subject: str) -> None:
    """Re-bind an existing user row to a new OIDC subject. Needed when the identity
    provider changes (the Entra ID -> Auth0 cutover): the same person comes back with a
    different `sub`, and the row must be adopted rather than re-inserted, which would
    violate the UNIQUE constraint on users.email."""
    with conn.cursor() as cur:
        cur.execute("UPDATE users SET oidc_subject = %s WHERE id = %s", (oidc_subject, user_id))
    conn.commit()


def get_user(conn, user_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        row = cur.fetchone()
    return dict(row) if row else None


def create_user(
    conn,
    user_id: str,
    email: str,
    oidc_subject: Optional[str],
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO users (id, email, first_name, last_name, oidc_subject, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
            (user_id, email, first_name, last_name, oidc_subject, _now()),
        )
    conn.commit()


def get_user_profile(conn, user_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id AS user_id, email, first_name, last_name, job_title FROM users WHERE id = %s", (user_id,)
        )
        row = cur.fetchone()
    return dict(row) if row else None


def update_user_profile(conn, user_id: str, first_name: Optional[str], last_name: Optional[str], job_title: Optional[str]) -> None:
    """Write the caller's own three profile fields; blank strings are stored as NULL."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE users SET first_name = %s, last_name = %s, job_title = %s WHERE id = %s",
            ((first_name or "").strip() or None, (last_name or "").strip() or None, (job_title or "").strip() or None, user_id),
        )
    conn.commit()


def create_org(conn, org_id: str, name: str) -> None:
    with conn.cursor() as cur:
        cur.execute("INSERT INTO orgs (id, name, created_at) VALUES (%s, %s, %s)", (org_id, name, _now()))
    conn.commit()


def get_org(conn, org_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM orgs WHERE id = %s", (org_id,))
        row = cur.fetchone()
    return dict(row) if row else None


def list_all_orgs(conn) -> List[dict]:
    """Every org, platform-wide — used by `doctor`'s hosted-worker credential check
    (ADR 0191 §7), not by any tenant-scoped route."""
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM orgs ORDER BY created_at")
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def update_org_name(conn, org_id: str, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("UPDATE orgs SET name = %s WHERE id = %s", (name, org_id))
        updated = cur.rowcount > 0
    conn.commit()
    return updated


def add_org_member(conn, org_id: str, user_id: str, role: str = "member") -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO org_members (org_id, user_id, created_at, role) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
            (org_id, user_id, _now(), role),
        )
    conn.commit()


def is_org_member(conn, org_id: str, user_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM org_members WHERE org_id = %s AND user_id = %s", (org_id, user_id))
        row = cur.fetchone()
    return row is not None


def get_org_role(conn, org_id: str, user_id: str) -> Optional[str]:
    """The caller's role in `org_id` — `'admin'` / `'member'` / `None` if not a member
    (VD4). Analogous single-row lookup to `is_org_member`."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT role FROM org_members WHERE org_id = %s AND user_id = %s", (org_id, user_id)
        )
        row = cur.fetchone()
    return row["role"] if row else None


def set_org_role(conn, org_id: str, user_id: str, role: str) -> bool:
    """Set an existing member's role (phase-b/10 unit S1, VD6). Returns `False` if no
    row matched — the target is not a member of this org. Callers guard the last-admin
    case with `count_org_admins` before calling."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE org_members SET role = %s WHERE org_id = %s AND user_id = %s",
            (role, org_id, user_id),
        )
        matched = cur.rowcount > 0
    conn.commit()
    return matched


def count_org_admins(conn, org_id: str) -> int:
    """Number of `admin`-role members in `org_id` (phase-b/10 unit S1). Used to refuse
    demoting or removing the last admin (VD6)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM org_members WHERE org_id = %s AND role = 'admin'",
            (org_id,),
        )
        row = cur.fetchone()
    return row["n"]


def list_org_members(conn, org_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.id AS user_id, u.email, u.first_name, u.last_name, m.created_at AS joined_at, m.role
            FROM org_members m
            JOIN users u ON u.id = m.user_id
            WHERE m.org_id = %s
            ORDER BY m.created_at ASC
            """,
            (org_id,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def list_orgs_for_user(conn, user_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT o.* FROM orgs o
            JOIN org_members m ON m.org_id = o.id
            WHERE m.user_id = %s
            ORDER BY m.created_at ASC
            """,
            (user_id,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- Founder links (unit P8, ADR 0091, spec phase-b/36 tasks/02) ------------

def create_founder_link(conn, token: str, email: str, minted_by: str, minted_at: str, expires_at: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO founder_links (token, email, minted_by, minted_at, expires_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (token, email, minted_by, minted_at, expires_at),
        )
    conn.commit()


def get_founder_link(conn, token: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM founder_links WHERE token = %s", (token,))
        row = cur.fetchone()
    return dict(row) if row else None


def consume_founder_link(conn, token: str, user_id: str, consumed_at: str) -> bool:
    """Mirrors db_sqlite.py's atomic `WHERE consumed_at IS NULL` guard (VD3)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE founder_links SET consumed_at = %s, consumed_by_user_id = %s "
            "WHERE token = %s AND consumed_at IS NULL",
            (consumed_at, user_id, token),
        )
        matched = cur.rowcount > 0
    conn.commit()
    return matched


# --- Repo connections -------------------------------------------------------

def create_repo_connection(
    conn,
    connection_id: str,
    org_id: str,
    provider: str,
    remote_url: str,
    default_branch: Optional[str],
    cache_mode: str,
    cache_config: Optional[str],
    github_installation_id: Optional[int] = None,
    scan_root: str = "src",
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO repo_connections
                (id, org_id, provider, remote_url, default_branch, cache_mode, cache_config, github_installation_id, scan_root, created_at, last_verified_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL)
            """,
            (connection_id, org_id, provider, remote_url, default_branch, cache_mode, cache_config, github_installation_id, scan_root, _now()),
        )
    conn.commit()


def list_repo_connections(conn, org_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM repo_connections WHERE org_id = %s ORDER BY created_at DESC", (org_id,))
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def get_repo_connection(conn, org_id: str, connection_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM repo_connections WHERE id = %s AND org_id = %s", (connection_id, org_id)
        )
        row = cur.fetchone()
    return dict(row) if row else None


def delete_repo_connection(conn, org_id: str, connection_id: str, *, product_id: Optional[str] = None) -> bool:
    with conn.cursor() as cur:
        # doc_mirror_files' durable-copy custody promise (ADR 0075 Decision 4) is
        # conditional on this cascade — the mirror must not outlive the connection it
        # was mirrored for. Same transaction as the connection delete.
        cur.execute(
            "DELETE FROM doc_mirror_files WHERE repo_connection_id = %s AND tenant_id = %s",
            (connection_id, org_id),
        )
        # ADR 0232 §3: the repo docs (pages + link index) are deleted with the connection,
        # in the same transaction, beside the mirror rows.
        cur.execute(
            "DELETE FROM repo_docs_links WHERE repo_connection_id = %s AND tenant_id = %s",
            (connection_id, org_id),
        )
        cur.execute(
            "DELETE FROM repo_docs_pages WHERE repo_connection_id = %s AND tenant_id = %s",
            (connection_id, org_id),
        )
        # ADR 0261 §5 (spec phase-b/96 VD9): the saved page choices go with the connection.
        cur.execute(
            "DELETE FROM repo_docs_choices WHERE repo_connection_id = %s AND tenant_id = %s",
            (connection_id, org_id),
        )
    # unit R22 (ADR 0193 §3): the connection's per-connection clone-cache entry is
    # deleted with the connection, beside the doc_mirror_files rows (ADR 0075's
    # delete-on-disconnect precedent). Best-effort and guarded: a missing entry is not
    # an error, and no cache condition may ever fail the disconnect. Lazy import —
    # agent_core.cli._clone imports this package's router, so a top-level import here
    # would be circular.
    try:
        from agent_core.cli import _clone

        _clone.delete_cache_entry(org_id, connection_id)
    except Exception:
        pass
    # unit U3 (ADR 0139 VD3): a connection is never edited, only removed and re-added —
    # everything learned from it is cleared, scoped to this connection alone.
    if product_id is not None:
        repo = get_repo_connection(conn, org_id, connection_id)
        delete_block_realizations_for_connection(conn, org_id, product_id, connection_id)
        if repo is not None:
            remove_repo_from_parts_answer(conn, org_id, product_id, repo["remote_url"])
        dismiss_product_questions_for_repo(conn, org_id, product_id, connection_id)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM repo_connections WHERE id = %s AND org_id = %s", (connection_id, org_id))
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def update_repo_connection_onboarding_state(conn, org_id: str, connection_id: str, onboarding_state: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE repo_connections SET onboarding_state = %s WHERE id = %s AND org_id = %s",
            (onboarding_state, connection_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def update_repo_connection_scan_root(conn, org_id: str, connection_id: str, scan_root: str) -> bool:
    """G6 Layer 2 — "where does your code live?" from the connect form / checklist."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE repo_connections SET scan_root = %s WHERE id = %s AND org_id = %s",
            (scan_root, connection_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def set_repo_connection_repo_profile(
    conn, org_id: str, connection_id: str, content: Optional[str], version: Optional[str] = None
) -> bool:
    """The repo profile body on a connection (unit D9, ADR 0096 §1 — the connection's prior
    "product rules override" column renamed and retargeted). `version` is the content hash
    of `content`, populated from `tasks/04` onward; a `None` here leaves the stored version
    untouched."""
    with conn.cursor() as cur:
        if version is None:
            cur.execute(
                "UPDATE repo_connections SET repo_profile = %s WHERE id = %s AND org_id = %s",
                (content, connection_id, org_id),
            )
        else:
            cur.execute(
                "UPDATE repo_connections SET repo_profile = %s, repo_profile_version = %s "
                "WHERE id = %s AND org_id = %s",
                (content, version, connection_id, org_id),
            )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def get_repo_connection_repo_profile(conn, org_id: str, connection_id: str) -> Optional[dict]:
    """`{"repo_profile": <body|None>, "repo_profile_version": <hash|None>}` for a
    connection, or `None` if the connection does not exist (unit D9, ADR 0096 §1)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT repo_profile, repo_profile_version FROM repo_connections "
            "WHERE id = %s AND org_id = %s",
            (connection_id, org_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return {"repo_profile": row[0], "repo_profile_version": row[1]}


def find_repo_connections_by_remote_url(conn, remote_urls: List[str]) -> List[dict]:
    """Cross-org lookup used only by `GitHubWebhookHandler` (phase-d/06 task 02, Step 8) —
    see db_sqlite.py's twin for the reasoning."""
    if not remote_urls:
        return []
    with conn.cursor() as cur:
        placeholders = ",".join(["%s"] * len(remote_urls))
        cur.execute(f"SELECT * FROM repo_connections WHERE remote_url IN ({placeholders})", remote_urls)
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def record_repo_connection_push_seen(conn, org_id: str, connection_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE repo_connections SET last_push_seen_at = %s WHERE id = %s AND org_id = %s",
            (_now(), connection_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def record_repo_connection_reindexed(conn, org_id: str, connection_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE repo_connections SET last_reindexed_at = %s WHERE id = %s AND org_id = %s",
            (_now(), connection_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def set_repo_connection_default_branch_if_empty(conn, org_id: str, connection_id: str, branch: str) -> bool:
    """Mirrors db_sqlite.py::set_repo_connection_default_branch_if_empty."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE repo_connections SET default_branch = %s "
            "WHERE id = %s AND org_id = %s AND (default_branch IS NULL OR default_branch = '')",
            (branch, connection_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def set_repo_connection_github_installation_id(
    conn, org_id: str, connection_id: str, github_installation_id: Optional[int]
) -> bool:
    """unit X1 / ADR 0127 §2: the connection's own GitHub App install. Written only by the
    install callback; `None` returns the connection to the org-level fallback."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE repo_connections SET github_installation_id = %s WHERE id = %s AND org_id = %s",
            (github_installation_id, connection_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


# --- Feature Dossiers (Phase D spec 06 task 02, D5/ADR 0022) ----------------

DOSSIER_SECTIONS = ("01", "03", "12", "11", "10")


def create_dossier(
    conn,
    dossier_id: str,
    org_id: str,
    product_id: str,
    pr_url: Optional[str],
    *,
    work_kind: Optional[str] = None,
    request_text: Optional[str] = None,
    requested_by: Optional[str] = None,
    title: Optional[str] = None,
) -> None:
    """Product-scoped since unit D8 (ADR 0094 §2); the work request (unit D15, ADR 0104
    §1/§2) since spec phase-d/23 `tasks/02` — see `db_sqlite.create_dossier`."""
    sections = {section: "unstarted" for section in DOSSIER_SECTIONS}
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO dossiers
                (id, tenant_id, product_id, pr_url, status, primary_run_id, sections_json,
                 claims_json, opened_at, closed_at, work_kind, request_text, requested_by, title)
            VALUES (%s, %s, %s, %s, 'open', NULL, %s, '{}', %s, NULL, %s, %s, %s, %s)
            """,
            (dossier_id, org_id, product_id, pr_url, json.dumps(sections), _now(),
             work_kind, request_text, requested_by, title),
        )
    conn.commit()


def get_dossier(conn, org_id: str, dossier_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM dossiers WHERE id = %s AND tenant_id = %s", (dossier_id, org_id))
        row = cur.fetchone()
    return dict(row) if row else None


def get_dossier_by_run_id(conn, org_id: str, run_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM dossiers WHERE primary_run_id = %s AND tenant_id = %s", (run_id, org_id)
        )
        row = cur.fetchone()
    return dict(row) if row else None


def get_dossiers_by_run_ids(conn, org_id: str, run_ids: List[str]) -> dict:
    """See `db_sqlite.get_dossiers_by_run_ids`."""
    if not run_ids:
        return {}
    placeholders = ",".join(["%s"] * len(run_ids))
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT * FROM dossiers WHERE tenant_id = %s AND primary_run_id IN ({placeholders})",
            [org_id, *run_ids],
        )
        rows = cur.fetchall()
    return {row["primary_run_id"]: dict(row) for row in rows}


def get_dossiers_by_ids(conn, org_id: str, dossier_ids: List[str]) -> dict:
    """See `db_sqlite.get_dossiers_by_ids`."""
    if not dossier_ids:
        return {}
    placeholders = ",".join(["%s"] * len(dossier_ids))
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT * FROM dossiers WHERE tenant_id = %s AND id IN ({placeholders})",
            [org_id, *dossier_ids],
        )
        rows = cur.fetchall()
    return {row["id"]: dict(row) for row in rows}


def list_dossiers_for_product(
    conn, org_id: str, product_id: str, *, status: Optional[str] = None
) -> List[dict]:
    """See `db_sqlite.list_dossiers_for_product` (unit D8, `tasks/09`)."""
    sql = "SELECT * FROM dossiers WHERE tenant_id = %s AND product_id = %s"
    params: list = [org_id, product_id]
    if status is not None:
        sql += " AND status = %s"
        params.append(status)
    sql += " ORDER BY opened_at DESC"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def list_open_dossiers(conn, org_id: str) -> List[dict]:
    """See `db_sqlite.list_open_dossiers`."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM dossiers WHERE tenant_id = %s AND status = 'open' ORDER BY opened_at DESC",
            (org_id,),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def set_dossier_primary_run_id(conn, org_id: str, dossier_id: str, run_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET primary_run_id = %s WHERE id = %s AND tenant_id = %s",
            (run_id, dossier_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def update_dossier_sections(conn, org_id: str, dossier_id: str, sections: dict) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET sections_json = %s WHERE id = %s AND tenant_id = %s",
            (json.dumps(sections), dossier_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


# --- Baseline sections (unit D1, ADR 0047) ---------------------------------

def _withdraw_stale_section_ratifications(cur, org_id: str, baseline_section_id: str, new_version: int) -> None:
    """See `db_sqlite._withdraw_stale_section_ratifications` — same contract, ADR 0168. Runs on
    the upsert's cursor, so it commits with the version bump."""
    cur.execute(
        """
        SELECT id, patch_data FROM approvals
         WHERE tenant_id = %s AND type = 'section_ratification' AND status = 'pending'
           AND patch_data LIKE %s
        """,
        (org_id, f'%"baseline_section_id": "{baseline_section_id}"%'),
    )
    now = _now()
    for row in cur.fetchall():
        try:
            payload = json.loads(row["patch_data"] or "{}")
        except (TypeError, ValueError):
            continue
        target = payload.get("target_version")
        if payload.get("baseline_section_id") != baseline_section_id or not isinstance(target, int):
            continue
        if target >= new_version:
            continue
        cur.execute(
            "UPDATE approvals SET status = 'withdrawn', decision = 'stale', reason = %s, "
            "resolved_at = %s, resolved_by = NULL WHERE id = %s AND status = 'pending'",
            (
                f"Out of date: section went from v{target} to v{new_version} after it was redrafted",
                now,
                row["id"],
            ),
        )


def upsert_baseline_section(
    conn,
    org_id: str,
    *,
    id: str,
    product_id: str,
    arc42_section: str,
    text: str,
    produced_by: Optional[str] = None,
    input_digest: Optional[str] = None,
    status: Optional[str] = None,
) -> dict:
    """See `db_sqlite.upsert_baseline_section` — same contract, ADR 0047 §2 + ADR 0048 §2.
    Product-scoped since unit D8 (ADR 0092 §1)."""
    from agent_monitoring.baseline_sections import section_content_hash

    if status is not None and status != "observed":
        raise ValueError(
            f"upsert_baseline_section cannot set status={status!r}: 'ratified' is written "
            "only by the section_ratification approval-resolve path (unit D1 invariant)"
        )

    content_hash = section_content_hash(text)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM baseline_sections WHERE product_id = %s AND arc42_section = %s AND tenant_id = %s",
            (product_id, arc42_section, org_id),
        )
        existing = cur.fetchone()

        if (
            existing is not None
            and input_digest is not None
            and existing["input_digest"] == input_digest
        ):
            conn.commit()
            return dict(existing)

        if existing is None:
            now = _now()
            cur.execute(
                """
                INSERT INTO baseline_sections
                    (id, tenant_id, product_id, arc42_section, version, content_hash,
                     text, status, ratified_against_version, ratified_by, ratified_at,
                     produced_by, input_digest, created_at, updated_at)
                VALUES (%s, %s, %s, %s, 1, %s, %s, 'observed', NULL, NULL, NULL, %s, %s, %s, %s)
                """,
                (id, org_id, product_id, arc42_section, content_hash, text, produced_by, input_digest, now, now),
            )
        elif existing["content_hash"] != content_hash:
            cur.execute(
                """
                UPDATE baseline_sections
                   SET version = version + 1, content_hash = %s, text = %s, produced_by = %s,
                       input_digest = %s, updated_at = %s
                 WHERE id = %s
                """,
                (content_hash, text, produced_by, input_digest, _now(), existing["id"]),
            )
            _withdraw_stale_section_ratifications(cur, org_id, existing["id"], existing["version"] + 1)
        elif input_digest is not None and existing["input_digest"] != input_digest:
            cur.execute(
                "UPDATE baseline_sections SET input_digest = %s, updated_at = %s WHERE id = %s",
                (input_digest, _now(), existing["id"]),
            )
        else:
            conn.commit()
            return dict(existing)

        cur.execute(
            "SELECT * FROM baseline_sections WHERE product_id = %s AND arc42_section = %s AND tenant_id = %s",
            (product_id, arc42_section, org_id),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


def get_baseline_sections(conn, org_id: str, product_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM baseline_sections WHERE product_id = %s AND tenant_id = %s ORDER BY arc42_section",
            (product_id, org_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def get_baseline_section(
    conn, org_id: str, product_id: str, arc42_section: str
) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM baseline_sections WHERE product_id = %s AND arc42_section = %s AND tenant_id = %s",
            (product_id, arc42_section, org_id),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def get_baseline_section_by_id(conn, org_id: str, section_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM baseline_sections WHERE id = %s AND tenant_id = %s",
            (section_id, org_id),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def set_section_code_checked_at(
    conn, org_id: str, product_id: str, arc42_section: str, at: str
) -> bool:
    """Spec phase-b/95 VD6 — see `db_sqlite.set_section_code_checked_at`. One column only."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE baseline_sections SET code_checked_at = %s "
            "WHERE product_id = %s AND arc42_section = %s AND tenant_id = %s",
            (at, product_id, arc42_section, org_id),
        )
        found = cur.rowcount > 0
    conn.commit()
    return found


def ratify_baseline_section(
    conn,
    org_id: str,
    *,
    section_id: str,
    ratified_against_version: int,
    ratified_by: Optional[str],
) -> dict:
    """The **only** write path that moves a baseline section to `status='ratified'`
    (unit D1 invariant, ADR 0047 §5) — see `db_sqlite.ratify_baseline_section`."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE baseline_sections
               SET status = 'ratified', ratified_against_version = %s, ratified_by = %s,
                   ratified_at = %s, updated_at = %s
             WHERE id = %s AND tenant_id = %s
            """,
            (ratified_against_version, ratified_by, now, now, section_id, org_id),
        )
        cur.execute(
            "SELECT * FROM baseline_sections WHERE id = %s AND tenant_id = %s",
            (section_id, org_id),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


# --- Product profile (unit D6, ADR 0071) ---------------------------------


def _profile_answer_hash(value) -> str:
    import hashlib
    import json

    normalized = json.dumps(value, sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def create_product_profile(conn, org_id: str, *, id: str, name: str, ontology_version: int) -> dict:
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO product_profiles
                (id, tenant_id, org_id, name, ontology_version, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (id, org_id, org_id, name, ontology_version, now, now),
        )
        cur.execute(
            "SELECT * FROM product_profiles WHERE id = %s AND tenant_id = %s", (id, org_id)
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


def get_product_profile(conn, org_id: str, product_profile_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_profiles WHERE id = %s AND tenant_id = %s",
            (product_profile_id, org_id),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row) if row else None


def get_or_create_org_product_profile(
    conn, org_id: str, *, name: str, ontology_version: int
) -> dict:
    """The org's single product profile (unit D6, ADR 0077 — one profile per org;
    org ≡ tenant, ADR 0067). Returns the earliest-created profile row for the org,
    creating it on first call."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_profiles WHERE tenant_id = %s ORDER BY created_at, id LIMIT 1",
            (org_id,),
        )
        row = cur.fetchone()
    conn.commit()
    if row:
        return dict(row)
    return create_product_profile(
        conn, org_id, id=str(uuid.uuid4()), name=name, ontology_version=ontology_version
    )


def get_profile_answers(conn, org_id: str, product_profile_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_profile_answers WHERE product_profile_id = %s AND tenant_id = %s "
            "ORDER BY field_key",
            (product_profile_id, org_id),
        )
        rows = cur.fetchall()
    conn.commit()
    return [dict(r) for r in rows]


def upsert_profile_answer(
    conn,
    org_id: str,
    *,
    id: str,
    product_profile_id: str,
    field_key: str,
    value,
    produced_by: Optional[str] = None,
    status: Optional[str] = None,
) -> dict:
    """See `db_sqlite.upsert_profile_answer` — same contract, ADR 0071 §5 + ADR 0047 §2."""
    import json

    if status is not None and status != "observed":
        raise ValueError(
            f"upsert_profile_answer cannot set status={status!r}: 'ratified' is written "
            "only by the approvals-resolve path via ratify_profile_answers (unit D6 invariant)"
        )

    profile = get_product_profile(conn, org_id, product_profile_id)
    if profile is not None:
        from agent_core.ontology import load_ontology

        ontology = load_ontology(version=profile["ontology_version"])
        field = ontology.field(field_key)
        if field.type == "secret_ref" and isinstance(value, str):
            from agent_monitoring.secret_refs import reject_if_credential_shaped

            reject_if_credential_shaped(field_key, value)

    content_hash = _profile_answer_hash(value)
    value_json = json.dumps(value)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_profile_answers WHERE product_profile_id = %s AND field_key = %s "
            "AND tenant_id = %s",
            (product_profile_id, field_key, org_id),
        )
        existing = cur.fetchone()

        if existing is None:
            now = _now()
            cur.execute(
                """
                INSERT INTO product_profile_answers
                    (id, tenant_id, product_profile_id, field_key, value_json, version,
                     content_hash, status, ratified_against_version, ratified_by, ratified_at,
                     produced_by, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, 1, %s, 'observed', NULL, NULL, NULL, %s, %s, %s)
                """,
                (id, org_id, product_profile_id, field_key, value_json, content_hash, produced_by, now, now),
            )
        elif (
            produced_by == "auto"
            and existing["produced_by"] is not None
            and existing["produced_by"] != "auto"
        ):
            # ADR 0157 §1: an `auto` proposal never overwrites a confirmed answer. Ahead of
            # the content-hash branch below, which would otherwise reset `produced_by` to
            # 'auto' along with the value — a re-run silently replacing a person's answer
            # with a guess. The rejected proposal is dropped, by decision (ADR 0157 §2).
            conn.commit()
            return dict(existing)
        elif existing["content_hash"] != content_hash:
            cur.execute(
                """
                UPDATE product_profile_answers
                   SET version = version + 1, value_json = %s, content_hash = %s, produced_by = %s,
                       updated_at = %s
                 WHERE id = %s
                """,
                (value_json, content_hash, produced_by, _now(), existing["id"]),
            )
        elif produced_by is not None and existing["produced_by"] != produced_by:
            cur.execute(
                "UPDATE product_profile_answers SET produced_by = %s, updated_at = %s WHERE id = %s",
                (produced_by, _now(), existing["id"]),
            )
        else:
            conn.commit()
            return dict(existing)

        cur.execute(
            "SELECT * FROM product_profile_answers WHERE product_profile_id = %s AND field_key = %s "
            "AND tenant_id = %s",
            (product_profile_id, field_key, org_id),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


def _field_category(ontology, field_key: str) -> Optional[str]:
    for cat in ontology.categories:
        if any(f.key == field_key for f in cat.fields):
            return cat.key
    return None


def ratify_profile_answers(
    conn,
    org_id: str,
    *,
    product_profile_id: str,
    category: str,
    ratified_by: Optional[str],
    target_versions: dict,
) -> List[dict]:
    """The **only** write path that moves `product_profile_answers` rows to
    `status='ratified'` — see `db_sqlite.ratify_profile_answers`."""
    from agent_core.ontology import load_ontology

    profile = get_product_profile(conn, org_id, product_profile_id)
    ontology = load_ontology(version=profile["ontology_version"]) if profile else load_ontology()
    category_keys = {f.key for f in ontology.all_fields() if _field_category(ontology, f.key) == category}

    now = _now()
    ratified_ids = []
    with conn.cursor() as cur:
        for field_key, target_version in target_versions.items():
            if field_key not in category_keys:
                continue
            cur.execute(
                "SELECT * FROM product_profile_answers WHERE product_profile_id = %s AND field_key = %s "
                "AND tenant_id = %s",
                (product_profile_id, field_key, org_id),
            )
            row = cur.fetchone()
            if row is None or row["version"] != target_version:
                continue
            cur.execute(
                """
                UPDATE product_profile_answers
                   SET status = 'ratified', ratified_against_version = %s, ratified_by = %s,
                       ratified_at = %s, updated_at = %s
                 WHERE id = %s
                """,
                (target_version, ratified_by, now, now, row["id"]),
            )
            ratified_ids.append(row["id"])
        out = []
        for rid in ratified_ids:
            cur.execute("SELECT * FROM product_profile_answers WHERE id = %s", (rid,))
            out.append(dict(cur.fetchone()))
    conn.commit()
    return out


def create_profile_ratification_approval(
    conn,
    org_id: str,
    *,
    product_profile_id: str,
    category: str,
    target_versions: dict,
    persona: Optional[str] = None,
) -> str:
    """See `db_sqlite.create_profile_ratification_approval` for the contract."""
    approval_id = str(uuid.uuid4())
    payload_obj = {
        "product_profile_id": product_profile_id,
        "category": category,
        "target_versions": target_versions,
    }
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
            VALUES (%s, NULL, 'profile_ratification', 'pending', NULL, NULL, %s, %s, NULL, %s, %s, NULL)
            """,
            (approval_id, json.dumps(payload_obj), _now(), org_id, persona),
        )
    conn.commit()
    return approval_id


def find_open_profile_ratification(conn, org_id: str, product_profile_id: str, category: str) -> Optional[dict]:
    """See `db_sqlite.find_open_profile_ratification` for the contract."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM approvals
             WHERE tenant_id = %s AND type = 'profile_ratification' AND status = 'pending'
               AND patch_data LIKE %s AND patch_data LIKE %s
            """,
            (
                org_id,
                f'%"product_profile_id": "{product_profile_id}"%',
                f'%"category": "{category}"%',
            ),
        )
        rows = cur.fetchall()
    conn.commit()
    return dict(rows[0]) if rows else None


# --- Product questions (unit U3, ADR 0140 §2/§4, spec phase-b/41 tasks/03) ----
# Mirror of `db_sqlite` — same contract, ADR 0007.


def create_product_questions(conn, org_id: str, product_id: str, *, questions: List[dict]) -> List[dict]:
    """See `db_sqlite.create_product_questions` for the contract."""
    now = _now()
    rows = []
    with conn.cursor() as cur:
        for q in questions:
            row_id = q.get("id") or str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO product_questions
                    (id, tenant_id, product_id, moment, question, options_json, fact_key,
                     source_repo_ids_json, evidence, status, answer_option, answer_text,
                     answered_by, prompt_version, created_at, answered_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'open', NULL, NULL, NULL, %s, %s, NULL)
                """,
                (
                    row_id, org_id, product_id, q["moment"], q["question"],
                    json.dumps(q["options"]), q.get("fact_key"),
                    json.dumps(q.get("source_repo_ids") or []), q.get("evidence"),
                    q["prompt_version"], now,
                ),
            )
            rows.append(row_id)
    conn.commit()
    return [get_product_question(conn, org_id, product_id, row_id) for row_id in rows]


def get_product_question(conn, org_id: str, product_id: str, question_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_questions WHERE id = %s AND product_id = %s AND tenant_id = %s",
            (question_id, product_id, org_id),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def list_product_questions(conn, org_id: str, product_id: str, *, status: Optional[str] = None) -> List[dict]:
    with conn.cursor() as cur:
        if status:
            cur.execute(
                "SELECT * FROM product_questions WHERE product_id = %s AND tenant_id = %s AND status = %s "
                "ORDER BY created_at",
                (product_id, org_id, status),
            )
        else:
            cur.execute(
                "SELECT * FROM product_questions WHERE product_id = %s AND tenant_id = %s ORDER BY created_at",
                (product_id, org_id),
            )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def resolve_product_question(
    conn,
    org_id: str,
    product_id: str,
    question_id: str,
    *,
    status: str,
    answer_option: Optional[str] = None,
    answer_text: Optional[str] = None,
    answered_by: Optional[str] = None,
) -> Optional[dict]:
    """See `db_sqlite.resolve_product_question` for the contract."""
    if status not in ("answered", "dismissed"):
        raise ValueError(f"resolve_product_question: status must be 'answered' or 'dismissed', got {status!r}")
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE product_questions
               SET status = %s, answer_option = %s, answer_text = %s, answered_by = %s, answered_at = %s
             WHERE id = %s AND product_id = %s AND tenant_id = %s AND status = 'open'
            """,
            (status, answer_option, answer_text, answered_by, now, question_id, product_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    if not changed:
        return None
    return get_product_question(conn, org_id, product_id, question_id)


def dismiss_product_questions_for_repo(conn, org_id: str, product_id: str, repo_connection_id: str) -> dict:
    """See `db_sqlite.dismiss_product_questions_for_repo` for the contract (VD3)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, source_repo_ids_json FROM product_questions "
            "WHERE product_id = %s AND tenant_id = %s AND status = 'open'",
            (product_id, org_id),
        )
        rows = cur.fetchall()
    deleted = 0
    dismissed = 0
    for row in rows:
        try:
            source_ids = json.loads(row["source_repo_ids_json"]) or []
        except (TypeError, ValueError):
            source_ids = []
        if repo_connection_id not in source_ids:
            continue
        if set(source_ids) == {repo_connection_id}:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM product_questions WHERE id = %s", (row["id"],))
            deleted += 1
        else:
            resolve_product_question(
                conn, org_id, product_id, row["id"], status="dismissed", answered_by=None,
            )
            dismissed += 1
    conn.commit()
    return {"deleted": deleted, "dismissed": dismissed}


# --- Product notes (unit U5, ADR 0145 §2, spec phase-b/43 tasks/01) -----------------
# Mirror of `db_sqlite` — same contract, ADR 0007.

PRODUCT_NOTE_SECTION_LABELS = {
    "01": "Introduction & Goals",
    "03": "Context & Scope",
    "12": "Glossary",
}


def create_product_note(
    conn, org_id: str, product_id: str, *, arc42_section: str, text: str, answered_by: Optional[str],
) -> dict:
    """See `db_sqlite.create_product_note` for the contract."""
    row_id = str(uuid.uuid4())
    now = _now()
    label = PRODUCT_NOTE_SECTION_LABELS[arc42_section]
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO product_questions
                (id, tenant_id, product_id, moment, question, options_json, fact_key,
                 source_repo_ids_json, evidence, status, answer_option, answer_text,
                 answered_by, prompt_version, created_at, answered_at)
            VALUES (%s, %s, %s, 'note', %s, '[]', NULL, '[]', %s, 'answered', NULL, %s, %s, 'note-v1', %s, %s)
            """,
            (
                row_id, org_id, product_id, f"Note on section {arc42_section} — {label}",
                f"arc42_section:{arc42_section}", text, answered_by, now, now,
            ),
        )
    conn.commit()
    return get_product_question(conn, org_id, product_id, row_id)


def withdraw_product_notes(
    conn,
    org_id: str,
    product_id: str,
    *,
    note_id: Optional[str] = None,
    arc42_section: Optional[str] = None,
    withdrawn_by: Optional[str],
) -> List[dict]:
    """See `db_sqlite.withdraw_product_notes` for the contract."""
    if (note_id is None) == (arc42_section is None):
        raise ValueError("withdraw_product_notes: exactly one of note_id / arc42_section is required")
    with conn.cursor() as cur:
        if note_id is not None:
            cur.execute(
                "SELECT id FROM product_questions WHERE id = %s AND product_id = %s AND tenant_id = %s "
                "AND moment = 'note' AND status = 'answered'",
                (note_id, product_id, org_id),
            )
        else:
            cur.execute(
                "SELECT id FROM product_questions WHERE product_id = %s AND tenant_id = %s "
                "AND moment = 'note' AND status = 'answered' AND evidence = %s",
                (product_id, org_id, f"arc42_section:{arc42_section}"),
            )
        rows = cur.fetchall()
    now = _now()
    moved_ids = []
    for row in rows:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE product_questions SET status = 'dismissed', answered_by = %s, answered_at = %s "
                "WHERE id = %s",
                (withdrawn_by, now, row["id"]),
            )
        moved_ids.append(row["id"])
    conn.commit()
    return [get_product_question(conn, org_id, product_id, rid) for rid in moved_ids]


def rename_product_profile(conn, org_id: str, product_profile_id: str, name: str) -> Optional[dict]:
    """See `db_sqlite.rename_product_profile` for the contract."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE product_profiles SET name = %s, updated_at = %s WHERE id = %s AND tenant_id = %s",
            (name, now, product_profile_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    if not changed:
        return None
    return get_product_profile(conn, org_id, product_profile_id)


def set_product_last_understood_at(conn, org_id: str, product_id: str) -> Optional[dict]:
    """See `db_sqlite.set_product_last_understood_at` for the contract (VD7/VD12)."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE product_profiles SET last_understood_at = %s, updated_at = %s WHERE id = %s AND tenant_id = %s",
            (now, now, product_id, org_id),
        )
    conn.commit()
    return get_product_profile(conn, org_id, product_id)


# --- Documentation mirror (unit D7, ADR 0075) ---------------------------------
# Mirror of `db_sqlite` — same contract, ADR 0007.


def upsert_doc_mirror_file(
    conn,
    org_id: str,
    *,
    id: str,
    repo_connection_id: str,
    file_path: str,
    text: str,
    produced_by: Optional[str] = None,
) -> dict:
    """See `db_sqlite.upsert_doc_mirror_file` — same contract, ADR 0075 Decision 1/3."""
    from agent_monitoring.doc_mirror import mirror_content_hash

    content_hash = mirror_content_hash(text)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM doc_mirror_files WHERE repo_connection_id = %s AND file_path = %s AND tenant_id = %s",
            (repo_connection_id, file_path, org_id),
        )
        existing = cur.fetchone()

        if existing is None:
            now = _now()
            cur.execute(
                """
                INSERT INTO doc_mirror_files
                    (id, tenant_id, repo_connection_id, file_path, version, content_hash,
                     text, produced_by, created_at, updated_at)
                VALUES (%s, %s, %s, %s, 1, %s, %s, %s, %s, %s)
                """,
                (id, org_id, repo_connection_id, file_path, content_hash, text, produced_by, now, now),
            )
        elif existing["content_hash"] != content_hash:
            cur.execute(
                """
                UPDATE doc_mirror_files
                   SET version = version + 1, content_hash = %s, text = %s, produced_by = %s,
                       updated_at = %s
                 WHERE id = %s
                """,
                (content_hash, text, produced_by, _now(), existing["id"]),
            )
        else:
            conn.commit()
            return dict(existing)

        cur.execute(
            "SELECT * FROM doc_mirror_files WHERE repo_connection_id = %s AND file_path = %s AND tenant_id = %s",
            (repo_connection_id, file_path, org_id),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


def replace_doc_mirror_files(
    conn,
    org_id: str,
    *,
    repo_connection_id: str,
    files: List[dict],
    produced_by: Optional[str] = None,
) -> List[dict]:
    """See `db_sqlite.replace_doc_mirror_files` — same contract, ADR 0075 Decision 3."""
    incoming_paths = {f["path"] for f in files}
    for f in files:
        upsert_doc_mirror_file(
            conn,
            org_id,
            id=str(uuid.uuid4()),
            repo_connection_id=repo_connection_id,
            file_path=f["path"],
            text=f["text"],
            produced_by=produced_by,
        )

    with conn.cursor() as cur:
        cur.execute(
            "SELECT file_path FROM doc_mirror_files WHERE repo_connection_id = %s AND tenant_id = %s",
            (repo_connection_id, org_id),
        )
        existing_rows = cur.fetchall()
        orphaned = [r["file_path"] for r in existing_rows if r["file_path"] not in incoming_paths]
        if orphaned:
            cur.executemany(
                "DELETE FROM doc_mirror_files WHERE repo_connection_id = %s AND tenant_id = %s AND file_path = %s",
                [(repo_connection_id, org_id, path) for path in orphaned],
            )
    conn.commit()

    return get_doc_mirror_files(conn, org_id, repo_connection_id)


def get_doc_mirror_files(conn, org_id: str, repo_connection_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM doc_mirror_files WHERE repo_connection_id = %s AND tenant_id = %s ORDER BY file_path",
            (repo_connection_id, org_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def get_doc_mirror_file(conn, org_id: str, repo_connection_id: str, file_path: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM doc_mirror_files WHERE repo_connection_id = %s AND file_path = %s AND tenant_id = %s",
            (repo_connection_id, file_path, org_id),
        )
        row = cur.fetchone()
    return dict(row) if row else None


# --- Repo docs: per-repo document set about the code + its link index ---------
# (unit U41, ADR 0232 §1 / ADR 0233 §1, spec phase-b/84 VD3). Mirror of `db_sqlite` —
# same contract, ADR 0007.

_REPO_DOCS_PAGE_LIST_COLUMNS = (
    "id, tenant_id, repo_connection_id, page_key, kind, title, folder_path, summary, "
    "prior_summary, origin, content_hash, version, commit_sha, status, error, created_at, updated_at"
)


def _repo_docs_recompute_status(cur, org_id: str, repo_connection_id: str, page_keys) -> None:
    """A page is `stale` while any of its links is, else `current` (VD6)."""
    for key in set(page_keys):
        cur.execute(
            "SELECT 1 AS x FROM repo_docs_links WHERE repo_connection_id = %s AND tenant_id = %s "
            "AND page_key = %s AND status = 'stale' LIMIT 1",
            (repo_connection_id, org_id, key),
        )
        stale = cur.fetchone()
        cur.execute(
            "UPDATE repo_docs_pages SET status = %s, updated_at = %s "
            "WHERE repo_connection_id = %s AND tenant_id = %s AND page_key = %s",
            ("stale" if stale else "current", _now(), repo_connection_id, org_id, key),
        )


def replace_repo_docs_pages(
    conn,
    org_id: str,
    repo_connection_id: str,
    pages: List[dict],
    links: List[dict],
    *,
    only_page_keys: Optional[List[str]] = None,
) -> List[dict]:
    """See `db_sqlite.replace_repo_docs_pages` — same contract (one transaction, VD11)."""
    import hashlib

    scope = None if only_page_keys is None else set(only_page_keys)
    incoming = {p["page_key"]: p for p in pages if scope is None or p["page_key"] in scope}
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM repo_docs_pages WHERE repo_connection_id = %s AND tenant_id = %s",
                (repo_connection_id, org_id),
            )
            existing = {r["page_key"]: dict(r) for r in cur.fetchall()}
            now = _now()
            for key, page in incoming.items():
                digest = hashlib.sha256(page["body_md"].encode("utf-8")).hexdigest()
                old = existing.get(key)
                if old is None:
                    cur.execute(
                        "INSERT INTO repo_docs_pages (id, tenant_id, repo_connection_id, page_key, kind, title, "
                        "folder_path, summary, prior_summary, body_md, origin, content_hash, version, commit_sha, "
                        "status, error, created_at, updated_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NULL, %s, %s, %s, 1, %s, 'current', NULL, %s, %s)",
                        (str(uuid.uuid4()), org_id, repo_connection_id, key, page["kind"], page["title"],
                         page.get("folder_path"), page.get("summary"), page["body_md"], page["origin"],
                         digest, page.get("commit_sha"), now, now),
                    )
                elif old["content_hash"] != digest:
                    cur.execute(
                        "UPDATE repo_docs_pages SET kind = %s, title = %s, folder_path = %s, prior_summary = %s, "
                        "summary = %s, body_md = %s, origin = %s, content_hash = %s, version = version + 1, "
                        "commit_sha = %s, status = 'current', error = NULL, updated_at = %s "
                        "WHERE repo_connection_id = %s AND tenant_id = %s AND page_key = %s",
                        (page["kind"], page["title"], page.get("folder_path"), old["summary"],
                         page.get("summary"), page["body_md"], page["origin"], digest,
                         page.get("commit_sha"), now, repo_connection_id, org_id, key),
                    )
                cur.execute(
                    "DELETE FROM repo_docs_links WHERE repo_connection_id = %s AND tenant_id = %s AND page_key = %s",
                    (repo_connection_id, org_id, key),
                )
            for link in links:
                if link["page_key"] not in incoming:
                    continue
                cur.execute(
                    "INSERT INTO repo_docs_links (id, tenant_id, repo_connection_id, page_key, line_no, "
                    "target_kind, target_path, target_name, blob_sha, status, checked_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (str(uuid.uuid4()), org_id, repo_connection_id, link["page_key"], link["line_no"],
                     link["target_kind"], link["target_path"], link.get("target_name"), link.get("blob_sha"),
                     link["status"], now),
                )
            if scope is None:
                for key in set(existing) - set(incoming):
                    cur.execute(
                        "DELETE FROM repo_docs_links WHERE repo_connection_id = %s AND tenant_id = %s "
                        "AND page_key = %s",
                        (repo_connection_id, org_id, key),
                    )
                    cur.execute(
                        "DELETE FROM repo_docs_pages WHERE repo_connection_id = %s AND tenant_id = %s "
                        "AND page_key = %s",
                        (repo_connection_id, org_id, key),
                    )
            _repo_docs_recompute_status(cur, org_id, repo_connection_id, incoming)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return list_repo_docs_pages(conn, org_id, repo_connection_id)


def list_repo_docs_pages(conn, org_id: str, repo_connection_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_REPO_DOCS_PAGE_LIST_COLUMNS} FROM repo_docs_pages "
            "WHERE repo_connection_id = %s AND tenant_id = %s ORDER BY page_key",
            (repo_connection_id, org_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def get_repo_docs_page(conn, org_id: str, repo_connection_id: str, page_key: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM repo_docs_pages WHERE repo_connection_id = %s AND page_key = %s AND tenant_id = %s",
            (repo_connection_id, page_key, org_id),
        )
        row = cur.fetchone()
        if row is None:
            return None
        page = dict(row)
        cur.execute(
            "SELECT * FROM repo_docs_links WHERE repo_connection_id = %s AND page_key = %s AND tenant_id = %s "
            "ORDER BY line_no, id",
            (repo_connection_id, page_key, org_id),
        )
        page["links"] = [dict(r) for r in cur.fetchall()]
    return page


def list_repo_docs_links(conn, org_id: str, repo_connection_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM repo_docs_links WHERE repo_connection_id = %s AND tenant_id = %s "
            "ORDER BY page_key, line_no, id",
            (repo_connection_id, org_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def set_repo_docs_link_statuses(conn, org_id: str, repo_connection_id: str, updates: List[tuple]) -> None:
    if not updates:
        return
    now = _now()
    affected = set()
    with conn.cursor() as cur:
        for link_id, status in updates:
            cur.execute(
                "SELECT page_key FROM repo_docs_links WHERE id = %s AND repo_connection_id = %s AND tenant_id = %s",
                (link_id, repo_connection_id, org_id),
            )
            row = cur.fetchone()
            if row is None:
                continue
            affected.add(row["page_key"])
            cur.execute(
                "UPDATE repo_docs_links SET status = %s, checked_at = %s "
                "WHERE id = %s AND repo_connection_id = %s AND tenant_id = %s",
                (status, now, link_id, repo_connection_id, org_id),
            )
        _repo_docs_recompute_status(cur, org_id, repo_connection_id, affected)
    conn.commit()


def set_repo_docs_step_error(
    conn, org_id: str, repo_connection_id: str, page_key: str, error: Optional[str]
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE repo_docs_pages SET error = %s, status = %s, updated_at = %s "
            "WHERE repo_connection_id = %s AND tenant_id = %s AND page_key = %s",
            (error, "failed" if error else "current", _now(), repo_connection_id, org_id, page_key),
        )
    conn.commit()


# ADR 0261 §5 (spec phase-b/96 VD9). Mirror of `db_sqlite` — same contract, ADR 0007.
def get_repo_docs_choice(conn, org_id: str, dossier_id: str, repo_connection_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM repo_docs_choices WHERE tenant_id = %s AND dossier_id = %s AND repo_connection_id = %s",
            (org_id, dossier_id, repo_connection_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    choice = dict(row)
    choice["chosen"] = json.loads(choice.pop("chosen_json") or "[]")
    choice["skipped"] = json.loads(choice.pop("skipped_json") or "[]")
    return choice


def save_repo_docs_choice(
    conn, org_id: str, dossier_id: str, repo_connection_id: str,
    chosen: List[dict], skipped: List[str],
) -> dict:
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO repo_docs_choices "
            "(id, tenant_id, dossier_id, repo_connection_id, chosen_json, skipped_json, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (tenant_id, dossier_id, repo_connection_id) DO UPDATE SET "
            "chosen_json = EXCLUDED.chosen_json, skipped_json = EXCLUDED.skipped_json, updated_at = EXCLUDED.updated_at",
            (str(uuid.uuid4()), org_id, dossier_id, repo_connection_id,
             json.dumps(chosen), json.dumps(skipped), now, now),
        )
    conn.commit()
    return get_repo_docs_choice(conn, org_id, dossier_id, repo_connection_id)


# --- Product roster: blocks, seams, seam consumers, block realizations -------
# (unit D8, ADR 0093 §1/§2/§4, spec phase-d/17 tasks/03). Mirror of `db_sqlite` —
# same contract, ADR 0007.

_SEAM_EVIDENCE_VALUES = ("derived", "declared", "unknown")
UNKNOWN_CONSUMERS_MESSAGE = "unknown consumers — human check"


def list_product_blocks(conn, org_id: str, product_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_blocks WHERE tenant_id = %s AND product_id = %s ORDER BY block_key",
            (org_id, product_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def get_product_block(conn, org_id: str, product_id: str, block_key: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_blocks WHERE tenant_id = %s AND product_id = %s AND block_key = %s",
            (org_id, product_id, block_key),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def upsert_product_block(
    conn,
    org_id: str,
    product_id: str,
    *,
    block_key: str,
    name: str,
    purpose: str,
    kind: str,
    owner_persona: Optional[str] = None,
    describing_section: str = "05",
) -> dict:
    """See `db_sqlite.upsert_product_block` — plain CRUD, conflict resolution is the
    caller's (`tasks/04`)."""
    now = _now()
    existing = get_product_block(conn, org_id, product_id, block_key)
    with conn.cursor() as cur:
        if existing is None:
            cur.execute(
                """
                INSERT INTO product_blocks
                    (id, tenant_id, product_id, block_key, name, purpose, kind,
                     owner_persona, describing_section, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (str(uuid.uuid4()), org_id, product_id, block_key, name, purpose, kind,
                 owner_persona, describing_section, now, now),
            )
        else:
            cur.execute(
                """
                UPDATE product_blocks
                   SET name = %s, purpose = %s, kind = %s, owner_persona = %s,
                       describing_section = %s, updated_at = %s
                 WHERE id = %s
                """,
                (name, purpose, kind, owner_persona, describing_section, now, existing["id"]),
            )
    conn.commit()
    return get_product_block(conn, org_id, product_id, block_key)


def delete_product_block(conn, org_id: str, product_id: str, block_key: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM product_blocks WHERE tenant_id = %s AND product_id = %s AND block_key = %s",
            (org_id, product_id, block_key),
        )
        deleted = cur.rowcount > 0
    conn.commit()
    return deleted


def list_product_seams(conn, org_id: str, product_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_seams WHERE tenant_id = %s AND product_id = %s ORDER BY seam_key",
            (org_id, product_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def get_product_seam(conn, org_id: str, product_id: str, seam_key: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM product_seams WHERE tenant_id = %s AND product_id = %s AND seam_key = %s",
            (org_id, product_id, seam_key),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def upsert_product_seam(
    conn,
    org_id: str,
    product_id: str,
    *,
    seam_key: str,
    provider_block_key: str,
    contract_kind: str,
    identifier: str,
    owner_persona: Optional[str] = None,
    stability: Optional[str] = None,
    relationship: Optional[str] = None,
    describing_section: str = "05",
) -> dict:
    """See `db_sqlite.upsert_product_seam` — `provider_block_key` is required (ADR
    0093 §1)."""
    if not provider_block_key:
        raise ValueError("product_seams.provider_block_key is required — a seam has exactly one provider")
    now = _now()
    existing = get_product_seam(conn, org_id, product_id, seam_key)
    with conn.cursor() as cur:
        if existing is None:
            cur.execute(
                """
                INSERT INTO product_seams
                    (id, tenant_id, product_id, seam_key, provider_block_key, contract_kind,
                     identifier, owner_persona, stability, relationship, describing_section,
                     created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (str(uuid.uuid4()), org_id, product_id, seam_key, provider_block_key, contract_kind,
                 identifier, owner_persona, stability, relationship, describing_section, now, now),
            )
        else:
            cur.execute(
                """
                UPDATE product_seams
                   SET provider_block_key = %s, contract_kind = %s, identifier = %s,
                       owner_persona = %s, stability = %s, relationship = %s,
                       describing_section = %s, updated_at = %s
                 WHERE id = %s
                """,
                (provider_block_key, contract_kind, identifier, owner_persona, stability,
                 relationship, describing_section, now, existing["id"]),
            )
    conn.commit()
    return get_product_seam(conn, org_id, product_id, seam_key)


def delete_product_seam(conn, org_id: str, product_id: str, seam_key: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM product_seams WHERE tenant_id = %s AND product_id = %s AND seam_key = %s",
            (org_id, product_id, seam_key),
        )
        deleted = cur.rowcount > 0
    conn.commit()
    return deleted


def clear_product_roster(conn, org_id: str, product_id: str) -> dict:
    """See `db_sqlite.clear_product_roster` — one transaction, tenant-scoped, the four roster
    tables only (spec phase-b/91 VD10)."""
    counts = {}
    try:
        with conn.cursor() as cur:
            for table in ("seam_consumers", "product_seams", "block_realizations", "product_blocks"):
                cur.execute(f"DELETE FROM {table} WHERE tenant_id = %s AND product_id = %s", (org_id, product_id))
                counts[table] = cur.rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return counts


def list_seam_consumers(conn, org_id: str, product_id: str, seam_key: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM seam_consumers
             WHERE tenant_id = %s AND product_id = %s AND seam_key = %s
             ORDER BY consumer_block_key
            """,
            (org_id, product_id, seam_key),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def upsert_seam_consumer(
    conn,
    org_id: str,
    product_id: str,
    *,
    seam_key: str,
    consumer_block_key: str,
    evidence: str,
    replace_unknown: bool = False,
) -> dict:
    """See `db_sqlite.upsert_seam_consumer` — `evidence` must be `derived`, `declared`,
    or `unknown` (ADR 0093 §5); `replace_unknown` is spec phase-b/91 VD7."""
    if evidence not in _SEAM_EVIDENCE_VALUES:
        raise ValueError(f"seam_consumers.evidence must be one of {_SEAM_EVIDENCE_VALUES}, got {evidence!r}")
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM seam_consumers
             WHERE tenant_id = %s AND product_id = %s AND seam_key = %s AND consumer_block_key = %s
            """,
            (org_id, product_id, seam_key, consumer_block_key),
        )
        existing = cur.fetchone()
        if existing is None:
            cur.execute(
                """
                INSERT INTO seam_consumers
                    (id, tenant_id, product_id, seam_key, consumer_block_key, evidence,
                     created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (str(uuid.uuid4()), org_id, product_id, seam_key, consumer_block_key, evidence, now, now),
            )
        else:
            cur.execute(
                "UPDATE seam_consumers SET evidence = %s, updated_at = %s WHERE id = %s",
                (evidence, now, existing["id"]),
            )
        if replace_unknown and evidence == "declared":
            cur.execute(
                """
                DELETE FROM seam_consumers
                 WHERE tenant_id = %s AND product_id = %s AND seam_key = %s AND evidence = 'unknown'
                   AND consumer_block_key != %s
                """,
                (org_id, product_id, seam_key, consumer_block_key),
            )
        cur.execute(
            """
            SELECT * FROM seam_consumers
             WHERE tenant_id = %s AND product_id = %s AND seam_key = %s AND consumer_block_key = %s
            """,
            (org_id, product_id, seam_key, consumer_block_key),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


def delete_seam_consumer(conn, org_id: str, product_id: str, seam_key: str, consumer_block_key: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM seam_consumers
             WHERE tenant_id = %s AND product_id = %s AND seam_key = %s AND consumer_block_key = %s
            """,
            (org_id, product_id, seam_key, consumer_block_key),
        )
        deleted = cur.rowcount > 0
    conn.commit()
    return deleted


def list_seams_with_consumers(conn, org_id: str, product_id: str) -> List[dict]:
    """See `db_sqlite.list_seams_with_consumers` — the unknown-consumer rule (ADR
    0093 §5) implemented once, here."""
    out = []
    for seam in list_product_seams(conn, org_id, product_id):
        consumers = list_seam_consumers(conn, org_id, product_id, seam["seam_key"])
        is_unknown = any(c["evidence"] == "unknown" for c in consumers)
        out.append({
            **seam,
            "consumers": consumers,
            "consumers_state": "unknown" if is_unknown else "known",
            "consumers_message": UNKNOWN_CONSUMERS_MESSAGE if is_unknown else None,
        })
    return out


def list_block_realizations(
    conn,
    org_id: str,
    product_id: str,
    *,
    block_keys: Optional[List[str]] = None,
) -> List[dict]:
    with conn.cursor() as cur:
        if block_keys is not None:
            if not block_keys:
                return []
            placeholders = ",".join(["%s"] * len(block_keys))
            cur.execute(
                f"""
                SELECT * FROM block_realizations
                 WHERE tenant_id = %s AND product_id = %s AND block_key IN ({placeholders})
                 ORDER BY block_key, path
                """,
                (org_id, product_id, *block_keys),
            )
        else:
            cur.execute(
                "SELECT * FROM block_realizations WHERE tenant_id = %s AND product_id = %s ORDER BY block_key, path",
                (org_id, product_id),
            )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def upsert_block_realization(
    conn,
    org_id: str,
    product_id: str,
    *,
    repo_connection_id: str,
    block_key: str,
    path: str,
    source: str,
) -> dict:
    """See `db_sqlite.upsert_block_realization` — replaces migration 0024's dropped
    per-connection edge table, at product scope (ADR 0093 §4)."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM block_realizations
             WHERE tenant_id = %s AND product_id = %s AND repo_connection_id = %s
               AND block_key = %s AND path = %s
            """,
            (org_id, product_id, repo_connection_id, block_key, path),
        )
        existing = cur.fetchone()
        if existing is None:
            cur.execute(
                """
                INSERT INTO block_realizations
                    (id, tenant_id, product_id, repo_connection_id, block_key, path, source,
                     created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (str(uuid.uuid4()), org_id, product_id, repo_connection_id, block_key, path, source, now, now),
            )
        else:
            cur.execute(
                "UPDATE block_realizations SET source = %s, updated_at = %s WHERE id = %s",
                (source, now, existing["id"]),
            )
        cur.execute(
            """
            SELECT * FROM block_realizations
             WHERE tenant_id = %s AND product_id = %s AND repo_connection_id = %s
               AND block_key = %s AND path = %s
            """,
            (org_id, product_id, repo_connection_id, block_key, path),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


def delete_block_realization(
    conn,
    org_id: str,
    product_id: str,
    *,
    repo_connection_id: str,
    block_key: str,
    path: str,
) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM block_realizations
             WHERE tenant_id = %s AND product_id = %s AND repo_connection_id = %s
               AND block_key = %s AND path = %s
            """,
            (org_id, product_id, repo_connection_id, block_key, path),
        )
        deleted = cur.rowcount > 0
    conn.commit()
    return deleted


def delete_block_realizations_for_connection(conn, org_id: str, product_id: str, repo_connection_id: str) -> int:
    """Removing a repo cascades to every `block_realizations` row it contributed (unit
    U3, ADR 0139 VD3) — a block realized by other repos too keeps its rows for them."""
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM block_realizations "
            "WHERE tenant_id = %s AND product_id = %s AND repo_connection_id = %s",
            (org_id, product_id, repo_connection_id),
        )
        removed = cur.rowcount
    conn.commit()
    return removed


def remove_repo_from_parts_answer(conn, org_id: str, product_profile_id: str, repo_url: str) -> int:
    """See `db_sqlite.remove_repo_from_parts_answer` — same contract, ADR 0139 VD3. A
    v2-only profile (this session) carries no `parts` answer yet and this is a no-op."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, value_json FROM product_profile_answers "
            "WHERE product_profile_id = %s AND field_key = 'parts' AND tenant_id = %s",
            (product_profile_id, org_id),
        )
        row = cur.fetchone()
        if row is None:
            return 0
        items = json.loads(row["value_json"]) or []
        if not isinstance(items, list):
            return 0
        kept = [item for item in items if not (isinstance(item, dict) and item.get("repo_url") == repo_url)]
        removed = len(items) - len(kept)
        if removed:
            cur.execute(
                "UPDATE product_profile_answers SET value_json = %s, updated_at = %s WHERE id = %s",
                (json.dumps(kept), _now(), row["id"]),
            )
    conn.commit()
    return removed


def update_dossier_claims(conn, org_id: str, dossier_id: str, claims: dict) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET claims_json = %s WHERE id = %s AND tenant_id = %s",
            (json.dumps(claims), dossier_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def set_dossier_title(conn, org_id: str, dossier_id: str, title: str) -> bool:
    """Spec phase-b/55 (ADR 0183) — mirrors `db_sqlite.set_dossier_title` (ADR 0007)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET title = %s WHERE id = %s AND tenant_id = %s AND status = 'open'",
            (title, dossier_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def update_dossier_work_kind(conn, org_id: str, dossier_id: str, work_kind: str) -> bool:
    """unit D15 (ADR 0104 §5, spec phase-d/23 `tasks/03` step 7) — mirrors
    `db_sqlite.update_dossier_work_kind` (ADR 0007)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET work_kind = %s WHERE id = %s AND tenant_id = %s",
            (work_kind, dossier_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def update_dossier_pr_url(
    conn, run_id: Optional[str], dossier_id: str, pr_url: Optional[str], tenant_id: Optional[str] = None,
) -> bool:
    """ADR 0216 Correction 2026-09-27 (owner ruling 2026-09-27, option a) — mirrors
    `db_sqlite.update_dossier_pr_url` (ADR 0007)."""
    tenant_id = tenant_id or _run_tenant_id(conn, run_id)
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET pr_url = %s WHERE id = %s AND tenant_id = %s",
            (pr_url, dossier_id, tenant_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def get_dossier_feature_brief(conn, org_id: str, dossier_id: str) -> Optional[dict]:
    """unit U15 (ADR 0194 §1) — mirrors `db_sqlite.get_dossier_feature_brief` (ADR 0007)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT feature_brief_json FROM dossiers WHERE id = %s AND tenant_id = %s",
            (dossier_id, org_id),
        )
        row = cur.fetchone()
    if not row or not row["feature_brief_json"]:
        return None
    try:
        return json.loads(row["feature_brief_json"])
    except (TypeError, ValueError):
        return None


def set_dossier_feature_brief(conn, org_id: str, dossier_id: str, brief: dict) -> bool:
    """unit U15 (ADR 0194 §1) — mirrors `db_sqlite.set_dossier_feature_brief` (ADR 0007)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET feature_brief_json = %s WHERE id = %s AND tenant_id = %s",
            (json.dumps(brief), dossier_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def append_dossier_feature_brief(conn, org_id: str, dossier_id: str, entry: dict) -> Optional[dict]:
    """unit U15 (ADR 0195 §1) — mirrors `db_sqlite.append_dossier_feature_brief` (ADR 0007)."""
    for _attempt in range(2):
        with conn.cursor() as cur:
            cur.execute(
                "SELECT feature_brief_json FROM dossiers WHERE id = %s AND tenant_id = %s",
                (dossier_id, org_id),
            )
            row = cur.fetchone()
        raw = row["feature_brief_json"] if row else None
        if not raw:
            return None
        try:
            brief = json.loads(raw)
        except (TypeError, ValueError):
            return None
        brief["version"] = int(brief.get("version") or 1) + 1
        entry = dict(entry)
        entry.setdefault("appended_at", _now())
        brief.setdefault("appends", []).append(entry)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE dossiers SET feature_brief_json = %s "
                "WHERE id = %s AND tenant_id = %s AND feature_brief_json = %s",
                (json.dumps(brief), dossier_id, org_id, raw),
            )
            changed = cur.rowcount > 0
        conn.commit()
        if changed:
            return brief
    return None


def close_dossier(conn, org_id: str, dossier_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE dossiers SET status = 'closed', closed_at = %s WHERE id = %s AND tenant_id = %s",
            (_now(), dossier_id, org_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


# --- Persona auto-coverage delegations (unit S6, ADR 0053 §2) --------------

def set_persona_delegation(
    conn,
    dossier_id: str,
    persona: str,
    enabled_by: str,
    enabled_at: str,
    model_ref: Optional[str] = None,
) -> None:
    """Upsert the `(dossier_id, persona)` auto delegation. Re-enabling an
    already-auto persona overwrites `enabled_by` / `enabled_at` / `model_ref`."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO dossier_persona_delegations
                (dossier_id, persona, enabled_by, enabled_at, model_ref)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (dossier_id, persona) DO UPDATE SET
                enabled_by = EXCLUDED.enabled_by,
                enabled_at = EXCLUDED.enabled_at,
                model_ref = EXCLUDED.model_ref
            """,
            (dossier_id, persona, enabled_by, enabled_at, model_ref),
        )
    conn.commit()


def delete_persona_delegation(conn, dossier_id: str, persona: str) -> bool:
    """Delete the delegation row. Returns True if a row was removed, False if none existed."""
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM dossier_persona_delegations WHERE dossier_id = %s AND persona = %s",
            (dossier_id, persona),
        )
        removed = cur.rowcount > 0
    conn.commit()
    return removed


def list_persona_delegations(conn, dossier_id: str) -> List[dict]:
    """All auto delegations for a dossier:
    `[{persona, enabled_by, enabled_at, model_ref}, ...]`."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT persona, enabled_by, enabled_at, model_ref "
            "FROM dossier_persona_delegations WHERE dossier_id = %s ORDER BY persona",
            (dossier_id,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- Org-scoped persona slots (unit R7, ADR 0063) ------------------------

def set_org_persona(
    conn,
    org_id: str,
    persona: str,
    user_id: str,
    assigned_by: Optional[str] = None,
    assigned_at: Optional[str] = None,
) -> None:
    """Upsert the `(org_id, persona)` slot. Reassigning is an admin act, not a conflict."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO org_personas (org_id, persona, user_id, assigned_by, assigned_at)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (org_id, persona) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                assigned_by = EXCLUDED.assigned_by,
                assigned_at = EXCLUDED.assigned_at
            """,
            (org_id, persona, user_id, assigned_by, assigned_at or _now()),
        )
    conn.commit()


def get_org_persona(conn, org_id: str, persona: str) -> Optional[dict]:
    """The `(org_id, persona)` slot, or `None` if unassigned."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT persona, user_id, assigned_by, assigned_at "
            "FROM org_personas WHERE org_id = %s AND persona = %s",
            (org_id, persona),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def list_org_personas(conn, org_id: str) -> List[dict]:
    """Every org-level persona slot for `org_id`, ordered by persona."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT persona, user_id, assigned_by, assigned_at "
            "FROM org_personas WHERE org_id = %s ORDER BY persona",
            (org_id,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def reassign_pending_cloud_change_approvals(conn, org_id: str, user_id: str) -> None:
    """Re-point every still-pending `cloud_change` approval in `org_id` to `user_id`
    (ADR 0063 §2). The `status = 'pending'` clause is load-bearing."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE approvals SET assigned_to = %s "
            "WHERE tenant_id = %s AND type = 'cloud_change' AND status = 'pending'",
            (user_id, org_id),
        )
    conn.commit()


# --- Per-org runtime routing config (unit P7, ADR 0065) ------------------

def get_org_runtime_config(conn, org_id: str) -> Optional[dict]:
    """The hosted-DB runtime routing config for one org (`org_id ≡ tenant_id`, ADR 0065),
    or `None` if an admin has not filled it in yet. Every binding field is an ADR 0015
    *reference*, never a resolved secret."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT org_id, cloud_provider, key_vault_uri, "
            "secrets_manager_arn, secret_manager_project, github_installation_id, "
            "ado_organization, ado_project, updated_at, updated_by, expected_repo_count "
            "FROM org_runtime_config WHERE org_id = %s",
            (org_id,),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def set_org_expected_repo_count(
    conn, org_id: str, expected_repo_count: int, updated_by: Optional[str] = None
) -> None:
    """Set `expected_repo_count` alone (unit U3, ADR 0139 VD1) — its own write path,
    deliberately not routed through `upsert_org_runtime_config`'s full-replace shape:
    the cloud runtime-config form submits its whole body without this field, and a
    full replace would null it out on every unrelated save. Creates the row (with the
    table's other defaults) if this org has never configured runtime routing."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO org_runtime_config (org_id, updated_at, updated_by, expected_repo_count)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (org_id) DO UPDATE SET
                expected_repo_count = EXCLUDED.expected_repo_count,
                updated_at = EXCLUDED.updated_at,
                updated_by = EXCLUDED.updated_by
            """,
            (org_id, now, updated_by, expected_repo_count),
        )
    conn.commit()


def upsert_org_runtime_config(
    conn,
    org_id: str,
    *,
    cloud_provider: Optional[str] = None,
    key_vault_uri: Optional[str] = None,
    secrets_manager_arn: Optional[str] = None,
    secret_manager_project: Optional[str] = None,
    github_installation_id: Optional[int] = None,
    ado_organization: Optional[str] = None,
    ado_project: Optional[str] = None,
    updated_by: Optional[str] = None,
) -> None:
    """Upsert the `org_id` row. Full replace, not a partial patch — the onboarding UI
    submits the whole config each time, mirroring `set_org_persona`. Validation
    (`cloud_provider` matches the one non-null binding; no plaintext credential) is the
    API write path's job (ADR 0065 §4)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO org_runtime_config
                (org_id, cloud_provider, key_vault_uri,
                 secrets_manager_arn, secret_manager_project, github_installation_id,
                 ado_organization, ado_project, updated_at, updated_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id) DO UPDATE SET
                cloud_provider = EXCLUDED.cloud_provider,
                key_vault_uri = EXCLUDED.key_vault_uri,
                secrets_manager_arn = EXCLUDED.secrets_manager_arn,
                secret_manager_project = EXCLUDED.secret_manager_project,
                github_installation_id = EXCLUDED.github_installation_id,
                ado_organization = EXCLUDED.ado_organization,
                ado_project = EXCLUDED.ado_project,
                updated_at = EXCLUDED.updated_at,
                updated_by = EXCLUDED.updated_by
            """,
            (
                org_id,
                cloud_provider,
                key_vault_uri,
                secrets_manager_arn,
                secret_manager_project,
                github_installation_id,
                ado_organization,
                ado_project,
                _now(),
                updated_by,
            ),
        )
    conn.commit()


# --- Customer-granted federated cloud access (unit R12, ADR 0078 + ADR 0080) ------
# Durable validation evidence + `check_failed` (unit R13, ADR 0081, migration 0033).
# See db_sqlite.py's twin for the reasoning behind each contract below.

_CLOUD_GRANT_COLUMNS = (
    "org_id, cloud, audience, external_id, feature_scopes, aws_role_arn, "
    "gcp_workload_identity_provider, gcp_service_account_email, azure_tenant_id, "
    "azure_consent_status, azure_subscription_id, azure_resource_group, "
    "azure_log_analytics_workspace_id, status, last_validated_at, last_error, "
    "created_at, updated_at, updated_by, validation_checks, validation_warnings, "
    "write_capable_roles, validation_failure_class, validation_raw_error, "
    "validated_by, last_check_attempted_at, preflight_can_create_identity, "
    "delegation_jti, delegation_recipient, delegation_issued_by, delegation_issued_at, "
    "delegation_expires_at, delegation_opened_at, delegation_revoked_at, aws_regions"
)

_CLOUD_GRANT_JSON_COLUMNS = ("validation_checks", "validation_warnings", "write_capable_roles")


def _deserialize_cloud_grant(row: dict) -> dict:
    for col in _CLOUD_GRANT_JSON_COLUMNS:
        raw = row.get(col)
        if raw is None:
            row[col] = []
        elif isinstance(raw, str):
            row[col] = json.loads(raw) if raw else []
        # else: the driver already decoded a JSON/JSONB column into a list.
    return row


def get_org_cloud_grant(conn, org_id: str, cloud: str) -> Optional[dict]:
    """One org's grant for one cloud, or `None`. Every per-cloud column is a reference,
    never a credential (ADR 0078 — there is no customer credential to store). A grant
    validated before migration 0033 (or never validated) returns empty evidence lists,
    never `None` masquerading as one (tasks/01 Step 2)."""
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_CLOUD_GRANT_COLUMNS} FROM org_cloud_grants "
            "WHERE org_id = %s AND cloud = %s",
            (org_id, cloud),
        )
        row = cur.fetchone()
    return _deserialize_cloud_grant(dict(row)) if row else None


def list_org_cloud_grants(conn, org_id: str) -> List[dict]:
    """Every cloud this org has connected (ADR 0036 — all three are first-class)."""
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_CLOUD_GRANT_COLUMNS} FROM org_cloud_grants "
            "WHERE org_id = %s ORDER BY cloud",
            (org_id,),
        )
        rows = cur.fetchall()
    return [_deserialize_cloud_grant(dict(r)) for r in rows]


def count_other_active_cloud_grants_by_tenant(
    conn, org_id: str, cloud: str, tenant_id: str
) -> int:
    """See db_sqlite.py's twin (VD5, unit R17 tasks/03) — a count only, never the other
    org's id or name."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM org_cloud_grants "
            "WHERE cloud = %s AND azure_tenant_id = %s AND org_id != %s AND status = 'active'",
            (cloud, tenant_id, org_id),
        )
        row = cur.fetchone()
    return int(row["n"]) if row else 0


def upsert_org_cloud_grant(
    conn,
    org_id: str,
    cloud: str,
    *,
    audience: Optional[str] = None,
    external_id: Optional[str] = None,
    feature_scopes: str = "",
    aws_role_arn: Optional[str] = None,
    gcp_workload_identity_provider: Optional[str] = None,
    gcp_service_account_email: Optional[str] = None,
    azure_tenant_id: Optional[str] = None,
    azure_consent_status: Optional[str] = None,
    azure_subscription_id: Optional[str] = None,
    azure_resource_group: Optional[str] = None,
    azure_log_analytics_workspace_id: Optional[str] = None,
    preflight_can_create_identity: Optional[str] = None,
    aws_regions: Optional[str] = None,
    status: str = "pending",
    updated_by: Optional[str] = None,
) -> None:
    """Create or replace the `(org_id, cloud)` grant. `audience` / `external_id` /
    `created_at` are minted once and never replaced (VD6); validation state belongs to
    `set_org_cloud_grant_validation`. `preflight_can_create_identity` (unit R14, migration
    0034) is set at create time and mutable by a later PATCH."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO org_cloud_grants
                (org_id, cloud, audience, external_id, feature_scopes, aws_role_arn,
                 gcp_workload_identity_provider, gcp_service_account_email, azure_tenant_id,
                 azure_consent_status, azure_subscription_id, azure_resource_group,
                 azure_log_analytics_workspace_id, preflight_can_create_identity,
                 aws_regions, status,
                 last_validated_at, last_error, created_at, updated_at, updated_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL, %s, %s, %s)
            ON CONFLICT (org_id, cloud) DO UPDATE SET
                feature_scopes = EXCLUDED.feature_scopes,
                aws_role_arn = EXCLUDED.aws_role_arn,
                gcp_workload_identity_provider = EXCLUDED.gcp_workload_identity_provider,
                gcp_service_account_email = EXCLUDED.gcp_service_account_email,
                azure_tenant_id = EXCLUDED.azure_tenant_id,
                azure_consent_status = EXCLUDED.azure_consent_status,
            azure_subscription_id = EXCLUDED.azure_subscription_id,
            azure_resource_group = EXCLUDED.azure_resource_group,
            azure_log_analytics_workspace_id = EXCLUDED.azure_log_analytics_workspace_id,
                preflight_can_create_identity = EXCLUDED.preflight_can_create_identity,
                aws_regions = EXCLUDED.aws_regions,
                status = EXCLUDED.status,
                updated_at = EXCLUDED.updated_at,
                updated_by = EXCLUDED.updated_by
            """,
            (
                org_id,
                cloud,
                audience,
                external_id,
                feature_scopes,
                aws_role_arn,
                gcp_workload_identity_provider,
                gcp_service_account_email,
                azure_tenant_id,
                azure_consent_status,
                azure_subscription_id,
                azure_resource_group,
                azure_log_analytics_workspace_id,
                preflight_can_create_identity,
                aws_regions,
                status,
                _now(),
                _now(),
                updated_by,
            ),
        )
    conn.commit()


def set_org_cloud_grant_validation(
    conn,
    org_id: str,
    cloud: str,
    status: str,
    last_error: Optional[str] = None,
    *,
    checks: Optional[list] = None,
    warnings: Optional[list] = None,
    write_capable_roles: Optional[list] = None,
    failure_class: Optional[str] = None,
    raw_error: Optional[str] = None,
    actor: Optional[str] = None,
) -> bool:
    """Record what the connect-time validator found (VD5). `status == "active"` is set here
    and only here (VD4). `checks=None` (a `check_failed` write) leaves prior evidence and
    `last_validated_at` untouched — see db_sqlite.py's twin for the full reasoning (VD3)."""
    now = _now()
    with conn.cursor() as cur:
        if checks is None:
            cur.execute(
                "UPDATE org_cloud_grants SET status = %s, last_error = %s, "
                "validation_raw_error = %s, last_check_attempted_at = %s, updated_at = %s "
                "WHERE org_id = %s AND cloud = %s",
                (status, last_error, raw_error, now, now, org_id, cloud),
            )
        else:
            cur.execute(
                "UPDATE org_cloud_grants SET status = %s, last_error = %s, "
                "last_validated_at = %s, last_check_attempted_at = %s, validation_checks = %s, "
                "validation_warnings = %s, write_capable_roles = %s, "
                "validation_failure_class = %s, validation_raw_error = %s, validated_by = %s, "
                "updated_at = %s WHERE org_id = %s AND cloud = %s",
                (
                    status,
                    last_error,
                    now,
                    now,
                    json.dumps(checks),
                    json.dumps(warnings or []),
                    json.dumps(write_capable_roles or []),
                    failure_class,
                    raw_error,
                    actor,
                    now,
                    org_id,
                    cloud,
                ),
            )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def set_org_cloud_grant_status(
    conn, org_id: str, cloud: str, status: str, updated_by: Optional[str] = None
) -> bool:
    """Lifecycle status only — see db_sqlite.py's twin for the full rationale (unit R15
    `tasks/03`, T2)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE org_cloud_grants SET status = %s, updated_at = %s, updated_by = %s "
            "WHERE org_id = %s AND cloud = %s",
            (status, _now(), updated_by, org_id, cloud),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def delete_org_cloud_grant(conn, org_id: str, cloud: str) -> bool:
    """Forget our record of the grant. Revokes nothing in the customer's account — only
    they can do that, and the delete path must say so (VD7)."""
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM org_cloud_grants WHERE org_id = %s AND cloud = %s", (org_id, cloud)
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


# --- The delegated cloud step (unit R14, spec phase-b/32 tasks/02, ADR 0082 §3) ----------
#
# The one active delegation link per grant, on the grant row so the admin's wait state is
# row-derived like every other step (spec VD1). Own setters — see db_sqlite.py's twins for
# the reasoning; `audience` / `external_id` are in none of these statements (spec VD2).


def set_org_cloud_grant_delegation(
    conn,
    org_id: str,
    cloud: str,
    *,
    jti: str,
    recipient: Optional[str],
    issued_by: Optional[str],
    issued_at: str,
    expires_at: str,
) -> bool:
    """Issue — or re-issue — the delegation link for this grant. A fresh `jti` invalidates
    any previous link; `opened_at` / `revoked_at` are cleared for the new one."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE org_cloud_grants SET delegation_jti = %s, delegation_recipient = %s, "
            "delegation_issued_by = %s, delegation_issued_at = %s, delegation_expires_at = %s, "
            "delegation_opened_at = NULL, delegation_revoked_at = NULL, updated_at = %s "
            "WHERE org_id = %s AND cloud = %s",
            (jti, recipient, issued_by, issued_at, expires_at, now, org_id, cloud),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def mark_org_cloud_grant_delegation_opened(conn, org_id: str, cloud: str) -> None:
    """First time the recipient loaded the grant under the link; only set while NULL."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE org_cloud_grants SET delegation_opened_at = %s "
            "WHERE org_id = %s AND cloud = %s AND delegation_opened_at IS NULL",
            (_now(), org_id, cloud),
        )
    conn.commit()


def revoke_org_cloud_grant_delegation(conn, org_id: str, cloud: str) -> bool:
    """Revoke immediately — clears `delegation_jti` so the next request under the old token
    fails the row match, and stamps `delegation_revoked_at`. False when nothing was live."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE org_cloud_grants SET delegation_revoked_at = %s, delegation_jti = NULL, "
            "updated_at = %s WHERE org_id = %s AND cloud = %s AND delegation_jti IS NOT NULL",
            (now, now, org_id, cloud),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


def find_org_id_by_repo_full_name(conn, full_name: str) -> Optional[str]:
    """`owner/repo` → `org_id` of a `repo_connections` row whose `remote_url` refers to it
    (unit P7 task 02) — see db_sqlite.py's twin for the reasoning."""
    if not full_name or "/" not in full_name:
        return None
    with conn.cursor() as cur:
        cur.execute(
            "SELECT org_id FROM repo_connections "
            "WHERE remote_url LIKE %s OR remote_url LIKE %s "
            "ORDER BY created_at DESC LIMIT 1",
            (f"%{full_name}", f"%{full_name}.git"),
        )
        row = cur.fetchone()
    return row["org_id"] if row else None


def find_org_id_by_installation_id(conn, installation_id: int) -> Optional[str]:
    """GitHub App installation id → `org_id`, off `org_runtime_config` (unit P7 task 02)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT org_id FROM org_runtime_config WHERE github_installation_id = %s LIMIT 1",
            (installation_id,),
        )
        row = cur.fetchone()
    return row["org_id"] if row else None


# --- Recommendations (unit S4, ADR 0062) ----------------------------------

def create_recommendation(
    conn,
    approval_id: str,
    tenant_id: str,
    author_user_id: str,
    author_email: Optional[str],
    body: str,
) -> str:
    """Attach a recommendation — advice, never a signature — to a pending `approvals`
    row (ADR 0037 / ADR 0062). Its own table: the gate-resolution path scans `approvals`
    and must never be able to see this."""
    rec_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO recommendations
                (id, approval_id, tenant_id, author_user_id, author_email, body, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (rec_id, approval_id, tenant_id, author_user_id, author_email, body, _now()),
        )
    conn.commit()
    return rec_id


def list_recommendations(conn, approval_id: str) -> List[dict]:
    """All recommendations on one decision, oldest first."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, approval_id, tenant_id, author_user_id, author_email, body, created_at "
            "FROM recommendations WHERE approval_id = %s ORDER BY created_at",
            (approval_id,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- Dossier learnings (unit U12, ADR 0189) -------------------------------
# Append-only: there is deliberately no update or delete helper for this table.

_DOSSIER_LEARNING_COLUMNS = (
    "id, dossier_id, tenant_id, origin_kind, origin_type, origin_id, event, text, "
    "author_persona, author_user_id, created_at, visibility"
)


def create_dossier_learning(
    conn,
    org_id: str,
    dossier_id: str,
    *,
    origin_kind: str,
    origin_type: str,
    origin_id: str,
    event: str,
    text: str,
    author_persona: Optional[str],
    author_user_id: Optional[str],
    visibility: str = "org",
) -> str:
    """Append one learning to a request's ledger (ADR 0189 §1)."""
    learning_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO dossier_learnings ({_DOSSIER_LEARNING_COLUMNS}) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (learning_id, dossier_id, org_id, origin_kind, origin_type, origin_id, event, text,
             author_persona, author_user_id, _now(), visibility),
        )
    conn.commit()
    return learning_id


def list_dossier_learnings(conn, org_id: str, dossier_id: str) -> List[dict]:
    """A request's ledger, newest first."""
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_DOSSIER_LEARNING_COLUMNS} FROM dossier_learnings "
            "WHERE tenant_id = %s AND dossier_id = %s ORDER BY created_at DESC",
            (org_id, dossier_id),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- Dossier session notes (ADR 0227) -------------------------------------------------

_DOSSIER_NOTE_COLUMNS = (
    "id, tenant_id, dossier_id, author_user_id, author_email, auth_source, kind, text, created_at"
)


def create_dossier_note(
    conn,
    org_id: str,
    dossier_id: str,
    *,
    author_user_id: Optional[str],
    author_email: Optional[str],
    auth_source: str,
    kind: str,
    text: str,
) -> dict:
    """Append one session note to a request (ADR 0227). Append-only; display-only."""
    note_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO dossier_notes ({_DOSSIER_NOTE_COLUMNS}) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING " + _DOSSIER_NOTE_COLUMNS,
            (note_id, org_id, dossier_id, author_user_id, author_email, auth_source, kind, text, _now()),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


def list_dossier_notes(conn, org_id: str, dossier_id: str) -> List[dict]:
    """A request's session notes, oldest first."""
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_DOSSIER_NOTE_COLUMNS} FROM dossier_notes "
            "WHERE tenant_id = %s AND dossier_id = %s ORDER BY created_at ASC, id ASC",
            (org_id, dossier_id),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- Model pass telemetry (unit R15, spec phase-b/33 tasks/01, ADR 0083 Review Note 10) --

_MODEL_PASS_TELEMETRY_COLUMNS = (
    "id",
    "tenant_id",
    "pass_kind",
    "cloud",
    "failure_class",
    "disposition",
    "model",
    "pass_version",
    "pass_hash",
    "kb_version",
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "created_at",
)


def record_model_pass_telemetry(
    conn,
    *,
    tenant_id: Optional[str],
    pass_kind: str,
    disposition: str,
    cloud: Optional[str] = None,
    failure_class: Optional[str] = None,
    model: Optional[str] = None,
    pass_version: Optional[str] = None,
    pass_hash: Optional[str] = None,
    kb_version: Optional[str] = None,
    input_tokens: Optional[int] = None,
    output_tokens: Optional[int] = None,
    cost_usd: Optional[float] = None,
) -> str:
    """One append-only row per completed model pass that runs outside a `runs` record
    (migration `0036`). Mirrors `db_sqlite.record_model_pass_telemetry` (ADR 0007). The
    connector remediation pass (ADR 0083) holds no DB handle, so `agent_monitoring/api.py`
    writes this after the pass returns. `NULL` on a metric means "not captured", never
    `0`."""
    row_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO model_pass_telemetry ({", ".join(_MODEL_PASS_TELEMETRY_COLUMNS)})
            VALUES ({", ".join("%s" for _ in _MODEL_PASS_TELEMETRY_COLUMNS)})
            """,
            (
                row_id,
                tenant_id,
                pass_kind,
                cloud,
                failure_class,
                disposition,
                model,
                pass_version,
                pass_hash,
                kb_version,
                input_tokens,
                output_tokens,
                cost_usd,
                _now(),
            ),
        )
    conn.commit()
    return row_id


def list_model_pass_telemetry(conn, tenant_id: Optional[str] = None, limit: int = 100) -> List[dict]:
    """Telemetry rows, newest first. `tenant_id=None` returns every tenant's rows."""
    with conn.cursor() as cur:
        if tenant_id is None:
            cur.execute(
                "SELECT * FROM model_pass_telemetry ORDER BY created_at DESC LIMIT %s",
                (limit,),
            )
        else:
            cur.execute(
                "SELECT * FROM model_pass_telemetry WHERE tenant_id = %s ORDER BY created_at DESC LIMIT %s",
                (tenant_id, limit),
            )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- Connector remediation cache (unit R15, spec phase-b/33 tasks/02, VD8) -------------
#
# Mirrors `db_sqlite.py` (ADR 0007). Org-wide, keyed by `(failure_class, signature)` —
# never `tenant_id`. Everything written here has already passed
# `agent_core/connector_remediation.py`'s redaction boundary; this module only stores and
# retrieves.


def get_remediation_cache_entry(conn, failure_class: str, signature: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM connector_remediation_cache WHERE failure_class = %s AND signature = %s",
            (failure_class, signature),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def set_remediation_cache_entry(
    conn,
    *,
    failure_class: str,
    signature: str,
    explanation: str,
    command: Optional[str],
    retry: bool,
    redacted_query: Optional[str] = None,
    learned_from: Optional[str] = None,
) -> None:
    """Insert or replace one cache entry. `ON CONFLICT` on the `(failure_class, signature)`
    primary key: a re-learned entry overwrites the stale one rather than accumulating rows."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO connector_remediation_cache
                (failure_class, signature, explanation, command, retry, redacted_query,
                 learned_from, learned_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (failure_class, signature) DO UPDATE SET
                explanation = excluded.explanation,
                command = excluded.command,
                retry = excluded.retry,
                redacted_query = excluded.redacted_query,
                learned_from = excluded.learned_from,
                learned_at = excluded.learned_at
            """,
            (failure_class, signature, explanation, command, bool(retry), redacted_query, learned_from, _now()),
        )
    conn.commit()


def delete_remediation_cache_entry(conn, failure_class: str, signature: str) -> bool:
    """Remove one entry — the "found and removed" half of Step 4 / Criterion 9."""
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM connector_remediation_cache WHERE failure_class = %s AND signature = %s",
            (failure_class, signature),
        )
        deleted = cur.rowcount > 0
    conn.commit()
    return deleted


def list_remediation_cache_entries(conn, limit: int = 200) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM connector_remediation_cache ORDER BY learned_at DESC LIMIT %s",
            (limit,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- T3 escalation dedup and rate limit (unit R15, spec phase-b/33 tasks/03, VD10) -----
#
# See db_sqlite.py's twin for the full rationale — additive, no new table, no new approval
# type, cross-org by design.


def find_open_connector_escalation(conn, signature: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM approvals WHERE type = 'pr_review' AND status = 'pending' "
            "AND patch_data LIKE '%%\"source\": \"connector_remediation_escalation\"%%' "
            "AND patch_data LIKE %s ORDER BY created_at ASC LIMIT 1",
            (f'%"signature": "{signature}"%',),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def count_recent_connector_escalations(conn, since_iso: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS c FROM approvals WHERE type = 'pr_review' AND created_at >= %s "
            "AND patch_data LIKE '%%\"source\": \"connector_remediation_escalation\"%%'",
            (since_iso,),
        )
        row = cur.fetchone()
    return int(row["c"]) if row else 0


# --- Dossier touches & hand-offs (unit D8, ADR 0094 §2/§3) ------------------

_DOSSIER_TOUCH_TARGET_TYPES = ("block", "seam", "section")
_DOSSIER_TOUCH_KINDS = ("predicted", "actual")


def add_dossier_touches(
    conn,
    org_id: str,
    dossier_id: str,
    *,
    kind: str,
    touches: List[dict],
    source: Optional[str] = None,
) -> int:
    """Idempotent insert of `dossier_touches` rows — see `db_sqlite.add_dossier_touches`.
    `predicted` and `actual` are separate rows; neither overwrites the other (ADR 0094 §5)."""
    if kind not in _DOSSIER_TOUCH_KINDS:
        raise ValueError(f"dossier_touches.kind must be one of {_DOSSIER_TOUCH_KINDS}, got {kind!r}")
    inserted = 0
    now = _now()
    with conn.cursor() as cur:
        for touch in touches:
            target_type = touch["target_type"]
            target_key = touch["target_key"]
            if target_type not in _DOSSIER_TOUCH_TARGET_TYPES:
                raise ValueError(
                    f"dossier_touches.target_type must be one of {_DOSSIER_TOUCH_TARGET_TYPES}, got {target_type!r}"
                )
            cur.execute(
                """
                INSERT INTO dossier_touches
                    (id, tenant_id, dossier_id, target_type, target_key, kind, source, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (dossier_id, target_type, target_key, kind) DO NOTHING
                """,
                (str(uuid.uuid4()), org_id, dossier_id, target_type, target_key, kind, source, now),
            )
            inserted += cur.rowcount
    conn.commit()
    return inserted


def list_dossier_touches(
    conn, org_id: str, dossier_id: str, *, kind: Optional[str] = None
) -> List[dict]:
    sql = "SELECT * FROM dossier_touches WHERE tenant_id = %s AND dossier_id = %s"
    params: list = [org_id, dossier_id]
    if kind is not None:
        sql += " AND kind = %s"
        params.append(kind)
    sql += " ORDER BY target_type, target_key, kind"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return [dict(r) for r in rows]


# --- experience_entries (unit D18, ADR 0112 §2/§3) ------------------------
# Mirrors `db_sqlite` (ADR 0007: both backends carry the same contract). VD1: tenant_id
# is the only scope column. VD2: not a second digest. VD10: no signature column.

def next_experience_sequence(conn, org_id: str, dossier_id: str) -> int:
    """The next monotonic `sequence` for `(tenant_id, dossier_id)`. Starts at 0."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT MAX(sequence) FROM experience_entries WHERE tenant_id = %s AND dossier_id = %s",
            (org_id, dossier_id),
        )
        row = cur.fetchone()
    value = row[0] if row is not None else None
    return 0 if value is None else int(value) + 1


def write_experience_entry(
    conn,
    org_id: str,
    *,
    dossier_id: str,
    work_kind: str,
    event: str,
    payload: dict,
    sequence: int,
    decision: Optional[str] = None,
    reason: Optional[str] = None,
    conditions_json: Optional[str] = None,
    occurred_at: Optional[str] = None,
) -> str:
    """Insert one `experience_entries` row — see `db_sqlite.write_experience_entry`.
    `work_kind` is copied from `dossiers.work_kind` by the caller (VD4)."""
    entry_id = str(uuid.uuid4())
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO experience_entries
                (id, tenant_id, dossier_id, work_kind, event, decision, reason,
                 conditions_json, payload_json, sequence, occurred_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                entry_id, org_id, dossier_id, work_kind, event, decision, reason,
                conditions_json, json.dumps(payload), sequence, occurred_at or _now(),
            ),
        )
    conn.commit()
    return entry_id


def list_experience_entries(
    conn,
    org_id: str,
    *,
    work_kind: Optional[str] = None,
    since_sequence: Optional[int] = None,
    limit: Optional[int] = None,
) -> List[dict]:
    sql = "SELECT * FROM experience_entries WHERE tenant_id = %s"
    params: list = [org_id]
    if work_kind is not None:
        sql += " AND work_kind = %s"
        params.append(work_kind)
    if since_sequence is not None:
        sql += " AND sequence >= %s"
        params.append(since_sequence)
    sql += " ORDER BY occurred_at, sequence"
    if limit is not None:
        sql += " LIMIT %s"
        params.append(limit)
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return [dict(r) for r in rows]


# --- wiki_pages (unit D18, ADR 0112 §6/§7/§8) -----------------------------
# Mirrors `db_sqlite` (ADR 0007). VD3: one wiki per tenant. VD9: `wiki.guard_wiki_write`
# keeps a compiled pass off the five authored pages. VD10: no signature column, nothing
# is stale, no approval. Seeding lives in `agent_monitoring/wiki.ensure_wiki_seeded`.

def upsert_wiki_page(
    conn,
    org_id: str,
    *,
    scope: str,
    page_key: str,
    body_md: str,
    origin: str,
    version: Optional[int] = None,
    input_digest: Optional[str] = None,
    updated_by: Optional[str] = None,
) -> dict:
    """See `db_sqlite.upsert_wiki_page`. Raises `wiki.WikiPageOriginError` if
    `origin='compiled'` targets an authored page (VD9)."""
    from agent_monitoring import wiki

    wiki.guard_wiki_write(scope, page_key, origin)
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, version FROM wiki_pages WHERE tenant_id = %s AND scope = %s AND page_key = %s",
            (org_id, scope, page_key),
        )
        existing = cur.fetchone()
        if existing is None:
            new_version = 1 if version is None else version
            cur.execute(
                """
                INSERT INTO wiki_pages
                    (id, tenant_id, scope, page_key, origin, body_md, version,
                     input_digest, updated_at, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    wiki.new_wiki_page_id(), org_id, scope, page_key, origin, body_md,
                    new_version, input_digest, now, updated_by,
                ),
            )
        else:
            new_version = (int(existing["version"]) + 1) if version is None else version
            cur.execute(
                """
                UPDATE wiki_pages
                   SET origin = %s, body_md = %s, version = %s, input_digest = %s,
                       updated_at = %s, updated_by = %s
                 WHERE id = %s
                """,
                (origin, body_md, new_version, input_digest, now, updated_by, existing["id"]),
            )
    conn.commit()
    return get_wiki_page(conn, org_id, scope, page_key)


def get_wiki_page(conn, org_id: str, scope: str, page_key: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM wiki_pages WHERE tenant_id = %s AND scope = %s AND page_key = %s",
            (org_id, scope, page_key),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def list_wiki_pages(
    conn,
    org_id: str,
    *,
    scope: Optional[str] = None,
    origin: Optional[str] = None,
) -> List[dict]:
    sql = "SELECT * FROM wiki_pages WHERE tenant_id = %s"
    params: list = [org_id]
    if scope is not None:
        sql += " AND scope = %s"
        params.append(scope)
    if origin is not None:
        sql += " AND origin = %s"
        params.append(origin)
    sql += " ORDER BY scope, page_key"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def delete_wiki_page(conn, org_id: str, scope: str, page_key: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM wiki_pages WHERE tenant_id = %s AND scope = %s AND page_key = %s",
            (org_id, scope, page_key),
        )
        deleted = cur.rowcount
    conn.commit()
    return deleted > 0


# --- packets (unit D10, ADR 0099 §1/§2/§3) ---------------------------------

# The provenance triple (ADR 0099 §4, spec phase-d/19 `tasks/03`) — mirrors
# `db_sqlite.PACKET_PRODUCERS` (ADR 0007: both backends carry the same contract).
PACKET_PRODUCERS = ("agent", "customer_upload", "absent")


def _coerce_packet(row: dict) -> dict:
    d = dict(row)
    d["repo_connection_ids"] = json.loads(d["repo_connection_ids"])
    d["payload_json"] = json.loads(d["payload_json"])
    return d


def create_packet(
    conn,
    org_id: str,
    *,
    type: str,
    producer: str,
    subject_type: str,
    subject_id: str,
    payload_json: dict,
    produced_by: Optional[str] = None,
    repo_connection_ids: Optional[List[str]] = None,
    signed_by: Optional[str] = None,
    signed_at: Optional[str] = None,
    signed_against: Optional[int] = None,
    supersedes: Optional[str] = None,
    status: str = "draft",
) -> dict:
    """Create one packet (ADR 0099 §1's envelope) — see `db_sqlite.create_packet`."""
    if producer not in PACKET_PRODUCERS:
        raise ValueError(
            f"unknown packet producer {producer!r} (allowed: {list(PACKET_PRODUCERS)})"
        )
    repo_connection_ids = repo_connection_ids or []
    if type == "repo_handoff":
        repo_connection_id = repo_connection_ids[0] if repo_connection_ids else None
        existing = list_packets(
            conn, org_id, subject_type=subject_type, subject_id=subject_id, type="repo_handoff"
        )
        if any(
            repo_connection_id in p["repo_connection_ids"] and p["status"] != "withdrawn"
            for p in existing
        ):
            raise ValueError(
                f"dossier hand-off for dossier {subject_id!r} / connection {repo_connection_id!r} "
                "already exists — a hand-off is cut once and never overwritten (ADR 0094 §3)"
            )
    now = _now()
    if status == "signed" and signed_at is None:
        signed_at = now
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COALESCE(MAX(version), 0) FROM packets WHERE tenant_id = %s AND subject_id = %s AND type = %s",
            (org_id, subject_id, type),
        )
        version = (cur.fetchone()[0] or 0) + 1
        packet_id = str(uuid.uuid4())
        cur.execute(
            """
            INSERT INTO packets
                (id, tenant_id, type, version, producer, produced_by, signed_by, signed_at,
                 signed_against, subject_type, subject_id, repo_connection_ids, payload_json,
                 supersedes, status, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                packet_id, org_id, type, version, producer, produced_by, signed_by, signed_at,
                signed_against, subject_type, subject_id, json.dumps(repo_connection_ids),
                json.dumps(payload_json), supersedes, status, now,
            ),
        )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def get_packet(conn, org_id: str, packet_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM packets WHERE id = %s AND tenant_id = %s", (packet_id, org_id)
        )
        row = cur.fetchone()
    return _coerce_packet(row) if row else None


def list_packets(
    conn,
    org_id: str,
    *,
    subject_type: Optional[str] = None,
    subject_id: Optional[str] = None,
    type: Optional[str] = None,
    repo_connection_id: Optional[str] = None,
) -> List[dict]:
    sql = "SELECT * FROM packets WHERE tenant_id = %s"
    params: list = [org_id]
    if subject_type is not None:
        sql += " AND subject_type = %s"
        params.append(subject_type)
    if subject_id is not None:
        sql += " AND subject_id = %s"
        params.append(subject_id)
    if type is not None:
        sql += " AND type = %s"
        params.append(type)
    sql += " ORDER BY subject_id, type, version"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = [_coerce_packet(r) for r in cur.fetchall()]
    if repo_connection_id is not None:
        rows = [r for r in rows if repo_connection_id in r["repo_connection_ids"]]
    return rows


def sign_packet(conn, org_id: str, packet_id: str, *, signed_by: str, signed_against: Optional[int] = None) -> dict:
    """The **only** path that moves a packet to `signed` (ADR 0035, ADR 0099 §5) — see
    `db_sqlite.sign_packet`."""
    packet = get_packet(conn, org_id, packet_id)
    if packet is None:
        raise LookupError(f"No packet {packet_id!r} for org {org_id!r}")
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE packets SET status = 'signed', signed_by = %s, signed_at = %s, signed_against = %s WHERE id = %s AND tenant_id = %s",
            (signed_by, _now(), signed_against if signed_against is not None else packet["version"], packet_id, org_id),
        )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def supersede_packet(conn, org_id: str, packet_id: str, *, payload_json: dict, producer: str = "agent", produced_by: Optional[str] = None) -> dict:
    """No cascade (ADR 0099 §3 Review Note 12) — see `db_sqlite.supersede_packet`."""
    old = get_packet(conn, org_id, packet_id)
    if old is None:
        raise LookupError(f"No packet {packet_id!r} for org {org_id!r}")
    new_packet = create_packet(
        conn, org_id,
        type=old["type"], producer=producer, produced_by=produced_by,
        subject_type=old["subject_type"], subject_id=old["subject_id"],
        payload_json=payload_json, repo_connection_ids=old["repo_connection_ids"],
        supersedes=packet_id, status="draft",
    )
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE packets SET status = 'superseded' WHERE id = %s AND tenant_id = %s", (packet_id, org_id)
        )
    conn.commit()
    return new_packet


def withdraw_packet(conn, org_id: str, packet_id: str, reason: Optional[str] = None) -> dict:
    """See `db_sqlite.withdraw_packet` — `reason` lands on `payload_json.withdrawn_reason`."""
    if reason:
        packet = get_packet(conn, org_id, packet_id)
        if packet:
            payload = dict(packet["payload_json"] or {})
            payload["withdrawn_reason"] = reason
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE packets SET payload_json = %s WHERE id = %s AND tenant_id = %s",
                    (json.dumps(payload), packet_id, org_id),
                )
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE packets SET status = 'withdrawn' WHERE id = %s AND tenant_id = %s", (packet_id, org_id)
        )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def mark_packet_superseded(conn, org_id: str, packet_id: str) -> dict:
    """Unit D12 tasks/02 — see `db_sqlite.mark_packet_superseded` for the contract."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE packets SET status = 'superseded' WHERE id = %s AND tenant_id = %s", (packet_id, org_id)
        )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


# --- Feature scores (unit D12 tasks/03, ADR 0102 §4/§5) ---------------------
# See `db_sqlite.create_feature_score` for the contract (ADR 0007: both backends mirror).

FEATURE_SCORE_SOURCES = ("derived", "human")


def _coerce_feature_score(row: dict) -> dict:
    d = dict(row)
    d["risk_snapshot_json"] = json.loads(d["risk_snapshot_json"]) if d["risk_snapshot_json"] else None
    return d


def create_feature_score(
    conn,
    org_id: str,
    dossier_id: str,
    *,
    impact: int,
    confidence: int,
    effort: int,
    impact_source: str,
    confidence_source: str,
    effort_source: str,
    created_by: str,
    reach: Optional[int] = None,
    reach_source: Optional[str] = None,
    risk_snapshot: Optional[dict] = None,
) -> dict:
    rice = (reach * impact * confidence / effort) if (reach is not None and effort) else None
    score_id = str(uuid.uuid4())
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COALESCE(MAX(version), 0) FROM feature_scores WHERE tenant_id = %s AND dossier_id = %s",
            (org_id, dossier_id),
        )
        version = (cur.fetchone()[0] or 0) + 1
        cur.execute(
            """
            INSERT INTO feature_scores
                (id, tenant_id, dossier_id, version, reach, impact, confidence, effort, rice,
                 reach_source, impact_source, confidence_source, effort_source,
                 risk_snapshot_json, created_by, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                score_id, org_id, dossier_id, version, reach, impact, confidence, effort, rice,
                reach_source, impact_source, confidence_source, effort_source,
                json.dumps(risk_snapshot) if risk_snapshot is not None else None, created_by, now,
            ),
        )
    conn.commit()
    return get_feature_score(conn, org_id, dossier_id, version)


def get_feature_score(conn, org_id: str, dossier_id: str, version: int) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM feature_scores WHERE tenant_id = %s AND dossier_id = %s AND version = %s",
            (org_id, dossier_id, version),
        )
        row = cur.fetchone()
    return _coerce_feature_score(row) if row else None


def get_latest_feature_score(conn, org_id: str, dossier_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM feature_scores WHERE tenant_id = %s AND dossier_id = %s ORDER BY version DESC LIMIT 1",
            (org_id, dossier_id),
        )
        row = cur.fetchone()
    return _coerce_feature_score(row) if row else None


def list_feature_scores(conn, org_id: str, dossier_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM feature_scores WHERE tenant_id = %s AND dossier_id = %s ORDER BY version",
            (org_id, dossier_id),
        )
        rows = cur.fetchall()
    return [_coerce_feature_score(r) for r in rows]


# --- Org agent settings (Phase D spec 02, D2/D3) ----------------------------

def get_org_agent_setting(conn, org_id: str, agent_name: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM org_agent_settings WHERE org_id = %s AND agent_name = %s", (org_id, agent_name)
        )
        row = cur.fetchone()
    return dict(row) if row else None


def list_org_agent_settings(conn, org_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM org_agent_settings WHERE org_id = %s", (org_id,))
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def set_org_agent_setting(conn, org_id: str, agent_name: str, enabled: bool, updated_by: str) -> dict:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO org_agent_settings (org_id, agent_name, enabled, updated_by, updated_at)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (org_id, agent_name) DO UPDATE SET
                enabled = EXCLUDED.enabled,
                updated_by = EXCLUDED.updated_by,
                updated_at = EXCLUDED.updated_at
            """,
            (org_id, agent_name, enabled, updated_by, _now()),
        )
    conn.commit()
    return get_org_agent_setting(conn, org_id, agent_name)


# --- API tokens (bearer PAT, ADR 0020) ---------------------------------------

def create_api_token(
    conn,
    token_id: str,
    user_id: str,
    org_id: str,
    name: str,
    token_hash: str,
    prefix: str,
    expires_at: Optional[str],
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO api_tokens
                (id, user_id, org_id, name, token_hash, prefix, created_at, last_used_at, expires_at, revoked_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s, NULL)
            """,
            (token_id, user_id, org_id, name, token_hash, prefix, _now(), expires_at),
        )
    conn.commit()


def list_api_tokens(conn, user_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM api_tokens WHERE user_id = %s ORDER BY created_at DESC", (user_id,))
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def get_api_token_by_hash(conn, token_hash: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM api_tokens WHERE token_hash = %s AND revoked_at IS NULL", (token_hash,))
        row = cur.fetchone()
    return dict(row) if row else None


def touch_api_token(conn, token_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE api_tokens SET last_used_at = %s WHERE id = %s", (_now(), token_id))
    conn.commit()


def revoke_api_token(conn, user_id: str, token_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE api_tokens SET revoked_at = %s WHERE id = %s AND user_id = %s AND revoked_at IS NULL",
            (_now(), token_id, user_id),
        )
        changed = cur.rowcount > 0
    conn.commit()
    return changed


# --- Internal service credentials (ADR 0191, unit R21) ----------------------

def create_internal_service_credential(
    conn,
    cred_id: str,
    org_id: str,
    name: str,
    token_hash: str,
    token_encrypted: str,
    prefix: str,
    expires_at: str,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO internal_service_credentials
                (id, org_id, name, token_hash, token_encrypted, prefix, created_at, expires_at, rotated_at, revoked_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL)
            """,
            (cred_id, org_id, name, token_hash, token_encrypted, prefix, _now(), expires_at),
        )
    conn.commit()


def get_internal_service_credential_by_org(conn, org_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM internal_service_credentials WHERE org_id = %s AND revoked_at IS NULL",
            (org_id,),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def get_internal_service_credential_by_hash(conn, token_hash: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM internal_service_credentials
            WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > %s
            """,
            (token_hash, _now()),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def revoke_internal_service_credential(conn, cred_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE internal_service_credentials SET revoked_at = %s WHERE id = %s AND revoked_at IS NULL",
            (_now(), cred_id),
        )
    conn.commit()


# --- Notification preferences + delivery ledger (Phase D spec 08, task 01) -

def get_notification_preference(
    conn, user_id: str, org_id: str, event_type: str, channel: str
) -> Optional[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT frequency FROM notification_preferences
            WHERE user_id = %s AND org_id = %s AND event_type = %s AND channel = %s
            """,
            (user_id, org_id, event_type, channel),
        )
        row = cur.fetchone()
    return row["frequency"] if row else None


def upsert_notification_preference(
    conn, user_id: str, org_id: str, event_type: str, channel: str, frequency: str
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO notification_preferences (user_id, org_id, event_type, channel, frequency, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id, org_id, event_type, channel) DO UPDATE SET
                frequency = EXCLUDED.frequency
            """,
            (user_id, org_id, event_type, channel, frequency, _now()),
        )
    conn.commit()


def list_notification_preferences(conn, user_id: str, org_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM notification_preferences WHERE user_id = %s AND org_id = %s",
            (user_id, org_id),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def find_recent_delivery(conn, run_id: str, user_id: str, channel: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM notification_deliveries
            WHERE run_id = %s AND user_id = %s AND channel = %s
            ORDER BY sent_at DESC LIMIT 1
            """,
            (run_id, user_id, channel),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def record_notification_delivery(
    conn,
    delivery_id: str,
    run_id: str,
    user_id: str,
    channel: str,
    status: str,
    approval_id: Optional[str] = None,
    external_ref: Optional[str] = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO notification_deliveries
                (id, approval_id, run_id, user_id, channel, external_ref, status, sent_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (delivery_id, approval_id, run_id, user_id, channel, external_ref, status, _now()),
        )
    conn.commit()


def list_queued_notification_deliveries(conn) -> List[dict]:
    """Digest-frequency deliveries (ADR 0023): rows a digest-preference recipient is
    still owed. A "queued" row *is* the cursor — the digest pass sends one bundled email
    per user for everything queued, then flips each row to "sent" via
    `mark_notification_delivery_status`, so there is no separate last-digest-sent column."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.*, u.email AS user_email, a.type AS approval_type,
                   a.pr_url AS pr_url, a.tenant_id AS org_id
            FROM notification_deliveries d
            JOIN users u ON u.id = d.user_id
            LEFT JOIN approvals a ON a.id = d.approval_id
            WHERE d.status = 'queued'
            ORDER BY d.user_id, d.sent_at ASC
            """
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def mark_notification_delivery_status(conn, delivery_id: str, status: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE notification_deliveries SET status = %s WHERE id = %s", (status, delivery_id)
        )
    conn.commit()


# --- Sessions & digests (Phase D spec 09, task 01) -------------------------

def open_session(
    conn, session_id: str, org_id: str, repo: str, title: str,
    opened_by: Optional[str], opened_at: str, dossier_id: Optional[str] = None,
) -> dict:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO sessions (id, org_id, repo, title, opened_by, opened_at, dossier_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (session_id, org_id, repo, title, opened_by, opened_at, dossier_id),
        )
    conn.commit()
    return get_session(conn, org_id, session_id)


def get_session_by_dossier_id(conn, org_id: str, dossier_id: str) -> Optional[dict]:
    """The session bound 1:1 to a Feature Dossier (D7/ADR 0049). Returns None for a
    dossier opened before task 03 shipped (no session row)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM sessions WHERE org_id = %s AND dossier_id = %s", (org_id, dossier_id)
        )
        row = cur.fetchone()
    return dict(row) if row else None


def set_session_input_digest(conn, session_id: str, input_digest: str) -> None:
    """The Stage-2 gate (D9): stored after a `write-session-digest` job re-drafts, so an
    unchanged re-run recomputes the same digest and no-ops without an LLM call."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE sessions SET input_digest = %s WHERE id = %s", (input_digest, session_id)
        )
    conn.commit()


def close_session(conn, session_id: str, org_id: str, closed_at: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE sessions SET closed_at = %s WHERE id = %s AND org_id = %s",
            (closed_at, session_id, org_id),
        )
    conn.commit()
    return get_session(conn, org_id, session_id)


def add_run_to_session(conn, session_id: str, run_id: str) -> bool:
    """A run belongs to at most one session. Returns False (no-ops) if the run is
    already linked to a *different* session; re-linking to the same session is a
    harmless no-op that returns True."""
    with conn.cursor() as cur:
        cur.execute("SELECT session_id FROM session_runs WHERE run_id = %s", (run_id,))
        row = cur.fetchone()
        if row is not None:
            return row["session_id"] == session_id
        cur.execute(
            "INSERT INTO session_runs (session_id, run_id) VALUES (%s, %s)", (session_id, run_id)
        )
    conn.commit()
    return True


def get_session(conn, org_id: str, session_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM sessions WHERE id = %s AND org_id = %s", (session_id, org_id))
        row = cur.fetchone()
    return dict(row) if row else None


def list_sessions(
    conn, org_id: str, repo: Optional[str] = None, actor: Optional[str] = None,
) -> List[dict]:
    query = "SELECT * FROM sessions WHERE org_id = %s"
    params: List[str] = [org_id]
    if repo:
        query += " AND repo = %s"
        params.append(repo)
    if actor:
        query += " AND opened_by = %s"
        params.append(actor)
    query += " ORDER BY opened_at DESC"
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def list_session_runs(conn, session_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT r.* FROM runs r
            JOIN session_runs sr ON sr.run_id = r.run_id
            WHERE sr.session_id = %s
            ORDER BY r.started_at ASC
            """,
            (session_id,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def save_session_digest(
    conn, session_id: str, digest_markdown: str, digest_path: Optional[str],
    expires_at: Optional[str],
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE sessions
            SET digest_markdown = %s, digest_path = %s, expires_at = %s
            WHERE id = %s
            """,
            (digest_markdown, digest_path, expires_at, session_id),
        )
    conn.commit()


def review_session_digest(
    conn, session_id: str, org_id: str, digest_markdown: str, reviewed_by: str, reviewed_at: str,
) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE sessions
            SET digest_markdown = %s, reviewed_by = %s, reviewed_at = %s
            WHERE id = %s AND org_id = %s
            """,
            (digest_markdown, reviewed_by, reviewed_at, session_id, org_id),
        )
    conn.commit()
    return get_session(conn, org_id, session_id)


def list_org_sessions_with_digests(conn, org_id: str) -> List[dict]:
    """Every session in the org with a non-null digest — what
    docs_bridge.materialize_session_digests walks to (re)write session-digests/*.md."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM sessions WHERE org_id = %s AND digest_markdown IS NOT NULL",
            (org_id,),
        )
        rows = cur.fetchall()
    return [dict(row) for row in rows]


# --- signal_records / incident_records (unit U8, ADR 0174 §10) ----------------
# Mirrors `db_sqlite` (ADR 0007).

def upsert_signal_shown(
    conn,
    org_id: str,
    product_id: str,
    *,
    signature_hash: str,
    masked_template: str,
    service: Optional[str],
    exception_type: Optional[str],
    top_frame: Optional[str],
    seen_at: str,
    shown_at: Optional[str] = None,
) -> None:
    """See `db_sqlite.upsert_signal_shown` — a new row is `shown`; an existing row keeps its state."""
    now = _now()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO signal_records
                (id, tenant_id, product_id, signature_hash, masked_template, service, exception_type,
                 top_frame, state, first_seen, last_seen, last_shown_at, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'shown', %s, %s, %s, %s, %s)
            ON CONFLICT (tenant_id, product_id, signature_hash) DO UPDATE
               SET last_seen = EXCLUDED.last_seen, last_shown_at = COALESCE(EXCLUDED.last_shown_at, signal_records.last_shown_at),
                   updated_at = EXCLUDED.updated_at
            """,
            (
                uuid.uuid4().hex, org_id, product_id, signature_hash, masked_template, service,
                exception_type, top_frame, seen_at, seen_at, shown_at, now, now,
            ),
        )
    conn.commit()


def list_signal_records(conn, org_id: str, product_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM signal_records WHERE tenant_id = %s AND product_id = %s ORDER BY first_seen",
            (org_id, product_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def list_incident_records(conn, org_id: str, product_id: str) -> List[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM incident_records WHERE tenant_id = %s AND product_id = %s ORDER BY incident_date DESC",
            (org_id, product_id),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def set_signal_state(
    conn,
    org_id: str,
    signal_id: str,
    *,
    state: str,
    marked_by: str,
    fixed_reference: Optional[str] = None,
) -> Optional[dict]:
    """See `db_sqlite.set_signal_state`."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE signal_records SET state = %s, marked_by = %s, fixed_reference = %s, updated_at = %s, "
            "last_shown_at = CASE WHEN %s = 'fixed' THEN NULL ELSE last_shown_at END "
            "WHERE id = %s AND tenant_id = %s RETURNING *",
            (state, marked_by, fixed_reference, _now(), state, signal_id, org_id),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row) if row else None


def insert_incident_record(
    conn,
    org_id: str,
    product_id: str,
    *,
    title: str,
    incident_date: str,
    severity: Optional[str],
    files: List[str],
    summary: Optional[str],
    root_cause: Optional[str],
    fix_reference: Optional[str],
    body_md: str,
    created_by: str,
) -> dict:
    """See `db_sqlite.insert_incident_record`."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO incident_records
                (id, tenant_id, product_id, title, incident_date, severity, files_json, summary,
                 root_cause, fix_reference, source, body_md, created_by, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'app', %s, %s, %s) RETURNING *
            """,
            (uuid.uuid4().hex, org_id, product_id, title, incident_date, severity, json.dumps(files),
             summary, root_cause, fix_reference, body_md, created_by, _now()),
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row)


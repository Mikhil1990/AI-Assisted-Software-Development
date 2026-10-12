"""SQLite backend for the Agent Monitoring store — the default backend, used unless
AGENT_MONITORING_DB_BACKEND=postgres selects agent_monitoring/db_postgres.py instead.
Import this module directly only from tests/tooling that specifically need the SQLite
implementation; everything else should go through agent_monitoring/db.py's router so it
respects the configured backend."""

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Set

from agent_monitoring.history import AgentRunRecord

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "agent_monitoring.db"
_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
_BASELINE_REVISION = "0001_baseline"
# ADR 0025: serialize schema bring-up. Must be an RLock so get_connection() can
# hold it across connect+migrate while init_db() (tests / direct callers) also
# takes it. A plain Lock around only init_db() is not enough: callers open a
# sqlite3 connection *before* init_db, so three idle connections sit on the
# file while Alembic's separate SQLAlchemy connection runs SQLite DDL
# (non-transactional). That is the duplicate-column / batch_alter race.
_INIT_DB_LOCK = threading.RLock()
# ADR 0028: databases this process has already brought to head. `get_connection` runs
# Alembic on the first connection to a given path and then skips it for the life of the
# process — a schema can only advance while this process runs if this process advances
# it, which is the same single-process assumption ADR 0025 already scoped to. Keyed by
# path (not a bare bool) so a test suite opening several tmp_path databases in one
# interpreter still migrates each one.
_MIGRATED_PATHS: set = set()


def resolve_db_path(path: Optional[Path] = None) -> Path:
    if path:
        return path
    env_path = os.environ.get("AGENT_MONITORING_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def _alembic_config(sqlalchemy_url: str):
    from alembic.config import Config

    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(_MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", sqlalchemy_url)
    return cfg


def init_db(conn: sqlite3.Connection) -> None:
    """Bring the schema to the current Alembic head (agent_monitoring/migrations/,
    ADR 0019). A database that already has the pre-Alembic tables but no
    alembic_version table is stamped at 0001_baseline instead of re-running its
    CREATE TABLE ops — adoption must not touch an existing deployment's data.

    Imports alembic lazily: this module is imported eagerly by agent_core/cli/
    via agent_monitoring/db.py, and alembic lives in the `monitoring` extra, not
    the base install (ADR 0016) — a top-level import here would break `agent-cli`
    for anyone without that extra.

    Serialized by `_INIT_DB_LOCK` (ADR 0025). `get_connection` takes the same
    lock *before* `sqlite3.connect` so no extra connections exist during the
    first upgrade."""
    with _INIT_DB_LOCK:
        _run_migrations(conn)


def _run_migrations(conn: sqlite3.Connection) -> None:
    from alembic import command

    db_path = conn.execute("PRAGMA database_list").fetchone()[2]
    cfg = _alembic_config(f"sqlite:///{db_path}")
    existing_tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    if "alembic_version" not in existing_tables and "runs" in existing_tables:
        command.stamp(cfg, _BASELINE_REVISION)
    else:
        command.upgrade(cfg, "head")
    conn.commit()


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    # The hosted deployment keeps this file on App Service's /home mount, which is Azure
    # Files over SMB (docs/architecture/07-deployment-view.md) — lock handoffs there are
    # far slower than on local disk, and the driver default (5s) turns a slow handoff
    # into a 500 rather than a wait. Deliberately NOT WAL: WAL needs a shared-memory
    # -shm file, which SQLite cannot mmap on an SMB/NFS mount.
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def get_connection(path: Optional[Path] = None) -> sqlite3.Connection:
    """Open a connection, bringing the schema to head on this process's *first*
    connection to `db_path` only (ADR 0028). Every call site keeps the guarantee ADR 0025
    protected — that `get_connection()` alone means an up-to-date schema — without paying
    a full Alembic `upgrade` per connection, which `JobWorkerPool` (1s poll) and the
    activity SSE stream (2.5s per open tab) were doing forever."""
    db_path = resolve_db_path(path)
    key = str(db_path)
    if key not in _MIGRATED_PATHS:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        # Hold the lock across connect+migrate so lifespan threads cannot open a
        # second SQLite handle while Alembic is rewriting tables (ADR 0025 amendment).
        # Re-checked inside: the first thread through migrates, the rest fall past.
        with _INIT_DB_LOCK:
            if key not in _MIGRATED_PATHS:
                conn = _connect(db_path)
                _run_migrations(conn)
                _MIGRATED_PATHS.add(key)
                return conn
    return _connect(db_path)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_run_start(conn: sqlite3.Connection, record: AgentRunRecord) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO runs
            (run_id, tenant_id, repo, pr_number, action, deployment_model,
             status, started_at, completed_at, error, report_chars, comment_action,
             initiated_by, cost_usd, input_tokens, output_tokens, prompt_hash,
             dossier_id, packet_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
    conn: sqlite3.Connection,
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
    conn.execute(
        """
        UPDATE runs
        SET status = ?, completed_at = ?, error = ?, report_chars = ?, comment_action = ?,
            cost_usd = ?, input_tokens = ?, output_tokens = ?, prompt_hash = ?
        WHERE run_id = ?
        """,
        (
            status, _now(), error, report_chars, comment_action,
            cost_usd, input_tokens, output_tokens, prompt_hash, run_id,
        ),
    )
    conn.commit()


def set_run_pr_number(conn: sqlite3.Connection, run_id: str, pr_number: int) -> None:
    """ADR 0230: a hosted `build` run learns its PR only after the build — record it on the
    run so the deploy-check reads it the native way (`runs.pr_number`)."""
    conn.execute("UPDATE runs SET pr_number = ? WHERE run_id = ?", (pr_number, run_id))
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


def get_run(conn: sqlite3.Connection, org_id: str, run_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM runs WHERE run_id = ? AND tenant_id = ?", (run_id, org_id)
    ).fetchone()
    return dict(row) if row else None


def get_runs_by_ids(conn: sqlite3.Connection, org_id: str, run_ids: List[str]) -> dict:
    """Batch form of `get_run`, keyed by `run_id` — see `get_dossiers_by_run_ids`."""
    if not run_ids:
        return {}
    placeholders = ",".join("?" for _ in run_ids)
    rows = conn.execute(
        f"SELECT * FROM runs WHERE tenant_id = ? AND run_id IN ({placeholders})",
        [org_id, *run_ids],
    ).fetchall()
    return {row["run_id"]: dict(row) for row in rows}


def list_runs(
    conn: sqlite3.Connection,
    org_id: str,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    actor: Optional[str] = None,
    *,
    dossier_id: Optional[str] = None,
) -> List[dict]:
    query = "SELECT * FROM runs WHERE tenant_id = ?"
    params: List[object] = [org_id]
    if status:
        query += " AND status = ?"
        params.append(status)
    if actor:
        query += " AND initiated_by = ?"
        params.append(actor)
    if dossier_id:
        query += " AND dossier_id = ?"
        params.append(dossier_id)
    query += " ORDER BY started_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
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
        WHERE runs.tenant_id = {p}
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
        WHERE jobs.tenant_id = {p} AND jobs.run_id IS NULL
    )
"""


def list_changes_since(conn: sqlite3.Connection, org_id: str, seq: int) -> List[dict]:
    """ADR 0266 — the org's `change_log` rows after `seq`, oldest first, at most 500."""
    rows = conn.execute(
        'SELECT seq, kind, "key", changed_at FROM change_log WHERE org_id = ? AND seq > ? ORDER BY seq LIMIT 500',
        (org_id, seq),
    ).fetchall()
    return [dict(row) for row in rows]


def prune_changes(conn: sqlite3.Connection, older_than_iso: str) -> int:
    """ADR 0266 §5 — delete `change_log` rows written before `older_than_iso` (all orgs)."""
    cur = conn.execute("DELETE FROM change_log WHERE changed_at < ?", (older_than_iso,))
    conn.commit()
    return cur.rowcount


def list_activity(
    conn: sqlite3.Connection,
    org_id: str,
    repo: Optional[str] = None,
    agent: Optional[str] = None,
    actor: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[dict]:
    """Phase D spec 05, task 01: one merged, org-scoped feed of everything in flight or
    historical, backed by `runs` (a run gets exactly one row, whether it was CLI-initiated
    directly or produced by a job) plus `jobs` that have no run yet (queued/paused, or a
    running job whose subprocess hasn't printed its run_id marker to `set_job_run_id`
    yet — see `agent_core/orchestrator.py::_run_job`'s stdout reader thread). A job's own
    row disappears once `jobs.run_id` is set, so a completed job isn't double-counted
    alongside the run row it produced.

    `unified_status` collapses `jobs.status` and `runs.status` into one vocabulary:
    queued, running, waiting_on_human (a running run with an unresolved approval),
    paused, succeeded, failed, cancelled, rejected. `cancel_requested` (job-side only, a
    kill signal in flight) reports as `running`, and `timed_out` (job-side only) reports
    as `failed` — neither is a state a caller needs to branch on separately.

    `agent` filters on `action` — there is no separate agent-registry table
    (phase-d/02 D1: capability cards are derived, not authored, so "agent" here just
    means the same `action` value `runs`/`jobs` already carry).

    Filtering and merging happen entirely in this query — see the spec's named
    invariant ("Filtering and merging happen in the query, not by fetching everything
    and filtering in the browser")."""
    filters = []
    params: List[object] = [org_id, org_id]
    if repo:
        filters.append("repo = ?")
        params.append(repo)
    if agent:
        filters.append("action = ?")
        params.append(agent)
    if actor:
        filters.append("actor = ?")
        params.append(actor)
    if status:
        filters.append("unified_status = ?")
        params.append(status)
    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""

    query = (
        _ACTIVITY_CTE.format(p="?")
        + f"SELECT * FROM activity {where_clause} ORDER BY started_at DESC LIMIT ? OFFSET ?"
    )
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def _run_tenant_id(conn: sqlite3.Connection, run_id: str) -> Optional[str]:
    row = conn.execute("SELECT tenant_id FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return row["tenant_id"] if row else None


def create_approval(
    conn: sqlite3.Connection,
    run_id: str,
    type_: str,
    pr_url: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
    extra_patch_data: Optional[dict] = None,
    tenant_id: Optional[str] = None,
) -> str:
    """`tenant_id` overrides the run-derived tenant — a gate opened before its run exists
    (ADR 0185 amendment, step zero) must not insert a NULL tenant.

    `extra_patch_data` (gap G4b, [ADR 0136] §2) attaches evidence to the gate in
    exactly the shape `create_section_ratification_approval` already uses for unit D4
    ([ADR 0073]): a property of the sign-off act, never of any section's text. Today the
    only caller passing it is `_open_ratified_persona_gates`, attaching a Feature Build's
    test-run evidence to a `test_coverage` gate under the `build_evidence` key. **No
    match attaches nothing** — the caller passes `None` and `patch_data` stays NULL,
    rather than an empty object that reads like evidence."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, ?, ?, 'pending', ?, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (
            approval_id, run_id, type_, pr_url,
            json.dumps(extra_patch_data) if extra_patch_data else None,
            _now(), tenant_id or _run_tenant_id(conn, run_id), persona, assigned_to,
        ),
    )
    conn.commit()
    return approval_id


def create_patch_approval(conn: sqlite3.Connection, run_id: str, patch_data_json: str) -> str:
    """Create a pre-apply approval item (type='code_correction_patch') gating a proposed
    patch before a human clears it to be applied — earlier than the code_correction_pr
    approval, which only gates the final PR merge. `patch_data_json` carries everything
    the Tech Lead's own Claude Code needs to apply, test and push the patch once approved
    (unit R19, ADR 0153 §4 — our servers no longer resume this flow themselves)."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id)
        VALUES (?, ?, 'code_correction_patch', 'pending', NULL, NULL, ?, ?, NULL, ?)
        """,
        (approval_id, run_id, patch_data_json, _now(), _run_tenant_id(conn, run_id)),
    )
    conn.commit()
    return approval_id


def create_pr_review_approval(
    conn: sqlite3.Connection,
    run_id: str,
    pr_url: str,
    review_data_json: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> str:
    """Create a `type='pr_review'` gate. Two producers share it:

    - Unit R11 ([ADR 0064]) — the hosted Model B PR path. The `impact-pr` worker job runs
      PU -> CIA and then parks here instead of posting a PR comment; `review_data_json`
      carries `{repo_full_name, pr_number, tenant_id, action, run_id, report}` so the
      follow-on `impact-pr-publish` job can post the one sticky comment once a human
      approves or rejects. Called with `persona`/`assigned_to` both omitted — unassigned by
      construction, any org member may resolve it (ADR 0045 §2).
    - Unit R15 `tasks/03` (ADR 0083 §5) — a T3 escalation. Called with
      `persona="sre_ops"` and a resolved `assigned_to` (ADR 0063/0074's org-persona-slot
      pattern), so `approve_approval`/`reject_approval` gate it to that slot's holder or an
      org admin, the same way `section_ratification` under `sre_ops` already does. **No
      new approval type and no migration** — `persona`/`assigned_to` are existing columns
      on this same table."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, ?, 'pr_review', 'pending', ?, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, run_id, pr_url, review_data_json, _now(), _run_tenant_id(conn, run_id), persona, assigned_to),
    )
    conn.commit()
    return approval_id


def create_planning_question_approval(
    conn: sqlite3.Connection,
    run_id: Optional[str],
    patch_data_json: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> str:
    """Create a `type='planning_question'` gate (unit D16, ADR 0108 §1). Same shape as
    `create_pr_review_approval`: `run_id` is the dossier-bound planning run that asked,
    `patch_data_json` carries the questions/round/replay argv `tasks/01` writes, and
    `persona`/`assigned_to` route it down VD4's fallback chain — `persona` always names
    the *question's* target persona (may be NULL for an untagged/out-of-vocabulary
    question), never the fallback signer who ends up `assigned_to`.

    `tenant_id`, given explicitly (unit R19 tasks/07, `plan_submissions.py`), is used
    as-is instead of derived from `run_id` — a plan submitted over HTTP has no local
    `runs` row to derive it from. `run_id` itself may be `None` for that same reason
    (the FK is nullable)."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, ?, 'planning_question', 'pending', NULL, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, run_id, patch_data_json, _now(), tenant_id or _run_tenant_id(conn, run_id), persona, assigned_to),
    )
    conn.commit()
    return approval_id


def create_ui_review_approval(
    conn: sqlite3.Connection,
    run_id: str,
    pr_url: str,
    patch_data_json: str,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> str:
    """Create a `type='ui_review'` gate (unit D17, ADR 0109 §3/§4). Opened by `cmd_build`
    after the draft PR exists, when both `ux_designer` is ratified and the produced diff
    is UI-touching. `patch_data_json` carries the PR url and the matched UI paths so the
    reviewer sees why they were asked. `persona` is always `"ux_designer"`; `assigned_to`
    is that slot's holder on the dossier, or NULL (an org admin then substitutes,
    ADR 0045 §5). No migration — `ui_review` is a new `type` value on this same table, the
    established pattern (`section_ratification`, `cloud_change`, `pr_review`)."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, ?, 'ui_review', 'pending', ?, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, run_id, pr_url, patch_data_json, _now(), _run_tenant_id(conn, run_id), persona, assigned_to),
    )
    conn.commit()
    return approval_id


def find_planning_question_approvals(
    conn: sqlite3.Connection, org_id: str, *, dossier_id: Optional[str] = None
) -> List[dict]:
    """Every `planning_question` approval for the org, newest first — optionally narrowed
    to one dossier (unit D16). Used to compute the next clarification round (VD8: the
    max round already opened for this dossier, plus one) — the same `patch_data LIKE`
    lookup `find_seam_change_approvals` already uses."""
    if dossier_id is not None:
        rows = conn.execute(
            """
            SELECT * FROM approvals
             WHERE tenant_id = ? AND type = 'planning_question' AND patch_data LIKE ?
             ORDER BY created_at DESC
            """,
            (org_id, f'%"dossier_id": "{dossier_id}"%'),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM approvals WHERE tenant_id = ? AND type = 'planning_question' ORDER BY created_at DESC",
            (org_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def create_section_ratification_approval(
    conn: sqlite3.Connection,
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
    """Open a `section_ratification` gate (unit D1, ADR 0047 §5). A baseline `Section`
    row — not a run — is the subject, so `run_id` is NULL and `tenant_id` is the org
    directly. The `baseline_section_id` and the section's `version` at open time ride in
    `patch_data`; the resolve path (api.py) refuses if the version has moved since.

    `assigned_to` / `supersedes` are set only for a **fresh gate opened by staleness
    propagation** (unit D3, VD4): `assigned_to` is copied from the staled ratification,
    `supersedes` (its approval id) rides in `patch_data`.

    `extra_patch_data` (unit D4, ADR 0073) merges additional keys into `patch_data` —
    today only the caller's `audit_report_id`/`audit_report_narrative` attach for a
    section-11 `sre_ops` gate. It never touches the section row itself."""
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
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, NULL, 'section_ratification', 'pending', NULL, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
    )
    conn.commit()
    return approval_id


def create_level_1_decision_approval(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    dossier_id: str,
    dispatch: dict,
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
    brief_repos: Optional[List[str]] = None,
    brief_repos_unmatched: Optional[List[str]] = None,
) -> str:
    """Open a `level_1_decision` gate (unit D8, ADR 0094 §2 — the first of the two
    mandatory human touchpoints). Follows `create_section_ratification_approval`'s shape:
    the subject is a dossier, not a run, so `run_id` is NULL and `tenant_id` is the org
    directly. The computed dispatch (touched blocks/seams/sections, the connections that
    realize them, the seam contracts and consumer states, the accountable persona per
    section) rides in `patch_data` under `dispatch`; the resolve path (`_helpers.py`)
    reads it to write `predicted` touches and cut the per-repo hand-offs.

    **It is always opened** — there is no confidence branch, no auto-approve, no
    "simple feature" shortcut (ADR 0094 §2, spec Review Note 8). A human sits in every
    one.

    `brief_repos` / `brief_repos_unmatched` (spec phase-b/90 VD10) are the dossier's stored
    brief's repos matched to connection ids; both ride at the top level of `patch_data`
    beside `dispatch`. `None` ⇒ neither key is written (a gate with no brief is unchanged)."""
    approval_id = str(uuid.uuid4())
    payload_obj = {"dossier_id": dossier_id, "dispatch": dispatch}
    if brief_repos is not None:
        payload_obj["brief_repos"] = list(brief_repos)
        payload_obj["brief_repos_unmatched"] = list(brief_repos_unmatched or [])
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, NULL, 'level_1_decision', 'pending', NULL, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
    )
    conn.commit()
    return approval_id


def find_level_1_decisions(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> List[dict]:
    """Every `level_1_decision` approval for one dossier, newest first — the SPA renders
    the latest, and the resolve path uses it to detect a re-opened gate (whose hand-off
    packets `create_packet` will refuse to overwrite, ADR 0094 §3)."""
    rows = conn.execute(
        """
        SELECT * FROM approvals
         WHERE tenant_id = ? AND type = 'level_1_decision' AND patch_data LIKE ?
         ORDER BY created_at DESC
        """,
        (org_id, f'%"dossier_id": "{dossier_id}"%'),
    ).fetchall()
    return [dict(r) for r in rows]


def refresh_level_1_dispatch_personas(
    conn: sqlite3.Connection, org_id: str, dossier_id: str, required_personas: dict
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
    conn.execute(
        "UPDATE approvals SET patch_data = ? WHERE id = ? AND tenant_id = ? AND status = 'pending'",
        (json.dumps(payload), gates[0]["id"], org_id),
    )
    conn.commit()
    return True


def refresh_level_1_brief_repos(
    conn: sqlite3.Connection,
    org_id: str,
    dossier_id: str,
    brief_repos: List[str],
    brief_repos_unmatched: List[str],
) -> bool:
    """Write the brief's repos (matched connection ids + names that matched none) onto the
dossier's **newest** `level_1_decision` approval, at the top level of `patch_data`, and
only while it is still `pending` (spec phase-b/90 VD3, ADR 0241). Called by the
`open-dossier` job once it has a brief. A resolved or superseded approval is never
rewritten. Returns True when a row was updated."""
    gates = find_level_1_decisions(conn, org_id, dossier_id)
    if not gates or gates[0]["status"] != "pending":
        return False
    payload = json.loads(gates[0]["patch_data"])
    payload["brief_repos"] = list(brief_repos)
    payload["brief_repos_unmatched"] = list(brief_repos_unmatched)
    conn.execute(
        "UPDATE approvals SET patch_data = ? WHERE id = ? AND tenant_id = ? AND status = 'pending'",
        (json.dumps(payload), gates[0]["id"], org_id),
    )
    conn.commit()
    return True


def create_seam_change_approval(
    conn: sqlite3.Connection,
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
    """Open a `seam_change` gate (unit D8, ADR 0094 §4 — the mid-flight callback). A new
    `type` value on the built `approvals` table, in the same shape as
    `create_section_ratification_approval`: `run_id` NULL, `tenant_id` the org directly,
    the payload in `patch_data`.

    `breaks_existing_callers` is a **human tick** carried verbatim from the request body —
    the platform never holds the seam schema (ADR 0093 §1) and so never computes or
    defaults it. `unknown_consumer_caused` records whether this callback was caused by an
    unrecorded / `unknown`-evidence consumer (ADR 0094 §5's sub-tally — it cannot be
    reconstructed later, so it is written now). `consumers_message` is the literal
    `unknown consumers — human check` when any consumer carries `evidence='unknown'`,
    never "no consumers"."""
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
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, NULL, 'seam_change', 'pending', NULL, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
    )
    conn.commit()
    return approval_id


def find_seam_change_approvals(
    conn: sqlite3.Connection, org_id: str, *, dossier_id: Optional[str] = None
) -> List[dict]:
    """Every `seam_change` approval for the org, newest first — optionally narrowed to one
    raising `dossier_id`. The callback counter (`tasks/09`) groups these by `dossier_id`;
    the sub-tally reads each row's `patch_data.unknown_consumer_caused`."""
    if dossier_id is not None:
        rows = conn.execute(
            """
            SELECT * FROM approvals
             WHERE tenant_id = ? AND type = 'seam_change' AND patch_data LIKE ?
             ORDER BY created_at DESC
            """,
            (org_id, f'%"dossier_id": "{dossier_id}"%'),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM approvals WHERE tenant_id = ? AND type = 'seam_change' ORDER BY created_at DESC",
            (org_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def create_drift_check_approval(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    dossier_id: str,
    arc42_section: str,
    predicted: List[dict],
    actual: List[dict],
    persona: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> str:
    """Open a `drift_check` gate (unit D8, ADR 0094 §6). Subject is a dossier, `run_id`
    NULL. `patch_data` carries the two touch sets and `classification` (null until the
    signer answers — `fine` or `something_wrong`)."""
    approval_id = str(uuid.uuid4())
    payload_obj = {
        "dossier_id": dossier_id,
        "arc42_section": arc42_section,
        "predicted": predicted,
        "actual": actual,
        "classification": None,
    }
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, NULL, 'drift_check', 'pending', NULL, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, json.dumps(payload_obj), _now(), org_id, persona, assigned_to),
    )
    conn.commit()
    return approval_id


def find_drift_checks(
    conn: sqlite3.Connection, org_id: str, *, dossier_id: Optional[str] = None
) -> List[dict]:
    """`drift_check` approvals for the org, newest first — optionally one dossier's."""
    if dossier_id is not None:
        rows = conn.execute(
            "SELECT * FROM approvals WHERE tenant_id = ? AND type = 'drift_check' AND patch_data LIKE ? ORDER BY created_at DESC",
            (org_id, f'%"dossier_id": "{dossier_id}"%'),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM approvals WHERE tenant_id = ? AND type = 'drift_check' ORDER BY created_at DESC",
            (org_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def set_ratification_snapshot(
    conn: sqlite3.Connection, approval_id: str, *, text: str, version: int
) -> None:
    """Snapshot the section body + version onto a `section_ratification` row at ratify
    time (unit D3, VD3) — `baseline_sections` overwrites `text` in place on a version
    bump, so the record has to carry what was signed."""
    conn.execute(
        "UPDATE approvals SET section_text_snapshot = ?, section_snapshot_version = ? WHERE id = ?",
        (text, version, approval_id),
    )
    conn.commit()


def mark_ratification_stale(
    conn: sqlite3.Connection, approval_id: str, *, against_version: int
) -> None:
    """Flag a resolved `section_ratification` row stale (unit D3, VD4). Monotonic: the
    `AND stale = 0` clause makes it idempotent, and there is **no** code path that sets
    `stale` back to 0 (ADR 0039 — nothing quietly clears a decision)."""
    conn.execute(
        "UPDATE approvals SET stale = 1, stale_against_version = ? WHERE id = ? AND stale = 0",
        (against_version, approval_id),
    )
    conn.commit()


def list_resolved_section_ratifications(
    conn: sqlite3.Connection, org_id: str, baseline_section_id: str
) -> List[dict]:
    """Approved `section_ratification` rows for one baseline section, newest first — the
    input to `recompute_section_staleness` (unit D3)."""
    rows = conn.execute(
        """
        SELECT * FROM approvals
         WHERE tenant_id = ? AND type = 'section_ratification' AND status = 'approved'
           AND patch_data LIKE ?
         ORDER BY created_at DESC
        """,
        (org_id, f'%"baseline_section_id": "{baseline_section_id}"%'),
    ).fetchall()
    return [dict(r) for r in rows]


def find_open_section_ratification(
    conn: sqlite3.Connection, org_id: str, baseline_section_id: str, persona: Optional[str], target_version: int
) -> Optional[dict]:
    """A still-pending `section_ratification` gate for this (section, persona, target
    version) — the idempotency guard for the staleness fresh-gate opener (unit D3)."""
    rows = conn.execute(
        """
        SELECT * FROM approvals
         WHERE tenant_id = ? AND type = 'section_ratification' AND status = 'pending'
           AND patch_data LIKE ? AND patch_data LIKE ?
        """,
        (
            org_id,
            f'%"baseline_section_id": "{baseline_section_id}"%',
            f'%"target_version": {target_version}%',
        ),
    ).fetchall()
    for r in rows:
        if (r["persona"] or None) == (persona or None):
            return dict(r)
    return None


def create_feature_spec_build_approval(
    conn: sqlite3.Connection,
    run_id: Optional[str],
    spec_json: str,
    persona: str = "tech_lead",
    assigned_to: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> str:
    """Create a `type='feature_spec_build'` approval gating an approve-triggers-build step: a
    Tech Lead marks the generated plan ready to build (ADR 0151 §1, ADR 0152 §4; was: the PM).
    Named `feature_spec_build`, not `feature_spec` — that string is already
    `DOSSIER_GATE_TYPES`' PM ratification gate on dossier section 03 (ADR 0022); reusing it
    would collide. `spec_json` is a `FeatureSpecBuildApproval.model_dump_json()` blob —
    everything Task 02's approve handler needs to resume without a live ContextBus (see
    agent_core.context.context_bus.FeatureSpecBuildApproval).

    `tenant_id`, given explicitly (unit R19 tasks/07, `plan_submissions.py`), is used
    as-is instead of derived from `run_id` — a plan submitted over HTTP has no local
    `runs` row to derive it from. `run_id` itself may be `None` for that same reason
    (the FK is nullable)."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, ?, 'feature_spec_build', 'pending', NULL, NULL, ?, ?, NULL, ?, ?, ?)
        """,
        (approval_id, run_id, spec_json, _now(), tenant_id or _run_tenant_id(conn, run_id), persona, assigned_to),
    )
    conn.commit()
    return approval_id


def create_guardrail_approval(conn: sqlite3.Connection, run_id: str, guardrail_json: str) -> str:
    """Create a `type='policy_guardrail'` approval gating a candidate constitution rule
    before it's appended to product-rules.md — see db_sqlite.py's create_patch_approval
    for the shape this copies. `guardrail_json` is a
    `PolicyGuardrailCandidate.model_dump_json()` blob (see
    agent_core.context.context_bus.PolicyGuardrailCandidate); the approve handler
    (Task 02) needs no live ContextBus to resume."""
    approval_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id)
        VALUES (?, ?, 'policy_guardrail', 'pending', NULL, NULL, ?, ?, NULL, ?)
        """,
        (approval_id, run_id, guardrail_json, _now(), _run_tenant_id(conn, run_id)),
    )
    conn.commit()
    return approval_id


def list_approvals(
    conn: sqlite3.Connection,
    org_id: str,
    status: Optional[str] = None,
    assigned_to: Optional[str] = None,
    stale: Optional[bool] = None,
) -> List[dict]:
    clauses = ["tenant_id = ?"]
    params: list = [org_id]
    if status:
        clauses.append("status = ?")
        params.append(status)
    if assigned_to is not None:
        clauses.append("assigned_to = ?")
        params.append(assigned_to)
    if stale is not None:
        clauses.append("stale = ?")
        params.append(1 if stale else 0)
    rows = conn.execute(
        f"SELECT * FROM approvals WHERE {' AND '.join(clauses)} ORDER BY created_at DESC",
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def set_pending_approvals_assignee(
    conn: sqlite3.Connection, org_id: str, run_id: str, persona: str, user_id: str
) -> None:
    """Backfill `assigned_to` on every still-pending approval for one dossier persona
    gate — called after a successful `POST /api/dossiers/{id}/claim` (phase-b/14). The
    `status = 'pending'` clause is load-bearing: a resolved approval's `assigned_to` is
    part of its historical record and must not change when a persona is re-claimed."""
    conn.execute(
        "UPDATE approvals SET assigned_to = ? "
        "WHERE tenant_id = ? AND run_id = ? AND persona = ? AND status = 'pending'",
        (user_id, org_id, run_id, persona),
    )
    conn.commit()


def get_approval(conn: sqlite3.Connection, org_id: str, approval_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM approvals WHERE id = ? AND tenant_id = ?", (approval_id, org_id)
    ).fetchone()
    return dict(row) if row else None


def resolve_approval(
    conn: sqlite3.Connection,
    approval_id: str,
    status: str,
    reason: Optional[str] = None,
    resolved_by: Optional[str] = None,
    job_id: Optional[str] = None,
) -> None:
    conn.execute(
        "UPDATE approvals SET status = ?, reason = ?, resolved_at = ?, resolved_by = ?, job_id = ? WHERE id = ?",
        (status, reason, _now(), resolved_by, job_id, approval_id),
    )
    conn.commit()


def set_approval_urgency(
    conn: sqlite3.Connection, approval_id: str, raised_by: str, reason: str
) -> None:
    """Mark one pending approval urgent (unit S5, ADR 0035 amendment). Urgency is a human
    write by a stakeholder *other than* the item's assignee — the route enforces the
    self-raise `403` and the non-empty `reason` `400`; this just records it. `age_days` is
    derived from `created_at` on read, so there is no age column to touch here."""
    conn.execute(
        "UPDATE approvals SET urgency_raised_by = ?, urgency_reason = ?, urgency_raised_at = ? "
        "WHERE id = ?",
        (raised_by, reason, _now(), approval_id),
    )
    conn.commit()


def update_approval_patch_data(conn: sqlite3.Connection, approval_id: str, patch_data_json: str) -> None:
    """Overwrite just `approvals.patch_data` for one row (unit S6, ADR 0053 §4). The
    auto-persona-decision job writes the recommendation payload here *before* it resolves
    the approval, so the record survives even if the resolve path errors."""
    conn.execute(
        "UPDATE approvals SET patch_data = ? WHERE id = ?",
        (patch_data_json, approval_id),
    )
    conn.commit()


def set_approval_reason(conn: sqlite3.Connection, approval_id: str, reason: str) -> None:
    """Overwrite just `approvals.reason` (unit R19, ADR 0153 §3, VD9) — a column-only
    write, unlike `resolve_approval`, for an approval that already resolved before the
    follow-on `impact-pr-publish` job discovered the GitHub App hasn't accepted its
    widened permissions yet."""
    conn.execute(
        "UPDATE approvals SET reason = ? WHERE id = ?",
        (reason, approval_id),
    )
    conn.commit()


def set_approval_decision(
    conn: sqlite3.Connection,
    approval_id: str,
    decision: str,
    reason: Optional[str] = None,
    conditions_json: Optional[str] = None,
) -> None:
    """Record the verb a reviewer actually invoked (unit D12, ADR 0102 §1). A **column-only**
    write — it never touches `status`, `resolved_at` or `resolved_by`, so it is safe to call
    both for the resolving verbs (after `approve_approval`/`reject_approval` has already moved
    `status`) and for `hold`, which must leave the row exactly as pending as it was. `reason` is
    only passed for `hold` (the other five already recorded their reason, if any, through the
    ordinary resolve path) — passing `None` here leaves the existing column untouched."""
    sets = ["decision = ?"]
    params: list = [decision]
    if reason is not None:
        sets.append("reason = ?")
        params.append(reason)
    if conditions_json is not None:
        sets.append("conditions = ?")
        params.append(conditions_json)
    params.append(approval_id)
    conn.execute(f"UPDATE approvals SET {', '.join(sets)} WHERE id = ?", params)
    conn.commit()


def attach_conditions_to_packet(conn: sqlite3.Connection, org_id: str, packet_id: str, conditions: list) -> dict:
    """`approve_with_conditions` (unit D12, ADR 0102 §1 Consequences) carries its conditions
    onto the named packet's `payload_json` so a downstream signer sees them. An in-place
    annotation, not a new version — this is reviewer commentary on the packet as it already
    is, not a regeneration (that is `recycle`'s job, and only `recycle`'s)."""
    packet = get_packet(conn, org_id, packet_id)
    if not packet:
        raise LookupError(f"No packet {packet_id!r} for org {org_id!r}")
    payload = json.loads(packet["payload_json"] or "{}")
    payload["conditions"] = conditions
    conn.execute(
        "UPDATE packets SET payload_json = ? WHERE id = ? AND tenant_id = ?",
        (json.dumps(payload), packet_id, org_id),
    )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def close_packet_decision(
    conn: sqlite3.Connection, org_id: str, packet_id: str, *, question: str, answer: str,
    closed_by_persona: Optional[str], origin_id: str,
) -> Optional[dict]:
    """ADR 0243: an answered spec-decision question moves its `decisions_required` row to
    `decisions_verified` on the still-`draft` packet that asked it — an in-place annotation
    like `attach_conditions_to_packet`, never a new version. A packet that is gone or no
    longer a draft is left alone (returns None): the next re-draft carries the answer."""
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
    conn.execute(
        "UPDATE packets SET payload_json = ? WHERE id = ? AND tenant_id = ?",
        (json.dumps(payload), packet_id, org_id),
    )
    conn.commit()
    return get_packet(conn, org_id, packet_id)

def get_stats(conn: sqlite3.Connection, org_id: str) -> dict:
    """Aggregate metrics for the dashboard/landing page (Phase B v1.5) — run volume,
    per-action pass/fail, pending-approval count, and average approval turnaround.
    Small COUNT/AVG queries against the existing runs/approvals tables, no new schema."""
    total_runs = conn.execute(
        "SELECT COUNT(*) AS c FROM runs WHERE tenant_id = ?", (org_id,)
    ).fetchone()["c"]

    runs_by_status = {
        row["status"]: row["c"]
        for row in conn.execute(
            "SELECT status, COUNT(*) AS c FROM runs WHERE tenant_id = ? GROUP BY status", (org_id,)
        ).fetchall()
    }
    runs_by_action = {
        row["action"]: row["c"]
        for row in conn.execute(
            "SELECT action, COUNT(*) AS c FROM runs WHERE tenant_id = ? GROUP BY action", (org_id,)
        ).fetchall()
    }

    pass_fail_by_action: dict = {}
    for row in conn.execute(
        "SELECT action, status, COUNT(*) AS c FROM runs WHERE tenant_id = ? AND status IN ('succeeded', 'failed') GROUP BY action, status",
        (org_id,),
    ).fetchall():
        pass_fail_by_action.setdefault(row["action"], {"succeeded": 0, "failed": 0})[row["status"]] = row["c"]

    pending_approvals = conn.execute(
        "SELECT COUNT(*) AS c FROM approvals WHERE status = 'pending' AND tenant_id = ?", (org_id,)
    ).fetchone()["c"]

    # SQLite has no native interval arithmetic; compute the average turnaround in Python
    # over resolved approvals' ISO timestamps rather than a DB-specific julianday() hack
    # that wouldn't port to the Postgres backend's equivalent query.
    turnaround_rows = conn.execute(
        "SELECT created_at, resolved_at FROM approvals WHERE resolved_at IS NOT NULL AND tenant_id = ?",
        (org_id,),
    ).fetchall()
    avg_turnaround_seconds = _avg_turnaround_seconds(
        [(row["created_at"], row["resolved_at"]) for row in turnaround_rows]
    )

    # phase-b/11 (P6, VD11) — SUM ignores NULL (legacy/native/pre-unit runs); stays None
    # when every row is NULL, and the UI renders "—" rather than "$0".
    total_cost_usd = conn.execute(
        "SELECT SUM(cost_usd) AS s FROM runs WHERE tenant_id = ?", (org_id,)
    ).fetchone()["s"]

    return {
        "total_runs": total_runs,
        "runs_by_status": runs_by_status,
        "runs_by_action": runs_by_action,
        "pass_fail_by_action": pass_fail_by_action,
        "pending_approvals": pending_approvals,
        "avg_approval_turnaround_seconds": avg_turnaround_seconds,
        "total_cost_usd": total_cost_usd,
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
    org_id: str,
    action: str,
    args_json: str,
    priority: int = 0,
    timeout_seconds: int = 1800,
    initiated_by: Optional[str] = None,
) -> str:
    job_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO jobs (job_id, tenant_id, action, args_json, status, priority, timeout_seconds, submitted_at, initiated_by)
        VALUES (?, ?, ?, ?, 'queued', ?, ?, ?, ?)
        """,
        (job_id, org_id, action, args_json, priority, timeout_seconds, _now(), initiated_by),
    )
    conn.commit()
    return job_id


def get_job(conn: sqlite3.Connection, org_id: str, job_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM jobs WHERE job_id = ? AND tenant_id = ?", (job_id, org_id)
    ).fetchone()
    return dict(row) if row else None


def list_jobs(conn: sqlite3.Connection, org_id: str, status: Optional[str] = None) -> List[dict]:
    query = "SELECT * FROM jobs WHERE tenant_id = ?"
    params: List[object] = [org_id]
    if status:
        query += " AND status = ?"
        params.append(status)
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
        cur = conn.execute(
            "UPDATE jobs SET status = 'running', started_at = ? WHERE job_id = ? AND status = 'queued'",
            (_now(), job["job_id"]),
        )
        conn.commit()
        if cur.rowcount:
            job["status"] = "running"
            return job
    return None


def fail_orphaned_jobs(conn: sqlite3.Connection) -> int:
    """Mark jobs a previous worker process left `running`/`cancel_requested` as `failed`.
    Called once when a worker pool starts; safe only because one pool runs per DB. Not
    requeued: a half-run job may already have pushed a branch, and running it twice is
    worse than surfacing the failure. A repo connection whose checklist a killed onboard
    left at `running` — or at `queued` for a job no longer waiting in the queue (phase-b/40
    Review Note 5) — is failed in the same pass; otherwise the panel polls it forever. So is
    the run row of any job that has ended (`_CLOSE_ORPHANED_RUNS_SQL`); otherwise Activity
    shows it running forever."""
    cur = conn.execute(
        "UPDATE jobs SET status = 'failed', error = ?, completed_at = ?, pid = NULL "
        "WHERE status IN ('running', 'cancel_requested')",
        ("Worker restarted while this job was running; it was not retried.", _now()),
    )
    count = cur.rowcount
    queued_job_ids = {r["job_id"] for r in conn.execute("SELECT job_id FROM jobs WHERE status = 'queued'")}
    rows = conn.execute(
        "SELECT id, onboarding_state FROM repo_connections "
        "WHERE onboarding_state LIKE '%running%' OR onboarding_state LIKE '%queued%'"
    ).fetchall()
    for row in rows:
        state = _orphaned_onboarding_state(row["onboarding_state"], queued_job_ids)
        if state is not None:
            conn.execute("UPDATE repo_connections SET onboarding_state = ? WHERE id = ?", (state, row["id"]))
    conn.execute(_CLOSE_ORPHANED_RUNS_SQL.format(p="?"), (_now(), ORPHANED_RUN_ERROR))
    conn.commit()
    return count


ORPHANED_RUN_ERROR = "Its job stopped before the run finished (the worker restarted, or the job was cancelled); it was not retried."
# A run left `running` whose job ended (failed now, above, or earlier — a cancel, a timeout, a
# restart before this sweep existed) is failed with the job's own error. Only a run with a job
# (`jobs.run_id`): a native run reported over `POST /api/runs` has none and may be live (ADR
# 0044). A run parked on a pending approval is `waiting_on_human`, not dead, and is left alone.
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
    """The `failed` form of an onboarding checklist left `running`, or left `queued` for a
    job that is not still queued; `None` otherwise."""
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


def set_job_pid(conn: sqlite3.Connection, job_id: str, pid: int) -> None:
    conn.execute("UPDATE jobs SET pid = ? WHERE job_id = ?", (pid, job_id))
    conn.commit()


def set_job_run_id(conn: sqlite3.Connection, job_id: str, run_id: str) -> None:
    """Link a still-running job to the run its subprocess just created, as soon as the
    orchestrator observes the run_id marker (agent_core/orchestrator.py's stdout reader
    thread) — not only at completion. Without this, a job in flight and the run row it
    already created (started at record_run_start, well before the job finishes) show up
    as two disconnected rows in the phase-d/05 merged activity feed for the entire time
    the job is running, which is the case that matters most for "what's in flight"."""
    conn.execute("UPDATE jobs SET run_id = ? WHERE job_id = ?", (run_id, job_id))
    conn.commit()


def complete_job(conn: sqlite3.Connection, job_id: str, status: str, run_id: Optional[str] = None, error: Optional[str] = None) -> None:
    conn.execute(
        "UPDATE jobs SET status = ?, run_id = ?, error = ?, completed_at = ?, pid = NULL WHERE job_id = ?",
        (status, run_id, error, _now(), job_id),
    )
    conn.commit()


def pause_job(conn: sqlite3.Connection, org_id: str, job_id: str) -> bool:
    """Pause a still-queued job so the worker pool skips it — no effect on a job that's
    already running (pausing mid-execution would need cooperative checkpointing the
    underlying agent-cli subprocess doesn't support; use cancel_job to stop a running one)."""
    cur = conn.execute(
        "UPDATE jobs SET status = 'paused' WHERE job_id = ? AND tenant_id = ? AND status = 'queued'",
        (job_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def resume_job(conn: sqlite3.Connection, org_id: str, job_id: str) -> bool:
    cur = conn.execute(
        "UPDATE jobs SET status = 'queued' WHERE job_id = ? AND tenant_id = ? AND status = 'paused'",
        (job_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def cancel_job(conn: sqlite3.Connection, org_id: str, job_id: str) -> Optional[str]:
    """Cancel a job. Queued/paused -> 'cancelled' immediately (never ran). Running ->
    'cancel_requested' — the worker pool polls for this status and sends the subprocess
    a kill signal, then marks it 'cancelled' itself once the process actually exits
    (cancellation of a running subprocess isn't synchronous from the caller's side).
    Returns the resulting status, or None if the job doesn't exist or already finished."""
    job = get_job(conn, org_id, job_id)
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


# --- Schedules (Phase 4 spec 03 — Scheduled Audit Runner, task 01) ---------

def create_schedule(
    conn: sqlite3.Connection,
    name: str,
    cron: str,
    action: str,
    args_json: str,
    tenant_id: str = "local",
    overlap_policy: str = "skip",
    timeout_seconds: int = 1800,
) -> str:
    schedule_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO schedules (schedule_id, tenant_id, name, cron, action, args_json, overlap_policy, timeout_seconds, enabled, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (schedule_id, tenant_id, name, cron, action, args_json, overlap_policy, timeout_seconds, _now()),
    )
    conn.commit()
    return schedule_id


def get_schedule(conn: sqlite3.Connection, schedule_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM schedules WHERE schedule_id = ?", (schedule_id,)).fetchone()
    return dict(row) if row else None


def list_schedules(conn: sqlite3.Connection, tenant_id: Optional[str] = None, enabled: Optional[bool] = None) -> List[dict]:
    query = "SELECT * FROM schedules WHERE 1 = 1"
    params: List[object] = []
    if tenant_id is not None:
        query += " AND tenant_id = ?"
        params.append(tenant_id)
    if enabled is not None:
        query += " AND enabled = ?"
        params.append(1 if enabled else 0)
    query += " ORDER BY created_at ASC"
    rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def update_schedule(conn: sqlite3.Connection, schedule_id: str, **fields) -> None:
    if not fields:
        return
    assignments = ", ".join(f"{key} = ?" for key in fields)
    conn.execute(
        f"UPDATE schedules SET {assignments} WHERE schedule_id = ?",
        (*fields.values(), schedule_id),
    )
    conn.commit()


def delete_schedule(conn: sqlite3.Connection, schedule_id: str) -> None:
    conn.execute("DELETE FROM schedules WHERE schedule_id = ?", (schedule_id,))
    conn.commit()


def due_schedules(conn: sqlite3.Connection, now: str) -> List[dict]:
    """Enabled schedules whose cron should be evaluated for a tick at `now`. This is not
    itself the cron match — agent_core/scheduler.py's next-fire computation (via croniter)
    decides which of these rows are actually due; this just narrows to candidates worth
    evaluating (enabled=1), same split as claim_next_job narrowing to status='queued'."""
    rows = conn.execute("SELECT * FROM schedules WHERE enabled = 1").fetchall()
    return [dict(row) for row in rows]


def mark_schedule_fired(conn: sqlite3.Connection, schedule_id: str, job_id: str, fired_at: str) -> None:
    conn.execute(
        "UPDATE schedules SET last_fired_at = ?, last_job_id = ? WHERE schedule_id = ?",
        (fired_at, job_id, schedule_id),
    )
    conn.commit()


# --- Audit reports (Phase 4 spec 01 — Compliance & Architecture Audit, task 02) ---------

def create_audit_report(
    conn: sqlite3.Connection,
    kind: str,
    findings_json: str,
    fingerprint: str,
    tenant_id: str = "local",
    run_id: Optional[str] = None,
    narrative: Optional[str] = None,
    repo_connection_id: Optional[str] = None,
) -> str:
    report_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO audit_reports (report_id, tenant_id, run_id, kind, findings_json, narrative, fingerprint, created_at, repo_connection_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (report_id, tenant_id, run_id, kind, findings_json, narrative, fingerprint, _now(), repo_connection_id),
    )
    conn.commit()
    return report_id


def get_latest_audit_report(
    conn: sqlite3.Connection,
    kind: str,
    tenant_id: str = "local",
    repo_connection_id: Optional[str] = None,
) -> Optional[dict]:
    """Most recent prior report of the same `kind`, for the delta view — the row a new run
    compares its fingerprint/findings against, never including the run being written now.

    `repo_connection_id` (unit D4, ADR 0073) is an optional additional filter, used only by
    D4's §11 release-sign-off attach lookup — every existing caller (`sre_digest.py`'s
    `kind="compliance"` read) passes no value and keeps today's tenant-only behavior."""
    if repo_connection_id is not None:
        row = conn.execute(
            "SELECT * FROM audit_reports WHERE kind = ? AND tenant_id = ? AND repo_connection_id = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (kind, tenant_id, repo_connection_id),
        ).fetchone()
        return dict(row) if row else None
    row = conn.execute(
        "SELECT * FROM audit_reports WHERE kind = ? AND tenant_id = ? ORDER BY created_at DESC LIMIT 1",
        (kind, tenant_id),
    ).fetchone()
    return dict(row) if row else None


def list_audit_reports(
    conn: sqlite3.Connection, kind: str, tenant_id: str = "local", limit: int = 20
) -> List[dict]:
    """Newest-first reports of one `kind` for a tenant — the report screen's list (phase-b/46)."""
    rows = conn.execute(
        "SELECT * FROM audit_reports WHERE kind = ? AND tenant_id = ? ORDER BY created_at DESC LIMIT ?",
        (kind, tenant_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def get_audit_report(conn: sqlite3.Connection, tenant_id: str, report_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM audit_reports WHERE report_id = ? AND tenant_id = ?", (report_id, tenant_id)
    ).fetchone()
    return dict(row) if row else None


# --- Identity: users, orgs, memberships (Phase D spec 01, task 02) ---------

def get_user_by_oidc_subject(conn: sqlite3.Connection, oidc_subject: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM users WHERE oidc_subject = ?", (oidc_subject,)).fetchone()
    return dict(row) if row else None


def get_user_by_email(conn: sqlite3.Connection, email: str) -> Optional[dict]:
    """Case-insensitive on both sides (VD11) — existing rows predate normalized writes
    (VD12: no backfill), so the query, not the caller, is what makes email matching
    lowercase-invariant everywhere it gates account linking or invite lookup."""
    row = conn.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email,)).fetchone()
    return dict(row) if row else None


def update_user_oidc_subject(conn: sqlite3.Connection, user_id: str, oidc_subject: str) -> None:
    """Re-bind an existing user row to a new OIDC subject. Needed when the identity
    provider changes (the Entra ID -> Auth0 cutover): the same person comes back with a
    different `sub`, and the row must be adopted rather than re-inserted, which would
    violate the UNIQUE constraint on users.email."""
    conn.execute("UPDATE users SET oidc_subject = ? WHERE id = ?", (oidc_subject, user_id))
    conn.commit()


def get_user(conn: sqlite3.Connection, user_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def create_user(
    conn: sqlite3.Connection,
    user_id: str,
    email: str,
    oidc_subject: Optional[str],
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
) -> None:
    conn.execute(
        "INSERT INTO users (id, email, first_name, last_name, oidc_subject, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, email, first_name, last_name, oidc_subject, _now()),
    )
    conn.commit()


def get_user_profile(conn: sqlite3.Connection, user_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT id AS user_id, email, first_name, last_name, job_title FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    return dict(row) if row else None


def update_user_profile(
    conn: sqlite3.Connection,
    user_id: str,
    first_name: Optional[str],
    last_name: Optional[str],
    job_title: Optional[str],
) -> None:
    """Write the caller's own three profile fields; blank strings are stored as NULL."""
    conn.execute(
        "UPDATE users SET first_name = ?, last_name = ?, job_title = ? WHERE id = ?",
        ((first_name or "").strip() or None, (last_name or "").strip() or None, (job_title or "").strip() or None, user_id),
    )
    conn.commit()


def create_org(conn: sqlite3.Connection, org_id: str, name: str) -> None:
    conn.execute("INSERT INTO orgs (id, name, created_at) VALUES (?, ?, ?)", (org_id, name, _now()))
    conn.commit()


def get_org(conn: sqlite3.Connection, org_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM orgs WHERE id = ?", (org_id,)).fetchone()
    return dict(row) if row else None


def list_all_orgs(conn: sqlite3.Connection) -> List[dict]:
    """Every org, platform-wide — used by `doctor`'s hosted-worker credential check
    (ADR 0191 §7), not by any tenant-scoped route."""
    rows = conn.execute("SELECT * FROM orgs ORDER BY created_at").fetchall()
    return [dict(row) for row in rows]


def update_org_name(conn: sqlite3.Connection, org_id: str, name: str) -> bool:
    cur = conn.execute("UPDATE orgs SET name = ? WHERE id = ?", (name, org_id))
    conn.commit()
    return cur.rowcount > 0


def add_org_member(
    conn: sqlite3.Connection, org_id: str, user_id: str, role: str = "member"
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO org_members (org_id, user_id, created_at, role) VALUES (?, ?, ?, ?)",
        (org_id, user_id, _now(), role),
    )
    conn.commit()


def is_org_member(conn: sqlite3.Connection, org_id: str, user_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM org_members WHERE org_id = ? AND user_id = ?", (org_id, user_id)
    ).fetchone()
    return row is not None


def get_org_role(conn: sqlite3.Connection, org_id: str, user_id: str) -> Optional[str]:
    """The caller's role in `org_id` — `'admin'` / `'member'` / `None` if not a member
    (VD4). Analogous single-row lookup to `is_org_member`."""
    row = conn.execute(
        "SELECT role FROM org_members WHERE org_id = ? AND user_id = ?", (org_id, user_id)
    ).fetchone()
    return row["role"] if row else None


def set_org_role(conn: sqlite3.Connection, org_id: str, user_id: str, role: str) -> bool:
    """Set an existing member's role (phase-b/10 unit S1, VD6). Returns `False` if no
    row matched — the target is not a member of this org. Callers guard the last-admin
    case with `count_org_admins` before calling."""
    cur = conn.execute(
        "UPDATE org_members SET role = ? WHERE org_id = ? AND user_id = ?",
        (role, org_id, user_id),
    )
    conn.commit()
    return cur.rowcount > 0


def count_org_admins(conn: sqlite3.Connection, org_id: str) -> int:
    """Number of `admin`-role members in `org_id` (phase-b/10 unit S1). Used to refuse
    demoting or removing the last admin (VD6)."""
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM org_members WHERE org_id = ? AND role = 'admin'",
        (org_id,),
    ).fetchone()
    return row["n"]


def list_org_members(conn: sqlite3.Connection, org_id: str) -> List[dict]:
    rows = conn.execute(
        """
        SELECT u.id AS user_id, u.email, u.first_name, u.last_name, m.created_at AS joined_at, m.role
        FROM org_members m
        JOIN users u ON u.id = m.user_id
        WHERE m.org_id = ?
        ORDER BY m.created_at ASC
        """,
        (org_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def list_orgs_for_user(conn: sqlite3.Connection, user_id: str) -> List[dict]:
    rows = conn.execute(
        """
        SELECT o.* FROM orgs o
        JOIN org_members m ON m.org_id = o.id
        WHERE m.user_id = ?
        ORDER BY m.created_at ASC
        """,
        (user_id,),
    ).fetchall()
    return [dict(row) for row in rows]


# --- Founder links (unit P8, ADR 0091, spec phase-b/36 tasks/02) ------------

def create_founder_link(
    conn: sqlite3.Connection,
    token: str,
    email: str,
    minted_by: str,
    minted_at: str,
    expires_at: str,
) -> None:
    conn.execute(
        "INSERT INTO founder_links (token, email, minted_by, minted_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (token, email, minted_by, minted_at, expires_at),
    )
    conn.commit()


def get_founder_link(conn: sqlite3.Connection, token: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM founder_links WHERE token = ?", (token,)).fetchone()
    return dict(row) if row else None


def consume_founder_link(conn: sqlite3.Connection, token: str, user_id: str, consumed_at: str) -> bool:
    """Marks the token consumed iff it hasn't been already — the `WHERE consumed_at IS
    NULL` is what makes a second consume attempt a no-op rather than a race (VD3).
    Returns `False` if the token was already consumed (or does not exist)."""
    cur = conn.execute(
        "UPDATE founder_links SET consumed_at = ?, consumed_by_user_id = ? "
        "WHERE token = ? AND consumed_at IS NULL",
        (consumed_at, user_id, token),
    )
    conn.commit()
    return cur.rowcount > 0


# --- Repo connections -------------------------------------------------------

def create_repo_connection(
    conn: sqlite3.Connection,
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
    conn.execute(
        """
        INSERT INTO repo_connections
            (id, org_id, provider, remote_url, default_branch, cache_mode, cache_config, github_installation_id, scan_root, created_at, last_verified_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
        """,
        (connection_id, org_id, provider, remote_url, default_branch, cache_mode, cache_config, github_installation_id, scan_root, _now()),
    )
    conn.commit()


def list_repo_connections(conn: sqlite3.Connection, org_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM repo_connections WHERE org_id = ? ORDER BY created_at DESC", (org_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_repo_connection(conn: sqlite3.Connection, org_id: str, connection_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM repo_connections WHERE id = ? AND org_id = ?", (connection_id, org_id)
    ).fetchone()
    return dict(row) if row else None


def delete_repo_connection(
    conn: sqlite3.Connection, org_id: str, connection_id: str, *, product_id: Optional[str] = None
) -> bool:
    # doc_mirror_files' durable-copy custody promise (ADR 0075 Decision 4) is
    # conditional on this cascade — the mirror must not outlive the connection it
    # was mirrored for. Same transaction as the connection delete.
    conn.execute(
        "DELETE FROM doc_mirror_files WHERE repo_connection_id = ? AND tenant_id = ?",
        (connection_id, org_id),
    )
    # ADR 0232 §3: the repo docs (pages + link index) are deleted with the connection, in
    # the same transaction, beside the mirror rows.
    conn.execute(
        "DELETE FROM repo_docs_links WHERE repo_connection_id = ? AND tenant_id = ?",
        (connection_id, org_id),
    )
    conn.execute(
        "DELETE FROM repo_docs_pages WHERE repo_connection_id = ? AND tenant_id = ?",
        (connection_id, org_id),
    )
    # ADR 0261 §5 (spec phase-b/96 VD9): the saved page choices go with the connection.
    conn.execute(
        "DELETE FROM repo_docs_choices WHERE repo_connection_id = ? AND tenant_id = ?",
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
    cur = conn.execute(
        "DELETE FROM repo_connections WHERE id = ? AND org_id = ?", (connection_id, org_id)
    )
    conn.commit()
    return cur.rowcount > 0


def update_repo_connection_onboarding_state(
    conn: sqlite3.Connection, org_id: str, connection_id: str, onboarding_state: str
) -> bool:
    cur = conn.execute(
        "UPDATE repo_connections SET onboarding_state = ? WHERE id = ? AND org_id = ?",
        (onboarding_state, connection_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def update_repo_connection_scan_root(
    conn: sqlite3.Connection, org_id: str, connection_id: str, scan_root: str
) -> bool:
    """G6 Layer 2 — "where does your code live?" from the connect form / checklist."""
    cur = conn.execute(
        "UPDATE repo_connections SET scan_root = ? WHERE id = ? AND org_id = ?",
        (scan_root, connection_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def set_repo_connection_repo_profile(
    conn: sqlite3.Connection,
    org_id: str,
    connection_id: str,
    content: Optional[str],
    version: Optional[str] = None,
) -> bool:
    """The repo profile body on a connection (unit D9, ADR 0096 §1 — the connection's prior
    "product rules override" column renamed and retargeted). `version` is the content hash
    of `content`, populated from `tasks/04` onward; a `None` here leaves the stored version
    untouched."""
    if version is None:
        cur = conn.execute(
            "UPDATE repo_connections SET repo_profile = ? WHERE id = ? AND org_id = ?",
            (content, connection_id, org_id),
        )
    else:
        cur = conn.execute(
            "UPDATE repo_connections SET repo_profile = ?, repo_profile_version = ? "
            "WHERE id = ? AND org_id = ?",
            (content, version, connection_id, org_id),
        )
    conn.commit()
    return cur.rowcount > 0


def get_repo_connection_repo_profile(
    conn: sqlite3.Connection, org_id: str, connection_id: str
) -> Optional[dict]:
    """`{"repo_profile": <body|None>, "repo_profile_version": <hash|None>}` for a
    connection, or `None` if the connection does not exist (unit D9, ADR 0096 §1)."""
    row = conn.execute(
        "SELECT repo_profile, repo_profile_version FROM repo_connections "
        "WHERE id = ? AND org_id = ?",
        (connection_id, org_id),
    ).fetchone()
    if row is None:
        return None
    return {"repo_profile": row[0], "repo_profile_version": row[1]}


def find_repo_connections_by_remote_url(conn: sqlite3.Connection, remote_urls: List[str]) -> List[dict]:
    """Cross-org lookup used only by `GitHubWebhookHandler` (phase-d/06 task 02, Step 8):
    a push event carries no `org_id`, so matching has to go by `remote_url` against every
    connection that could plausibly refer to the same repo (caller passes the small set of
    URL-form variants, e.g. `https://...`, `https://....git`, `git@...:...`)."""
    if not remote_urls:
        return []
    placeholders = ",".join("?" for _ in remote_urls)
    rows = conn.execute(
        f"SELECT * FROM repo_connections WHERE remote_url IN ({placeholders})", remote_urls
    ).fetchall()
    return [dict(row) for row in rows]


def record_repo_connection_push_seen(conn: sqlite3.Connection, org_id: str, connection_id: str) -> bool:
    cur = conn.execute(
        "UPDATE repo_connections SET last_push_seen_at = ? WHERE id = ? AND org_id = ?",
        (_now(), connection_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def record_repo_connection_reindexed(conn: sqlite3.Connection, org_id: str, connection_id: str) -> bool:
    cur = conn.execute(
        "UPDATE repo_connections SET last_reindexed_at = ? WHERE id = ? AND org_id = ?",
        (_now(), connection_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def set_repo_connection_default_branch_if_empty(
    conn: sqlite3.Connection, org_id: str, connection_id: str, branch: str
) -> bool:
    """phase-b/40 VD3: onboarding records the checkout's HEAD branch once. A branch already
    set (from the connect form or an earlier onboard) is never overwritten."""
    cur = conn.execute(
        "UPDATE repo_connections SET default_branch = ? "
        "WHERE id = ? AND org_id = ? AND (default_branch IS NULL OR default_branch = '')",
        (branch, connection_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def set_repo_connection_github_installation_id(
    conn: sqlite3.Connection, org_id: str, connection_id: str, github_installation_id: Optional[int]
) -> bool:
    """unit X1 / ADR 0127 §2: the connection's own GitHub App install. Written only by the
    install callback; `None` returns the connection to the org-level fallback."""
    cur = conn.execute(
        "UPDATE repo_connections SET github_installation_id = ? WHERE id = ? AND org_id = ?",
        (github_installation_id, connection_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


# --- Feature Dossiers (Phase D spec 06 task 02, D5/ADR 0022) ----------------

DOSSIER_SECTIONS = ("01", "03", "12", "11", "10")


def create_dossier(
    conn: sqlite3.Connection,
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
    """A dossier is a change proposal against **the product's** baseline (unit D8,
    ADR 0094 §2) — `product_id` is `product_profiles.id`, resolved by the caller through
    `get_or_create_org_product_profile`. It is no longer keyed by a repo connection;
    it may still *reference* connections through `block_realizations` / `packets`.

    **Unit D15 (ADR 0104 §1/§2, spec phase-d/23 `tasks/02`):** `work_kind` /
    `request_text` / `requested_by` are the work request — all three keyword-only and
    `None`-default so every pre-existing caller keeps working unchanged. `NULL` for a
    dossier that predates this task or is opened by an ingress with no human-set kind yet
    (ADR 0104 §1/VD4) — never backfilled."""
    sections = {section: "unstarted" for section in DOSSIER_SECTIONS}
    conn.execute(
        """
        INSERT INTO dossiers
            (id, tenant_id, product_id, pr_url, status, primary_run_id, sections_json,
             claims_json, opened_at, closed_at, work_kind, request_text, requested_by, title)
        VALUES (?, ?, ?, ?, 'open', NULL, ?, '{}', ?, NULL, ?, ?, ?, ?)
        """,
        (dossier_id, org_id, product_id, pr_url, json.dumps(sections), _now(),
         work_kind, request_text, requested_by, title),
    )
    conn.commit()


def get_dossier(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM dossiers WHERE id = ? AND tenant_id = ?", (dossier_id, org_id)
    ).fetchone()
    return dict(row) if row else None


def get_dossier_by_run_id(conn: sqlite3.Connection, org_id: str, run_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM dossiers WHERE primary_run_id = ? AND tenant_id = ?", (run_id, org_id)
    ).fetchone()
    return dict(row) if row else None


def get_dossiers_by_run_ids(conn: sqlite3.Connection, org_id: str, run_ids: List[str]) -> dict:
    """Batch form of `get_dossier_by_run_id`, keyed by `primary_run_id` — used by
    `_helpers.annotate_request` to turn its per-row lookups into one query."""
    if not run_ids:
        return {}
    placeholders = ",".join("?" for _ in run_ids)
    rows = conn.execute(
        f"SELECT * FROM dossiers WHERE tenant_id = ? AND primary_run_id IN ({placeholders})",
        [org_id, *run_ids],
    ).fetchall()
    return {row["primary_run_id"]: dict(row) for row in rows}


def get_dossiers_by_ids(conn: sqlite3.Connection, org_id: str, dossier_ids: List[str]) -> dict:
    """Batch form of `get_dossier`, keyed by `id` — see `get_dossiers_by_run_ids`."""
    if not dossier_ids:
        return {}
    placeholders = ",".join("?" for _ in dossier_ids)
    rows = conn.execute(
        f"SELECT * FROM dossiers WHERE tenant_id = ? AND id IN ({placeholders})",
        [org_id, *dossier_ids],
    ).fetchall()
    return {row["id"]: dict(row) for row in rows}


def list_dossiers_for_product(
    conn: sqlite3.Connection, org_id: str, product_id: str, *, status: Optional[str] = None
) -> List[dict]:
    """Every dossier scoped to one product (unit D8, `tasks/09` — the benchmark window is
    this product's closed dossiers). `status='closed'` narrows to the closed set."""
    sql = "SELECT * FROM dossiers WHERE tenant_id = ? AND product_id = ?"
    params: list = [org_id, product_id]
    if status is not None:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY opened_at DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def list_open_dossiers(conn: sqlite3.Connection, org_id: str) -> List[dict]:
    """Every still-open request of the org, newest first — the Inbox's in-progress rows."""
    rows = conn.execute(
        "SELECT * FROM dossiers WHERE tenant_id = ? AND status = 'open' ORDER BY opened_at DESC",
        (org_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def set_dossier_primary_run_id(conn: sqlite3.Connection, org_id: str, dossier_id: str, run_id: str) -> bool:
    cur = conn.execute(
        "UPDATE dossiers SET primary_run_id = ? WHERE id = ? AND tenant_id = ?",
        (run_id, dossier_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def update_dossier_sections(conn: sqlite3.Connection, org_id: str, dossier_id: str, sections: dict) -> bool:
    cur = conn.execute(
        "UPDATE dossiers SET sections_json = ? WHERE id = ? AND tenant_id = ?",
        (json.dumps(sections), dossier_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def update_dossier_claims(conn: sqlite3.Connection, org_id: str, dossier_id: str, claims: dict) -> bool:
    cur = conn.execute(
        "UPDATE dossiers SET claims_json = ? WHERE id = ? AND tenant_id = ?",
        (json.dumps(claims), dossier_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def set_dossier_title(conn: sqlite3.Connection, org_id: str, dossier_id: str, title: str) -> bool:
    """Spec phase-b/55 (ADR 0183): the request's system-written heading. Writes only a
    still-open dossier — a closed one is never touched; intake and the `open-dossier`
    job / level-1 kind correction are the only writers."""
    cur = conn.execute(
        "UPDATE dossiers SET title = ? WHERE id = ? AND tenant_id = ? AND status = 'open'",
        (title, dossier_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def update_dossier_work_kind(conn: sqlite3.Connection, org_id: str, dossier_id: str, work_kind: str) -> bool:
    """unit D15 (ADR 0104 §5, spec phase-d/23 `tasks/03` step 7): the level-1 signer may
    correct the requester's kind label on approval; this writes the corrected value
    directly onto `dossiers.work_kind`. A correction never re-runs
    `compute_required_personas` (ADR 0015) — it edits the ratified answer, the same as an
    edited persona set already does."""
    cur = conn.execute(
        "UPDATE dossiers SET work_kind = ? WHERE id = ? AND tenant_id = ?",
        (work_kind, dossier_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def update_dossier_pr_url(
    conn: sqlite3.Connection, run_id: Optional[str], dossier_id: str, pr_url: Optional[str],
    tenant_id: Optional[str] = None,
) -> bool:
    """ADR 0216 Correction 2026-09-27 (owner ruling 2026-09-27, option a): `dossiers.pr_url`
    was write-once at `create_dossier`, so a non-PR-originated request's build never had
    its own PR recorded on the dossier — `section_artifact_ready`'s `implementation` and
    `verification` checks read `dossier.get("pr_url")` and could never pass. `cmd_build`
    calls this once its own PR exists, resolving the tenant from the run the same way
    `create_ui_review_approval`/`create_approval` already do (`_run_tenant_id` —
    `cmd_build` has no `--org-id`), so it overwrites whatever `pr_url` the dossier started
    with with the build's actual PR. `tenant_id` overrides the run-derived tenant — a
    hand-set link (`PUT /api/dossiers/{id}/pr-url`) has no run."""
    tenant_id = tenant_id or _run_tenant_id(conn, run_id)
    cur = conn.execute(
        "UPDATE dossiers SET pr_url = ? WHERE id = ? AND tenant_id = ?",
        (pr_url, dossier_id, tenant_id),
    )
    conn.commit()
    return cur.rowcount > 0


def get_dossier_feature_brief(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> Optional[dict]:
    """unit U15 (ADR 0194 §1): the living, dossier-scoped context document. A missing row
    or a corrupt column is never an error into a render — both return `None`."""
    row = conn.execute(
        "SELECT feature_brief_json FROM dossiers WHERE id = ? AND tenant_id = ?",
        (dossier_id, org_id),
    ).fetchone()
    if not row or not row["feature_brief_json"]:
        return None
    try:
        return json.loads(row["feature_brief_json"])
    except (TypeError, ValueError):
        return None


def set_dossier_feature_brief(conn: sqlite3.Connection, org_id: str, dossier_id: str, brief: dict) -> bool:
    """unit U15 (ADR 0194 §1): the intake draft write (v1). Later gates append through
    `append_dossier_feature_brief` — this setter is never called after intake."""
    cur = conn.execute(
        "UPDATE dossiers SET feature_brief_json = ? WHERE id = ? AND tenant_id = ?",
        (json.dumps(brief), dossier_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def append_dossier_feature_brief(
    conn: sqlite3.Connection, org_id: str, dossier_id: str, entry: dict
) -> Optional[dict]:
    """unit U15 (ADR 0195 §1): a guarded read-modify-write. Refuses a missing brief (an
    intake failure is not healed by a later append — returns `None` without writing);
    bumps `version`, stamps `appended_at` when absent, appends `entry` to `appends[]`.
    Structurally rare concurrent writers (ADR 0185: one live step per request) — insurance,
    not enforcement — so a lost race retries once against the freshly-read row, then
    surfaces `None` rather than blocking or raising into the caller's resolve path."""
    for _attempt in range(2):
        row = conn.execute(
            "SELECT feature_brief_json FROM dossiers WHERE id = ? AND tenant_id = ?",
            (dossier_id, org_id),
        ).fetchone()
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
        cur = conn.execute(
            "UPDATE dossiers SET feature_brief_json = ? "
            "WHERE id = ? AND tenant_id = ? AND feature_brief_json = ?",
            (json.dumps(brief), dossier_id, org_id, raw),
        )
        conn.commit()
        if cur.rowcount > 0:
            return brief
    return None


def close_dossier(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> bool:
    cur = conn.execute(
        "UPDATE dossiers SET status = 'closed', closed_at = ? WHERE id = ? AND tenant_id = ?",
        (_now(), dossier_id, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


# --- Persona auto-coverage delegations (unit S6, ADR 0053 §2) --------------

def set_persona_delegation(
    conn: sqlite3.Connection,
    dossier_id: str,
    persona: str,
    enabled_by: str,
    enabled_at: str,
    model_ref: Optional[str] = None,
) -> None:
    """Upsert the `(dossier_id, persona)` auto delegation. Re-enabling an
    already-auto persona overwrites `enabled_by` / `enabled_at` / `model_ref`."""
    conn.execute(
        """
        INSERT INTO dossier_persona_delegations
            (dossier_id, persona, enabled_by, enabled_at, model_ref)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(dossier_id, persona) DO UPDATE SET
            enabled_by = excluded.enabled_by,
            enabled_at = excluded.enabled_at,
            model_ref = excluded.model_ref
        """,
        (dossier_id, persona, enabled_by, enabled_at, model_ref),
    )
    conn.commit()


def delete_persona_delegation(conn: sqlite3.Connection, dossier_id: str, persona: str) -> bool:
    """Delete the delegation row. Returns True if a row was removed, False if none existed."""
    cur = conn.execute(
        "DELETE FROM dossier_persona_delegations WHERE dossier_id = ? AND persona = ?",
        (dossier_id, persona),
    )
    conn.commit()
    return cur.rowcount > 0


def list_persona_delegations(conn: sqlite3.Connection, dossier_id: str) -> List[dict]:
    """All auto delegations for a dossier:
    `[{persona, enabled_by, enabled_at, model_ref}, ...]`."""
    rows = conn.execute(
        "SELECT persona, enabled_by, enabled_at, model_ref "
        "FROM dossier_persona_delegations WHERE dossier_id = ? ORDER BY persona",
        (dossier_id,),
    ).fetchall()
    return [dict(row) for row in rows]


# --- Org-scoped persona slots (unit R7, ADR 0063) ------------------------

def set_org_persona(
    conn: sqlite3.Connection,
    org_id: str,
    persona: str,
    user_id: str,
    assigned_by: Optional[str] = None,
    assigned_at: Optional[str] = None,
) -> None:
    """Upsert the `(org_id, persona)` slot. Reassigning is an admin act, not a conflict —
    it overwrites `user_id` / `assigned_by` / `assigned_at`."""
    conn.execute(
        """
        INSERT INTO org_personas (org_id, persona, user_id, assigned_by, assigned_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(org_id, persona) DO UPDATE SET
            user_id = excluded.user_id,
            assigned_by = excluded.assigned_by,
            assigned_at = excluded.assigned_at
        """,
        (org_id, persona, user_id, assigned_by, assigned_at or _now()),
    )
    conn.commit()


def get_org_persona(conn: sqlite3.Connection, org_id: str, persona: str) -> Optional[dict]:
    """The `(org_id, persona)` slot as `{persona, user_id, assigned_by, assigned_at}`, or
    `None` if unassigned."""
    row = conn.execute(
        "SELECT persona, user_id, assigned_by, assigned_at "
        "FROM org_personas WHERE org_id = ? AND persona = ?",
        (org_id, persona),
    ).fetchone()
    return dict(row) if row else None


def list_org_personas(conn: sqlite3.Connection, org_id: str) -> List[dict]:
    """Every org-level persona slot for `org_id`, ordered by persona."""
    rows = conn.execute(
        "SELECT persona, user_id, assigned_by, assigned_at "
        "FROM org_personas WHERE org_id = ? ORDER BY persona",
        (org_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def reassign_pending_cloud_change_approvals(
    conn: sqlite3.Connection, org_id: str, user_id: str
) -> None:
    """Re-point every still-pending `cloud_change` approval in `org_id` to `user_id` —
    called after an admin (re)assigns the org's SRE/Ops slot (ADR 0063 §2). The
    `status = 'pending'` clause is load-bearing (same reasoning as
    `set_pending_approvals_assignee`)."""
    conn.execute(
        "UPDATE approvals SET assigned_to = ? "
        "WHERE tenant_id = ? AND type = 'cloud_change' AND status = 'pending'",
        (user_id, org_id),
    )
    conn.commit()


# --- Per-org runtime routing config (unit P7, ADR 0065) ------------------

def get_org_runtime_config(conn: sqlite3.Connection, org_id: str) -> Optional[dict]:
    """The hosted-DB runtime routing config for one org (`org_id ≡ tenant_id`, ADR 0065),
    or `None` if an admin has not filled it in yet. Every binding field is an ADR 0015
    *reference*, never a resolved secret."""
    row = conn.execute(
        "SELECT org_id, cloud_provider, key_vault_uri, "
        "secrets_manager_arn, secret_manager_project, github_installation_id, "
        "ado_organization, ado_project, updated_at, updated_by, expected_repo_count "
        "FROM org_runtime_config WHERE org_id = ?",
        (org_id,),
    ).fetchone()
    return dict(row) if row else None


def set_org_expected_repo_count(
    conn: sqlite3.Connection, org_id: str, expected_repo_count: int, updated_by: Optional[str] = None
) -> None:
    """Set `expected_repo_count` alone (unit U3, ADR 0139 VD1) — its own write path,
    deliberately not routed through `upsert_org_runtime_config`'s full-replace shape:
    the cloud runtime-config form submits its whole body without this field, and a
    full replace would null it out on every unrelated save. Creates the row (with the
    table's other defaults) if this org has never configured runtime routing."""
    now = _now()
    conn.execute(
        """
        INSERT INTO org_runtime_config (org_id, updated_at, updated_by, expected_repo_count)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(org_id) DO UPDATE SET
            expected_repo_count = excluded.expected_repo_count,
            updated_at = excluded.updated_at,
            updated_by = excluded.updated_by
        """,
        (org_id, now, updated_by, expected_repo_count),
    )
    conn.commit()


def upsert_org_runtime_config(
    conn: sqlite3.Connection,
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
    conn.execute(
        """
        INSERT INTO org_runtime_config
            (org_id, cloud_provider, key_vault_uri,
             secrets_manager_arn, secret_manager_project, github_installation_id,
             ado_organization, ado_project, updated_at, updated_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(org_id) DO UPDATE SET
            cloud_provider = excluded.cloud_provider,
            key_vault_uri = excluded.key_vault_uri,
            secrets_manager_arn = excluded.secrets_manager_arn,
            secret_manager_project = excluded.secret_manager_project,
            github_installation_id = excluded.github_installation_id,
            ado_organization = excluded.ado_organization,
            ado_project = excluded.ado_project,
            updated_at = excluded.updated_at,
            updated_by = excluded.updated_by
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

# Columns stored as JSON text (ADR 0081 §1) — deserialized on every read so a caller
# never sees a JSON string where it expects a list.
_CLOUD_GRANT_JSON_COLUMNS = ("validation_checks", "validation_warnings", "write_capable_roles")


def _deserialize_cloud_grant(row: dict) -> dict:
    for col in _CLOUD_GRANT_JSON_COLUMNS:
        raw = row.get(col)
        row[col] = json.loads(raw) if raw else []
    return row


def get_org_cloud_grant(conn: sqlite3.Connection, org_id: str, cloud: str) -> Optional[dict]:
    """One org's grant for one cloud, or `None` if they have not connected it. Every
    per-cloud column is a **reference**, never a credential — under ADR 0078 there is no
    customer credential in existence to store. A grant validated before migration 0033
    (or never validated) returns empty evidence lists, never `None` masquerading as one
    (tasks/01 Step 2)."""
    row = conn.execute(
        f"SELECT {_CLOUD_GRANT_COLUMNS} FROM org_cloud_grants WHERE org_id = ? AND cloud = ?",
        (org_id, cloud),
    ).fetchone()
    return _deserialize_cloud_grant(dict(row)) if row else None


def list_org_cloud_grants(conn: sqlite3.Connection, org_id: str) -> List[dict]:
    """Every cloud this org has connected. An org may hold grants for more than one cloud
    at once (ADR 0036 — all three are first-class)."""
    rows = conn.execute(
        f"SELECT {_CLOUD_GRANT_COLUMNS} FROM org_cloud_grants WHERE org_id = ? ORDER BY cloud",
        (org_id,),
    ).fetchall()
    return [_deserialize_cloud_grant(dict(r)) for r in rows]


def count_other_active_cloud_grants_by_tenant(
    conn: sqlite3.Connection, org_id: str, cloud: str, tenant_id: str
) -> int:
    """How many **other** orgs hold an `active` grant for `cloud` against `tenant_id` —
    a count only, never their id or name (VD5, unit R17 tasks/03). Generalized on
    `cloud`/`tenant_id` rather than hardcoded to Azure: the query has no azure-specific
    SQL, only an azure-specific caller today (Azure is the only cloud that stores a
    shared-tenant identifier a second org can collide on)."""
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM org_cloud_grants "
        "WHERE cloud = ? AND azure_tenant_id = ? AND org_id != ? AND status = 'active'",
        (cloud, tenant_id, org_id),
    ).fetchone()
    return int(row["n"]) if row else 0


def upsert_org_cloud_grant(
    conn: sqlite3.Connection,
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
    """Create or replace the `(org_id, cloud)` grant.

    **`audience`, `external_id` and `created_at` are minted once and never replaced** — on
    conflict the stored values win, whatever the caller passes. VD6 is explicit that there
    is no rotate-in-place path: rotating an audience means creating a new grant. Everything
    else is a full replace of what the caller supplies, so the API read-merge-writes.

    Validation state is deliberately **not** settable here — `set_org_cloud_grant_validation`
    owns it, so the validator never has to replace a whole row to record a result.
    """
    conn.execute(
        """
        INSERT INTO org_cloud_grants
            (org_id, cloud, audience, external_id, feature_scopes, aws_role_arn,
             gcp_workload_identity_provider, gcp_service_account_email, azure_tenant_id,
             azure_consent_status, azure_subscription_id, azure_resource_group,
             azure_log_analytics_workspace_id, preflight_can_create_identity, aws_regions,
             status, last_validated_at, last_error, created_at, updated_at, updated_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)
        ON CONFLICT(org_id, cloud) DO UPDATE SET
            feature_scopes = excluded.feature_scopes,
            aws_role_arn = excluded.aws_role_arn,
            gcp_workload_identity_provider = excluded.gcp_workload_identity_provider,
            gcp_service_account_email = excluded.gcp_service_account_email,
            azure_tenant_id = excluded.azure_tenant_id,
            azure_consent_status = excluded.azure_consent_status,
            azure_subscription_id = excluded.azure_subscription_id,
            azure_resource_group = excluded.azure_resource_group,
            azure_log_analytics_workspace_id = excluded.azure_log_analytics_workspace_id,
            preflight_can_create_identity = excluded.preflight_can_create_identity,
            aws_regions = excluded.aws_regions,
            status = excluded.status,
            updated_at = excluded.updated_at,
            updated_by = excluded.updated_by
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
    conn: sqlite3.Connection,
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
    """Record what the connect-time validator found (VD5). Its own setter so `tasks/02`-`04`
    never replace a whole row to write a result. `status == "active"` is set **here and
    only here** — never by an admin's claim that they consented (VD4).

    `last_check_attempted_at` moves on every call, `check_failed` included — it is "we last
    tried at this time." `last_validated_at` and the evidence columns move only when
    `checks` is not `None`, i.e. the customer's cloud actually answered (VD3, ADR 0081 §2):
    a `check_failed` write passes `checks=None` and leaves yesterday's evidence, dated,
    exactly where it was. Passing `checks=[]` (an empty but real outcome) still overwrites —
    only `None` means "this call carries no evidence."""
    now = _now()
    if checks is None:
        cur = conn.execute(
            "UPDATE org_cloud_grants SET status = ?, last_error = ?, "
            "validation_raw_error = ?, last_check_attempted_at = ?, updated_at = ? "
            "WHERE org_id = ? AND cloud = ?",
            (status, last_error, raw_error, now, now, org_id, cloud),
        )
    else:
        cur = conn.execute(
            "UPDATE org_cloud_grants SET status = ?, last_error = ?, last_validated_at = ?, "
            "last_check_attempted_at = ?, validation_checks = ?, validation_warnings = ?, "
            "write_capable_roles = ?, validation_failure_class = ?, validation_raw_error = ?, "
            "validated_by = ?, updated_at = ? WHERE org_id = ? AND cloud = ?",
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
    conn.commit()
    return cur.rowcount > 0


def set_org_cloud_grant_status(
    conn: sqlite3.Connection, org_id: str, cloud: str, status: str, updated_by: Optional[str] = None
) -> bool:
    """Lifecycle status only — no validation evidence touched (unit R15 `tasks/03`, T2).
    Distinct from `set_org_cloud_grant_validation`, which owns the evidence columns: a T2
    re-render did not run a live check, so writing through that function would fabricate an
    evidence row. `audience` and `external_id` are untouched by construction — this
    function has no parameter for them (Step 3: never re-minted)."""
    cur = conn.execute(
        "UPDATE org_cloud_grants SET status = ?, updated_at = ?, updated_by = ? "
        "WHERE org_id = ? AND cloud = ?",
        (status, _now(), updated_by, org_id, cloud),
    )
    conn.commit()
    return cur.rowcount > 0


def delete_org_cloud_grant(conn: sqlite3.Connection, org_id: str, cloud: str) -> bool:
    """Forget our record of the grant. **This revokes nothing in the customer's account** —
    only they can delete the IAM role / WIF provider / enterprise application, and the
    delete path must tell them so (VD7)."""
    cur = conn.execute(
        "DELETE FROM org_cloud_grants WHERE org_id = ? AND cloud = ?", (org_id, cloud)
    )
    conn.commit()
    return cur.rowcount > 0


# --- The delegated cloud step (unit R14, spec phase-b/32 tasks/02, ADR 0082 §3) ----------
#
# The one active delegation link per grant, stored on the grant row so the wait state the
# issuing admin sees is derived from the row like every other step (spec VD1). Its own
# setters — like `set_org_cloud_grant_validation` — so a delegation write never replaces a
# whole row, and `audience` / `external_id` are in none of these statements and never
# change (spec VD2).


def set_org_cloud_grant_delegation(
    conn: sqlite3.Connection,
    org_id: str,
    cloud: str,
    *,
    jti: str,
    recipient: Optional[str],
    issued_by: Optional[str],
    issued_at: str,
    expires_at: str,
) -> bool:
    """Issue — or re-issue — the delegation link for this grant. Writes a fresh `jti`,
    which is what invalidates any previous link (the enforcement check matches the token's
    `jti` against this column), and clears `opened_at` / `revoked_at` for the new link."""
    now = _now()
    cur = conn.execute(
        "UPDATE org_cloud_grants SET delegation_jti = ?, delegation_recipient = ?, "
        "delegation_issued_by = ?, delegation_issued_at = ?, delegation_expires_at = ?, "
        "delegation_opened_at = NULL, delegation_revoked_at = NULL, updated_at = ? "
        "WHERE org_id = ? AND cloud = ?",
        (jti, recipient, issued_by, issued_at, expires_at, now, org_id, cloud),
    )
    conn.commit()
    return cur.rowcount > 0


def mark_org_cloud_grant_delegation_opened(
    conn: sqlite3.Connection, org_id: str, cloud: str
) -> None:
    """Record the first time the recipient loaded the grant under the link. Only sets it
    while still NULL, so the wait state shows first-open, not last-open."""
    conn.execute(
        "UPDATE org_cloud_grants SET delegation_opened_at = ? "
        "WHERE org_id = ? AND cloud = ? AND delegation_opened_at IS NULL",
        (_now(), org_id, cloud),
    )
    conn.commit()


def revoke_org_cloud_grant_delegation(
    conn: sqlite3.Connection, org_id: str, cloud: str
) -> bool:
    """Revoke immediately. Clears `delegation_jti` so the next request under the old token
    fails the row match within the same request cycle, and stamps `delegation_revoked_at`
    for the wait state. Returns False when there was no active link to revoke."""
    now = _now()
    cur = conn.execute(
        "UPDATE org_cloud_grants SET delegation_revoked_at = ?, delegation_jti = NULL, "
        "updated_at = ? WHERE org_id = ? AND cloud = ? AND delegation_jti IS NOT NULL",
        (now, now, org_id, cloud),
    )
    conn.commit()
    return cur.rowcount > 0


def find_org_id_by_repo_full_name(conn: sqlite3.Connection, full_name: str) -> Optional[str]:
    """`owner/repo` → the `org_id` of a `repo_connections` row whose `remote_url` refers
    to it (unit P7 task 02 — the hosted `TenantRegistry.lookup_by_repo`). Cross-org, like
    `find_repo_connections_by_remote_url`; matches the URL forms onboarding stores
    (`https://…/owner/repo`, `…/owner/repo.git`, `git@…:owner/repo(.git)`)."""
    if not full_name or "/" not in full_name:
        return None
    row = conn.execute(
        "SELECT org_id FROM repo_connections "
        "WHERE remote_url LIKE ? OR remote_url LIKE ? "
        "ORDER BY created_at DESC LIMIT 1",
        (f"%{full_name}", f"%{full_name}.git"),
    ).fetchone()
    return row["org_id"] if row else None


def find_org_id_by_installation_id(conn: sqlite3.Connection, installation_id: int) -> Optional[str]:
    """GitHub App installation id → `org_id`, off the `org_runtime_config` store (unit P7
    task 02 — the hosted `TenantRegistry.lookup_by_installation`)."""
    row = conn.execute(
        "SELECT org_id FROM org_runtime_config WHERE github_installation_id = ? LIMIT 1",
        (installation_id,),
    ).fetchone()
    return row["org_id"] if row else None


# --- Recommendations (unit S4, ADR 0062) ----------------------------------

def create_recommendation(
    conn: sqlite3.Connection,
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
    conn.execute(
        """
        INSERT INTO recommendations
            (id, approval_id, tenant_id, author_user_id, author_email, body, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (rec_id, approval_id, tenant_id, author_user_id, author_email, body, _now()),
    )
    conn.commit()
    return rec_id


def list_recommendations(conn: sqlite3.Connection, approval_id: str) -> List[dict]:
    """All recommendations on one decision, oldest first."""
    rows = conn.execute(
        "SELECT id, approval_id, tenant_id, author_user_id, author_email, body, created_at "
        "FROM recommendations WHERE approval_id = ? ORDER BY created_at",
        (approval_id,),
    ).fetchall()
    return [dict(row) for row in rows]


# --- Dossier learnings (unit U12, ADR 0189) -------------------------------
# Append-only: there is deliberately no update or delete helper for this table.

_DOSSIER_LEARNING_COLUMNS = (
    "id, dossier_id, tenant_id, origin_kind, origin_type, origin_id, event, text, "
    "author_persona, author_user_id, created_at, visibility"
)


def create_dossier_learning(
    conn: sqlite3.Connection,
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
    conn.execute(
        f"INSERT INTO dossier_learnings ({_DOSSIER_LEARNING_COLUMNS}) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (learning_id, dossier_id, org_id, origin_kind, origin_type, origin_id, event, text,
         author_persona, author_user_id, _now(), visibility),
    )
    conn.commit()
    return learning_id


def list_dossier_learnings(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> List[dict]:
    """A request's ledger, newest first."""
    rows = conn.execute(
        f"SELECT {_DOSSIER_LEARNING_COLUMNS} FROM dossier_learnings "
        "WHERE tenant_id = ? AND dossier_id = ? ORDER BY created_at DESC, rowid DESC",
        (org_id, dossier_id),
    ).fetchall()
    return [dict(row) for row in rows]


# --- Dossier session notes (ADR 0227) -------------------------------------------------

_DOSSIER_NOTE_COLUMNS = (
    "id, tenant_id, dossier_id, author_user_id, author_email, auth_source, kind, text, created_at"
)


def create_dossier_note(
    conn: sqlite3.Connection,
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
    conn.execute(
        f"INSERT INTO dossier_notes ({_DOSSIER_NOTE_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (note_id, org_id, dossier_id, author_user_id, author_email, auth_source, kind, text, _now()),
    )
    conn.commit()
    row = conn.execute(
        f"SELECT {_DOSSIER_NOTE_COLUMNS} FROM dossier_notes WHERE id = ?", (note_id,)
    ).fetchone()
    return dict(row)


def list_dossier_notes(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> List[dict]:
    """A request's session notes, oldest first."""
    rows = conn.execute(
        f"SELECT {_DOSSIER_NOTE_COLUMNS} FROM dossier_notes "
        "WHERE tenant_id = ? AND dossier_id = ? ORDER BY created_at ASC, rowid ASC",
        (org_id, dossier_id),
    ).fetchall()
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
    conn: sqlite3.Connection,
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
    (migration `0036`). The connector remediation pass (ADR 0083) is the first such caller;
    it holds no DB handle, so `agent_monitoring/api.py` writes this after the pass returns.
    Every metric is nullable — a knowledge-base hit has no tokens and no cost, and `NULL`
    means "not captured", never `0` (P6 / ADR 0046 §1)."""
    row_id = str(uuid.uuid4())
    conn.execute(
        f"""
        INSERT INTO model_pass_telemetry ({", ".join(_MODEL_PASS_TELEMETRY_COLUMNS)})
        VALUES ({", ".join("?" for _ in _MODEL_PASS_TELEMETRY_COLUMNS)})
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


def list_model_pass_telemetry(
    conn: sqlite3.Connection, tenant_id: Optional[str] = None, limit: int = 100
) -> List[dict]:
    """Telemetry rows, newest first. `tenant_id=None` returns every tenant's rows."""
    if tenant_id is None:
        rows = conn.execute(
            "SELECT * FROM model_pass_telemetry ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM model_pass_telemetry WHERE tenant_id = ? ORDER BY created_at DESC LIMIT ?",
            (tenant_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


# --- Connector remediation cache (unit R15, spec phase-b/33 tasks/02, VD8) -------------
#
# Org-wide, keyed by `(failure_class, signature)` — never `tenant_id`. Everything written
# here has already passed `agent_core/connector_remediation.py`'s redaction boundary; this
# module only stores and retrieves.


def get_remediation_cache_entry(
    conn: sqlite3.Connection, failure_class: str, signature: str
) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM connector_remediation_cache WHERE failure_class = ? AND signature = ?",
        (failure_class, signature),
    ).fetchone()
    return dict(row) if row else None


def set_remediation_cache_entry(
    conn: sqlite3.Connection,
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
    conn.execute(
        """
        INSERT INTO connector_remediation_cache
            (failure_class, signature, explanation, command, retry, redacted_query,
             learned_from, learned_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(failure_class, signature) DO UPDATE SET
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


def delete_remediation_cache_entry(conn: sqlite3.Connection, failure_class: str, signature: str) -> bool:
    """Remove one entry — the "found and removed" half of Step 4 / Criterion 9."""
    cur = conn.execute(
        "DELETE FROM connector_remediation_cache WHERE failure_class = ? AND signature = ?",
        (failure_class, signature),
    )
    conn.commit()
    return cur.rowcount > 0


def list_remediation_cache_entries(conn: sqlite3.Connection, limit: int = 200) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM connector_remediation_cache ORDER BY learned_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


# --- T3 escalation dedup and rate limit (unit R15, spec phase-b/33 tasks/03, VD10) -----
#
# Additive query functions only — no new table, no new approval type. Dedup and the rate
# limit both need visibility **across every org** (Review Note 7: a provider change breaks
# everyone at once), unlike every other approval query in this module, which is
# `tenant_id`-scoped by design. The signature is embedded in `patch_data` as JSON (the
# `create_patch_approval` precedent ADR 0064 already cites) — a `LIKE` match on its
# rendered form is a small, honest cost for staying inside "no migration" (VD9).


def find_open_connector_escalation(conn: sqlite3.Connection, signature: str) -> Optional[dict]:
    """The open (`pending`) `pr_review` escalation for this failure signature, if any, from
    **any** org — "one signature, one open escalation, however many orgs hit it"
    (Criterion 7). `None` once it resolves (approved or rejected), so a genuinely new
    occurrence after a prior one closed opens a fresh escalation rather than being
    suppressed forever."""
    signature_needle = f'%"signature": "{signature}"%'
    row = conn.execute(
        "SELECT * FROM approvals WHERE type = 'pr_review' AND status = 'pending' "
        "AND patch_data LIKE '%\"source\": \"connector_remediation_escalation\"%' "
        "AND patch_data LIKE ? ORDER BY created_at ASC LIMIT 1",
        (signature_needle,),
    ).fetchone()
    return dict(row) if row else None


def count_recent_connector_escalations(conn: sqlite3.Connection, since_iso: str) -> int:
    """How many T3 escalations (any signature, any org) were opened at or after
    `since_iso` — the rate-limit backstop (Step 6, Criterion 8), independent of dedup."""
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM approvals WHERE type = 'pr_review' AND created_at >= ? "
        "AND patch_data LIKE '%\"source\": \"connector_remediation_escalation\"%'",
        (since_iso,),
    ).fetchone()
    return int(row["c"]) if row else 0


# --- Baseline sections (unit D1, ADR 0047) ---------------------------------

def upsert_baseline_section(
    conn: sqlite3.Connection,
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
    """Insert or content-hash-diff a baseline section (ADR 0047 §2, ADR 0048 §2).

    Product-scoped since unit D8 (ADR 0092 §1): `product_id` is
    `product_profiles.id`, resolved by the caller through
    `get_or_create_org_product_profile`.

    - existing row **and** its stored `input_digest` is non-null **and** equals the
      incoming `input_digest` → **no-op**, return the row unchanged (any `text`). This
      is the input-gate: an unchanged derivation costs no version bump.
    - no existing row → INSERT `version=1`, `status='observed'`
    - existing row, content hash differs → `version = version + 1`, update
      text/hash/produced_by/input_digest/updated_at; `status` **unchanged**
    - existing row, content hash identical → refresh `input_digest`/`updated_at` only,
      **no** version bump

    Never writes `status='ratified'` — that transition lives only in the approval-resolve
    path (tasks/02).
    """
    from agent_monitoring.baseline_sections import section_content_hash

    # The unit D1 invariant (ADR 0047 §5): `status='ratified'` is written **only** by the
    # section_ratification approval-resolve path (`ratify_baseline_section`). Every other
    # write path — this one included — refuses it.
    if status is not None and status != "observed":
        raise ValueError(
            f"upsert_baseline_section cannot set status={status!r}: 'ratified' is written "
            "only by the section_ratification approval-resolve path (unit D1 invariant)"
        )

    content_hash = section_content_hash(text)
    existing = conn.execute(
        "SELECT * FROM baseline_sections WHERE product_id = ? AND arc42_section = ? AND tenant_id = ?",
        (product_id, arc42_section, org_id),
    ).fetchone()

    if (
        existing is not None
        and input_digest is not None
        and existing["input_digest"] == input_digest
    ):
        return dict(existing)

    if existing is None:
        now = _now()
        conn.execute(
            """
            INSERT INTO baseline_sections
                (id, tenant_id, product_id, arc42_section, version, content_hash,
                 text, status, ratified_against_version, ratified_by, ratified_at,
                 produced_by, input_digest, created_at, updated_at)
            VALUES (?, ?, ?, ?, 1, ?, ?, 'observed', NULL, NULL, NULL, ?, ?, ?, ?)
            """,
            (id, org_id, product_id, arc42_section, content_hash, text, produced_by, input_digest, now, now),
        )
        conn.commit()
    elif existing["content_hash"] != content_hash:
        conn.execute(
            """
            UPDATE baseline_sections
               SET version = version + 1, content_hash = ?, text = ?, produced_by = ?,
                   input_digest = ?, updated_at = ?
             WHERE id = ?
            """,
            (content_hash, text, produced_by, input_digest, _now(), existing["id"]),
        )
        _withdraw_stale_section_ratifications(conn, org_id, existing["id"], existing["version"] + 1)
        conn.commit()
    elif input_digest is not None and existing["input_digest"] != input_digest:
        conn.execute(
            "UPDATE baseline_sections SET input_digest = ?, updated_at = ? WHERE id = ?",
            (input_digest, _now(), existing["id"]),
        )
        conn.commit()
    else:
        return dict(existing)

    row = conn.execute(
        "SELECT * FROM baseline_sections WHERE product_id = ? AND arc42_section = ? AND tenant_id = ?",
        (product_id, arc42_section, org_id),
    ).fetchone()
    return dict(row)


def _withdraw_stale_section_ratifications(
    conn: sqlite3.Connection, org_id: str, baseline_section_id: str, new_version: int
) -> None:
    """ADR 0168: a pending sign-off request asked about a version the section has just left.
    Withdraw it in the same write as the bump — never signs, never re-opens, never touches
    an `approved` row (D3's). Idempotent: only still-pending rows below `new_version` match.
    Runs before `conn.commit()`, so it commits with the bump."""
    rows = conn.execute(
        """
        SELECT id, patch_data FROM approvals
         WHERE tenant_id = ? AND type = 'section_ratification' AND status = 'pending'
           AND patch_data LIKE ?
        """,
        (org_id, f'%"baseline_section_id": "{baseline_section_id}"%'),
    ).fetchall()
    now = _now()
    for row in rows:
        try:
            payload = json.loads(row["patch_data"] or "{}")
        except (TypeError, ValueError):
            continue
        target = payload.get("target_version")
        if payload.get("baseline_section_id") != baseline_section_id or not isinstance(target, int):
            continue
        if target >= new_version:
            continue
        conn.execute(
            "UPDATE approvals SET status = 'withdrawn', decision = 'stale', reason = ?, "
            "resolved_at = ?, resolved_by = NULL WHERE id = ? AND status = 'pending'",
            (
                f"Out of date: section went from v{target} to v{new_version} after it was redrafted",
                now,
                row["id"],
            ),
        )


def get_baseline_sections(
    conn: sqlite3.Connection, org_id: str, product_id: str
) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM baseline_sections WHERE product_id = ? AND tenant_id = ? ORDER BY arc42_section",
        (product_id, org_id),
    ).fetchall()
    return [dict(r) for r in rows]


def get_baseline_section(
    conn: sqlite3.Connection, org_id: str, product_id: str, arc42_section: str
) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM baseline_sections WHERE product_id = ? AND arc42_section = ? AND tenant_id = ?",
        (product_id, arc42_section, org_id),
    ).fetchone()
    return dict(row) if row else None


def get_baseline_section_by_id(
    conn: sqlite3.Connection, org_id: str, section_id: str
) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM baseline_sections WHERE id = ? AND tenant_id = ?",
        (section_id, org_id),
    ).fetchone()
    return dict(row) if row else None


def set_section_code_checked_at(
    conn: sqlite3.Connection, org_id: str, product_id: str, arc42_section: str, at: str
) -> bool:
    """Spec phase-b/95 VD6: the date a section was last checked against code. Metadata only —
    it updates this one column and never goes through `upsert_baseline_section`, so `version`,
    `content_hash`, `status`, `ratified_*` and `updated_at` stay as they were. False when the
    section has no row."""
    cur = conn.execute(
        "UPDATE baseline_sections SET code_checked_at = ? "
        "WHERE product_id = ? AND arc42_section = ? AND tenant_id = ?",
        (at, product_id, arc42_section, org_id),
    )
    conn.commit()
    return cur.rowcount > 0


def ratify_baseline_section(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    section_id: str,
    ratified_against_version: int,
    ratified_by: Optional[str],
) -> dict:
    """The **only** write path that moves a baseline section to `status='ratified'`
    (unit D1 invariant, ADR 0047 §5). Called solely from the section_ratification
    approval-resolve path in `agent_monitoring/api.py`."""
    now = _now()
    conn.execute(
        """
        UPDATE baseline_sections
           SET status = 'ratified', ratified_against_version = ?, ratified_by = ?,
               ratified_at = ?, updated_at = ?
         WHERE id = ? AND tenant_id = ?
        """,
        (ratified_against_version, ratified_by, now, now, section_id, org_id),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM baseline_sections WHERE id = ? AND tenant_id = ?",
        (section_id, org_id),
    ).fetchone()
    return dict(row)


# --- Product profile (unit D6, ADR 0071) ---------------------------------


def _profile_answer_hash(value) -> str:
    import hashlib

    normalized = json.dumps(value, sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def create_product_profile(
    conn: sqlite3.Connection, org_id: str, *, id: str, name: str, ontology_version: int
) -> dict:
    now = _now()
    conn.execute(
        """
        INSERT INTO product_profiles
            (id, tenant_id, org_id, name, ontology_version, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (id, org_id, org_id, name, ontology_version, now, now),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM product_profiles WHERE id = ? AND tenant_id = ?", (id, org_id)
    ).fetchone()
    return dict(row)


def get_product_profile(conn: sqlite3.Connection, org_id: str, product_profile_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM product_profiles WHERE id = ? AND tenant_id = ?",
        (product_profile_id, org_id),
    ).fetchone()
    return dict(row) if row else None


def get_or_create_org_product_profile(
    conn: sqlite3.Connection, org_id: str, *, name: str, ontology_version: int
) -> dict:
    """The org's single product profile (unit D6, ADR 0077 — one profile per org;
    org ≡ tenant, ADR 0067). Returns the earliest-created profile row for the org,
    creating it on first call. A live `cmd_onboard_repo` run resolves the
    `product_profile_id` for the interview through this."""
    row = conn.execute(
        "SELECT * FROM product_profiles WHERE tenant_id = ? ORDER BY created_at, id LIMIT 1",
        (org_id,),
    ).fetchone()
    if row:
        return dict(row)
    return create_product_profile(
        conn, org_id, id=str(uuid.uuid4()), name=name, ontology_version=ontology_version
    )


def get_profile_answers(conn: sqlite3.Connection, org_id: str, product_profile_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM product_profile_answers WHERE product_profile_id = ? AND tenant_id = ? "
        "ORDER BY field_key",
        (product_profile_id, org_id),
    ).fetchall()
    return [dict(r) for r in rows]


def upsert_profile_answer(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    id: str,
    product_profile_id: str,
    field_key: str,
    value,
    produced_by: Optional[str] = None,
    status: Optional[str] = None,
) -> dict:
    """Insert or content-hash-diff one profile answer (unit D6, ADR 0071 §5 — mirrors
    `upsert_baseline_section`, ADR 0047 §2):

    - no existing row → INSERT `version=1`, `status='observed'`
    - existing row, content hash differs → `version = version + 1`; `status` **unchanged**
    - existing row, content hash identical → no-op, return the row unchanged

    A `secret_ref`-typed field (per the profile's own `ontology_version`) rejects a
    token-looking value (`agent_monitoring.secret_refs`, same message class as
    `api.py::_validate_binding_reference`). Never writes `status='ratified'` — that
    transition lives only in `ratify_profile_answers`, called from the approvals-resolve
    path (tasks/02).
    """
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
    existing = conn.execute(
        "SELECT * FROM product_profile_answers WHERE product_profile_id = ? AND field_key = ? "
        "AND tenant_id = ?",
        (product_profile_id, field_key, org_id),
    ).fetchone()

    if existing is None:
        now = _now()
        conn.execute(
            """
            INSERT INTO product_profile_answers
                (id, tenant_id, product_profile_id, field_key, value_json, version,
                 content_hash, status, ratified_against_version, ratified_by, ratified_at,
                 produced_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, 'observed', NULL, NULL, NULL, ?, ?, ?)
            """,
            (id, org_id, product_profile_id, field_key, value_json, content_hash, produced_by, now, now),
        )
        conn.commit()
    elif (
        produced_by == "auto"
        and existing["produced_by"] is not None
        and existing["produced_by"] != "auto"
    ):
        # ADR 0157 §1: an `auto` proposal never overwrites a confirmed answer. Ahead of the
        # content-hash branch below, which would otherwise reset `produced_by` to 'auto'
        # along with the value — a re-run silently replacing a person's answer with a guess.
        # The rejected proposal is dropped, by decision (ADR 0157 §2), not recorded.
        return dict(existing)
    elif existing["content_hash"] != content_hash:
        conn.execute(
            """
            UPDATE product_profile_answers
               SET version = version + 1, value_json = ?, content_hash = ?, produced_by = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (value_json, content_hash, produced_by, _now(), existing["id"]),
        )
        conn.commit()
    elif produced_by is not None and existing["produced_by"] != produced_by:
        # Same value, different producer — the confirm-a-proposal case (unit D6
        # tasks/02, Review Note 4): an admin confirming an unchanged auto-detected value
        # must flip `produced_by` from 'auto' to a confirmed source without a version
        # bump (the value itself did not change).
        conn.execute(
            "UPDATE product_profile_answers SET produced_by = ?, updated_at = ? WHERE id = ?",
            (produced_by, _now(), existing["id"]),
        )
        conn.commit()
    else:
        return dict(existing)

    row = conn.execute(
        "SELECT * FROM product_profile_answers WHERE product_profile_id = ? AND field_key = ? "
        "AND tenant_id = ?",
        (product_profile_id, field_key, org_id),
    ).fetchone()
    return dict(row)


def _field_category(ontology, field_key: str) -> Optional[str]:
    for cat in ontology.categories:
        if any(f.key == field_key for f in cat.fields):
            return cat.key
    return None


def ratify_profile_answers(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    product_profile_id: str,
    category: str,
    ratified_by: Optional[str],
    target_versions: dict,
) -> List[dict]:
    """The **only** write path that moves `product_profile_answers` rows to
    `status='ratified'` (unit D6 invariant, mirrors `ratify_baseline_section`,
    ADR 0047 §5). Called solely from the approvals-resolve path (tasks/02).

    `target_versions` is `{field_key: version}` as recorded when the gate was opened —
    per-field, not a single shared version, since a category's fields are answered (and
    so versioned) independently. Ratifies each row whose current `version` still matches
    its recorded target; a row that has moved since is left `observed` rather than
    ratified against a version the admin never saw (same stale-on-arrival refusal
    `tasks/02 Before-you-start #2` applies to baseline sections). Any key in
    `target_versions` outside `category` is ignored, not trusted from the caller."""
    from agent_core.ontology import load_ontology

    profile = get_product_profile(conn, org_id, product_profile_id)
    ontology = load_ontology(version=profile["ontology_version"]) if profile else load_ontology()
    category_keys = {f.key for f in ontology.all_fields() if _field_category(ontology, f.key) == category}

    now = _now()
    ratified = []
    for field_key, target_version in target_versions.items():
        if field_key not in category_keys:
            continue
        row = conn.execute(
            "SELECT * FROM product_profile_answers WHERE product_profile_id = ? AND field_key = ? "
            "AND tenant_id = ?",
            (product_profile_id, field_key, org_id),
        ).fetchone()
        if row is None or row["version"] != target_version:
            continue
        conn.execute(
            """
            UPDATE product_profile_answers
               SET status = 'ratified', ratified_against_version = ?, ratified_by = ?,
                   ratified_at = ?, updated_at = ?
             WHERE id = ?
            """,
            (target_version, ratified_by, now, now, row["id"]),
        )
        ratified.append(row["id"])
    conn.commit()
    return [
        dict(
            conn.execute(
                "SELECT * FROM product_profile_answers WHERE id = ?", (rid,)
            ).fetchone()
        )
        for rid in ratified
    ]


def create_profile_ratification_approval(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    product_profile_id: str,
    category: str,
    target_versions: dict,
    persona: Optional[str] = None,
) -> str:
    """Open a `profile_ratification` gate (unit D6, tasks/02 Step 5) — one per
    category, created once that category's required fields are all answered. Mirrors
    `create_section_ratification_approval`'s pattern: the target state at open time
    (`target_versions`, a `{field_key: version}` map — a category has several
    independently-versioned fields, unlike one baseline section) rides in `patch_data`;
    the resolve path calls `ratify_profile_answers` and refuses a moved field."""
    approval_id = str(uuid.uuid4())
    payload_obj = {
        "product_profile_id": product_profile_id,
        "category": category,
        "target_versions": target_versions,
    }
    conn.execute(
        """
        INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id, persona, assigned_to)
        VALUES (?, NULL, 'profile_ratification', 'pending', NULL, NULL, ?, ?, NULL, ?, ?, NULL)
        """,
        (approval_id, json.dumps(payload_obj), _now(), org_id, persona),
    )
    conn.commit()
    return approval_id


def find_open_profile_ratification(
    conn: sqlite3.Connection, org_id: str, product_profile_id: str, category: str
) -> Optional[dict]:
    """A still-pending `profile_ratification` gate for this (profile, category) — the
    idempotency guard so re-checking completeness on every answer doesn't open a second
    gate for a category already awaiting ratification."""
    rows = conn.execute(
        """
        SELECT * FROM approvals
         WHERE tenant_id = ? AND type = 'profile_ratification' AND status = 'pending'
           AND patch_data LIKE ? AND patch_data LIKE ?
        """,
        (
            org_id,
            f'%"product_profile_id": "{product_profile_id}"%',
            f'%"category": "{category}"%',
        ),
    ).fetchall()
    return dict(rows[0]) if rows else None


# --- Product questions (unit U3, ADR 0140 §2/§4, spec phase-b/41 tasks/03) ----
#
# The AI-led interview's clarifying questions, across the three moments
# `repo｜cross_repo｜new_repo` (ADR 0140 §2). A `fact_key`-bearing question is answered
# through `ingest_profile_answer` at the API layer (VD8) — this store never writes
# `product_profile_answers` itself.


def create_product_questions(
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    *,
    questions: List[dict],
) -> List[dict]:
    """Insert a batch of freshly-asked questions from one interview pass (`moment`,
    `question`, `options`, `fact_key`, `source_repo_ids`, `evidence`, `prompt_version` —
    already validated and guard-applied by `agent_core.onboarding_interview`, VD11: this
    store trusts its caller and writes exactly what it is given, one row per question."""
    now = _now()
    rows = []
    for q in questions:
        row_id = q.get("id") or str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO product_questions
                (id, tenant_id, product_id, moment, question, options_json, fact_key,
                 source_repo_ids_json, evidence, status, answer_option, answer_text,
                 answered_by, prompt_version, created_at, answered_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', NULL, NULL, NULL, ?, ?, NULL)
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


def get_product_question(conn: sqlite3.Connection, org_id: str, product_id: str, question_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM product_questions WHERE id = ? AND product_id = ? AND tenant_id = ?",
        (question_id, product_id, org_id),
    ).fetchone()
    return dict(row) if row else None


def list_product_questions(
    conn: sqlite3.Connection, org_id: str, product_id: str, *, status: Optional[str] = None
) -> List[dict]:
    if status:
        rows = conn.execute(
            "SELECT * FROM product_questions WHERE product_id = ? AND tenant_id = ? AND status = ? "
            "ORDER BY created_at",
            (product_id, org_id, status),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM product_questions WHERE product_id = ? AND tenant_id = ? ORDER BY created_at",
            (product_id, org_id),
        ).fetchall()
    return [dict(r) for r in rows]


def resolve_product_question(
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    question_id: str,
    *,
    status: str,
    answer_option: Optional[str] = None,
    answer_text: Optional[str] = None,
    answered_by: Optional[str] = None,
) -> Optional[dict]:
    """Move one question to `answered` or `dismissed` (VD8) — the one write path for
    both a person's answer and a person's dismiss. "I don't know" is `answered` with
    both `answer_option` and `answer_text` left `NULL` (VD8); a `repo removed` cascade
    dismissal (VD3) calls this too, with `answered_by=None` marking it a system action
    rather than a person's."""
    if status not in ("answered", "dismissed"):
        raise ValueError(f"resolve_product_question: status must be 'answered' or 'dismissed', got {status!r}")
    now = _now()
    cur = conn.execute(
        """
        UPDATE product_questions
           SET status = ?, answer_option = ?, answer_text = ?, answered_by = ?, answered_at = ?
         WHERE id = ? AND product_id = ? AND tenant_id = ? AND status = 'open'
        """,
        (status, answer_option, answer_text, answered_by, now, question_id, product_id, org_id),
    )
    conn.commit()
    if cur.rowcount == 0:
        return None
    return get_product_question(conn, org_id, product_id, question_id)


def dismiss_product_questions_for_repo(
    conn: sqlite3.Connection, org_id: str, product_id: str, repo_connection_id: str
) -> dict:
    """VD3's cascade on repo removal: a question whose `source_repo_ids` names **only**
    this repo is deleted outright (it can no longer mean anything — the repo it was
    about is gone); a question naming this repo **and** others is dismissed, not
    deleted, `answered_by=None` (a system action, Review Note 6 — other repos' parts
    and answered cross-repo questions are never touched by this cascade)."""
    rows = conn.execute(
        "SELECT id, source_repo_ids_json FROM product_questions "
        "WHERE product_id = ? AND tenant_id = ? AND status = 'open'",
        (product_id, org_id),
    ).fetchall()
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
            conn.execute("DELETE FROM product_questions WHERE id = ?", (row["id"],))
            deleted += 1
        else:
            resolve_product_question(
                conn, org_id, product_id, row["id"], status="dismissed", answered_by=None,
            )
            dismissed += 1
    conn.commit()
    return {"deleted": deleted, "dismissed": dismissed}


# --- Product notes (unit U5, ADR 0145 §2, spec phase-b/43 tasks/01) -----------------
#
# A note is a `product_questions` row born already `answered`, with no `fact_key`
# (VD5) — it reaches drafting unchanged through the existing `clarifications` path
# (`product_import.py::_load_product_inputs`). Only `01`, `03`, `12` carry notes,
# because only those sections' input document reads `clarifications`.

PRODUCT_NOTE_SECTION_LABELS = {
    "01": "Introduction & Goals",
    "03": "Context & Scope",
    "12": "Glossary",
}


def create_product_note(
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    *,
    arc42_section: str,
    text: str,
    answered_by: Optional[str],
) -> dict:
    """Insert one note as an already-answered `product_questions` row (VD5) — never
    created `open` and answered in a second call (Review Note 1), so it never appears
    in "Questions for you"."""
    row_id = str(uuid.uuid4())
    now = _now()
    label = PRODUCT_NOTE_SECTION_LABELS[arc42_section]
    conn.execute(
        """
        INSERT INTO product_questions
            (id, tenant_id, product_id, moment, question, options_json, fact_key,
             source_repo_ids_json, evidence, status, answer_option, answer_text,
             answered_by, prompt_version, created_at, answered_at)
        VALUES (?, ?, ?, 'note', ?, '[]', NULL, '[]', ?, 'answered', NULL, ?, ?, 'note-v1', ?, ?)
        """,
        (
            row_id, org_id, product_id, f"Note on section {arc42_section} — {label}",
            f"arc42_section:{arc42_section}", text, answered_by, now, now,
        ),
    )
    conn.commit()
    return get_product_question(conn, org_id, product_id, row_id)


def withdraw_product_notes(
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    *,
    note_id: Optional[str] = None,
    arc42_section: Optional[str] = None,
    withdrawn_by: Optional[str],
) -> List[dict]:
    """Move active notes (`moment='note' AND status='answered'`) to `dismissed` —
    either one note by id, or every note on one section (the send-back withdraw, VD10).
    Filtered on `moment='note'` so a person's real answered question is never touched
    (Review Note 2). Exactly one of `note_id` / `arc42_section` is required."""
    if (note_id is None) == (arc42_section is None):
        raise ValueError("withdraw_product_notes: exactly one of note_id / arc42_section is required")
    if note_id is not None:
        rows = conn.execute(
            "SELECT id FROM product_questions WHERE id = ? AND product_id = ? AND tenant_id = ? "
            "AND moment = 'note' AND status = 'answered'",
            (note_id, product_id, org_id),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id FROM product_questions WHERE product_id = ? AND tenant_id = ? "
            "AND moment = 'note' AND status = 'answered' AND evidence = ?",
            (product_id, org_id, f"arc42_section:{arc42_section}"),
        ).fetchall()
    now = _now()
    moved_ids = []
    for row in rows:
        conn.execute(
            "UPDATE product_questions SET status = 'dismissed', answered_by = ?, answered_at = ? "
            "WHERE id = ?",
            (withdrawn_by, now, row["id"]),
        )
        moved_ids.append(row["id"])
    conn.commit()
    return [get_product_question(conn, org_id, product_id, rid) for rid in moved_ids]


def rename_product_profile(
    conn: sqlite3.Connection, org_id: str, product_profile_id: str, name: str
) -> Optional[dict]:
    """Admin rename of the product's own name (ADR 0146) — touches `product_profiles.name`
    only; the org's name and `update_org_name` are two separate facts (Review Note 10)."""
    now = _now()
    cur = conn.execute(
        "UPDATE product_profiles SET name = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
        (name, now, product_profile_id, org_id),
    )
    conn.commit()
    if cur.rowcount == 0:
        return None
    return get_product_profile(conn, org_id, product_profile_id)


def set_product_last_understood_at(conn: sqlite3.Connection, org_id: str, product_id: str) -> Optional[dict]:
    """Stamp `product_profiles.last_understood_at` = now (VD7/VD12) — every interview
    pass (repo, cross-repo, fit) calls this once it finishes, whether or not it
    produced any proposal or question, so the "code changed since we last understood
    your product" comparison (VD14) has a real timestamp to compare against."""
    now = _now()
    conn.execute(
        "UPDATE product_profiles SET last_understood_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
        (now, now, product_id, org_id),
    )
    conn.commit()
    return get_product_profile(conn, org_id, product_id)


# --- Documentation mirror (unit D7, ADR 0075) ---------------------------------
#
# The verbatim, content-hash-versioned copy of a repo's documentation files. No
# ratification, no persona, no `arc42_section` — none of `baseline_sections`'
# machinery applies to arbitrary customer markdown (ADR 0075 Decision 2). Only
# the current text is kept — an upsert overwrites text/hash in place, same shape
# `upsert_baseline_section` uses (ADR 0075 Decision 3).


def upsert_doc_mirror_file(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    id: str,
    repo_connection_id: str,
    file_path: str,
    text: str,
    produced_by: Optional[str] = None,
) -> dict:
    """Insert or content-hash-diff one mirrored file (ADR 0075 Decision 1/3).

    - no existing row -> INSERT `version=1`
    - existing row, content hash differs -> `version = version + 1`, update
      text/hash/produced_by/updated_at
    - existing row, content hash identical -> no write, return the row unchanged
    """
    from agent_monitoring.doc_mirror import mirror_content_hash

    content_hash = mirror_content_hash(text)
    existing = conn.execute(
        "SELECT * FROM doc_mirror_files WHERE repo_connection_id = ? AND file_path = ? AND tenant_id = ?",
        (repo_connection_id, file_path, org_id),
    ).fetchone()

    if existing is None:
        now = _now()
        conn.execute(
            """
            INSERT INTO doc_mirror_files
                (id, tenant_id, repo_connection_id, file_path, version, content_hash,
                 text, produced_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
            """,
            (id, org_id, repo_connection_id, file_path, content_hash, text, produced_by, now, now),
        )
        conn.commit()
    elif existing["content_hash"] != content_hash:
        conn.execute(
            """
            UPDATE doc_mirror_files
               SET version = version + 1, content_hash = ?, text = ?, produced_by = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (content_hash, text, produced_by, _now(), existing["id"]),
        )
        conn.commit()
    else:
        return dict(existing)

    row = conn.execute(
        "SELECT * FROM doc_mirror_files WHERE repo_connection_id = ? AND file_path = ? AND tenant_id = ?",
        (repo_connection_id, file_path, org_id),
    ).fetchone()
    return dict(row)


def replace_doc_mirror_files(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    repo_connection_id: str,
    files: List[dict],
    produced_by: Optional[str] = None,
) -> List[dict]:
    """Reconcile `repo_connection_id`'s full mirror row set to `files`
    (`[{"path": str, "text": str}, ...]`) — the current, complete file listing a
    report always carries. Upserts every incoming path by content hash, then
    deletes every existing row whose path is **not** in the incoming set, so the
    mirror never accumulates rows for files the customer has since deleted
    (ADR 0075 Decision 3). One call, one connection's worth of reconciliation."""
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

    existing_rows = conn.execute(
        "SELECT file_path FROM doc_mirror_files WHERE repo_connection_id = ? AND tenant_id = ?",
        (repo_connection_id, org_id),
    ).fetchall()
    orphaned = [r["file_path"] for r in existing_rows if r["file_path"] not in incoming_paths]
    if orphaned:
        conn.executemany(
            "DELETE FROM doc_mirror_files WHERE repo_connection_id = ? AND tenant_id = ? AND file_path = ?",
            [(repo_connection_id, org_id, path) for path in orphaned],
        )
        conn.commit()

    return get_doc_mirror_files(conn, org_id, repo_connection_id)


def get_doc_mirror_files(conn: sqlite3.Connection, org_id: str, repo_connection_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM doc_mirror_files WHERE repo_connection_id = ? AND tenant_id = ? ORDER BY file_path",
        (repo_connection_id, org_id),
    ).fetchall()
    return [dict(r) for r in rows]


def get_doc_mirror_file(
    conn: sqlite3.Connection, org_id: str, repo_connection_id: str, file_path: str
) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM doc_mirror_files WHERE repo_connection_id = ? AND file_path = ? AND tenant_id = ?",
        (repo_connection_id, file_path, org_id),
    ).fetchone()
    return dict(row) if row else None


# --- Repo docs: per-repo document set about the code + its link index ---------
# (unit U41, ADR 0232 §1 / ADR 0233 §1, spec phase-b/84 VD3). Pages are text we write,
# never source; `origin` is code | ai | flow. Every statement filters on tenant_id.

_REPO_DOCS_PAGE_LIST_COLUMNS = (
    "id, tenant_id, repo_connection_id, page_key, kind, title, folder_path, summary, "
    "prior_summary, origin, content_hash, version, commit_sha, status, error, created_at, updated_at"
)


def _repo_docs_recompute_status(conn: sqlite3.Connection, org_id: str, repo_connection_id: str, page_keys) -> None:
    """A page is `stale` while any of its links is, else `current` (VD6)."""
    for key in set(page_keys):
        stale = conn.execute(
            "SELECT 1 FROM repo_docs_links WHERE repo_connection_id = ? AND tenant_id = ? "
            "AND page_key = ? AND status = 'stale' LIMIT 1",
            (repo_connection_id, org_id, key),
        ).fetchone()
        conn.execute(
            "UPDATE repo_docs_pages SET status = ?, updated_at = ? "
            "WHERE repo_connection_id = ? AND tenant_id = ? AND page_key = ?",
            ("stale" if stale else "current", _now(), repo_connection_id, org_id, key),
        )


def replace_repo_docs_pages(
    conn: sqlite3.Connection,
    org_id: str,
    repo_connection_id: str,
    pages: List[dict],
    links: List[dict],
    *,
    only_page_keys: Optional[List[str]] = None,
) -> List[dict]:
    """Write one pass's pages and links in ONE transaction, or none (VD11). Per page:
    insert; update when `content_hash` differs (`version + 1`, `prior_summary` = the old
    summary); untouched when equal. `only_page_keys=None` also deletes pages not in
    `pages`; a list touches only those keys. Links of every processed page are replaced
    wholesale. Any exception rolls back everything."""
    import hashlib

    scope = None if only_page_keys is None else set(only_page_keys)
    incoming = {p["page_key"]: p for p in pages if scope is None or p["page_key"] in scope}
    try:
        existing = {
            r["page_key"]: dict(r)
            for r in conn.execute(
                "SELECT * FROM repo_docs_pages WHERE repo_connection_id = ? AND tenant_id = ?",
                (repo_connection_id, org_id),
            ).fetchall()
        }
        now = _now()
        for key, page in incoming.items():
            digest = hashlib.sha256(page["body_md"].encode("utf-8")).hexdigest()
            old = existing.get(key)
            if old is None:
                conn.execute(
                    "INSERT INTO repo_docs_pages (id, tenant_id, repo_connection_id, page_key, kind, title, "
                    "folder_path, summary, prior_summary, body_md, origin, content_hash, version, commit_sha, "
                    "status, error, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, 1, ?, 'current', NULL, ?, ?)",
                    (str(uuid.uuid4()), org_id, repo_connection_id, key, page["kind"], page["title"],
                     page.get("folder_path"), page.get("summary"), page["body_md"], page["origin"],
                     digest, page.get("commit_sha"), now, now),
                )
            elif old["content_hash"] != digest:
                conn.execute(
                    "UPDATE repo_docs_pages SET kind = ?, title = ?, folder_path = ?, prior_summary = ?, "
                    "summary = ?, body_md = ?, origin = ?, content_hash = ?, version = version + 1, "
                    "commit_sha = ?, status = 'current', error = NULL, updated_at = ? "
                    "WHERE repo_connection_id = ? AND tenant_id = ? AND page_key = ?",
                    (page["kind"], page["title"], page.get("folder_path"), old["summary"],
                     page.get("summary"), page["body_md"], page["origin"], digest,
                     page.get("commit_sha"), now, repo_connection_id, org_id, key),
                )
            conn.execute(
                "DELETE FROM repo_docs_links WHERE repo_connection_id = ? AND tenant_id = ? AND page_key = ?",
                (repo_connection_id, org_id, key),
            )
        for link in links:
            if link["page_key"] not in incoming:
                continue
            conn.execute(
                "INSERT INTO repo_docs_links (id, tenant_id, repo_connection_id, page_key, line_no, "
                "target_kind, target_path, target_name, blob_sha, status, checked_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), org_id, repo_connection_id, link["page_key"], link["line_no"],
                 link["target_kind"], link["target_path"], link.get("target_name"), link.get("blob_sha"),
                 link["status"], now),
            )
        if scope is None:
            for key in set(existing) - set(incoming):
                conn.execute(
                    "DELETE FROM repo_docs_links WHERE repo_connection_id = ? AND tenant_id = ? AND page_key = ?",
                    (repo_connection_id, org_id, key),
                )
                conn.execute(
                    "DELETE FROM repo_docs_pages WHERE repo_connection_id = ? AND tenant_id = ? AND page_key = ?",
                    (repo_connection_id, org_id, key),
                )
        _repo_docs_recompute_status(conn, org_id, repo_connection_id, incoming)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return list_repo_docs_pages(conn, org_id, repo_connection_id)


def list_repo_docs_pages(conn: sqlite3.Connection, org_id: str, repo_connection_id: str) -> List[dict]:
    """The connection's pages without `body_md`, ordered by key."""
    rows = conn.execute(
        f"SELECT {_REPO_DOCS_PAGE_LIST_COLUMNS} FROM repo_docs_pages "
        "WHERE repo_connection_id = ? AND tenant_id = ? ORDER BY page_key",
        (repo_connection_id, org_id),
    ).fetchall()
    return [dict(r) for r in rows]


def get_repo_docs_page(
    conn: sqlite3.Connection, org_id: str, repo_connection_id: str, page_key: str
) -> Optional[dict]:
    """One page with `body_md` and its `links`, or None."""
    row = conn.execute(
        "SELECT * FROM repo_docs_pages WHERE repo_connection_id = ? AND page_key = ? AND tenant_id = ?",
        (repo_connection_id, page_key, org_id),
    ).fetchone()
    if row is None:
        return None
    page = dict(row)
    page["links"] = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM repo_docs_links WHERE repo_connection_id = ? AND page_key = ? AND tenant_id = ? "
            "ORDER BY line_no, id",
            (repo_connection_id, page_key, org_id),
        ).fetchall()
    ]
    return page


def list_repo_docs_links(conn: sqlite3.Connection, org_id: str, repo_connection_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM repo_docs_links WHERE repo_connection_id = ? AND tenant_id = ? ORDER BY page_key, line_no, id",
        (repo_connection_id, org_id),
    ).fetchall()
    return [dict(r) for r in rows]


def set_repo_docs_link_statuses(
    conn: sqlite3.Connection, org_id: str, repo_connection_id: str, updates: List[tuple]
) -> None:
    """`updates` = `[(link_id, status), ...]`. Recomputes each affected page's status:
    `stale` if any of its links is, else `current` (VD6)."""
    if not updates:
        return
    now = _now()
    affected = set()
    for link_id, status in updates:
        row = conn.execute(
            "SELECT page_key FROM repo_docs_links WHERE id = ? AND repo_connection_id = ? AND tenant_id = ?",
            (link_id, repo_connection_id, org_id),
        ).fetchone()
        if row is None:
            continue
        affected.add(row["page_key"])
        conn.execute(
            "UPDATE repo_docs_links SET status = ?, checked_at = ? "
            "WHERE id = ? AND repo_connection_id = ? AND tenant_id = ?",
            (status, now, link_id, repo_connection_id, org_id),
        )
    _repo_docs_recompute_status(conn, org_id, repo_connection_id, affected)
    conn.commit()


def set_repo_docs_step_error(
    conn: sqlite3.Connection, org_id: str, repo_connection_id: str, page_key: str, error: Optional[str]
) -> None:
    """Mark one page `failed` with `error`; `None` clears it back to `current`."""
    conn.execute(
        "UPDATE repo_docs_pages SET error = ?, status = ?, updated_at = ? "
        "WHERE repo_connection_id = ? AND tenant_id = ? AND page_key = ?",
        (error, "failed" if error else "current", _now(), repo_connection_id, org_id, page_key),
    )
    conn.commit()


# ADR 0261 §5 (spec phase-b/96 VD9): the pages a planning run chose for one request, per repo.
def get_repo_docs_choice(
    conn: sqlite3.Connection, org_id: str, dossier_id: str, repo_connection_id: str
) -> Optional[dict]:
    """The saved choice with `chosen` / `skipped` decoded, or None."""
    row = conn.execute(
        "SELECT * FROM repo_docs_choices WHERE tenant_id = ? AND dossier_id = ? AND repo_connection_id = ?",
        (org_id, dossier_id, repo_connection_id),
    ).fetchone()
    if row is None:
        return None
    choice = dict(row)
    choice["chosen"] = json.loads(choice.pop("chosen_json") or "[]")
    choice["skipped"] = json.loads(choice.pop("skipped_json") or "[]")
    return choice


def save_repo_docs_choice(
    conn: sqlite3.Connection, org_id: str, dossier_id: str, repo_connection_id: str,
    chosen: List[dict], skipped: List[str],
) -> dict:
    """One atomic upsert on the unique key (never read-then-write, Review Note 10): keeps
    `created_at`, replaces `chosen`/`skipped`, moves `updated_at`."""
    now = _now()
    conn.execute(
        "INSERT INTO repo_docs_choices "
        "(id, tenant_id, dossier_id, repo_connection_id, chosen_json, skipped_json, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (tenant_id, dossier_id, repo_connection_id) DO UPDATE SET "
        "chosen_json = excluded.chosen_json, skipped_json = excluded.skipped_json, updated_at = excluded.updated_at",
        (str(uuid.uuid4()), org_id, dossier_id, repo_connection_id,
         json.dumps(chosen), json.dumps(skipped), now, now),
    )
    conn.commit()
    return get_repo_docs_choice(conn, org_id, dossier_id, repo_connection_id)


# --- Product roster: blocks, seams, seam consumers, block realizations -------
# (unit D8, ADR 0093 §1/§2/§4, spec phase-d/17 tasks/03)
#
# Product-scoped, unsigned rows — none carries `status`/`version`/`ratified_by`
# (ADR 0092 §3): a roster row belongs to exactly one arc42 section
# (`describing_section`) and inherits that section's owner and staleness for free.
# `block_realizations` replaces the unit D2 per-connection edge table dropped by this
# migration, at product scope, generalizing it across repos.
#
# Grain rule of thumb (ADR 0093 §2, deliberately unenforced — no cap, no warning,
# ADR 0039): one block = one deployable thing, or one datastore, or one external
# system.

_SEAM_EVIDENCE_VALUES = ("derived", "declared", "unknown")
UNKNOWN_CONSUMERS_MESSAGE = "unknown consumers — human check"


def list_product_blocks(conn: sqlite3.Connection, org_id: str, product_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM product_blocks WHERE tenant_id = ? AND product_id = ? ORDER BY block_key",
        (org_id, product_id),
    ).fetchall()
    return [dict(r) for r in rows]


def get_product_block(conn: sqlite3.Connection, org_id: str, product_id: str, block_key: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM product_blocks WHERE tenant_id = ? AND product_id = ? AND block_key = ?",
        (org_id, product_id, block_key),
    ).fetchone()
    return dict(row) if row else None


def upsert_product_block(
    conn: sqlite3.Connection,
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
    """Insert or overwrite one `product_blocks` row by `(product_id, block_key)`. Plain
    CRUD — a proposal's conflict against the existing row is decided by the caller
    (the import, `tasks/04`) before this is ever invoked, never here."""
    now = _now()
    existing = get_product_block(conn, org_id, product_id, block_key)
    if existing is None:
        conn.execute(
            """
            INSERT INTO product_blocks
                (id, tenant_id, product_id, block_key, name, purpose, kind,
                 owner_persona, describing_section, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), org_id, product_id, block_key, name, purpose, kind,
             owner_persona, describing_section, now, now),
        )
    else:
        conn.execute(
            """
            UPDATE product_blocks
               SET name = ?, purpose = ?, kind = ?, owner_persona = ?,
                   describing_section = ?, updated_at = ?
             WHERE id = ?
            """,
            (name, purpose, kind, owner_persona, describing_section, now, existing["id"]),
        )
    conn.commit()
    return get_product_block(conn, org_id, product_id, block_key)


def delete_product_block(conn: sqlite3.Connection, org_id: str, product_id: str, block_key: str) -> bool:
    cur = conn.execute(
        "DELETE FROM product_blocks WHERE tenant_id = ? AND product_id = ? AND block_key = ?",
        (org_id, product_id, block_key),
    )
    conn.commit()
    return cur.rowcount > 0


def clear_product_roster(conn: sqlite3.Connection, org_id: str, product_id: str) -> dict:
    """Delete the product's roster — `seam_consumers`, `product_seams`, `block_realizations`,
    `product_blocks` — in one transaction (spec phase-b/91 VD10, "Start fresh"). Nothing else:
    never sections, approvals, claim checks, the parts answer or the doc mirror. Returns the
    deleted row counts."""
    counts = {}
    try:
        for table in ("seam_consumers", "product_seams", "block_realizations", "product_blocks"):
            counts[table] = conn.execute(
                f"DELETE FROM {table} WHERE tenant_id = ? AND product_id = ?", (org_id, product_id)
            ).rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return counts


def list_product_seams(conn: sqlite3.Connection, org_id: str, product_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM product_seams WHERE tenant_id = ? AND product_id = ? ORDER BY seam_key",
        (org_id, product_id),
    ).fetchall()
    return [dict(r) for r in rows]


def get_product_seam(conn: sqlite3.Connection, org_id: str, product_id: str, seam_key: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM product_seams WHERE tenant_id = ? AND product_id = ? AND seam_key = ?",
        (org_id, product_id, seam_key),
    ).fetchone()
    return dict(row) if row else None


def upsert_product_seam(
    conn: sqlite3.Connection,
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
    """Insert or overwrite one `product_seams` row by `(product_id, seam_key)`.
    `provider_block_key` is required — a seam with no provider, or two providers, is
    not representable (ADR 0093 §1)."""
    if not provider_block_key:
        raise ValueError("product_seams.provider_block_key is required — a seam has exactly one provider")
    now = _now()
    existing = get_product_seam(conn, org_id, product_id, seam_key)
    if existing is None:
        conn.execute(
            """
            INSERT INTO product_seams
                (id, tenant_id, product_id, seam_key, provider_block_key, contract_kind,
                 identifier, owner_persona, stability, relationship, describing_section,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), org_id, product_id, seam_key, provider_block_key, contract_kind,
             identifier, owner_persona, stability, relationship, describing_section, now, now),
        )
    else:
        conn.execute(
            """
            UPDATE product_seams
               SET provider_block_key = ?, contract_kind = ?, identifier = ?,
                   owner_persona = ?, stability = ?, relationship = ?,
                   describing_section = ?, updated_at = ?
             WHERE id = ?
            """,
            (provider_block_key, contract_kind, identifier, owner_persona, stability,
             relationship, describing_section, now, existing["id"]),
        )
    conn.commit()
    return get_product_seam(conn, org_id, product_id, seam_key)


def delete_product_seam(conn: sqlite3.Connection, org_id: str, product_id: str, seam_key: str) -> bool:
    cur = conn.execute(
        "DELETE FROM product_seams WHERE tenant_id = ? AND product_id = ? AND seam_key = ?",
        (org_id, product_id, seam_key),
    )
    conn.commit()
    return cur.rowcount > 0


def list_seam_consumers(conn: sqlite3.Connection, org_id: str, product_id: str, seam_key: str) -> List[dict]:
    rows = conn.execute(
        """
        SELECT * FROM seam_consumers
         WHERE tenant_id = ? AND product_id = ? AND seam_key = ?
         ORDER BY consumer_block_key
        """,
        (org_id, product_id, seam_key),
    ).fetchall()
    return [dict(r) for r in rows]


def upsert_seam_consumer(
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    *,
    seam_key: str,
    consumer_block_key: str,
    evidence: str,
    replace_unknown: bool = False,
) -> dict:
    """Insert or overwrite one `seam_consumers` row by `(product_id, seam_key,
    consumer_block_key)`. `evidence` must be `derived`, `declared`, or `unknown`
    (ADR 0093 §5) — never omitted, and an unrecorded consumer is `unknown`, never a
    dropped row (which would silently read as "no consumers"). `replace_unknown` (spec
    phase-b/91 VD7): a `declared` row removes the seam's `unknown` row in the same
    commit, so the seam is never left with zero rows."""
    if evidence not in _SEAM_EVIDENCE_VALUES:
        raise ValueError(f"seam_consumers.evidence must be one of {_SEAM_EVIDENCE_VALUES}, got {evidence!r}")
    now = _now()
    existing = conn.execute(
        """
        SELECT * FROM seam_consumers
         WHERE tenant_id = ? AND product_id = ? AND seam_key = ? AND consumer_block_key = ?
        """,
        (org_id, product_id, seam_key, consumer_block_key),
    ).fetchone()
    if existing is None:
        conn.execute(
            """
            INSERT INTO seam_consumers
                (id, tenant_id, product_id, seam_key, consumer_block_key, evidence,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), org_id, product_id, seam_key, consumer_block_key, evidence, now, now),
        )
    else:
        conn.execute(
            "UPDATE seam_consumers SET evidence = ?, updated_at = ? WHERE id = ?",
            (evidence, now, existing["id"]),
        )
    if replace_unknown and evidence == "declared":
        conn.execute(
            """
            DELETE FROM seam_consumers
             WHERE tenant_id = ? AND product_id = ? AND seam_key = ? AND evidence = 'unknown'
               AND consumer_block_key != ?
            """,
            (org_id, product_id, seam_key, consumer_block_key),
        )
    conn.commit()
    row = conn.execute(
        """
        SELECT * FROM seam_consumers
         WHERE tenant_id = ? AND product_id = ? AND seam_key = ? AND consumer_block_key = ?
        """,
        (org_id, product_id, seam_key, consumer_block_key),
    ).fetchone()
    return dict(row)


def delete_seam_consumer(
    conn: sqlite3.Connection, org_id: str, product_id: str, seam_key: str, consumer_block_key: str
) -> bool:
    cur = conn.execute(
        """
        DELETE FROM seam_consumers
         WHERE tenant_id = ? AND product_id = ? AND seam_key = ? AND consumer_block_key = ?
        """,
        (org_id, product_id, seam_key, consumer_block_key),
    )
    conn.commit()
    return cur.rowcount > 0


def list_seams_with_consumers(conn: sqlite3.Connection, org_id: str, product_id: str) -> List[dict]:
    """Every seam with its consumer rows joined in — the read level 1 (`tasks/07`) and
    the roster API both need, written once so four call sites don't invent it.

    The unknown-consumer rule (ADR 0093 §5), implemented **once**, here: a seam whose
    consumer list includes any `evidence == 'unknown'` row gets `consumers_state ==
    'unknown'` and a non-null `consumers_message`. `consumers_state == 'known'` — and
    only that — may report `consumers == []` as "no consumers"."""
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
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    *,
    block_keys: Optional[List[str]] = None,
) -> List[dict]:
    if block_keys is not None:
        if not block_keys:
            return []
        placeholders = ",".join("?" for _ in block_keys)
        rows = conn.execute(
            f"""
            SELECT * FROM block_realizations
             WHERE tenant_id = ? AND product_id = ? AND block_key IN ({placeholders})
             ORDER BY block_key, path
            """,
            (org_id, product_id, *block_keys),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM block_realizations WHERE tenant_id = ? AND product_id = ? ORDER BY block_key, path",
            (org_id, product_id),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_block_realization(
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    *,
    repo_connection_id: str,
    block_key: str,
    path: str,
    source: str,
) -> dict:
    """Insert or overwrite one `block_realizations` row by `(product_id,
    repo_connection_id, block_key, path)`. Replaces migration 0024's dropped
    per-connection edge table — a block in the middle, spanning repos (ADR 0093 §4)."""
    now = _now()
    existing = conn.execute(
        """
        SELECT * FROM block_realizations
         WHERE tenant_id = ? AND product_id = ? AND repo_connection_id = ?
           AND block_key = ? AND path = ?
        """,
        (org_id, product_id, repo_connection_id, block_key, path),
    ).fetchone()
    if existing is None:
        conn.execute(
            """
            INSERT INTO block_realizations
                (id, tenant_id, product_id, repo_connection_id, block_key, path, source,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), org_id, product_id, repo_connection_id, block_key, path, source, now, now),
        )
    else:
        conn.execute(
            "UPDATE block_realizations SET source = ?, updated_at = ? WHERE id = ?",
            (source, now, existing["id"]),
        )
    conn.commit()
    row = conn.execute(
        """
        SELECT * FROM block_realizations
         WHERE tenant_id = ? AND product_id = ? AND repo_connection_id = ?
           AND block_key = ? AND path = ?
        """,
        (org_id, product_id, repo_connection_id, block_key, path),
    ).fetchone()
    return dict(row)


def delete_block_realization(
    conn: sqlite3.Connection,
    org_id: str,
    product_id: str,
    *,
    repo_connection_id: str,
    block_key: str,
    path: str,
) -> bool:
    cur = conn.execute(
        """
        DELETE FROM block_realizations
         WHERE tenant_id = ? AND product_id = ? AND repo_connection_id = ?
           AND block_key = ? AND path = ?
        """,
        (org_id, product_id, repo_connection_id, block_key, path),
    )
    conn.commit()
    return cur.rowcount > 0


def delete_block_realizations_for_connection(
    conn: sqlite3.Connection, org_id: str, product_id: str, repo_connection_id: str
) -> int:
    """Removing a repo cascades to every `block_realizations` row it contributed (unit
    U3, ADR 0139 VD3) — a block realized by other repos too keeps its rows for them."""
    cur = conn.execute(
        "DELETE FROM block_realizations "
        "WHERE tenant_id = ? AND product_id = ? AND repo_connection_id = ?",
        (org_id, product_id, repo_connection_id),
    )
    conn.commit()
    return cur.rowcount


def remove_repo_from_parts_answer(
    conn: sqlite3.Connection, org_id: str, product_profile_id: str, repo_url: str
) -> int:
    """Removing a repo strips its items out of the `parts` profile answer (unit U3,
    ADR 0139 VD3) — items belonging to another repo are untouched. Field key is
    literally `parts` (ontology v3, unit U3 tasks/02); on a v2-only profile (this
    session) no such answer exists yet and this is a no-op. A raw update, not
    `upsert_profile_answer`: this is a structural cascade, not a new observation, so
    it must not bump `version` or touch `status`/`produced_by`."""
    row = conn.execute(
        "SELECT id, value_json FROM product_profile_answers "
        "WHERE product_profile_id = ? AND field_key = 'parts' AND tenant_id = ?",
        (product_profile_id, org_id),
    ).fetchone()
    if row is None:
        return 0
    items = json.loads(row["value_json"]) or []
    if not isinstance(items, list):
        return 0
    kept = [item for item in items if not (isinstance(item, dict) and item.get("repo_url") == repo_url)]
    removed = len(items) - len(kept)
    if removed:
        conn.execute(
            "UPDATE product_profile_answers SET value_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(kept), _now(), row["id"]),
        )
        conn.commit()
    return removed


# --- Dossier touches & hand-offs (unit D8, ADR 0094 §2/§3) ------------------

_DOSSIER_TOUCH_TARGET_TYPES = ("block", "seam", "section")
_DOSSIER_TOUCH_KINDS = ("predicted", "actual")


def add_dossier_touches(
    conn: sqlite3.Connection,
    org_id: str,
    dossier_id: str,
    *,
    kind: str,
    touches: List[dict],
    source: Optional[str] = None,
) -> int:
    """Insert `dossier_touches` rows, idempotent on `UNIQUE(dossier_id, target_type,
    target_key, kind)`. `kind` ∈ `predicted｜actual` — `predicted` is written at level 1
    (`tasks/07`), `actual` at close (`tasks/09`); **neither ever overwrites the other**
    (ADR 0094 §5), so this only ever inserts. Each item in `touches` is
    `{"target_type", "target_key"}`. Returns the number of rows actually inserted."""
    if kind not in _DOSSIER_TOUCH_KINDS:
        raise ValueError(f"dossier_touches.kind must be one of {_DOSSIER_TOUCH_KINDS}, got {kind!r}")
    inserted = 0
    now = _now()
    for touch in touches:
        target_type = touch["target_type"]
        target_key = touch["target_key"]
        if target_type not in _DOSSIER_TOUCH_TARGET_TYPES:
            raise ValueError(
                f"dossier_touches.target_type must be one of {_DOSSIER_TOUCH_TARGET_TYPES}, got {target_type!r}"
            )
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO dossier_touches
                (id, tenant_id, dossier_id, target_type, target_key, kind, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), org_id, dossier_id, target_type, target_key, kind, source, now),
        )
        inserted += cur.rowcount
    conn.commit()
    return inserted


def list_dossier_touches(
    conn: sqlite3.Connection, org_id: str, dossier_id: str, *, kind: Optional[str] = None
) -> List[dict]:
    sql = "SELECT * FROM dossier_touches WHERE tenant_id = ? AND dossier_id = ?"
    params: list = [org_id, dossier_id]
    if kind is not None:
        sql += " AND kind = ?"
        params.append(kind)
    sql += " ORDER BY target_type, target_key, kind"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


# --- experience_entries (unit D18, ADR 0112 §2/§3) ------------------------
# The outcome half of a completed work execution. VD1: scoped by tenant_id only, no
# agent partition column. VD2: not a second digest, not a seventh packet type. VD10:
# no signature column. Nothing reads these rows yet — `tasks/03` is the first reader.

def next_experience_sequence(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> int:
    """The next monotonic `sequence` for `(tenant_id, dossier_id)`, so a run of recycles
    keeps the order they fired in. Starts at 0."""
    row = conn.execute(
        "SELECT MAX(sequence) FROM experience_entries WHERE tenant_id = ? AND dossier_id = ?",
        (org_id, dossier_id),
    ).fetchone()
    return 0 if row is None or row[0] is None else int(row[0]) + 1


def write_experience_entry(
    conn: sqlite3.Connection,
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
    """Insert one `experience_entries` row. `work_kind` is copied from `dossiers.work_kind`
    by the caller — no vocabulary is re-declared here (VD4). Returns the row id."""
    entry_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO experience_entries
            (id, tenant_id, dossier_id, work_kind, event, decision, reason,
             conditions_json, payload_json, sequence, occurred_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            entry_id, org_id, dossier_id, work_kind, event, decision, reason,
            conditions_json, json.dumps(payload), sequence, occurred_at or _now(),
        ),
    )
    conn.commit()
    return entry_id


def list_experience_entries(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    work_kind: Optional[str] = None,
    since_sequence: Optional[int] = None,
    limit: Optional[int] = None,
) -> List[dict]:
    sql = "SELECT * FROM experience_entries WHERE tenant_id = ?"
    params: list = [org_id]
    if work_kind is not None:
        sql += " AND work_kind = ?"
        params.append(work_kind)
    if since_sequence is not None:
        sql += " AND sequence >= ?"
        params.append(since_sequence)
    sql += " ORDER BY occurred_at, sequence"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


# --- wiki_pages (unit D18, ADR 0112 §6/§7/§8) -----------------------------
# The product how-to wiki, one per tenant (VD3). VD9: pages 1–5 are authored and a
# compiled pass may never write them — enforced by `wiki.guard_wiki_write`, called
# below on every write, not by a prompt. VD10: no signature column, nothing is stale,
# no route here creates an approval. Seeding (five authored pages + nine skill rows)
# lives in `agent_monitoring/wiki.ensure_wiki_seeded`; the nine skill rows are
# OVERWRITABLE SEEDS, not a protected floor.

def upsert_wiki_page(
    conn: sqlite3.Connection,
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
    """Insert or replace the `(tenant_id, scope, page_key)` row, bumping `version` on
    every write (or setting it to `version` when the caller passes an explicit one).
    Raises `wiki.WikiPageOriginError` if `origin='compiled'` targets an authored page."""
    from agent_monitoring import wiki

    wiki.guard_wiki_write(scope, page_key, origin)
    now = _now()
    existing = conn.execute(
        "SELECT id, version FROM wiki_pages WHERE tenant_id = ? AND scope = ? AND page_key = ?",
        (org_id, scope, page_key),
    ).fetchone()
    if existing is None:
        new_version = 1 if version is None else version
        conn.execute(
            """
            INSERT INTO wiki_pages
                (id, tenant_id, scope, page_key, origin, body_md, version,
                 input_digest, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                wiki.new_wiki_page_id(), org_id, scope, page_key, origin, body_md,
                new_version, input_digest, now, updated_by,
            ),
        )
    else:
        new_version = (int(existing["version"]) + 1) if version is None else version
        conn.execute(
            """
            UPDATE wiki_pages
               SET origin = ?, body_md = ?, version = ?, input_digest = ?,
                   updated_at = ?, updated_by = ?
             WHERE id = ?
            """,
            (origin, body_md, new_version, input_digest, now, updated_by, existing["id"]),
        )
    conn.commit()
    return get_wiki_page(conn, org_id, scope, page_key)


def get_wiki_page(
    conn: sqlite3.Connection, org_id: str, scope: str, page_key: str
) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM wiki_pages WHERE tenant_id = ? AND scope = ? AND page_key = ?",
        (org_id, scope, page_key),
    ).fetchone()
    return dict(row) if row else None


def list_wiki_pages(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    scope: Optional[str] = None,
    origin: Optional[str] = None,
) -> List[dict]:
    sql = "SELECT * FROM wiki_pages WHERE tenant_id = ?"
    params: list = [org_id]
    if scope is not None:
        sql += " AND scope = ?"
        params.append(scope)
    if origin is not None:
        sql += " AND origin = ?"
        params.append(origin)
    sql += " ORDER BY scope, page_key"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def delete_wiki_page(
    conn: sqlite3.Connection, org_id: str, scope: str, page_key: str
) -> bool:
    cur = conn.execute(
        "DELETE FROM wiki_pages WHERE tenant_id = ? AND scope = ? AND page_key = ?",
        (org_id, scope, page_key),
    )
    conn.commit()
    return cur.rowcount > 0


# --- packets (unit D10, ADR 0099 §1/§2/§3) ---------------------------------

# The provenance triple (ADR 0099 §4, spec phase-d/19 `tasks/03` Step 1). `absent` is a
# first-class value, not a missing row: "the customer declined this step and produced
# nothing" is information a NULL cannot carry (spec Review Note 1).
PACKET_PRODUCERS = ("agent", "customer_upload", "absent")


def _coerce_packet(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["repo_connection_ids"] = json.loads(d["repo_connection_ids"])
    d["payload_json"] = json.loads(d["payload_json"])
    return d


def create_packet(
    conn: sqlite3.Connection,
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
    """Create one packet (ADR 0099 §1's envelope). `version` is monotonic per
    `(tenant_id, subject_id, type)`. **`repo_handoff` is write-once** per
    `(subject_id, repo_connection_id)` — a second write raises `ValueError`, carrying
    forward D8's write-once rule verbatim (ADR 0094 §3, ADR 0099 §3 fold);
    every other type may have several versions."""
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
    row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) FROM packets WHERE tenant_id = ? AND subject_id = ? AND type = ?",
        (org_id, subject_id, type),
    ).fetchone()
    version = (row[0] or 0) + 1
    packet_id = str(uuid.uuid4())
    now = _now()
    if status == "signed" and signed_at is None:
        signed_at = now
    conn.execute(
        """
        INSERT INTO packets
            (id, tenant_id, type, version, producer, produced_by, signed_by, signed_at,
             signed_against, subject_type, subject_id, repo_connection_ids, payload_json,
             supersedes, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            packet_id, org_id, type, version, producer, produced_by, signed_by, signed_at,
            signed_against, subject_type, subject_id, json.dumps(repo_connection_ids),
            json.dumps(payload_json), supersedes, status, now,
        ),
    )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def get_packet(conn: sqlite3.Connection, org_id: str, packet_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM packets WHERE id = ? AND tenant_id = ?", (packet_id, org_id)
    ).fetchone()
    return _coerce_packet(row) if row else None


def list_packets(
    conn: sqlite3.Connection,
    org_id: str,
    *,
    subject_type: Optional[str] = None,
    subject_id: Optional[str] = None,
    type: Optional[str] = None,
    repo_connection_id: Optional[str] = None,
) -> List[dict]:
    sql = "SELECT * FROM packets WHERE tenant_id = ?"
    params: list = [org_id]
    if subject_type is not None:
        sql += " AND subject_type = ?"
        params.append(subject_type)
    if subject_id is not None:
        sql += " AND subject_id = ?"
        params.append(subject_id)
    if type is not None:
        sql += " AND type = ?"
        params.append(type)
    sql += " ORDER BY subject_id, type, version"
    rows = [_coerce_packet(r) for r in conn.execute(sql, params).fetchall()]
    if repo_connection_id is not None:
        rows = [r for r in rows if repo_connection_id in r["repo_connection_ids"]]
    return rows


def sign_packet(
    conn: sqlite3.Connection, org_id: str, packet_id: str, *, signed_by: str, signed_against: Optional[int] = None
) -> dict:
    """The **only** path that moves a packet to `signed` — a human action, always
    (ADR 0035, ADR 0099 §5). Callers that already hold a human's identity from an
    approval resolution (e.g. the level-1 dispatch cutting a `repo_handoff`) pass
    `status='signed'` directly to `create_packet` instead of calling this."""
    packet = get_packet(conn, org_id, packet_id)
    if packet is None:
        raise LookupError(f"No packet {packet_id!r} for org {org_id!r}")
    conn.execute(
        "UPDATE packets SET status = 'signed', signed_by = ?, signed_at = ?, signed_against = ? WHERE id = ? AND tenant_id = ?",
        (signed_by, _now(), signed_against if signed_against is not None else packet["version"], packet_id, org_id),
    )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def supersede_packet(
    conn: sqlite3.Connection, org_id: str, packet_id: str, *, payload_json: dict, producer: str = "agent", produced_by: Optional[str] = None
) -> dict:
    """Create a new version of `packet_id`'s packet, superseding it. **No cascade**
    (ADR 0099 §3 Review Note 12) — nothing derived from the superseded packet is
    regenerated here; that is a caller's decision, not this function's."""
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
    conn.execute(
        "UPDATE packets SET status = 'superseded' WHERE id = ? AND tenant_id = ?", (packet_id, org_id)
    )
    conn.commit()
    return new_packet


def withdraw_packet(
    conn: sqlite3.Connection, org_id: str, packet_id: str, reason: Optional[str] = None
) -> dict:
    """Set a packet `withdrawn`. `reason` (ADR 0178) is recorded on `payload_json` as
    `withdrawn_reason` — no column, no migration."""
    if reason:
        packet = get_packet(conn, org_id, packet_id)
        if packet:
            payload = dict(packet["payload_json"] or {})
            payload["withdrawn_reason"] = reason
            conn.execute(
                "UPDATE packets SET payload_json = ? WHERE id = ? AND tenant_id = ?",
                (json.dumps(payload), packet_id, org_id),
            )
    conn.execute(
        "UPDATE packets SET status = 'withdrawn' WHERE id = ? AND tenant_id = ?", (packet_id, org_id)
    )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


def mark_packet_superseded(conn: sqlite3.Connection, org_id: str, packet_id: str) -> dict:
    """Unit D12 tasks/02 (ADR 0102 §2). Marks a packet `superseded` the moment a recycle
    is requested — before its regeneration job has necessarily produced a replacement.
    If the job fails, the packet stays `superseded` and the failure is visible rather
    than silently staying authoritative for a redo nobody completed; recycle is never
    auto-retried (Review Note 5). `supersede_packet` (called if/when the job succeeds and
    writes the real replacement) re-asserts the same status update — idempotent."""
    conn.execute(
        "UPDATE packets SET status = 'superseded' WHERE id = ? AND tenant_id = ?", (packet_id, org_id)
    )
    conn.commit()
    return get_packet(conn, org_id, packet_id)


# --- Feature scores (unit D12 tasks/03, ADR 0102 §4/§5) ---------------------
# The advisory RICE row, versioned per dossier. `agent_monitoring/feature_score.py`
# computes the values; this layer only ever inserts (VD6, Review Note 10) — there is no
# `update_feature_score`.

FEATURE_SCORE_SOURCES = ("derived", "human")


def _coerce_feature_score(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["risk_snapshot_json"] = json.loads(d["risk_snapshot_json"]) if d["risk_snapshot_json"] else None
    return d


def create_feature_score(
    conn: sqlite3.Connection,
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
    """Insert the next version of the dossier's feature score. Never updates an existing
    row — `feature_score.py` is the only caller, and it always computes `rice` itself
    (`None` while `reach` is empty) before calling this."""
    row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) FROM feature_scores WHERE tenant_id = ? AND dossier_id = ?",
        (org_id, dossier_id),
    ).fetchone()
    version = (row[0] or 0) + 1
    rice = (reach * impact * confidence / effort) if (reach is not None and effort) else None
    score_id = str(uuid.uuid4())
    now = _now()
    conn.execute(
        """
        INSERT INTO feature_scores
            (id, tenant_id, dossier_id, version, reach, impact, confidence, effort, rice,
             reach_source, impact_source, confidence_source, effort_source,
             risk_snapshot_json, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            score_id, org_id, dossier_id, version, reach, impact, confidence, effort, rice,
            reach_source, impact_source, confidence_source, effort_source,
            json.dumps(risk_snapshot) if risk_snapshot is not None else None, created_by, now,
        ),
    )
    conn.commit()
    return get_feature_score(conn, org_id, dossier_id, version)


def get_feature_score(conn: sqlite3.Connection, org_id: str, dossier_id: str, version: int) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM feature_scores WHERE tenant_id = ? AND dossier_id = ? AND version = ?",
        (org_id, dossier_id, version),
    ).fetchone()
    return _coerce_feature_score(row) if row else None


def get_latest_feature_score(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM feature_scores WHERE tenant_id = ? AND dossier_id = ? ORDER BY version DESC LIMIT 1",
        (org_id, dossier_id),
    ).fetchone()
    return _coerce_feature_score(row) if row else None


def list_feature_scores(conn: sqlite3.Connection, org_id: str, dossier_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM feature_scores WHERE tenant_id = ? AND dossier_id = ? ORDER BY version",
        (org_id, dossier_id),
    ).fetchall()
    return [_coerce_feature_score(r) for r in rows]


# --- Org agent settings (Phase D spec 02, D2/D3) ----------------------------

def _coerce_agent_setting(row: sqlite3.Row) -> dict:
    # SQLite has no native boolean type — the column round-trips as 0/1 (sqlite3.Row),
    # so cast it back to bool at the accessor boundary rather than leaking an int where
    # every caller (the API's `enabled: bool` contract, the SPA's TS type) expects bool.
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    return d


def get_org_agent_setting(conn: sqlite3.Connection, org_id: str, agent_name: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM org_agent_settings WHERE org_id = ? AND agent_name = ?", (org_id, agent_name)
    ).fetchone()
    return _coerce_agent_setting(row) if row else None


def list_org_agent_settings(conn: sqlite3.Connection, org_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM org_agent_settings WHERE org_id = ?", (org_id,)
    ).fetchall()
    return [_coerce_agent_setting(row) for row in rows]


def set_org_agent_setting(
    conn: sqlite3.Connection, org_id: str, agent_name: str, enabled: bool, updated_by: str
) -> dict:
    conn.execute(
        """
        INSERT INTO org_agent_settings (org_id, agent_name, enabled, updated_by, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (org_id, agent_name) DO UPDATE SET
            enabled = excluded.enabled,
            updated_by = excluded.updated_by,
            updated_at = excluded.updated_at
        """,
        (org_id, agent_name, enabled, updated_by, _now()),
    )
    conn.commit()
    return get_org_agent_setting(conn, org_id, agent_name)


# --- API tokens (bearer PAT, ADR 0020) ---------------------------------------

def create_api_token(
    conn: sqlite3.Connection,
    token_id: str,
    user_id: str,
    org_id: str,
    name: str,
    token_hash: str,
    prefix: str,
    expires_at: Optional[str],
) -> None:
    conn.execute(
        """
        INSERT INTO api_tokens
            (id, user_id, org_id, name, token_hash, prefix, created_at, last_used_at, expires_at, revoked_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, NULL)
        """,
        (token_id, user_id, org_id, name, token_hash, prefix, _now(), expires_at),
    )
    conn.commit()


def list_api_tokens(conn: sqlite3.Connection, user_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM api_tokens WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_api_token_by_hash(conn: sqlite3.Connection, token_hash: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM api_tokens WHERE token_hash = ? AND revoked_at IS NULL", (token_hash,)
    ).fetchone()
    return dict(row) if row else None


def touch_api_token(conn: sqlite3.Connection, token_id: str) -> None:
    conn.execute("UPDATE api_tokens SET last_used_at = ? WHERE id = ?", (_now(), token_id))
    conn.commit()


def revoke_api_token(conn: sqlite3.Connection, user_id: str, token_id: str) -> bool:
    cur = conn.execute(
        "UPDATE api_tokens SET revoked_at = ? WHERE id = ? AND user_id = ? AND revoked_at IS NULL",
        (_now(), token_id, user_id),
    )
    conn.commit()
    return cur.rowcount > 0


# --- Internal service credentials (ADR 0191, unit R21) ----------------------

def create_internal_service_credential(
    conn: sqlite3.Connection,
    cred_id: str,
    org_id: str,
    name: str,
    token_hash: str,
    token_encrypted: str,
    prefix: str,
    expires_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO internal_service_credentials
            (id, org_id, name, token_hash, token_encrypted, prefix, created_at, expires_at, rotated_at, revoked_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
        """,
        (cred_id, org_id, name, token_hash, token_encrypted, prefix, _now(), expires_at),
    )
    conn.commit()


def get_internal_service_credential_by_org(conn: sqlite3.Connection, org_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM internal_service_credentials WHERE org_id = ? AND revoked_at IS NULL",
        (org_id,),
    ).fetchone()
    return dict(row) if row else None


def get_internal_service_credential_by_hash(conn: sqlite3.Connection, token_hash: str) -> Optional[dict]:
    row = conn.execute(
        """
        SELECT * FROM internal_service_credentials
        WHERE token_hash = ? AND revoked_at IS NULL AND expires_at > ?
        """,
        (token_hash, _now()),
    ).fetchone()
    return dict(row) if row else None


def revoke_internal_service_credential(conn: sqlite3.Connection, cred_id: str) -> None:
    conn.execute(
        "UPDATE internal_service_credentials SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
        (_now(), cred_id),
    )
    conn.commit()


# --- Notification preferences + delivery ledger (Phase D spec 08, task 01) -

def get_notification_preference(
    conn: sqlite3.Connection, user_id: str, org_id: str, event_type: str, channel: str
) -> Optional[str]:
    row = conn.execute(
        """
        SELECT frequency FROM notification_preferences
        WHERE user_id = ? AND org_id = ? AND event_type = ? AND channel = ?
        """,
        (user_id, org_id, event_type, channel),
    ).fetchone()
    return row["frequency"] if row else None


def upsert_notification_preference(
    conn: sqlite3.Connection, user_id: str, org_id: str, event_type: str, channel: str, frequency: str
) -> None:
    conn.execute(
        """
        INSERT INTO notification_preferences (user_id, org_id, event_type, channel, frequency, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (user_id, org_id, event_type, channel)
        DO UPDATE SET frequency = excluded.frequency
        """,
        (user_id, org_id, event_type, channel, frequency, _now()),
    )
    conn.commit()


def list_notification_preferences(conn: sqlite3.Connection, user_id: str, org_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM notification_preferences WHERE user_id = ? AND org_id = ?",
        (user_id, org_id),
    ).fetchall()
    return [dict(row) for row in rows]


def find_recent_delivery(
    conn: sqlite3.Connection, run_id: str, user_id: str, channel: str
) -> Optional[dict]:
    """The dedupe check: is there already an open notification for this (run, user,
    channel)? One run's several approvals collapse into one delivery per recipient
    rather than one per approval."""
    row = conn.execute(
        """
        SELECT * FROM notification_deliveries
        WHERE run_id = ? AND user_id = ? AND channel = ?
        ORDER BY sent_at DESC LIMIT 1
        """,
        (run_id, user_id, channel),
    ).fetchone()
    return dict(row) if row else None


def record_notification_delivery(
    conn: sqlite3.Connection,
    delivery_id: str,
    run_id: str,
    user_id: str,
    channel: str,
    status: str,
    approval_id: Optional[str] = None,
    external_ref: Optional[str] = None,
) -> None:
    conn.execute(
        """
        INSERT INTO notification_deliveries
            (id, approval_id, run_id, user_id, channel, external_ref, status, sent_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (delivery_id, approval_id, run_id, user_id, channel, external_ref, status, _now()),
    )
    conn.commit()


def list_queued_notification_deliveries(conn: sqlite3.Connection) -> List[dict]:
    """Digest-frequency deliveries (ADR 0023): rows a digest-preference recipient is
    still owed. A "queued" row *is* the cursor — the digest pass sends one bundled email
    per user for everything queued, then flips each row to "sent" via
    `mark_notification_delivery_status`, so there is no separate last-digest-sent column."""
    rows = conn.execute(
        """
        SELECT d.*, u.email AS user_email, a.type AS approval_type,
               a.pr_url AS pr_url, a.tenant_id AS org_id
        FROM notification_deliveries d
        JOIN users u ON u.id = d.user_id
        LEFT JOIN approvals a ON a.id = d.approval_id
        WHERE d.status = 'queued'
        ORDER BY d.user_id, d.sent_at ASC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def mark_notification_delivery_status(conn: sqlite3.Connection, delivery_id: str, status: str) -> None:
    conn.execute(
        "UPDATE notification_deliveries SET status = ? WHERE id = ?", (status, delivery_id)
    )
    conn.commit()


# --- Sessions & digests (Phase D spec 09, task 01) -------------------------

def open_session(
    conn: sqlite3.Connection, session_id: str, org_id: str, repo: str, title: str,
    opened_by: Optional[str], opened_at: str, dossier_id: Optional[str] = None,
) -> dict:
    conn.execute(
        """
        INSERT INTO sessions (id, org_id, repo, title, opened_by, opened_at, dossier_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (session_id, org_id, repo, title, opened_by, opened_at, dossier_id),
    )
    conn.commit()
    return get_session(conn, org_id, session_id)


def get_session_by_dossier_id(
    conn: sqlite3.Connection, org_id: str, dossier_id: str
) -> Optional[dict]:
    """The session bound 1:1 to a Feature Dossier (D7/ADR 0049). Returns None for a
    dossier opened before task 03 shipped (no session row)."""
    row = conn.execute(
        "SELECT * FROM sessions WHERE org_id = ? AND dossier_id = ?", (org_id, dossier_id)
    ).fetchone()
    return dict(row) if row else None


def set_session_input_digest(
    conn: sqlite3.Connection, session_id: str, input_digest: str
) -> None:
    """The Stage-2 gate (D9): stored after a `write-session-digest` job re-drafts, so an
    unchanged re-run recomputes the same digest and no-ops without an LLM call."""
    conn.execute(
        "UPDATE sessions SET input_digest = ? WHERE id = ?", (input_digest, session_id)
    )
    conn.commit()


def close_session(conn: sqlite3.Connection, session_id: str, org_id: str, closed_at: str) -> Optional[dict]:
    conn.execute(
        "UPDATE sessions SET closed_at = ? WHERE id = ? AND org_id = ?",
        (closed_at, session_id, org_id),
    )
    conn.commit()
    return get_session(conn, org_id, session_id)


def add_run_to_session(conn: sqlite3.Connection, session_id: str, run_id: str) -> bool:
    """A run belongs to at most one session. Returns False (no-ops) if the run is
    already linked to a *different* session; re-linking to the same session is a
    harmless no-op that returns True."""
    row = conn.execute(
        "SELECT session_id FROM session_runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    if row is not None:
        return row["session_id"] == session_id
    conn.execute(
        "INSERT INTO session_runs (session_id, run_id) VALUES (?, ?)", (session_id, run_id)
    )
    conn.commit()
    return True


def get_session(conn: sqlite3.Connection, org_id: str, session_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM sessions WHERE id = ? AND org_id = ?", (session_id, org_id)
    ).fetchone()
    return dict(row) if row else None


def list_sessions(
    conn: sqlite3.Connection, org_id: str, repo: Optional[str] = None,
    actor: Optional[str] = None,
) -> List[dict]:
    query = "SELECT * FROM sessions WHERE org_id = ?"
    params: List[str] = [org_id]
    if repo:
        query += " AND repo = ?"
        params.append(repo)
    if actor:
        query += " AND opened_by = ?"
        params.append(actor)
    query += " ORDER BY opened_at DESC"
    rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def list_session_runs(conn: sqlite3.Connection, session_id: str) -> List[dict]:
    rows = conn.execute(
        """
        SELECT r.* FROM runs r
        JOIN session_runs sr ON sr.run_id = r.run_id
        WHERE sr.session_id = ?
        ORDER BY r.started_at ASC
        """,
        (session_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def save_session_digest(
    conn: sqlite3.Connection, session_id: str, digest_markdown: str,
    digest_path: Optional[str], expires_at: Optional[str],
) -> None:
    conn.execute(
        """
        UPDATE sessions
        SET digest_markdown = ?, digest_path = ?, expires_at = ?
        WHERE id = ?
        """,
        (digest_markdown, digest_path, expires_at, session_id),
    )
    conn.commit()


def review_session_digest(
    conn: sqlite3.Connection, session_id: str, org_id: str, digest_markdown: str,
    reviewed_by: str, reviewed_at: str,
) -> Optional[dict]:
    conn.execute(
        """
        UPDATE sessions
        SET digest_markdown = ?, reviewed_by = ?, reviewed_at = ?
        WHERE id = ? AND org_id = ?
        """,
        (digest_markdown, reviewed_by, reviewed_at, session_id, org_id),
    )
    conn.commit()
    return get_session(conn, org_id, session_id)


def list_org_sessions_with_digests(conn: sqlite3.Connection, org_id: str) -> List[dict]:
    """Every session in the org with a non-null digest — what
    docs_bridge.materialize_session_digests walks to (re)write session-digests/*.md."""
    rows = conn.execute(
        "SELECT * FROM sessions WHERE org_id = ? AND digest_markdown IS NOT NULL",
        (org_id,),
    ).fetchall()
    return [dict(row) for row in rows]


# --- signal_records / incident_records (unit U8, ADR 0174 §10) ----------------
# `signal_records` is the digest's only cross-run memory: `upsert_signal_shown` writes the
# fact "this was shown" and never a human state; `known`/`fixed` move only through the
# marking route (tasks/02). `incident_records` is a plain log a person writes — this task
# only reads it.

def upsert_signal_shown(
    conn: sqlite3.Connection,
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
    """Record that a run displayed this signature. A new row starts as `shown`; an existing
    row keeps its state (`known` / `fixed` stay a person's call) and only moves its
    last_seen, plus last_shown_at when `shown_at` is given (the run displayed it)."""
    now = _now()
    conn.execute(
        """
        INSERT INTO signal_records
            (id, tenant_id, product_id, signature_hash, masked_template, service, exception_type,
             top_frame, state, first_seen, last_seen, last_shown_at, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'shown', ?, ?, ?, ?, ?)
        ON CONFLICT (tenant_id, product_id, signature_hash) DO UPDATE
           SET last_seen = excluded.last_seen, last_shown_at = COALESCE(excluded.last_shown_at, signal_records.last_shown_at),
               updated_at = excluded.updated_at
        """,
        (
            uuid.uuid4().hex, org_id, product_id, signature_hash, masked_template, service,
            exception_type, top_frame, seen_at, seen_at, shown_at, now, now,
        ),
    )
    conn.commit()


def list_signal_records(conn: sqlite3.Connection, org_id: str, product_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM signal_records WHERE tenant_id = ? AND product_id = ? ORDER BY first_seen",
        (org_id, product_id),
    ).fetchall()
    return [dict(r) for r in rows]


def list_incident_records(conn: sqlite3.Connection, org_id: str, product_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM incident_records WHERE tenant_id = ? AND product_id = ? ORDER BY incident_date DESC",
        (org_id, product_id),
    ).fetchall()
    return [dict(r) for r in rows]


def set_signal_state(
    conn: sqlite3.Connection,
    org_id: str,
    signal_id: str,
    *,
    state: str,
    marked_by: str,
    fixed_reference: Optional[str] = None,
) -> Optional[dict]:
    """A person's mark (`known` | `fixed`) — the only writer of a human state. Returns the
    updated row, or None when the signal is not in this org."""
    cur = conn.execute(
        "UPDATE signal_records SET state = ?, marked_by = ?, fixed_reference = ?, updated_at = ?, "
        "last_shown_at = CASE WHEN ? = 'fixed' THEN NULL ELSE last_shown_at END "
        "WHERE id = ? AND tenant_id = ?",
        (state, marked_by, fixed_reference, _now(), state, signal_id, org_id),
    )
    conn.commit()
    if not cur.rowcount:
        return None
    row = conn.execute("SELECT * FROM signal_records WHERE id = ?", (signal_id,)).fetchone()
    return dict(row)


def insert_incident_record(
    conn: sqlite3.Connection,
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
    """The Record-incident form's write (source `app`) — never called by a digest run."""
    row_id = uuid.uuid4().hex
    conn.execute(
        """
        INSERT INTO incident_records
            (id, tenant_id, product_id, title, incident_date, severity, files_json, summary,
             root_cause, fix_reference, source, body_md, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'app', ?, ?, ?)
        """,
        (row_id, org_id, product_id, title, incident_date, severity, json.dumps(files), summary,
         root_cause, fix_reference, body_md, created_by, _now()),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM incident_records WHERE id = ?", (row_id,)).fetchone())


from pathlib import Path

import pytest

from agent_monitoring import db
from agent_monitoring.history import AgentRunRecord


@pytest.fixture
def conn(tmp_path: Path):
    connection = db.get_connection(tmp_path / "test.db")
    yield connection
    connection.close()


def _run_record(run_id="run-1", tenant_id="local", status="running") -> AgentRunRecord:
    return AgentRunRecord(
        run_id=run_id,
        tenant_id=tenant_id,
        repo="octo/demo",
        pr_number=42,
        action="correct",
        deployment_model="A",
        status=status,
        started_at="2026-08-10T00:00:00+00:00",
    )


def test_record_run_start_and_get(conn):
    db.record_run_start(conn, _run_record())

    run = db.get_run(conn, "local", "run-1")

    assert run is not None
    assert run["tenant_id"] == "local"
    assert run["repo"] == "octo/demo"
    assert run["status"] == "running"
    assert run["completed_at"] is None


def test_get_run_missing_returns_none(conn):
    assert db.get_run(conn, "local", "nope") is None


def test_record_run_complete_updates_status(conn):
    db.record_run_start(conn, _run_record())

    db.record_run_complete(conn, "run-1", status="succeeded", report_chars=120)

    run = db.get_run(conn, "local", "run-1")
    assert run["status"] == "succeeded"
    assert run["report_chars"] == 120
    assert run["completed_at"] is not None


def test_record_run_complete_with_error(conn):
    db.record_run_start(conn, _run_record())

    db.record_run_complete(conn, "run-1", status="failed", error="boom")

    run = db.get_run(conn, "local", "run-1")
    assert run["status"] == "failed"
    assert run["error"] == "boom"


def test_list_runs_filters_and_orders(conn):
    db.record_run_start(conn, _run_record(run_id="run-1", tenant_id="local"))
    db.record_run_start(conn, _run_record(run_id="run-2", tenant_id="other"))
    db.record_run_start(conn, _run_record(run_id="run-3", tenant_id="local", status="failed"))

    local_runs = db.list_runs(conn, "local")
    assert {r["run_id"] for r in local_runs} == {"run-1", "run-3"}

    failed_runs = db.list_runs(conn, "local", status="failed")
    assert [r["run_id"] for r in failed_runs] == ["run-3"]


def test_list_runs_respects_limit_and_offset(conn):
    for i in range(5):
        db.record_run_start(conn, _run_record(run_id=f"run-{i}"))

    page = db.list_runs(conn, "local", limit=2, offset=1)
    assert len(page) == 2


def test_context_snapshot_roundtrip(conn):
    db.record_run_start(conn, _run_record())

    assert db.get_context_snapshot(conn, "run-1") is None

    db.save_context_snapshot(conn, "run-1", '{"git_diff": "diff --git a b"}')

    snapshot = db.get_context_snapshot(conn, "run-1")
    assert snapshot == '{"git_diff": "diff --git a b"}'


def test_context_snapshot_overwrite(conn):
    db.record_run_start(conn, _run_record())
    db.save_context_snapshot(conn, "run-1", '{"v": 1}')
    db.save_context_snapshot(conn, "run-1", '{"v": 2}')

    assert db.get_context_snapshot(conn, "run-1") == '{"v": 2}'


def test_create_and_get_approval(conn):
    db.record_run_start(conn, _run_record())

    approval_id = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")

    approval = db.get_approval(conn, "local", approval_id)
    assert approval["run_id"] == "run-1"
    assert approval["type"] == "code_correction_pr"
    assert approval["status"] == "pending"
    assert approval["pr_url"] == "https://example.com/pr/1"
    assert approval["reason"] is None
    assert approval["tenant_id"] == "local"


def test_list_approvals_filters_by_status(conn):
    db.record_run_start(conn, _run_record())
    a1 = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")
    a2 = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/2")
    db.resolve_approval(conn, a2, status="approved")

    pending = db.list_approvals(conn, "local", status="pending")
    approved = db.list_approvals(conn, "local", status="approved")

    assert [a["id"] for a in pending] == [a1]
    assert [a["id"] for a in approved] == [a2]


def test_resolve_approval_reject_requires_reason_is_caller_responsibility(conn):
    db.record_run_start(conn, _run_record())
    approval_id = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")

    db.resolve_approval(conn, approval_id, status="rejected", reason="flaky test coverage")

    approval = db.get_approval(conn, "local", approval_id)
    assert approval["status"] == "rejected"
    assert approval["reason"] == "flaky test coverage"
    assert approval["resolved_at"] is not None


def test_get_approval_missing_returns_none(conn):
    assert db.get_approval(conn, "local", "nope") is None


# --- phase-b/14 (unit S2) — assigned_to / per-person approval queue -------------


def test_assigned_to_filter_isolates_two_users(conn):
    """create_approval carries assigned_to; list_approvals(assigned_to=) returns only
    that user's rows — the core "disjoint inboxes for the same org" done-condition."""
    db.record_run_start(conn, _run_record())
    a_user_a = db.create_approval(
        conn, "run-1", "feature_scope", None, persona="business_stakeholder", assigned_to="user-a"
    )
    a_user_b = db.create_approval(
        conn, "run-1", "feature_spec", None, persona="product_manager", assigned_to="user-b"
    )
    unassigned = db.create_approval(conn, "run-1", "code_correction_pr", "https://x/pr/1")

    assert [a["id"] for a in db.list_approvals(conn, "local", assigned_to="user-a")] == [a_user_a]
    assert [a["id"] for a in db.list_approvals(conn, "local", assigned_to="user-b")] == [a_user_b]
    # the unassigned (non-dossier) row is in nobody's filtered queue but still in the full list
    all_ids = {a["id"] for a in db.list_approvals(conn, "local")}
    assert {a_user_a, a_user_b, unassigned} <= all_ids


def test_set_pending_approvals_assignee_backfills_only_matching_pending_rows(conn):
    """A gate created before its persona is claimed starts NULL and is backfilled on
    claim; a different persona's gate and a resolved row are left alone."""
    db.record_run_start(conn, _run_record())
    scope = db.create_approval(conn, "run-1", "feature_scope", None, persona="business_stakeholder")
    spec = db.create_approval(conn, "run-1", "feature_spec", None, persona="product_manager")
    assert db.get_approval(conn, "local", scope)["assigned_to"] is None

    db.set_pending_approvals_assignee(conn, "local", "run-1", "business_stakeholder", "user-a")

    assert db.get_approval(conn, "local", scope)["assigned_to"] == "user-a"
    assert db.get_approval(conn, "local", spec)["assigned_to"] is None  # other persona untouched


def test_set_pending_approvals_assignee_does_not_touch_resolved_rows(conn):
    """A resolved approval's assigned_to is historical — re-claiming the persona later
    must not rewrite it. The WHERE status = 'pending' clause is what protects this."""
    db.record_run_start(conn, _run_record())
    scope = db.create_approval(
        conn, "run-1", "feature_scope", None, persona="business_stakeholder", assigned_to="user-a"
    )
    db.resolve_approval(conn, scope, status="approved", resolved_by="user-a")

    db.set_pending_approvals_assignee(conn, "local", "run-1", "business_stakeholder", "user-b")

    assert db.get_approval(conn, "local", scope)["assigned_to"] == "user-a"


def test_init_db_is_idempotent(tmp_path):
    path = tmp_path / "idempotent.db"
    conn1 = db.get_connection(path)
    conn1.close()
    conn2 = db.get_connection(path)  # re-init on existing file must not raise
    conn2.close()

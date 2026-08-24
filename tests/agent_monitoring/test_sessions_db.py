from pathlib import Path

import pytest

from agent_monitoring import db
from agent_monitoring.history import AgentRunRecord


@pytest.fixture
def conn(tmp_path: Path):
    connection = db.get_connection(tmp_path / "test.db")
    yield connection
    connection.close()


def _run_record(run_id: str) -> AgentRunRecord:
    return AgentRunRecord(
        run_id=run_id,
        tenant_id="org-1",
        repo="octo/demo",
        pr_number=1,
        action="build",
        deployment_model="A",
        status="succeeded",
        started_at="2026-08-10T00:00:00+00:00",
    )


def test_open_and_get_session(conn):
    session = db.open_session(conn, "sess-1", "org-1", "octo/demo", "Checkout work", "ana@x.com", "2026-08-10T00:00:00+00:00")
    assert session["id"] == "sess-1"
    assert session["closed_at"] is None

    fetched = db.get_session(conn, "org-1", "sess-1")
    assert fetched == session


def test_get_session_wrong_org_returns_none(conn):
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "Checkout work", "ana@x.com", "2026-08-10T00:00:00+00:00")
    assert db.get_session(conn, "org-2", "sess-1") is None


def test_close_session_sets_closed_at(conn):
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "Checkout work", "ana@x.com", "2026-08-10T00:00:00+00:00")
    closed = db.close_session(conn, "sess-1", "org-1", "2026-08-10T01:00:00+00:00")
    assert closed["closed_at"] == "2026-08-10T01:00:00+00:00"


def test_add_run_to_session_links_run(conn):
    db.record_run_start(conn, _run_record("run-1"))
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "Checkout work", "ana@x.com", "2026-08-10T00:00:00+00:00")

    assert db.add_run_to_session(conn, "sess-1", "run-1") is True
    runs = db.list_session_runs(conn, "sess-1")
    assert [r["run_id"] for r in runs] == ["run-1"]


def test_add_run_to_session_rejects_second_session(conn):
    db.record_run_start(conn, _run_record("run-1"))
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "A", "ana@x.com", "2026-08-10T00:00:00+00:00")
    db.open_session(conn, "sess-2", "org-1", "octo/demo", "B", "ana@x.com", "2026-08-10T00:00:00+00:00")

    assert db.add_run_to_session(conn, "sess-1", "run-1") is True
    assert db.add_run_to_session(conn, "sess-2", "run-1") is False
    # still only linked to sess-1
    assert [r["run_id"] for r in db.list_session_runs(conn, "sess-1")] == ["run-1"]
    assert db.list_session_runs(conn, "sess-2") == []


def test_add_run_to_session_relink_same_session_is_noop_true(conn):
    db.record_run_start(conn, _run_record("run-1"))
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "A", "ana@x.com", "2026-08-10T00:00:00+00:00")
    assert db.add_run_to_session(conn, "sess-1", "run-1") is True
    assert db.add_run_to_session(conn, "sess-1", "run-1") is True


def test_list_sessions_filters_by_repo_and_actor(conn):
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "A", "ana@x.com", "2026-08-10T00:00:00+00:00")
    db.open_session(conn, "sess-2", "org-1", "octo/other", "B", "ben@x.com", "2026-08-11T00:00:00+00:00")

    assert {s["id"] for s in db.list_sessions(conn, "org-1")} == {"sess-1", "sess-2"}
    assert [s["id"] for s in db.list_sessions(conn, "org-1", repo="octo/demo")] == ["sess-1"]
    assert [s["id"] for s in db.list_sessions(conn, "org-1", actor="ben@x.com")] == ["sess-2"]


def test_save_and_review_session_digest(conn):
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "A", "ana@x.com", "2026-08-10T00:00:00+00:00")
    db.save_session_digest(conn, "sess-1", "---\ntitle: A\n---\nbody", "session-digests/sess-1.md", "2027-02-10T00:00:00+00:00")

    session = db.get_session(conn, "org-1", "sess-1")
    assert session["digest_markdown"] == "---\ntitle: A\n---\nbody"
    assert session["reviewed_by"] is None
    assert session["expires_at"] == "2027-02-10T00:00:00+00:00"

    reviewed = db.review_session_digest(conn, "sess-1", "org-1", "edited body", "ben@x.com", "2026-08-12T00:00:00+00:00")
    assert reviewed["digest_markdown"] == "edited body"
    assert reviewed["reviewed_by"] == "ben@x.com"
    assert reviewed["reviewed_at"] == "2026-08-12T00:00:00+00:00"


def test_list_org_sessions_with_digests_only_returns_ones_with_a_digest(conn):
    db.open_session(conn, "sess-1", "org-1", "octo/demo", "A", "ana@x.com", "2026-08-10T00:00:00+00:00")
    db.open_session(conn, "sess-2", "org-1", "octo/demo", "B", "ana@x.com", "2026-08-10T00:00:00+00:00")
    db.save_session_digest(conn, "sess-1", "digest body", "session-digests/sess-1.md", None)

    result = db.list_org_sessions_with_digests(conn, "org-1")
    assert [s["id"] for s in result] == ["sess-1"]

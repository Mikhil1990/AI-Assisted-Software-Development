import json
from pathlib import Path

from agent_monitoring import db
from agent_monitoring.history import AgentHistoryEngine


def _engine(tmp_path: Path) -> AgentHistoryEngine:
    return AgentHistoryEngine(
        storage_path=tmp_path / "history.jsonl",
        sqlite_path=tmp_path / "monitoring.db",
    )


def test_start_run_dual_writes_jsonl_and_sqlite(tmp_path):
    engine = _engine(tmp_path)

    record = engine.start_run(tenant_id="local", repo="octo/demo", pr_number=1, action="correct")

    jsonl_lines = (tmp_path / "history.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(jsonl_lines) == 1
    assert json.loads(jsonl_lines[0])["run_id"] == record.run_id

    conn = db.get_connection(tmp_path / "monitoring.db")
    try:
        row = db.get_run(conn, "local", record.run_id)
    finally:
        conn.close()
    assert row is not None
    assert row["repo"] == "octo/demo"
    assert row["status"] == "running"


def test_complete_run_dual_writes_jsonl_and_sqlite(tmp_path):
    engine = _engine(tmp_path)
    record = engine.start_run(tenant_id="local", repo="octo/demo", pr_number=1, action="correct")

    engine.complete_run(record.run_id, status="succeeded", report="hello world")

    jsonl_lines = (tmp_path / "history.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(jsonl_lines) == 2
    complete_entry = json.loads(jsonl_lines[1])
    assert complete_entry["event"] == "complete"
    assert complete_entry["report_chars"] == len("hello world")

    conn = db.get_connection(tmp_path / "monitoring.db")
    try:
        row = db.get_run(conn, "local", record.run_id)
    finally:
        conn.close()
    assert row["status"] == "succeeded"
    assert row["report_chars"] == len("hello world")
    assert row["completed_at"] is not None


def test_sqlite_write_failure_does_not_break_jsonl_write(tmp_path, monkeypatch):
    engine = _engine(tmp_path)

    def _boom(*args, **kwargs):
        raise RuntimeError("sqlite unavailable")

    monkeypatch.setattr(db, "get_connection", _boom)

    # Must not raise even though the SQLite dual-write fails.
    record = engine.start_run(tenant_id="local", repo="octo/demo", pr_number=1, action="correct")

    jsonl_lines = (tmp_path / "history.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(jsonl_lines) == 1
    assert json.loads(jsonl_lines[0])["run_id"] == record.run_id

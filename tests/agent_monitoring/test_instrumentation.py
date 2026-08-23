from pathlib import Path

from agent_core.context.context_bus import ContextBus
from agent_monitoring import db, instrumentation


def _paths(tmp_path: Path):
    return tmp_path / "history.jsonl", tmp_path / "monitoring.db"


def test_start_run_record_persists_run(tmp_path):
    storage_path, sqlite_path = _paths(tmp_path)

    record = instrumentation.start_run_record(
        tenant_id="local",
        repo="octo/demo",
        pr_number=7,
        action="correct",
        storage_path=storage_path,
        sqlite_path=sqlite_path,
    )

    conn = db.get_connection(sqlite_path)
    try:
        row = db.get_run(conn, "local", record.run_id)
    finally:
        conn.close()
    assert row is not None
    assert row["action"] == "correct"
    assert row["status"] == "running"


def test_finish_run_record_completes_run_and_saves_context(tmp_path):
    storage_path, sqlite_path = _paths(tmp_path)
    record = instrumentation.start_run_record(
        tenant_id="local",
        repo="octo/demo",
        pr_number=7,
        action="correct",
        storage_path=storage_path,
        sqlite_path=sqlite_path,
    )
    context = ContextBus(git_diff="diff --git a b", modified_files=["a.py"])

    instrumentation.finish_run_record(
        record.run_id,
        status="succeeded",
        context=context,
        report="report text",
        storage_path=storage_path,
        sqlite_path=sqlite_path,
    )

    conn = db.get_connection(sqlite_path)
    try:
        row = db.get_run(conn, "local", record.run_id)
        snapshot = db.get_context_snapshot(conn, record.run_id)
    finally:
        conn.close()
    assert row["status"] == "succeeded"
    assert row["report_chars"] == len("report text")
    assert snapshot is not None
    restored = ContextBus.from_json(snapshot)
    assert restored.git_diff == "diff --git a b"
    assert restored.modified_files == ["a.py"]


def test_finish_run_record_on_failure_still_saves_context(tmp_path):
    storage_path, sqlite_path = _paths(tmp_path)
    record = instrumentation.start_run_record(
        tenant_id="local",
        repo="octo/demo",
        pr_number=7,
        action="impact",
        storage_path=storage_path,
        sqlite_path=sqlite_path,
    )
    context = ContextBus(git_diff="diff", modified_files=["b.py"])

    instrumentation.finish_run_record(
        record.run_id,
        status="failed",
        context=context,
        error="LLM timeout",
        storage_path=storage_path,
        sqlite_path=sqlite_path,
    )

    conn = db.get_connection(sqlite_path)
    try:
        row = db.get_run(conn, "local", record.run_id)
        snapshot = db.get_context_snapshot(conn, record.run_id)
    finally:
        conn.close()
    assert row["status"] == "failed"
    assert row["error"] == "LLM timeout"
    assert snapshot is not None

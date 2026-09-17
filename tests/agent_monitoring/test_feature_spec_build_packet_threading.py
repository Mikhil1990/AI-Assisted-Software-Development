"""The primary flow closes the boundary (unit D11, ADR 0101): `cmd_plan` creates a
`draft` `feature_spec` packet, and the Tech Lead marking the `feature_spec_build` gate ready
signs it. Since ADR 0152 §4 / ADR 0151 §1 (spec phase-d/30 `tasks/02`, VD7) marking it
ready **queues nothing** and writes no task file — the build runs in the developer's own
Claude Code, which admits the signed packet by id. (This test asserted the old enqueue of
`build` with `--packet-id`; it now asserts the new decision.)"""

from pathlib import Path

import pytest

from agent_core.context.context_bus import FeatureSpecBuildApproval
from agent_monitoring import db
from agent_monitoring.api import _helpers
from agent_monitoring.db_sqlite import AgentRunRecord


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(tmp_path / "m.db"))
    c = db.get_connection()
    yield c
    c.close()


def test_mark_ready_signs_the_packet_and_queues_nothing(conn, tmp_path, monkeypatch):
    db.record_run_start(
        conn,
        AgentRunRecord(
            run_id="run-1", tenant_id="local", repo="octo/demo", pr_number=0,
            action="plan", deployment_model="A", status="running",
            started_at="2026-09-06T00:00:00+00:00",
        ),
    )
    packet = db.create_packet(
        conn, "local", type="feature_spec", producer="agent", produced_by="feature_planning",
        subject_type="run", subject_id="run-1", payload_json={"summary": "x", "acceptance_criteria": []},
        status="draft",
    )
    payload = FeatureSpecBuildApproval(
        spec_markdown="# spec", task_file_content="Step 1.", repo_root=str(tmp_path),
        build_argv_extra=["--repo-path", str(tmp_path)], feature_spec_packet_id=packet["id"],
    )
    approval_id = db.create_feature_spec_build_approval(conn, "run-1", payload.model_dump_json())
    approval = db.get_approval(conn, "local", approval_id)

    calls = []
    monkeypatch.setattr(
        "agent_core.orchestrator.enqueue_job",
        lambda action, argv, org_id, **kw: calls.append(action) or "job-1",
    )

    result = _helpers._approve_feature_spec_build_approval(conn, approval, "local", "tl@vyomgrid.com")

    assert db.get_packet(conn, "local", packet["id"])["status"] == "signed"
    assert db.get_packet(conn, "local", packet["id"])["signed_by"] == "tl@vyomgrid.com"
    assert result["status"] == "approved"
    assert calls == []
    assert not (tmp_path / "feature-plans").exists()

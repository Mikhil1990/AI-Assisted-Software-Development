"""The primary flow closes the boundary (unit D11, ADR 0101): `cmd_plan` creates a
`draft` `feature_spec` packet, the PM's approval of the `feature_spec_build` gate signs
it, and `--packet-id` is threaded into the enqueued build so the admission check `cmd_build`
now runs can pass."""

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


def test_approve_signs_the_packet_and_threads_packet_id(conn, tmp_path, monkeypatch):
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

    captured = {}
    monkeypatch.setattr(
        "agent_core.orchestrator.enqueue_job",
        lambda action, argv, org_id, **kw: captured.update(action=action, argv=argv) or "job-1",
    )

    _helpers._approve_feature_spec_build_approval(conn, approval, "local", "pm@vyomgrid.com")

    assert db.get_packet(conn, "local", packet["id"])["status"] == "signed"
    assert db.get_packet(conn, "local", packet["id"])["signed_by"] == "pm@vyomgrid.com"
    assert "--packet-id" in captured["argv"]
    assert captured["argv"][captured["argv"].index("--packet-id") + 1] == packet["id"]

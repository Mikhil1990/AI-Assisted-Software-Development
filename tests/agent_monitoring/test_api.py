from pathlib import Path

from fastapi.testclient import TestClient

from agent_monitoring import api, db
from agent_monitoring.history import AgentRunRecord

from .conftest import SEED_CSRF, override_identity, seed_identity_member

# `client` is defined in conftest.py — it seeds a member identity and overrides the
# auth dependencies (phase-b/12: there is no unauthenticated path any more).


def _seed_run(db_path: Path, run_id="run-1", action="correct", status="succeeded") -> None:
    conn = db.get_connection(db_path)
    try:
        db.record_run_start(
            conn,
            AgentRunRecord(
                run_id=run_id,
                tenant_id="local",
                repo="octo/demo",
                pr_number=1,
                action=action,
                deployment_model="A",
                status="running",
                started_at="2026-08-10T00:00:00+00:00",
            ),
        )
        db.record_run_complete(conn, run_id, status=status, report_chars=42)
        db.save_context_snapshot(
            conn,
            run_id,
            '{"change_impact_report": "Looks risky.", "code_correction": {"status": "proposed", "pr_url": "https://example.com/pr/1"}}',
        )
    finally:
        conn.close()


def test_api_list_runs_empty(client):
    test_client, _ = client
    resp = test_client.get("/api/runs")
    assert resp.status_code == 200
    assert resp.json() == []


def test_api_list_and_get_run(client):
    test_client, db_path = client
    _seed_run(db_path)

    list_resp = test_client.get("/api/runs")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    get_resp = test_client.get("/api/runs/run-1")
    assert get_resp.status_code == 200
    assert get_resp.json()["repo"] == "octo/demo"


def test_api_get_run_not_found(client):
    test_client, _ = client
    resp = test_client.get("/api/runs/nope")
    assert resp.status_code == 404


def test_api_get_run_context_includes_pipeline_stages(client):
    test_client, db_path = client
    _seed_run(db_path, action="correct")

    resp = test_client.get("/api/runs/run-1/context")
    assert resp.status_code == 200
    body = resp.json()
    assert body["context"]["change_impact_report"] == "Looks risky."
    stage_names = [s["name"] for s in body["pipeline_stages"]]
    assert stage_names == ["product_understanding", "incident_learning", "change_impact", "code_correction"]
    assert all(s["status"] == "reached" for s in body["pipeline_stages"])


def test_api_approve_merges_and_updates_status(client):
    test_client, db_path = client
    _seed_run(db_path)
    conn = db.get_connection(db_path)
    try:
        approval_id = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")
    finally:
        conn.close()

    resp = test_client.post(f"/api/approvals/{approval_id}/approve")

    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"


def test_api_reject_requires_reason(client):
    test_client, db_path = client
    _seed_run(db_path)
    conn = db.get_connection(db_path)
    try:
        approval_id = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")
    finally:
        conn.close()

    resp = test_client.post(f"/api/approvals/{approval_id}/reject")

    assert resp.status_code == 422  # FastAPI's required-form-field validation error


def test_api_reject_with_reason_updates_status(client):
    test_client, db_path = client
    _seed_run(db_path)
    conn = db.get_connection(db_path)
    try:
        approval_id = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")
    finally:
        conn.close()

    resp = test_client.post(
        f"/api/approvals/{approval_id}/reject", data={"reason": "flaky coverage", "csrf_token": SEED_CSRF}
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"
    assert body["reason"] == "flaky coverage"


def test_api_approve_missing_approval_404(client):
    test_client, _ = client
    resp = test_client.post("/api/approvals/nope/approve")
    assert resp.status_code == 404


def test_api_approve_already_resolved_409(client):
    test_client, db_path = client
    _seed_run(db_path)
    conn = db.get_connection(db_path)
    try:
        approval_id = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")
        db.resolve_approval(conn, approval_id, status="approved")
    finally:
        conn.close()

    resp = test_client.post(f"/api/approvals/{approval_id}/approve")
    assert resp.status_code == 409


def test_api_approve_gh_failure_502(tmp_path, monkeypatch):
    db_path = tmp_path / "monitoring.db"
    monkeypatch.setattr(api._helpers, "_github_pr_write", lambda *a, **k: (1, "", "merge conflict"))
    app = api.create_app(db_path=db_path)
    seed_identity_member(db_path)
    override_identity(app)
    test_client = TestClient(app)
    _seed_run(db_path)
    conn = db.get_connection(db_path)
    try:
        approval_id = db.create_approval(conn, "run-1", "code_correction_pr", "https://example.com/pr/1")
    finally:
        conn.close()

    resp = test_client.post(f"/api/approvals/{approval_id}/approve")
    assert resp.status_code == 502


# --- Pre-apply patch approval (code_correction_patch) -----------------

def _seed_patch_approval(db_path: Path, run_id="run-1") -> str:
    _seed_run(db_path, run_id=run_id, action="correct", status="pending_approval")
    conn = db.get_connection(db_path)
    try:
        import json

        approval_id = db.create_patch_approval(
            conn,
            run_id,
            json.dumps(
                {
                    "repo_root": "/tmp/does-not-matter",
                    "patch": "--- a/x\n+++ b/x\n",
                    "explanation": "adds a guard",
                    "test_command": ["true"],
                    "branch_prefix": "code-correction",
                    "incident_titles": "2024-11 payment outage",
                    "change_impact_report": "risky",
                }
            ),
        )
    finally:
        conn.close()
    return approval_id


def test_api_approve_patch_success_chains_pr_approval(client, monkeypatch):
    test_client, db_path = client
    approval_id = _seed_patch_approval(db_path)

    from agent_core.context.context_bus import CodeCorrectionResult

    monkeypatch.setattr(
        "agent_core.agents.code_correction.apply_and_propose_patch",
        lambda **kwargs: CodeCorrectionResult(status="proposed", pr_url="https://example.com/pr/9", tests_passed=True),
    )

    resp = test_client.post(f"/api/approvals/{approval_id}/approve")

    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"

    approvals = test_client.get("/api/approvals").json()
    pr_approvals = [a for a in approvals if a["type"] == "code_correction_pr"]
    assert len(pr_approvals) == 1
    assert pr_approvals[0]["pr_url"] == "https://example.com/pr/9"

    run = test_client.get("/api/runs/run-1").json()
    assert run["status"] == "succeeded"


def test_api_approve_patch_test_failure_marks_apply_failed(client, monkeypatch):
    test_client, db_path = client
    approval_id = _seed_patch_approval(db_path)

    from agent_core.context.context_bus import CodeCorrectionResult

    monkeypatch.setattr(
        "agent_core.agents.code_correction.apply_and_propose_patch",
        lambda **kwargs: CodeCorrectionResult(status="tests_failed", tests_passed=False, detail="tests failed"),
    )

    resp = test_client.post(f"/api/approvals/{approval_id}/approve")

    assert resp.status_code == 200
    assert resp.json()["status"] == "apply_failed"

    approvals = test_client.get("/api/approvals").json()
    assert not [a for a in approvals if a["type"] == "code_correction_pr"]

    run = test_client.get("/api/runs/run-1").json()
    assert run["status"] == "failed"


def test_api_reject_patch_approval_does_not_call_gh(client, monkeypatch):
    test_client, db_path = client
    approval_id = _seed_patch_approval(db_path)

    calls = []
    monkeypatch.setattr(api._helpers, "_github_pr_write", lambda *a, **k: calls.append(a) or (0, "", ""))

    resp = test_client.post(
        f"/api/approvals/{approval_id}/reject", data={"reason": "not worth it", "csrf_token": SEED_CSRF}
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"
    assert body["reason"] == "not worth it"
    assert calls == []

    run = test_client.get("/api/runs/run-1").json()
    assert run["status"] == "rejected"

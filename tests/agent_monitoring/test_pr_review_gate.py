"""Unit R11 / phase-b/28 — the hosted Model B PR-review HITL gate (ADR 0064).

The `impact-pr` worker job parks at a `pr_review` approval and posts nothing to the PR;
the human decision enqueues an `impact-pr-publish` job that posts the one sticky comment.
"""

import contextlib
import json
from pathlib import Path

import pytest

from agent_monitoring import api, db
from agent_monitoring.history import AgentRunRecord

from .conftest import SEED_CSRF, SEED_ORG_ID, SEED_USER_ID


def _migrated_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "monitoring.db"
    api.create_app(db_path=db_path)  # runs migrations to head
    return db_path


def _tenant_config():
    from agent_core.models.tenant import TenantConfig

    return TenantConfig(tenant_id=SEED_ORG_ID, github_installation_id=42)


def _seed_pr_review_approval(db_path: Path, run_id="pr-run-1") -> str:
    conn = db.get_connection(db_path)
    try:
        db.record_run_start(
            conn,
            AgentRunRecord(
                run_id=run_id,
                tenant_id=SEED_ORG_ID,
                repo="octo/demo",
                pr_number=7,
                action="impact-pr",
                deployment_model="B",
                status="running",
                started_at="2026-08-31T00:00:00+00:00",
            ),
        )
        db.record_run_complete(conn, run_id, status="succeeded")
        payload = json.dumps(
            {
                "repo_full_name": "octo/demo",
                "pr_number": 7,
                "tenant_id": SEED_ORG_ID,
                "action": "opened",
                "run_id": run_id,
                "report": "## Change Impact\n\nBlast radius: 3 files. Looks moderate.",
            }
        )
        # ADR 0151 §1/§2: a plain `pr_review` is the Tech Lead's; with no dossier the org
        # `tech_lead` slot holder resolves it (was: open to any org member, ADR 0064 §4).
        db.set_org_persona(conn, SEED_ORG_ID, "tech_lead", SEED_USER_ID, assigned_by="admin")
        return db.create_pr_review_approval(
            conn, run_id, "https://github.com/octo/demo/pull/7", payload
        )
    finally:
        conn.close()


# --- the worker parks, posts nothing --------------------------------------


def test_impact_pr_parks_at_gate_and_posts_no_comment(tmp_path, monkeypatch):
    db_path = _migrated_db(tmp_path)
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(db_path))
    monkeypatch.setenv("AGENT_HISTORY_PATH", str(tmp_path / "h.jsonl"))

    import agent_core.pipeline as pipeline
    import agent_core.cli as cli

    monkeypatch.setattr(pipeline, "_model_b_installation_token", lambda *a, **k: "tok")
    monkeypatch.setattr(
        pipeline, "fetch_pr_diff_via_api", lambda *a, **k: ("--- a/x\n+++ b/x\n", ["x.py"], {"title": "t"})
    )
    monkeypatch.setattr(
        pipeline,
        "prepare_tenant_artifacts",
        lambda *a, **k: (tmp_path / "map.json", tmp_path / "rules.md", contextlib.nullcontext()),
    )
    monkeypatch.setattr(pipeline, "run_change_impact_pipeline", lambda *a, **k: "THE ASSESSMENT")
    comment = _no_call_mock(monkeypatch, pipeline, "upsert_sticky_pr_comment")

    import agent_core.tenant_registry as tr

    monkeypatch.setattr(tr.TenantRegistry, "lookup_by_tenant_id", lambda self, tid: _tenant_config())

    import argparse

    rc = cli.cmd_impact_pr(
        argparse.Namespace(
            repo_full_name="octo/demo", pr=7, action="opened", tenant_id=SEED_ORG_ID, initiated_by=None
        )
    )
    assert rc == 0
    assert comment.calls == []

    conn = db.get_connection(db_path)
    try:
        approvals = [a for a in db.list_approvals(conn, SEED_ORG_ID) if a["type"] == "pr_review"]
    finally:
        conn.close()
    assert len(approvals) == 1
    row = approvals[0]
    assert row["status"] == "pending"
    assert row["persona"] is None and row["assigned_to"] is None
    assert json.loads(row["patch_data"])["report"] == "THE ASSESSMENT"


class _Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return {"_action": "posted"}


def _no_call_mock(monkeypatch, module, name):
    rec = _Recorder()
    monkeypatch.setattr(module, name, rec)
    return rec


# --- the decision enqueues the publish job -------------------------------


def _client(tmp_path, monkeypatch):
    db_path = _migrated_db(tmp_path)
    from .conftest import override_identity, seed_identity_member

    monkeypatch.setattr(api._helpers, "_github_pr_write", lambda *a, **k: (0, "", ""))
    app = api.create_app(db_path=db_path)
    seed_identity_member(db_path)
    override_identity(app)
    from fastapi.testclient import TestClient

    return TestClient(app), db_path


def test_approve_pr_review_enqueues_publish_job(tmp_path, monkeypatch):
    test_client, db_path = _client(tmp_path, monkeypatch)
    approval_id = _seed_pr_review_approval(db_path)

    calls = []
    import agent_core.orchestrator as orch

    monkeypatch.setattr(orch, "enqueue_job", lambda action, argv, org_id, **k: calls.append((action, argv, org_id)) or "job-1")

    resp = test_client.post(f"/api/approvals/{approval_id}/approve")
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"

    assert len(calls) == 1
    action, argv, org_id = calls[0]
    assert action == "impact-pr-publish"
    assert "--decision" in argv and argv[argv.index("--decision") + 1] == "approve"
    assert "--approval-id" in argv and argv[argv.index("--approval-id") + 1] == approval_id
    assert org_id == SEED_ORG_ID


def test_reject_pr_review_enqueues_publish_job_and_marks_run(tmp_path, monkeypatch):
    test_client, db_path = _client(tmp_path, monkeypatch)
    approval_id = _seed_pr_review_approval(db_path)

    calls = []
    import agent_core.orchestrator as orch

    monkeypatch.setattr(orch, "enqueue_job", lambda action, argv, org_id, **k: calls.append((action, argv)) or "job-2")

    resp = test_client.post(
        f"/api/approvals/{approval_id}/reject",
        data={"reason": "regression risk", "csrf_token": SEED_CSRF},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"

    assert len(calls) == 1 and calls[0][0] == "impact-pr-publish"
    assert calls[0][1][calls[0][1].index("--decision") + 1] == "reject"

    conn = db.get_connection(db_path)
    try:
        assert db.get_run(conn, SEED_ORG_ID, "pr-run-1")["status"] == "rejected"
        assert db.get_approval(conn, SEED_ORG_ID, approval_id)["reason"] == "regression risk"
    finally:
        conn.close()


def test_reject_pr_review_without_reason_is_400(tmp_path, monkeypatch):
    test_client, db_path = _client(tmp_path, monkeypatch)
    approval_id = _seed_pr_review_approval(db_path)

    resp = test_client.post(
        f"/api/approvals/{approval_id}/reject", data={"reason": "  ", "csrf_token": SEED_CSRF}
    )
    assert resp.status_code == 400


def test_approve_pr_review_enqueue_failure_marks_failed(tmp_path, monkeypatch):
    test_client, db_path = _client(tmp_path, monkeypatch)
    approval_id = _seed_pr_review_approval(db_path)

    import agent_core.orchestrator as orch

    def _boom(*a, **k):
        raise RuntimeError("queue down")

    monkeypatch.setattr(orch, "enqueue_job", _boom)

    resp = test_client.post(f"/api/approvals/{approval_id}/approve")
    assert resp.status_code == 200
    assert resp.json()["status"] == "enqueue_failed"

    conn = db.get_connection(db_path)
    try:
        assert db.get_run(conn, SEED_ORG_ID, "pr-run-1")["status"] == "failed"
    finally:
        conn.close()


# --- the publish job's one comment --------------------------------------


def test_run_model_b_pr_publish_approve_posts_assessment(tmp_path, monkeypatch):
    import agent_core.pipeline as pipeline

    monkeypatch.setattr(pipeline, "_model_b_installation_token", lambda *a, **k: "tok")
    rec = _no_call_mock(monkeypatch, pipeline, "upsert_sticky_pr_comment")

    out = pipeline.run_model_b_pr_publish(
        None,
        _tenant_config(),
        repo_full_name="octo/demo",
        pr_number=7,
        decision="approve",
        report="THE ASSESSMENT",
    )
    assert out["status"] == "success"
    assert len(rec.calls) == 1
    body = rec.calls[0][0][4]
    assert body.startswith(pipeline._PR_REVIEW_APPROVED_HEADER)
    assert "THE ASSESSMENT" in body


def test_run_model_b_pr_publish_reject_posts_blocking_comment(tmp_path, monkeypatch):
    import agent_core.pipeline as pipeline

    monkeypatch.setattr(pipeline, "_model_b_installation_token", lambda *a, **k: "tok")
    rec = _no_call_mock(monkeypatch, pipeline, "upsert_sticky_pr_comment")

    pipeline.run_model_b_pr_publish(
        None,
        _tenant_config(),
        repo_full_name="octo/demo",
        pr_number=7,
        decision="reject",
        report="THE ASSESSMENT",
        reason="regression risk",
    )
    body = rec.calls[0][0][4]
    assert "Rejected — blocking" in body
    assert "**Reason:** regression risk" in body
    assert "THE ASSESSMENT" in body


def test_run_model_b_pr_publish_rejects_bad_decision():
    import agent_core.pipeline as pipeline

    with pytest.raises(ValueError):
        pipeline.run_model_b_pr_publish(
            None,
            _tenant_config(),
            repo_full_name="octo/demo",
            pr_number=7,
            decision="maybe",
            report="x",
        )

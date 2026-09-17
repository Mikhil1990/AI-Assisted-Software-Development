"""Unit R19 (ADR 0149, spec phase-d/30 `tasks/04`) — there is no more per-repo execution
switch: `repo_connections.execution_mode` and its `local`/`hosted` choice are deleted
outright (Review Note 6), not folded into the hosted path under a new name. Every
connection is hosted now; `POST .../onboard` always enqueues exactly one job. The
onboarding-state ingest endpoint survives as a plain progress-report route.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _mint(db_path: Path, org_id: str, user_id: str, role: str = "admin") -> str:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(conn, user_id, email=f"{user_id}@example.test", oidc_subject=None, display_name=user_id)
        db.add_org_member(conn, org_id, user_id, role=role)
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(conn, f"tok-{org_id}-{user_id}", user_id, org_id, "test", token_hash, prefix, None)
    finally:
        conn.close()
    return plaintext


def _h(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}"}


def test_new_connection_has_no_execution_mode_field(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    resp = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git"},
        headers=_h(admin),
    )
    assert resp.status_code in (200, 201), resp.text
    assert "execution_mode" not in resp.json()

    listed = client.get("/api/orgs/org-x/repos", headers=_h(admin)).json()
    assert "execution_mode" not in listed[0]


def test_a_stale_client_sending_execution_mode_is_ignored_not_rejected(tmp_path):
    """pydantic ignores the extra field (`RepoConnectionCreateRequest` has no
    `model_config`) — an old SPA tab that still sends it keeps working, per this task's
    Evaluation Criterion 5."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    resp = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git", "execution_mode": "hosted"},
        headers=_h(admin),
    )
    assert resp.status_code in (200, 201), resp.text
    assert "execution_mode" not in resp.json()


def test_onboard_always_enqueues_exactly_one_job(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    repo = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git"},
        headers=_h(admin),
    ).json()

    resp = client.post(f"/api/orgs/org-x/repos/{repo['id']}/onboard", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "job_id" in body or "id" in body  # db.get_job's row shape

    conn = db.get_connection(db_path)
    try:
        jobs = db.list_jobs(conn, "org-x")
    finally:
        conn.close()
    assert len(jobs) == 1
    assert jobs[0]["action"] == "onboard-repo"


def test_onboarding_state_ingest_updates_state_and_stamps_reindexed(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    repo = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git"},
        headers=_h(admin),
    ).json()

    state = {"status": "succeeded", "steps": {"repo_reachable": {"status": "done"}}}
    resp = client.post(
        f"/api/orgs/org-x/repos/{repo['id']}/onboarding-state",
        json={"onboarding_state": state},
        headers=_h(admin),
    )
    assert resp.status_code == 200, resp.text

    onboarding = client.get(f"/api/orgs/org-x/repos/{repo['id']}/onboarding", headers=_h(admin)).json()
    assert onboarding["status"] == "succeeded"
    assert onboarding["last_reindexed_at"] is not None
    assert "execution_mode" not in onboarding
    assert "awaiting_runtime" not in onboarding
    assert "local_onboard_command" not in onboarding


def test_onboarding_state_ingest_rejects_another_orgs_pat(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin_x = _mint(db_path, "org-x", "admin-u")
    admin_y = _mint(db_path, "org-y", "other-u")

    repo = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git"},
        headers=_h(admin_x),
    ).json()

    resp = client.post(
        f"/api/orgs/org-x/repos/{repo['id']}/onboarding-state",
        json={"onboarding_state": {"status": "succeeded", "steps": {}}},
        headers=_h(admin_y),
    )
    assert resp.status_code == 404

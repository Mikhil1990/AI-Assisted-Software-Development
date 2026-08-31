"""Unit X3 / ADR 0070 §4 — local-first execution (spec phase-b/29 `tasks/03`, Steps 1-5).

A new connection defaults to `execution_mode='local'`; `POST .../onboard` on a `local`
connection enqueues no job and returns the runtime command instead; a `hosted` connection
still enqueues exactly one job, as before. The onboarding-state ingest endpoint is how a
local runtime (no DB access) reports per-step progress back to the hosted checklist.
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


def test_new_connection_defaults_to_local(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    resp = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git"},
        headers=_h(admin),
    )
    assert resp.status_code in (200, 201), resp.text
    assert resp.json()["execution_mode"] == "local"

    listed = client.get("/api/orgs/org-x/repos", headers=_h(admin)).json()
    assert listed[0]["execution_mode"] == "local"


def test_onboard_on_local_connection_enqueues_no_job(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    repo = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git"},
        headers=_h(admin),
    ).json()

    conn = db.get_connection(db_path)
    try:
        before = len(db.list_jobs(conn, "org-x"))
    finally:
        conn.close()

    resp = client.post(f"/api/orgs/org-x/repos/{repo['id']}/onboard", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["execution_mode"] == "local"
    assert "--org-id" in body["command"]
    assert "--connection-id" in body["command"]

    conn = db.get_connection(db_path)
    try:
        after = len(db.list_jobs(conn, "org-x"))
    finally:
        conn.close()
    assert after == before

    onboarding = client.get(f"/api/orgs/org-x/repos/{repo['id']}/onboarding", headers=_h(admin)).json()
    assert onboarding["awaiting_runtime"] is True
    assert onboarding["execution_mode"] == "local"
    assert onboarding["local_onboard_command"] is not None


def test_onboard_on_hosted_connection_enqueues_one_job(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    repo = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git", "execution_mode": "hosted"},
        headers=_h(admin),
    ).json()
    assert repo["execution_mode"] == "hosted"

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


def test_invalid_execution_mode_rejected(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    resp = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git", "execution_mode": "bogus"},
        headers=_h(admin),
    )
    assert resp.status_code == 422


def test_onboarding_state_ingest_updates_state_and_stamps_reindexed(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint(db_path, "org-x", "admin-u")

    repo = client.post(
        "/api/orgs/org-x/repos",
        json={"provider": "github", "remote_url": "https://github.com/o/r.git"},
        headers=_h(admin),
    ).json()

    state = {"status": "succeeded", "steps": {"repo_reachable": {"status": "done", "local_checkout": True}}}
    resp = client.post(
        f"/api/orgs/org-x/repos/{repo['id']}/onboarding-state",
        json={"onboarding_state": state},
        headers=_h(admin),
    )
    assert resp.status_code == 200, resp.text

    onboarding = client.get(f"/api/orgs/org-x/repos/{repo['id']}/onboarding", headers=_h(admin)).json()
    assert onboarding["status"] == "succeeded"
    assert onboarding["last_reindexed_at"] is not None
    assert onboarding["awaiting_runtime"] is False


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

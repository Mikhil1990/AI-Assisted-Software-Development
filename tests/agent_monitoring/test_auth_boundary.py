"""The hosted auth boundary, exercised without the dependency override (VD2 / phase-b/12).

These mint a real credential and go through `get_identity` end to end — the override
used everywhere else would mask exactly the behaviour under test.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db

from .conftest import SEED_ORG_ID


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _mint_pat(db_path: Path, org_id: str, user_id: str = "pat-user") -> str:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(conn, user_id, email=f"{user_id}@example.test", oidc_subject=None, display_name="PAT")
        db.add_org_member(conn, org_id, user_id)
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(conn, f"tok-{user_id}", user_id, org_id, "test", token_hash, prefix, None)
    finally:
        conn.close()
    return plaintext


def test_no_credential_is_401(tmp_path):
    app, _ = _app(tmp_path)
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/api/runs").status_code == 401


def test_valid_pat_is_200(tmp_path):
    app, db_path = _app(tmp_path)
    pat = _mint_pat(db_path, SEED_ORG_ID)
    client = TestClient(app)
    resp = client.get("/api/runs", headers={"Authorization": f"Bearer {pat}"})
    assert resp.status_code == 200


def test_pat_for_other_org_cannot_read_that_org(tmp_path):
    app, db_path = _app(tmp_path)
    pat = _mint_pat(db_path, SEED_ORG_ID, user_id="org-a-user")
    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, "org-b", name="Org B")
    finally:
        conn.close()
    client = TestClient(app)
    # Org B exists but the caller is not a member -> 403, distinguishable from a 404.
    resp = client.get("/api/orgs/org-b/members", headers={"Authorization": f"Bearer {pat}"})
    assert resp.status_code == 403


def test_pat_lookup_db_failure_fails_closed_503(tmp_path, monkeypatch):
    app, _ = _app(tmp_path)

    def boom(*args, **kwargs):
        raise RuntimeError("db unreachable")

    monkeypatch.setattr("agent_monitoring.db.get_api_token_by_hash", boom)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/runs", headers={"Authorization": "Bearer agtp_whatever"})
    assert resp.status_code == 503

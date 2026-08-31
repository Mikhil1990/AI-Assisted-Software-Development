"""Unit X3 / ADR 0070 §5 — `remote_url` is validated at write time in
`POST /api/orgs/{org_id}/repos`; a rejected value 422s and nothing is stored."""

from pathlib import Path

from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _mint_admin(db_path: Path, org_id: str = "org-x", user_id: str = "admin-u") -> str:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(conn, user_id, email=f"{user_id}@example.test", oidc_subject=None, display_name=user_id)
        db.add_org_member(conn, org_id, user_id, role="admin")
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(conn, f"tok-{user_id}", user_id, org_id, "test", token_hash, prefix, None)
    finally:
        conn.close()
    return plaintext


def _h(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}"}


REJECTED = [
    "ext::sh -c whoami",
    "file:///etc",
    "--upload-pack=touch /tmp/x",
    "https://u:t0ken@github.com/o/r.git",
    "git://host/r.git",
    "https://github.com/o/r.git\nmalicious",
]

ACCEPTED = [
    "https://github.com/o/r.git",
    "git@github.com:o/r.git",
    "ssh://git@ado.example/o/r",
]


def test_rejected_urls_422_and_store_nothing(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_admin(db_path)

    for url in REJECTED:
        resp = client.post(
            "/api/orgs/org-x/repos",
            json={"provider": "github", "remote_url": url},
            headers=_h(pat),
        )
        assert resp.status_code == 422, (url, resp.status_code, resp.text)

    resp = client.get("/api/orgs/org-x/repos", headers=_h(pat))
    assert resp.json() == []


def test_accepted_urls_created(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_admin(db_path)

    for url in ACCEPTED:
        resp = client.post(
            "/api/orgs/org-x/repos",
            json={"provider": "github", "remote_url": url},
            headers=_h(pat),
        )
        assert resp.status_code in (200, 201), (url, resp.status_code, resp.text)

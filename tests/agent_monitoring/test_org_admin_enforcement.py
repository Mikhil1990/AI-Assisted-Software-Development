"""phase-b/10 unit S1 task 02 — the admin role is enforced on org-configuration
mutations, and reads / approval actions are not (VD3).

Like `test_auth_boundary.py`, these mint real PATs and go through `get_identity`
end to end — the dependency override used elsewhere would mask the role check.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _mint_pat(db_path: Path, org_id: str, user_id: str, role: str = "member") -> str:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(
                conn, user_id, email=f"{user_id}@example.test", oidc_subject=None, display_name=user_id
            )
        db.add_org_member(conn, org_id, user_id, role=role)
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(
            conn, f"tok-{org_id}-{user_id}", user_id, org_id, "test", token_hash, prefix, None
        )
    finally:
        conn.close()
    return plaintext


def _h(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}"}


def test_config_route_admin_200_member_403(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-x", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-x", "member-u", role="member")

    # an account the invite can resolve to
    conn = db.get_connection(db_path)
    try:
        db.create_user(conn, "invitee-u", email="invitee@example.test", oidc_subject=None, display_name="i")
    finally:
        conn.close()

    body = {"email": "invitee@example.test"}
    assert client.post("/api/orgs/org-x/invites", json=body, headers=_h(admin)).status_code == 200
    assert client.post("/api/orgs/org-x/invites", json=body, headers=_h(member)).status_code == 403

    rename = {"name": "renamed"}
    assert client.patch("/api/orgs/org-x", json=rename, headers=_h(admin)).status_code == 200
    assert client.patch("/api/orgs/org-x", json=rename, headers=_h(member)).status_code == 403

    repo = {"provider": "github", "remote_url": "https://github.com/x/y"}
    assert client.post("/api/orgs/org-x/repos", json=repo, headers=_h(admin)).status_code == 200
    assert client.post("/api/orgs/org-x/repos", json=repo, headers=_h(member)).status_code == 403


def test_reads_and_approvals_not_admin_gated(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-r", "member-u", role="member")

    assert client.get("/api/orgs/org-r/members", headers=_h(member)).status_code == 200
    # passes the auth/role layer, fails only on lookup — not a 403
    assert client.post("/api/approvals/nonexistent/approve", headers=_h(member)).status_code == 404


def test_set_member_role_promote_and_guards(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-p", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-p", "member-u", role="member")

    # member cannot manage roles
    r = client.put("/api/orgs/org-p/members/admin-u", json={"role": "member"}, headers=_h(member))
    assert r.status_code == 403

    # admin promotes the member
    r = client.put("/api/orgs/org-p/members/member-u", json={"role": "admin"}, headers=_h(admin))
    assert r.status_code == 200
    conn = db.get_connection(db_path)
    try:
        assert db.get_org_role(conn, "org-p", "member-u") == "admin"
    finally:
        conn.close()

    # bad role -> 422; non-member target -> 404
    assert client.put(
        "/api/orgs/org-p/members/member-u", json={"role": "owner"}, headers=_h(admin)
    ).status_code == 422
    assert client.put(
        "/api/orgs/org-p/members/ghost", json={"role": "member"}, headers=_h(admin)
    ).status_code == 404


def test_last_admin_cannot_be_demoted(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-l", "admin-u", role="admin")
    _mint_pat(db_path, "org-l", "member-u", role="member")

    # sole admin -> 409
    assert client.put(
        "/api/orgs/org-l/members/admin-u", json={"role": "member"}, headers=_h(admin)
    ).status_code == 409

    # promote a second admin, then the first may step down
    assert client.put(
        "/api/orgs/org-l/members/member-u", json={"role": "admin"}, headers=_h(admin)
    ).status_code == 200
    assert client.put(
        "/api/orgs/org-l/members/admin-u", json={"role": "member"}, headers=_h(admin)
    ).status_code == 200


def test_me_role_is_per_current_org(tmp_path):
    """task 03 — `GET /api/me` `role` is the caller's role in the *current* org, and each
    `orgs[]` entry carries the caller's role in that org (Review Note 7)."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    # Same user, admin in org A, plain member in org B. A PAT is bound to one org, so its
    # `/me` reflects that org.
    pat_a = _mint_pat(db_path, "org-a", "u1", role="admin")
    pat_b = _mint_pat(db_path, "org-b", "u1", role="member")

    me_a = client.get("/api/me", headers=_h(pat_a)).json()
    assert me_a["org_id"] == "org-a"
    assert me_a["role"] == "admin"

    me_b = client.get("/api/me", headers=_h(pat_b)).json()
    assert me_b["org_id"] == "org-b"
    assert me_b["role"] == "member"

    roles_by_org = {o["id"]: o["role"] for o in me_a["orgs"]}
    assert roles_by_org == {"org-a": "admin", "org-b": "member"}

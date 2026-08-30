"""unit P7 / spec phase-1/08 task 02 (ADR 0065) — `GET /api/runtime/tenant-config`,
the hosted source behind `TenantRegistry`'s unchanged lookup methods.

Mints real PATs and goes through `get_identity` end to end (like
`test_org_runtime_config.py`) — the scoped-PAT auth and the wrong-org 403 are the point.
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


def _seed_config(db_path: Path, org_id: str, **kw) -> None:
    conn = db.get_connection(db_path)
    try:
        db.upsert_org_runtime_config(conn, org_id, **kw)
    finally:
        conn.close()


def test_returns_tenant_config_shape_with_binding_reference(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-a", "u")
    _seed_config(
        db_path, "org-a",
        deployment_model="B", cloud_provider="azure",
        key_vault_uri="https://acme.vault.azure.net/", github_installation_id=4242,
    )
    conn = db.get_connection(db_path)
    try:
        db.create_repo_connection(
            conn, "rc1", "org-a", "github", "https://github.com/acme/widgets.git", "main", "hosted", None
        )
    finally:
        conn.close()

    r = client.get("/api/runtime/tenant-config", headers=_h(pat))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tenant_id"] == "org-a"
    assert body["deployment_model"] == "B"
    assert body["github_installation_id"] == 4242
    assert body["repos"] == ["acme/widgets"]
    assert body["environment"]["cloud_provider"] == "azure"
    assert body["environment"]["azure"]["key_vault_uri"] == "https://acme.vault.azure.net/"
    # no artifact URIs for a hosted org (per-run cache, ADR 0015)
    assert body["codebase_map_uri"] is None and body["constitution_uri"] is None


def test_no_resolved_secret_in_body(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-b", "u")
    _seed_config(
        db_path, "org-b", cloud_provider="aws",
        secrets_manager_arn="arn:aws:secretsmanager:us-east-1:1:secret:acme",
    )
    body = client.get("/api/runtime/tenant-config", headers=_h(pat)).json()
    env = body["environment"]
    assert env["aws"]["secrets_manager_arn"] == "arn:aws:secretsmanager:us-east-1:1:secret:acme"
    # only the reference is present; no *value* field anywhere in the tree
    flat = str(body)
    assert "secret_value" not in flat and "password" not in flat


def test_unconfigured_org_gets_defaults(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-c", "u")
    body = client.get("/api/runtime/tenant-config", headers=_h(pat)).json()
    assert body["tenant_id"] == "org-c"
    assert body["deployment_model"] == "B"
    assert body["environment"] is None
    assert body["repos"] == []


def test_wrong_org_pat_is_403(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    _mint_pat(db_path, "org-d", "owner")
    other = _mint_pat(db_path, "org-e", "intruder")
    r = client.get("/api/runtime/tenant-config?tenant_id=org-d", headers=_h(other))
    assert r.status_code == 403


def test_unauthenticated_is_401(tmp_path):
    app, _ = _app(tmp_path)
    client = TestClient(app)
    assert client.get("/api/runtime/tenant-config").status_code == 401


def test_repo_selector_resolves_same_org(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-f", "u")
    conn = db.get_connection(db_path)
    try:
        db.create_repo_connection(
            conn, "rc", "org-f", "github", "https://github.com/acme/api", "main", "hosted", None
        )
    finally:
        conn.close()
    r = client.get("/api/runtime/tenant-config?repo=acme/api", headers=_h(pat))
    assert r.status_code == 200
    assert r.json()["tenant_id"] == "org-f"


def test_installation_selector_belonging_to_another_org_is_403(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    _mint_pat(db_path, "org-g", "owner")
    _seed_config(db_path, "org-g", github_installation_id=999)
    other = _mint_pat(db_path, "org-h", "u")
    r = client.get("/api/runtime/tenant-config?installation_id=999", headers=_h(other))
    assert r.status_code == 403


def test_unknown_selector_is_404(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-i", "u")
    assert client.get(
        "/api/runtime/tenant-config?repo=nobody/nothing", headers=_h(pat)
    ).status_code == 404


def test_two_selectors_is_422(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-j", "u")
    r = client.get(
        "/api/runtime/tenant-config?tenant_id=org-j&repo=a/b", headers=_h(pat)
    )
    assert r.status_code == 422

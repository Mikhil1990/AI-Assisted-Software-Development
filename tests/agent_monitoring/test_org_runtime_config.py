"""unit P7 / spec phase-1/08 task 01 (ADR 0065) — the hosted-DB per-org runtime
routing-config store, its admin-only write path, and its "reference, never a credential"
invariant (ADR 0015).

Mints real PATs and goes through `get_identity` end to end, like
`test_org_admin_enforcement.py` — the dependency override elsewhere would mask the role
check.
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


_AZURE = {"cloud_provider": "azure", "key_vault_uri": "https://acme.vault.azure.net/"}


def test_store_roundtrips_through_db_layer(tmp_path):
    db_path = tmp_path / "m.db"
    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, "o1", name="o1")
        assert db.get_org_runtime_config(conn, "o1") is None
        db.upsert_org_runtime_config(
            conn, "o1", cloud_provider="aws",
            secrets_manager_arn="arn:aws:secretsmanager:us-east-1:1:secret:x", updated_by="u1",
        )
        row = db.get_org_runtime_config(conn, "o1")
        assert row["cloud_provider"] == "aws"
        assert row["secrets_manager_arn"].startswith("arn:aws:secretsmanager:")
        assert row["updated_by"] == "u1"
        # upsert is a full replace
        db.upsert_org_runtime_config(conn, "o1", cloud_provider=None)
        row = db.get_org_runtime_config(conn, "o1")
        assert row["cloud_provider"] is None and row["secrets_manager_arn"] is None
    finally:
        conn.close()


def test_put_admin_200_member_403(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-x", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-x", "member-u", role="member")

    assert client.put("/api/orgs/org-x/runtime-config", json=_AZURE, headers=_h(member)).status_code == 403
    r = client.put("/api/orgs/org-x/runtime-config", json=_AZURE, headers=_h(admin))
    assert r.status_code == 200, r.text
    assert r.json()["cloud_provider"] == "azure"

    got = client.get("/api/orgs/org-x/runtime-config", headers=_h(member))
    assert got.status_code == 200
    assert got.json()["key_vault_uri"] == "https://acme.vault.azure.net/"
    assert got.json()["configured"] is True


def test_get_defaults_when_unconfigured(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-y", "m", role="member")
    body = client.get("/api/orgs/org-y/runtime-config", headers=_h(member)).json()
    assert "deployment_model" not in body
    assert body["cloud_provider"] is None
    assert body["key_vault_uri"] is None
    assert body["secrets_manager_arn"] is None
    assert body["secret_manager_project"] is None
    assert body["github_installation_id"] is None
    assert body["ado_organization"] is None
    assert body["ado_project"] is None
    assert body["updated_at"] is None
    assert body["updated_by"] is None
    assert body["configured"] is False


def test_binding_must_match_cloud_provider(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-z", "a", role="admin")
    bad = {"cloud_provider": "aws", "key_vault_uri": "https://acme.vault.azure.net/"}
    r = client.put("/api/orgs/org-z/runtime-config", json=bad, headers=_h(admin))
    assert r.status_code == 422


def test_binding_without_cloud_provider_rejected(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-z2", "a", role="admin")
    r = client.put(
        "/api/orgs/org-z2/runtime-config",
        json={"key_vault_uri": "https://acme.vault.azure.net/"},
        headers=_h(admin),
    )
    assert r.status_code == 422


def test_deployment_model_in_body_is_ignored_not_validated(tmp_path):
    """Unit R19 (ADR 0149): the switch is gone, so a stale client still sending
    `deployment_model` is silently ignored (pydantic extra) rather than validated or
    rejected — the route no longer knows the field exists."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-z3", "a", role="admin")
    r = client.put(
        "/api/orgs/org-z3/runtime-config", json={"deployment_model": "Z"}, headers=_h(admin)
    )
    assert r.status_code == 200, r.text
    assert "deployment_model" not in r.json()


def test_plaintext_secret_in_binding_rejected(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-z4", "a", role="admin")
    for cloud, field, token in [
        ("azure", "key_vault_uri", "sk-abcdef0123456789abcdef0123456789"),
        ("aws", "secrets_manager_arn", "AKIAIOSFODNN7EXAMPLESECRETVALUE"),
        ("gcp", "secret_manager_project", "ghp_0123456789abcdef0123456789abcdef0123"),
    ]:
        r = client.put(
            f"/api/orgs/org-z4/runtime-config",
            json={"cloud_provider": cloud, field: token},
            headers=_h(admin),
        )
        assert r.status_code == 422, (cloud, r.text)
    # and the store stays empty — nothing token-shaped landed
    conn = db.get_connection(db_path)
    try:
        assert db.get_org_runtime_config(conn, "org-z4") is None
    finally:
        conn.close()

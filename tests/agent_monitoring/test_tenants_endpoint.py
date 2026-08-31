"""unit P7 / spec phase-1/08 task 04 (ADR 0065) — `GET /api/tenants`, the
credential-free tenant list that backs the SPA switcher (§ API Contract).

The invariant under test: the payload never carries a secret-store binding
(`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project`) or any
credential, because this route has no per-tenant isolation and `tenant_id` is
not an authorization decision (ADR 0065 §6).
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _mint_pat(db_path: Path, org_id: str, user_id: str) -> str:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(
                conn, user_id, email=f"{user_id}@example.test", oidc_subject=None, display_name=user_id
            )
        db.add_org_member(conn, org_id, user_id, role="member")
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(
            conn, f"tok-{org_id}", user_id, org_id, "test", token_hash, prefix, None
        )
    finally:
        conn.close()
    return plaintext


def _h(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}"}


_REGISTRY = [
    {
        "tenant_id": "acme",
        "deployment_model": "B",
        "github_installation_id": 4242,
        "repos": ["acme/api", "acme/web"],
        "environment": {
            "tenant_id": "acme",
            "cloud_provider": "azure",
            "azure": {"key_vault_uri": "https://acme.vault.azure.net/"},
        },
    },
    {
        "tenant_id": "globex",
        "deployment_model": "A",
        "repos": ["globex/monolith"],
        "environment": {
            "tenant_id": "globex",
            "cloud_provider": "aws",
            "aws": {"secrets_manager_arn": "arn:aws:secretsmanager:us-east-1:1:secret:globex"},
        },
    },
]


def test_lists_tenants_without_any_secret_binding(tmp_path, monkeypatch):
    reg = tmp_path / "tenants.json"
    reg.write_text(json.dumps(_REGISTRY), encoding="utf-8")
    monkeypatch.setenv("TENANT_REGISTRY_PATH", str(reg))
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)

    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-a", "u")

    r = client.get("/api/tenants", headers=_h(pat))
    assert r.status_code == 200, r.text
    body = r.json()
    assert [t["tenant_id"] for t in body] == ["acme", "globex"]
    assert body[0] == {
        "tenant_id": "acme",
        "deployment_model": "B",
        "repos": ["acme/api", "acme/web"],
        "cloud_provider": "azure",
    }
    assert body[1]["cloud_provider"] == "aws"

    flat = json.dumps(body)
    for forbidden in ("key_vault_uri", "secrets_manager_arn", "secret_manager_project",
                      "vault.azure.net", "arn:aws:secretsmanager", "installation"):
        assert forbidden not in flat


def test_empty_registry_returns_empty_list(tmp_path, monkeypatch):
    monkeypatch.setenv("TENANT_REGISTRY_PATH", str(tmp_path / "does-not-exist.json"))
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-b", "u")
    r = client.get("/api/tenants", headers=_h(pat))
    assert r.status_code == 200
    assert r.json() == []


def test_unreadable_registry_degrades_to_empty_list(tmp_path, monkeypatch):
    reg = tmp_path / "broken.json"
    reg.write_text("{ not json", encoding="utf-8")
    monkeypatch.setenv("TENANT_REGISTRY_PATH", str(reg))
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "org-c", "u")
    r = client.get("/api/tenants", headers=_h(pat))
    assert r.status_code == 200
    assert r.json() == []


def test_unauthenticated_is_401(tmp_path):
    app, _ = _app(tmp_path)
    client = TestClient(app)
    assert client.get("/api/tenants").status_code == 401

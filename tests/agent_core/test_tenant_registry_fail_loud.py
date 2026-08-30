"""unit P7 / spec phase-1/08 task 03 (ADR 0065 §5) — the tenant registry fails loudly on
a *contradictory or broken* config, at load (file path) or first-resolve (hosted path),
naming the offending entry — instead of routing silently to no tenant and surfacing as a
webhook 404 later. A genuine miss against a valid registry still returns ``None``.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent_core import hosted_client
from agent_core.tenant_registry import TenantRegistry, TenantRegistryError
from agent_monitoring import api, auth, db


def _write(tmp_path: Path, entries: list) -> Path:
    p = tmp_path / "tenants.json"
    p.write_text(json.dumps(entries))
    return p


def test_duplicate_repo_mapping_raises_at_construction(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    path = _write(tmp_path, [
        {"tenant_id": "org-a", "repos": ["acme/shared"]},
        {"tenant_id": "org-b", "repos": ["acme/shared"]},
    ])
    with pytest.raises(TenantRegistryError) as exc:
        TenantRegistry(registry_path=path)
    assert "acme/shared" in str(exc.value)
    assert "org-a" in str(exc.value) and "org-b" in str(exc.value)


def test_duplicate_installation_id_raises_at_construction(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    path = _write(tmp_path, [
        {"tenant_id": "org-a", "github_installation_id": 42},
        {"tenant_id": "org-b", "github_installation_id": 42},
    ])
    with pytest.raises(TenantRegistryError) as exc:
        TenantRegistry(registry_path=path)
    assert "42" in str(exc.value)
    assert "org-a" in str(exc.value) and "org-b" in str(exc.value)


def test_malformed_entry_raises_at_construction_not_at_lookup(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    path = _write(tmp_path, [
        {"tenant_id": "org-a", "repos": ["acme/one"]},
        {"tenant_id": "org-b", "deployment_model": "not-a-model"},
    ])
    with pytest.raises(TenantRegistryError) as exc:
        TenantRegistry(registry_path=path)
    assert "org-b" in str(exc.value)


def test_unreadable_json_raises_at_construction(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    p = tmp_path / "tenants.json"
    p.write_text("{ this is not json")
    with pytest.raises(TenantRegistryError):
        TenantRegistry(registry_path=p)


def test_missing_file_is_an_empty_registry_not_an_error(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    reg = TenantRegistry(registry_path=tmp_path / "nope.json")
    assert reg.list_tenants() == []
    assert reg.lookup_by_repo("who/what") is None


def test_unknown_repo_against_valid_registry_still_returns_none(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    path = _write(tmp_path, [{"tenant_id": "org-a", "repos": ["acme/one"]}])
    reg = TenantRegistry(registry_path=path)
    assert reg.lookup_by_repo("acme/unheard-of") is None
    assert reg.lookup_by_tenant_id("org-z") is None


# --- hosted path -----------------------------------------------------------------

def _mint_pat(db_path: Path, org_id: str, user_id: str) -> str:
    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, org_id, name=org_id)
        db.create_user(conn, user_id, email=f"{user_id}@e.test", oidc_subject=None, display_name=user_id)
        db.add_org_member(conn, org_id, user_id, role="member")
        db.upsert_org_runtime_config(conn, org_id, deployment_model="B", cloud_provider="gcp",
                                     secret_manager_project="p-01", github_installation_id=5)
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(conn, "t", user_id, org_id, "test", token_hash, prefix, None)
    finally:
        conn.close()
    return plaintext


@pytest.fixture
def hosted_env(tmp_path, monkeypatch):
    for k, v in {
        "AGENT_MONITORING_OIDC_ISSUER": "https://issuer.example.test",
        "AGENT_MONITORING_OIDC_CLIENT_ID": "test-client",
        "AGENT_MONITORING_OIDC_CLIENT_SECRET": "test-client-secret",
        "AGENT_MONITORING_SESSION_SECRET": "x" * 40,
    }.items():
        monkeypatch.setenv(k, v)
    auth.reset_auth_config_cache()
    db_path = tmp_path / "m.db"
    client = TestClient(api.create_app(db_path=db_path))
    pat = _mint_pat(db_path, "real-org", "u")

    def routed(*, api_url, pat, timeout=10.0, **selectors):  # noqa: ARG001
        params = {k: v for k, v in selectors.items() if v is not None}
        resp = client.get("/api/runtime/tenant-config", params=params,
                          headers={"Authorization": f"Bearer {pat}"})
        if resp.status_code != 200:
            raise hosted_client.HostedClientError(f"{resp.status_code}: {resp.text}")
        return resp.json()

    monkeypatch.setattr(hosted_client, "get_runtime_tenant_config", routed)
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", pat)
    yield


def test_hosted_unknown_tenant_id_raises_named_error(hosted_env):
    reg = TenantRegistry()
    with pytest.raises(TenantRegistryError) as exc:
        reg.lookup_by_tenant_id("org_does_not_exist")
    assert "org_does_not_exist" in str(exc.value)


def test_hosted_discovery_miss_still_returns_none(hosted_env):
    reg = TenantRegistry()
    assert reg.lookup_by_repo("nobody/nothing") is None
    assert reg.lookup_by_installation(999999) is None
